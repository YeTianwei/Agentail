"""Antigravity usage limits, from Antigravity's own CLI and nothing else.

Antigravity's terms forbid using its login (OAuth tokens) in third-party software but allow
running the unmodified CLI headless (https://antigravity.google/docs/faq, checked 2026-12-01).
So the daemon never reads a token, a credentials file or an internal endpoint: it runs

    agy -p /usage --output-format json

which answers from the CLI itself, without starting a turn, spending quota or leaving a
conversation behind (changelog, CLI 1.1.11), here (``[usage] antigravity_agy``) and on each
server over ssh (``antigravity_agy_servers``). Both switches are off until the user turns them
on (config.UsageSwitches); off, no process is ever started. Design: docs/usage-antigravity.md.

The answer (verified with agy 1.5.21 on 2026-12-01,
tests/fixtures/antigravity/usage-agy-1.5.21.json): ``status`` ``"SUCCESS"`` and
``command.data.groups[]``, one per model group (``name`` "Gemini Models", "Claude and GPT
models"), each with ``buckets[]``: ``window`` ("5h" or "weekly"), ``remaining_fraction`` and
``reset_time`` (ISO, UTC). A bucket that has not been used has ``remaining_fraction`` 1 and
``reset_time`` "1970-01-01T00:00:00Z": no reset time, not a past one. There is no plan in it.
Every field is untrusted: numbers are validated by usage.make_window, the group name becomes
a short plain-text label, and nothing of the answer is logged.

agy exits with 2 for an account without quota (a ``GEMINI_API_KEY``; changelog). Where agy
is: the path install-local recorded from the user's shell, PATH, ``~/.local/bin/agy`` (the CLI
installer) and ``~/.gemini/bin/agy`` (the copy the VS Code extension ships and runs as its
``agy --hub`` backend; verified with extension 1.13.0, 2026-12-01). It runs in an empty dir
of its own, with stdin closed and stderr discarded.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
import shutil
import signal
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from agentail import paths, shellenv
from agentail.adapters.base import EventKind
from agentail.daemon.ingest import LOCAL_SOURCE
from agentail.daemon.schedule import RemoteSchedule
from agentail.daemon.usage_claude_api import (
    ERROR,
    NEEDS_LOGIN,
    OFF,
    OK,
    PENDING,
    FetchError,
    Schedule,
)
from agentail.sshexec import ssh_argv
from agentail.usage import (
    SOURCE_AGY,
    SOURCE_SERVER_AGY,
    UsageReading,
    clean_label,
    clean_plan,
    make_window,
    sorted_windows,
)

log = logging.getLogger(__name__)

AGENT = "antigravity"
AGY_ARGS = ("-p", "/usage", "--output-format", "json")
TIMEOUT_S = 30.0
REMOTE_TIMEOUT_S = 50.0  # ssh, python start-up and agy's own TIMEOUT_S
MAX_OUTPUT = 1024 * 1024
# The places agy is installed to, under $HOME, after PATH: the CLI installer's, then the copy
# the VS Code extension ships.
HOME_BIN_DIRS = (".local/bin", ".gemini/bin")
# agy runs here (under ~/.agentail), an empty dir: no workspace for it to look at.
WORK_DIR = "agy-cwd"

# States of the usage_api status besides usage_claude_api's OFF, PENDING, OK, NEEDS_LOGIN, ERROR.
MISSING = "missing"  # no agy on this computer
NO_QUOTA = "no_quota"  # the account has no quota to show (an API key, an enterprise plan)

# Shown by `agentail usage-api --agent antigravity` and by install-local once it is on.
NOTE = (
    "Antigravity usage (off until you turn it on): the daemon runs Antigravity's own CLI, "
    "`agy -p /usage --output-format json`, when an Antigravity turn ends or the panel opens, "
    "and shows the limits it prints. It reads no login or token. Without agy installed "
    "(~/.local/bin/agy, or the copy the VS Code extension keeps in ~/.gemini/bin) there is "
    "nothing to show. Switch it in the panel's settings (the gear, top right) or with "
    "`agentail usage-api on --agent antigravity`; `--servers` runs agy on each server instead."
)
# Shown by install-local while the user has not chosen and Antigravity is used here.
OFFER = (
    "Antigravity usage: Agentail can show your Antigravity limits by running `agy -p /usage`; "
    "turn it on in the panel's settings or with `agentail usage-api on --agent antigravity`."
)

_WINDOWS = {"5h": 300, "weekly": 10080}
# Before this, a reset time means "none" (agy writes the epoch for an unused bucket).
_NO_RESET_BEFORE = 86400 * 365
_LABEL_CHARS = re.compile(r"[^A-Za-z0-9 ._+-]")
# Words in an error that mean agy has no usable login. TODO(M0): agy's real wording when
# signed out is not known yet.
_LOGIN_WORDS = ("sign in", "signed in", "sign-in", "log in", "logged in", "login", "auth")


def _epoch(val: Any) -> float | None:
    if not isinstance(val, str):
        return None
    try:
        dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return None
    ts = dt.timestamp()
    return ts if ts >= _NO_RESET_BEFORE else None


def group_label(name: Any) -> str | None:
    """A group's name as a short plain-text label: "Gemini Models" -> "Gemini", "Claude and GPT
    models" -> "Claude and GPT". Characters a label cannot hold are dropped."""
    if not isinstance(name, str):
        return None
    text = " ".join(_LABEL_CHARS.sub(" ", name).split())
    if text.lower().endswith(" models"):
        text = text[: -len(" models")]
    return clean_label(text[:24].rstrip())


def _bucket_window(bucket: Any, label: str | None, minutes: int | None, now: float):
    if not isinstance(bucket, dict) or bucket.get("disabled") is True or minutes is None:
        return None
    left = bucket.get("remaining_fraction")
    if isinstance(left, bool) or not isinstance(left, (int, float)):
        return None  # TODO(M0): `remaining_amount` without a total cannot be a percentage
    reset = _epoch(bucket.get("reset_time"))
    if reset is None:
        secs = bucket.get("reset_in_seconds")
        if isinstance(secs, (int, float)) and not isinstance(secs, bool) and secs > 0:
            reset = now + secs
    return make_window(100.0 * (1.0 - left), minutes, reset, now, label)


def _quota_windows(quota: Any, now: float) -> list:
    """The statusLine's ``quota`` mapping (bucket id -> bucket, docs/cli/statusline), as a
    fallback: the id says the window ("gemini-5h") and the group ("gemini", "3p")."""
    out: list = []
    if not isinstance(quota, dict):
        return out
    names = {"gemini": "Gemini", "3p": "Claude and GPT"}
    for bucket_id, bucket in quota.items():
        if not isinstance(bucket_id, str) or "-" not in bucket_id:
            continue
        group, _, window = bucket_id.rpartition("-")
        label = names.get(group) or group_label(group)
        out.append(_bucket_window(bucket, label, _WINDOWS.get(window), now))
    return out


def parse_usage(body: Any, host: str, now: float, source: str) -> UsageReading | None:
    """The reading in agy's answer, None when it holds no usable limit."""
    if not isinstance(body, dict):
        return None
    windows: list = []
    command = body.get("command")
    data = command.get("data") if isinstance(command, dict) else None
    groups = data.get("groups") if isinstance(data, dict) else None
    for group in groups if isinstance(groups, list) else []:
        if not isinstance(group, dict):
            continue
        label = group_label(group.get("name"))
        buckets = group.get("buckets")
        for bucket in buckets if isinstance(buckets, list) else []:
            window = bucket.get("window") if isinstance(bucket, dict) else None
            minutes = _WINDOWS.get(window) if isinstance(window, str) else None
            windows.append(_bucket_window(bucket, label, minutes, now))
    if not any(windows):
        windows = _quota_windows(body.get("quota"), now)
    ordered = sorted_windows(windows)
    if not ordered:
        return None
    tier = body.get("plan_tier")  # statusLine only; /usage names no plan
    plan = clean_plan(tier.lower()) if isinstance(tier, str) else None
    return UsageReading(host, AGENT, ordered, now, plan, (), source)


def interpret(code: int | None, raw: bytes, host: str, now: float, source: str) -> UsageReading:
    """agy's exit code and stdout as a reading. Raises FetchError; its detail never repeats
    what agy printed."""
    if code == 2:
        raise FetchError(NO_QUOTA, "agy has no account quota to show (signed in with an API key?)")
    try:
        body = json.loads(raw)
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise FetchError(
            ERROR, f"agy exited with code {code}" if code else "agy's answer is not JSON"
        )
    if code != 0 or body.get("status") != "SUCCESS":
        error = body.get("error")
        if isinstance(error, str) and any(w in error.lower() for w in _LOGIN_WORDS):
            raise FetchError(NEEDS_LOGIN, "agy is not signed in: run agy once")
        raise FetchError(ERROR, f"agy exited with code {code}" if code else "agy reported an error")
    reading = parse_usage(body, host, now, source)
    if reading is None:
        raise FetchError(NO_QUOTA, "agy shows no quota for this account")
    return reading


# ---- this computer -------------------------------------------------------------------------


def find_agy() -> str | None:
    """The agy install-local recorded from the user's shell (shellenv), if it is still
    executable, else agy on PATH, in ``~/.local/bin`` or in ``~/.gemini/bin``."""
    recorded = shellenv.recorded_binary("agy")
    if recorded:
        return recorded
    path = os.pathsep.join(
        [os.environ.get("PATH", ""), *(str(Path.home() / d) for d in HOME_BIN_DIRS)]
    )
    return shutil.which("agy", path=path)


def work_dir() -> Path:
    d = paths.agentail_home() / WORK_DIR
    paths.ensure_private_dir(d)
    return d


async def run_agy(argv: list[str], timeout: float = TIMEOUT_S) -> tuple[int | None, bytes]:
    """Run ``argv`` (agy and AGY_ARGS): its exit code and stdout. Raises FetchError."""
    env = {**os.environ, **shellenv.daemon_proxies()}
    try:
        cwd = str(work_dir())
    except OSError:
        cwd = str(Path.home())
    try:
        proc = await asyncio.create_subprocess_exec(
            *argv,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            cwd=cwd,
            env=env,
            start_new_session=True,  # on a timeout its children go too
        )
    except OSError as exc:
        raise FetchError(ERROR, f"cannot run agy: {type(exc).__name__}") from None
    try:
        assert proc.stdout is not None
        raw = await asyncio.wait_for(proc.stdout.read(MAX_OUTPUT + 1), timeout)
        await asyncio.wait_for(proc.wait(), 5)
    except TimeoutError:
        raise FetchError(ERROR, "agy did not answer in time", transient=True) from None
    finally:
        if proc.returncode is None:
            with contextlib.suppress(OSError):
                os.killpg(proc.pid, signal.SIGKILL)
            with contextlib.suppress(Exception):
                await proc.wait()
    if len(raw) > MAX_OUTPUT:
        raise FetchError(ERROR, "agy's answer is too large")
    return proc.returncode, raw


async def fetch_local(find: Callable[[], str | None] | None = None) -> UsageReading:
    agy = (find or find_agy)()
    if not agy:
        raise FetchError(MISSING, "agy is not installed on this computer")
    code, raw = await run_agy([agy, *AGY_ARGS])
    return interpret(code, raw, LOCAL_SOURCE, time.time(), SOURCE_AGY)


# ---- a server ------------------------------------------------------------------------------

# Runs agy on a server and relays its exit code and stdout, nothing else. Arguments: agy's
# timeout in seconds, then agy's arguments. Python 3.6, stdlib only. TODO(M0): on a server the
# App reached with "Connect over SSH" (~/.antigravity-hub-server), whether an agy is there.
SCRIPT = r"""
import json, os, signal, subprocess, sys
def out(d):
    sys.stdout.write(json.dumps(d))
    sys.stdout.flush()
try:
    home = os.path.expanduser("~")
    dirs = [d for d in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(d)]
    dirs += [os.path.join(home, ".local", "bin"), os.path.join(home, ".gemini", "bin")]
    agy = None
    for d in dirs:
        p = os.path.join(d, "agy")
        if os.path.isfile(p) and os.access(p, os.X_OK):
            agy = p
            break
    if agy is None:
        out({"state": "missing"})
        sys.exit(0)
    cwd = os.path.join(home, ".agentail", "agy-cwd")
    try:
        os.makedirs(cwd, mode=0o700)
    except OSError:
        pass
    if not os.path.isdir(cwd):
        cwd = home
    try:
        proc = subprocess.Popen([agy] + sys.argv[2:], stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=cwd,
                                start_new_session=True)
    except Exception as exc:
        out({"state": "error", "detail": "cannot run agy: " + type(exc).__name__})
        sys.exit(0)
    try:
        data, _ = proc.communicate(timeout=float(sys.argv[1]))
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            proc.kill()
        proc.wait()
        out({"state": "timeout"})
        sys.exit(0)
    if len(data) > 1048576:
        out({"state": "error", "detail": "answer too large"})
    else:
        out({"state": "ran", "exit": proc.returncode, "stdout": data.decode("utf-8", "replace")})
except Exception as exc:
    out({"state": "error", "detail": "helper failed: " + type(exc).__name__})
"""


def remote_argv(ssh: str, alias: str, python: str) -> list[str]:
    return ssh_argv(ssh, alias, [python or "python3", "-c", SCRIPT, str(int(TIMEOUT_S)), *AGY_ARGS])


def parse_output(raw: bytes, host: str, now: float) -> UsageReading:
    """SCRIPT's output as a reading. Raises FetchError."""
    try:
        out = json.loads(raw)
    except ValueError:
        out = None
    if not isinstance(out, dict):
        raise FetchError(ERROR, "no answer from the server")
    state = out.get("state")
    if state == "missing":
        raise FetchError(MISSING, "agy is not installed on the server")
    if state == "timeout":
        raise FetchError(ERROR, "agy on the server did not answer in time", transient=True)
    if state != "ran":
        raise FetchError(ERROR, "the query on the server failed")
    code, stdout = out.get("exit"), out.get("stdout")
    if isinstance(code, bool) or not isinstance(code, int) or not isinstance(stdout, str):
        raise FetchError(ERROR, "no answer from the server")
    return interpret(code, stdout.encode("utf-8"), host, now, SOURCE_SERVER_AGY)


async def fetch_remote(
    argv: list[str], host: str, timeout: float = REMOTE_TIMEOUT_S
) -> UsageReading:
    """Run ``remote_argv``'s command and parse its output. Raises FetchError."""
    try:
        proc = await asyncio.create_subprocess_exec(
            *argv,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
    except OSError as exc:
        raise FetchError(ERROR, f"cannot run ssh: {type(exc).__name__}") from None
    limit = 4 * MAX_OUTPUT  # stdout as a JSON string may be escaped
    try:
        assert proc.stdout is not None
        raw = await asyncio.wait_for(proc.stdout.read(limit + 1), timeout)
        await asyncio.wait_for(proc.wait(), 5)
    except TimeoutError:
        raise FetchError(ERROR, "the server did not answer in time", transient=True) from None
    finally:
        if proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            with contextlib.suppress(Exception):
                await proc.wait()
    if len(raw) > limit:
        raise FetchError(ERROR, "answer too large")
    if proc.returncode == 255:
        raise FetchError(ERROR, "ssh failed", transient=True)
    return parse_output(raw, host, time.time())


# ---- when to ask ---------------------------------------------------------------------------


class AntigravityUsage:
    """The two switches, their schedules and their queries; the daemon feeds it events and
    the panel's openings, and gets readings (``on_reading``) and the usage_api status
    (``on_status``) back. Same rules as Claude's queries (docs/usage-api-design.md section 5):

    - this computer: once when switched on (and at start), 15 s after the last Antigravity
      Stop on any host (the servers are assumed to use the same account), when the panel
      opens and the reading is a minute old; never more than once a minute, with backoff on
      errors. No agy, no quota or no login stop the background queries until the panel opens;
    - each server set up for Antigravity: after a Stop there, when the panel opens (once
      Antigravity was seen there), at most once a minute, backing off on failures;
    - a switch turned off cancels its queries and drops what it had fetched
      (``drop_source``); off, no process is ever started.
    """

    def __init__(
        self,
        on_reading: Callable[[UsageReading], None],
        on_status: Callable[[dict[str, Any]], None],
        drop_source: Callable[[str], None],
        host_state: Callable[[str], str | None],
        ssh: str = "ssh",
        schedule: Schedule | None = None,
        remote_schedule: Callable[[], RemoteSchedule] = RemoteSchedule,
        find: Callable[[], str | None] | None = None,
        remote_timeout: float = REMOTE_TIMEOUT_S,
    ) -> None:
        self._on_reading = on_reading
        self._on_status = on_status
        self._drop_source = drop_source
        self._host_state = host_state
        self._ssh = ssh
        self.schedule = schedule or Schedule()
        self._remote_schedule = remote_schedule
        self._find = find
        self._remote_timeout = remote_timeout
        self.local_on = False
        self.servers_on = False
        self._hosts: dict[str, Any] = {}  # alias -> config.Host, those set up for Antigravity
        self.servers: dict[str, RemoteSchedule] = {}
        self._task: asyncio.Task[None] | None = None
        self._tasks: dict[str, asyncio.Task[None]] = {}
        # The usage_api record of the UI protocol. ``used``: Antigravity is set up here or on a
        # server, so the panel offers the switches.
        self.status: dict[str, Any] = {"state": OFF, "detail": "", "servers": False, "used": False}

    # -- inputs from the daemon ----------------------------------------------------------------

    def configure(self, local: bool, servers: bool) -> None:
        """The switches as config.toml says (both already off while usage is off)."""
        if servers != self.servers_on:
            self.servers_on = servers
            log.info("Antigravity usage on the servers %s", "on" if servers else "off")
            if not servers:
                for task in self._tasks.values():
                    task.cancel()
                self._drop_source(SOURCE_SERVER_AGY)
        if local != self.local_on:
            self.local_on = local
            log.info("Antigravity usage on this computer %s", "on" if local else "off")
            if local:
                self.schedule.reset()
                self._set_state(PENDING)
            else:
                if self._task is not None:
                    self._task.cancel()
                self._set_state(OFF)
                self._drop_source(SOURCE_AGY)
        self._publish()

    def set_hosts(self, hosts: dict[str, Any]) -> None:
        """The configured servers (alias -> config.Host); only those set up for Antigravity
        count."""
        self._hosts = {a: h for a, h in hosts.items() if AGENT in h.agents}
        for alias in [a for a in self.servers if a not in self._hosts]:
            del self.servers[alias]
            task = self._tasks.pop(alias, None)
            if task is not None:
                task.cancel()
        self._publish()

    def on_event(self, host: str, kind: EventKind) -> None:
        """An Antigravity event from ``host``."""
        now = time.monotonic()
        if kind is EventKind.STOP:
            self.schedule.record_stop(now)
        if host == LOCAL_SOURCE:
            return
        sched = self._server(host)
        if sched is not None:
            sched.seen = True
            if kind is EventKind.STOP and self.servers_on:
                sched.record_stop(now)

    def panel_opened(self, with_readings: set[str] = frozenset()) -> None:
        """Someone opened the panel. ``with_readings``: hosts with an Antigravity reading."""
        now = time.monotonic()
        if self.local_on and self.schedule.panel_opened(now):
            self._start_local(now)
        if not self.servers_on:
            return
        for alias in list(self._hosts):
            sched = self._server(alias)
            if sched is None:
                continue
            if alias in with_readings:
                sched.seen = True
            if sched.panel_opened(now):
                self._start_server(alias, now)

    def tick(self) -> None:
        """Start the queries that are due. Called from the daemon's loop every few seconds."""
        now = time.monotonic()
        if self.local_on:
            due = self.schedule.next_due(now)
            if due is not None and now >= due:
                self._start_local(now)
        if self.servers_on:
            for alias, sched in list(self.servers.items()):
                due = sched.next_due()
                if due is not None and now >= due:
                    self._start_server(alias, now)

    def tasks(self) -> list[asyncio.Task[None]]:
        return [t for t in (self._task, *self._tasks.values()) if t is not None]

    def close(self) -> None:
        for task in self.tasks():
            task.cancel()

    # -- this computer --------------------------------------------------------------------------

    def _start_local(self, now: float) -> None:
        if self._task is not None and not self._task.done():
            return
        self.schedule.record_start(now)
        self._task = asyncio.get_running_loop().create_task(self._local_query())

    async def _local_query(self) -> None:
        try:
            reading = await fetch_local(self._find)
        except FetchError as exc:
            # No agy, no quota, no login: wait for the panel (the user may fix it) instead of
            # retrying in the background.
            stop = exc.state in (MISSING, NO_QUOTA, NEEDS_LOGIN)
            self.schedule.record_failure(
                NEEDS_LOGIN if stop else ERROR, time.monotonic(), exc.retry_after
            )
            log.info("Antigravity usage: %s", exc.detail)
            if self.local_on:
                self._set_state(exc.state, exc.detail)
            return
        except Exception:  # an unexpected answer must never take the daemon down
            self.schedule.record_failure(ERROR, time.monotonic())
            log.exception("Antigravity usage query failed")
            if self.local_on:
                self._set_state(ERROR, "unexpected error, see the log")
            return
        self.schedule.record_success()
        if not self.local_on:  # switched off while agy was running
            return
        self._set_state(OK)
        self._on_reading(reading)

    # -- the servers ----------------------------------------------------------------------------

    def _server(self, alias: str) -> RemoteSchedule | None:
        if alias not in self._hosts:
            return None
        if alias not in self.servers:
            self.servers[alias] = self._remote_schedule()
        return self.servers[alias]

    def _start_server(self, alias: str, now: float) -> None:
        if self._host_state(alias) != "connected":
            return  # ssh would fail too; a later Stop or panel opening tries again
        task = self._tasks.get(alias)
        if task is not None and not task.done():
            return
        self.servers[alias].record_start(now)
        self._tasks[alias] = asyncio.get_running_loop().create_task(self._server_query(alias))

    async def _server_query(self, alias: str) -> None:
        host = self._hosts.get(alias)
        if host is None:
            return
        argv = remote_argv(self._ssh, alias, host.python)
        try:
            reading = await fetch_remote(argv, alias, self._remote_timeout)
        except FetchError as exc:
            self._server_result(alias, False)
            log.info("Antigravity usage on %s: %s", alias, exc.detail)
            return
        except Exception:  # a broken server must never take the daemon down
            self._server_result(alias, False)
            log.exception("Antigravity usage on %s failed", alias)
            return
        self._server_result(alias, True)
        if alias in self._hosts and self.servers_on:
            self._on_reading(reading)

    def _server_result(self, alias: str, ok: bool) -> None:
        sched = self.servers.get(alias)
        if sched is not None:
            sched.record_result(ok)

    # -- status ---------------------------------------------------------------------------------

    def _used(self) -> bool:
        from agentail import agents

        spec = agents.get(AGENT)
        return bool(self._hosts) or (spec is not None and spec.used())

    def _set_state(self, state: str, detail: str = "") -> None:
        status = {**self.status, "state": state, "detail": detail}
        if state == OK:
            status["ok_ts"] = time.time()
        self.status = status
        self._publish(force=True)

    def _publish(self, force: bool = False) -> None:
        status = {**self.status, "servers": self.servers_on, "used": self._used()}
        if status == self.status and not force:
            return
        self.status = status
        self._on_status(dict(status))
