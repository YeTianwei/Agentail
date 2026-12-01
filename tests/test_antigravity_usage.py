"""Antigravity usage limits from `agy -p /usage` (daemon/usage_antigravity.py).

Never runs a real agy or ssh: agy is a shell script in a temporary dir, the "server" is
tests/fakessh.py with its own temporary HOME, and PATH is pinned so the developer's own agy
(~/.local/bin/agy) is never found."""

import ast
import asyncio
import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest
from test_claude_usage_api import _read, _until

from agentail import config, paths
from agentail.adapters.base import EventKind
from agentail.daemon import usage_antigravity as ag
from agentail.daemon.main import Daemon
from agentail.daemon.schedule import RemoteSchedule
from agentail.daemon.usage_claude_api import ERROR, NEEDS_LOGIN, FetchError, Schedule
from agentail.protocol import HookMessage
from agentail.usage import SOURCE_AGY, SOURCE_SERVER_AGY

FIXTURE = Path(__file__).parent / "fixtures" / "antigravity" / "usage-agy-1.5.21.json"
SAFE_PATH = "/usr/bin:/bin"
NOW = datetime(2026, 12, 1, 9, 22, tzinfo=UTC).timestamp()


def _body():
    return json.loads(FIXTURE.read_text())


def _rows(reading):
    return [
        (w.window_minutes, w.label, round(w.used_percent, 1), w.resets_at) for w in reading.windows
    ]


def _epoch(text):
    return int(datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp())


# ---- parsing --------------------------------------------------------------------------------


def test_parses_the_real_answer():
    r = ag.parse_usage(_body(), "local", NOW, SOURCE_AGY)
    assert r is not None and (r.agent, r.host, r.source, r.plan) == (
        "antigravity",
        "local",
        "agy",
        None,
    )
    assert _rows(r) == [
        # an unused bucket's 1970 reset time means "no reset time", not "already reset"
        (300, "Claude and GPT", 0.0, None),
        (300, "Gemini", 4.0, _epoch("2026-12-01T13:36:33Z")),
        (10080, "Claude and GPT", 0.0, None),
        (10080, "Gemini", 1.8, _epoch("2026-12-08T08:36:33Z")),
    ]


def test_answer_is_untrusted():
    body = _body()
    groups = body["command"]["data"]["groups"]
    groups[0]["name"] = "Gemini <b>&</b> friends with a very long name indeed"
    buckets = groups[0]["buckets"]
    buckets[0]["remaining_fraction"] = "0.5"  # not a number
    buckets[1]["window"] = "monthly"  # unknown window
    groups[1]["buckets"][0]["remaining_fraction"] = -3  # clamped to 100% used
    groups[1]["buckets"][1]["disabled"] = True
    groups.append("junk")
    groups.append({"name": 7, "buckets": [None, {"window": "5h", "remaining_fraction": True}]})
    r = ag.parse_usage(body, "local", NOW, SOURCE_AGY)
    assert _rows(r) == [(10080, "Claude and GPT", 100.0, None)]
    assert ag.group_label("Gemini <b>&</b> friends") == "Gemini b b friends"
    assert len(ag.group_label("x" * 80)) == 24
    assert ag.group_label("<>&") is None and ag.group_label(None) is None


def test_statusline_style_quota_is_a_fallback():
    body = {
        "plan_tier": "Pro",
        "quota": {
            "gemini-weekly": {"remaining_fraction": 0.75, "reset_time": "2026-12-08T08:36:33Z"},
            "3p-5h": {"remaining_fraction": 1, "reset_in_seconds": 600},
            "odd": {"remaining_fraction": 0.1},
        },
    }
    r = ag.parse_usage(body, "local", NOW, SOURCE_AGY)
    assert r.plan == "pro"
    assert _rows(r) == [
        (300, "Claude and GPT", 0.0, int(NOW + 600)),
        (10080, "Gemini", 25.0, _epoch("2026-12-08T08:36:33Z")),
    ]


@pytest.mark.parametrize(
    ("code", "out", "state", "detail"),
    [
        (2, b"", "no_quota", "API key"),
        (1, b"Error: something", ERROR, "code 1"),
        (0, b"not json", ERROR, "not JSON"),
        (
            0,
            json.dumps({"status": "ERROR", "error": "please sign in first"}).encode(),
            NEEDS_LOGIN,
            "run agy once",
        ),
        (3, json.dumps({"status": "ERROR", "error": "boom"}).encode(), ERROR, "code 3"),
        (
            0,
            json.dumps({"status": "SUCCESS", "command": {"data": {"groups": []}}}).encode(),
            "no_quota",
            "no quota",
        ),
    ],
)
def test_interpret_failures(code, out, state, detail):
    with pytest.raises(FetchError) as err:
        ag.interpret(code, out, "local", NOW, SOURCE_AGY)
    assert err.value.state == state and detail in err.value.detail
    assert "boom" not in err.value.detail and "sign in first" not in err.value.detail


# ---- running agy here -----------------------------------------------------------------------


def _fake_agy(d: Path, body: str, name: str = "agy") -> Path:
    """An agy that records its arguments and working dir, then runs ``body`` (sh)."""
    d.mkdir(parents=True, exist_ok=True)
    agy = d / name
    agy.write_text(
        f'#!/bin/sh\nprintf "%s\\n" "$PWD" "$@" > "{d}/args"\n{body}\n', encoding="utf-8"
    )
    agy.chmod(0o755)
    return agy


@pytest.fixture
def safe_path(monkeypatch):
    monkeypatch.setenv("PATH", SAFE_PATH)


async def test_fetch_local_runs_agy_in_its_own_dir(isolated_home, safe_path, tmp_path):
    agy = _fake_agy(tmp_path / "bin", f"cat '{FIXTURE}'")
    r = await ag.fetch_local(lambda: str(agy))
    assert r.source == SOURCE_AGY and len(r.windows) == 4
    cwd, *args = (tmp_path / "bin" / "args").read_text().splitlines()
    assert args == ["-p", "/usage", "--output-format", "json"]
    assert Path(cwd) == paths.agentail_home() / "agy-cwd" and not any(Path(cwd).iterdir())


async def test_fetch_local_failures(isolated_home, safe_path, tmp_path, monkeypatch):
    with pytest.raises(FetchError) as err:
        await ag.fetch_local(lambda: None)
    assert err.value.state == "missing"
    agy = _fake_agy(tmp_path / "bin", "exit 2")
    with pytest.raises(FetchError) as err:
        await ag.fetch_local(lambda: str(agy))
    assert err.value.state == "no_quota"
    agy = _fake_agy(tmp_path / "slow", "sleep 30")
    with pytest.raises(FetchError) as err:
        await ag.run_agy([str(agy)], timeout=0.3)
    assert err.value.state == ERROR and "in time" in err.value.detail


def test_find_agy_looks_where_the_installers_put_it(isolated_home, safe_path, monkeypatch):
    assert ag.find_agy() is None
    ext = _fake_agy(isolated_home / ".gemini" / "bin", "true")  # the VS Code extension's copy
    assert ag.find_agy() == str(ext)
    cli = _fake_agy(isolated_home / ".local" / "bin", "true")  # the CLI installer's
    assert ag.find_agy() == str(cli)


# ---- running agy on a server ----------------------------------------------------------------


def test_script_is_python36():
    ast.parse(ag.SCRIPT, feature_version=(3, 6))


def _run_script(home, timeout="5"):
    return subprocess.run(
        [sys.executable, "-c", ag.SCRIPT, timeout, *ag.AGY_ARGS],
        env={"HOME": str(home), "PATH": SAFE_PATH},
        capture_output=True,
        timeout=30,
        check=True,
    )


def test_script_finds_agy_and_relays_only_its_answer(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    assert json.loads(_run_script(home).stdout) == {"state": "missing"}
    _fake_agy(home / ".gemini" / "bin", f"cat '{FIXTURE}'; echo secret >&2; exit 0")
    out = json.loads(_run_script(home).stdout)
    assert out["state"] == "ran" and out["exit"] == 0
    assert json.loads(out["stdout"]) == _body()
    assert b"secret" not in _run_script(home).stdout  # stderr is dropped
    cwd, *args = (home / ".gemini" / "bin" / "args").read_text().splitlines()
    assert cwd == str(home / ".agentail" / "agy-cwd") and args == list(ag.AGY_ARGS)
    r = ag.parse_output(_run_script(home).stdout, "gpu1", NOW)
    assert (r.host, r.source, len(r.windows)) == ("gpu1", SOURCE_SERVER_AGY, 4)

    _fake_agy(home / ".local" / "bin", "sleep 30")
    assert json.loads(_run_script(home, timeout="0.5").stdout) == {"state": "timeout"}


def test_parse_output_failures():
    for raw, state in (
        (b"", ERROR),
        (b'{"state": "missing"}', "missing"),
        (b'{"state": "timeout"}', ERROR),
        (b'{"state": "ran", "exit": "0", "stdout": ""}', ERROR),
        (b'{"state": "ran", "exit": 2, "stdout": ""}', "no_quota"),
    ):
        with pytest.raises(FetchError) as err:
            ag.parse_output(raw, "gpu1", NOW)
        assert err.value.state == state


def test_remote_argv_passes_only_constants():
    import shlex

    argv = ag.remote_argv("ssh", "gpu1", "/usr/bin/python3")
    assert argv[-2] == "gpu1"
    assert shlex.split(argv[-1]) == [
        "/usr/bin/python3",
        "-c",
        ag.SCRIPT,
        str(int(ag.TIMEOUT_S)),
        *ag.AGY_ARGS,
    ]


# ---- the schedule ---------------------------------------------------------------------------


def _controller(**kw):
    out = {"readings": [], "status": [], "dropped": []}
    c = ag.AntigravityUsage(
        on_reading=out["readings"].append,
        on_status=out["status"].append,
        drop_source=out["dropped"].append,
        host_state=lambda alias: "connected",
        **kw,
    )
    return c, out


async def test_off_never_runs_agy(isolated_home, safe_path, tmp_path):
    ran = []
    c, out = _controller(find=lambda: ran.append(1) or None)
    c.on_event("local", EventKind.STOP)
    c.panel_opened()
    c.tick()
    await asyncio.sleep(0.05)
    assert ran == [] and c.tasks() == [] and out["readings"] == []


async def test_switching_on_queries_and_off_drops(isolated_home, safe_path, tmp_path):
    agy = _fake_agy(tmp_path / "bin", f"cat '{FIXTURE}'")
    c, out = _controller(find=lambda: str(agy), schedule=Schedule(debounce=0.05, throttle=0.05))
    c.configure(True, False)
    assert c.status["state"] == "pending"
    c.tick()
    await asyncio.gather(*c.tasks())
    assert c.status["state"] == "ok" and "ok_ts" in c.status
    assert [r.source for r in out["readings"]] == [SOURCE_AGY]
    # a Stop on any host asks again after the debounce
    c.on_event("gpu1", EventKind.STOP)
    await asyncio.sleep(0.1)
    c.tick()
    await asyncio.gather(*c.tasks())
    assert len(out["readings"]) == 2
    c.configure(False, False)
    assert c.status["state"] == "off" and out["dropped"] == [SOURCE_AGY]


async def test_missing_agy_waits_for_the_panel(isolated_home, safe_path):
    c, out = _controller(find=lambda: None, schedule=Schedule(throttle=0, panel_stale=0))
    c.configure(True, False)
    c.tick()
    await asyncio.gather(*c.tasks())
    assert (c.status["state"], c.status["detail"]) == (
        "missing",
        "agy is not installed on this computer",
    )
    c.on_event("local", EventKind.STOP)
    assert c.schedule.next_due(time.monotonic()) is None  # no background retries
    assert c.schedule.panel_opened(time.monotonic() + 1)  # the panel tries again


# ---- the daemon -----------------------------------------------------------------------------


def _stop_msg():
    return HookMessage(
        agent="antigravity",
        event="Stop",
        mode="fire",
        ts=time.time(),
        ppid=1,
        cwd="/w",
        stdin=json.dumps({"conversationId": "c1", "hookEventName": "Stop", "cwd": "/w"}),
    )


async def test_daemon_runs_agy_here_and_on_a_server(
    runtime_env, fake_ssh, short_tmp, monkeypatch, safe_path
):
    from agentail.config import Host, save_host

    local = _fake_agy(short_tmp / "lbin", f"cat '{FIXTURE}'")
    monkeypatch.setattr(ag, "find_agy", lambda: str(local))
    server_home = fake_ssh.add_host("gpu1")
    _fake_agy(server_home / ".local" / "bin", f"cat '{FIXTURE}'")
    save_host(Host("gpu1", agents=("antigravity",), python=sys.executable))
    config.set_claude_usage_api(True, agent="antigravity")

    d = Daemon(codex_usage_home=short_tmp / "none", ssh=str(fake_ssh.path), hosts_poll=0.05)
    d.antigravity.schedule = Schedule(debounce=0.1, throttle=0.1)
    d.antigravity._remote_schedule = lambda: RemoteSchedule(debounce=0.1, interval=0.1)
    task = asyncio.create_task(d.run(handle_signals=False))
    await asyncio.wait_for(d.started.wait(), 5)
    try:
        r, w = await asyncio.open_unix_connection(str(paths.ui_sock()))
        snap = await _read(r)
        assert snap["usage_api"]["antigravity"]["used"] is True  # gpu1 is set up for it
        msg = await _until(r, lambda m: m["type"] == "usage_update")
        assert (msg["usage"]["host"], msg["usage"]["source"]) == ("local", "agy")
        assert [x["label"] for x in msg["usage"]["windows"]] == [
            "Claude and GPT",
            "Gemini",
            "Claude and GPT",
            "Gemini",
        ]
        d._set_host("gpu1", "connected", "")
        # the servers' switch is off: agy is not run there
        await d.handle("gpu1", _stop_msg())
        await asyncio.sleep(0.4)
        assert not (server_home / ".local" / "bin" / "args").exists()
        config.set_claude_usage_api(servers=True, agent="antigravity")
        await _until(
            r,
            lambda m: (
                m["type"] == "usage_api_status"
                and m["agent"] == "antigravity"
                and m["status"]["servers"]
            ),
        )
        await d.handle("gpu1", _stop_msg())
        msg = await _until(
            r, lambda m: m["type"] == "usage_update" and m["usage"]["host"] == "gpu1"
        )
        assert msg["usage"]["source"] == "server_agy"
        # switching the servers off drops what they reported
        config.set_claude_usage_api(servers=False, agent="antigravity")
        msg = await _until(r, lambda m: m["type"] == "usage_remove")
        assert (msg["host"], msg["agent"]) == ("gpu1", "antigravity")
        config.set_claude_usage_api(False, agent="antigravity")
        msg = await _until(r, lambda m: m["type"] == "usage_remove")
        assert (msg["host"], msg["agent"]) == ("local", "antigravity")
        w.close()
    finally:
        d.stop()
        await asyncio.wait_for(task, 5)


def test_config_round_trip(runtime_env):
    sw = config.load_usage_switches()
    assert (sw.agy_local, sw.agy_servers, sw.agy_decided) == (False, False, False)
    config.set_claude_usage_api(True, servers=False, agent="antigravity")
    sw = config.load_usage_switches()
    assert (sw.agy_local, sw.agy_servers, sw.agy_decided) == (True, False, True)
    assert (sw.claude_api, sw.claude_api_servers) == (None, None)  # Claude's untouched
    config.set_claude_usage_api(enabled=False)
    assert config.load_usage_switches().agy_local is False
    text = paths.settings_file().read_text()
    assert "antigravity_agy = true" in text and "antigravity_agy_servers = false" in text
    assert os.stat(paths.settings_file()).st_size > 0


# ---- doctor, the CLI and install-local ------------------------------------------------------


def test_doctor_rows(runtime_env, isolated_home):
    from agentail import doctor

    def rows(snap=None):
        return {c.name: c for c in doctor.agy_usage_checks(snap, now=1000.0)}

    assert rows() == {}  # Antigravity is not set up here: nothing to say
    (isolated_home / ".gemini" / "antigravity").mkdir(parents=True)
    c = rows()["antigravity usage"]
    assert c.status == doctor.INFO and c.hint == "agentail usage-api on --agent antigravity"
    config.set_claude_usage_api(True, agent="antigravity")

    def status(**s):
        return rows({"usage_api": {"antigravity": s}})["antigravity usage"]

    assert status(state="ok", ok_ts=940.0).status == doctor.OK
    c = status(state="missing", detail="agy is not installed on this computer")
    assert c.status == doctor.WARN and "agy" in c.hint
    assert status(state="no_quota", detail="x").status == doctor.INFO
    assert status(state="needs_login", detail="x").hint == "run agy once and sign in"
    assert rows({"usage_api": {}})["antigravity usage"].status == doctor.WARN  # older daemon


def test_cli_switches_antigravity_only(runtime_env, capsys):
    from agentail import cli

    assert cli.main(["usage-api", "on", "--agent", "antigravity"]) == 0
    assert "agy -p /usage" in capsys.readouterr().out
    sw = config.load_usage_switches()
    assert (sw.agy_local, sw.agy_servers, sw.claude_api) == (True, False, None)
    assert cli.main(["usage-api", "on", "--agent", "antigravity", "--servers"]) == 0
    assert config.load_usage_switches().agy_servers is True
    assert cli.main(["usage-api", "off", "--agent", "antigravity", "--all"]) == 0
    sw = config.load_usage_switches()
    assert (sw.antigravity_agy, sw.antigravity_agy_servers) == (False, False)
    assert cli.main(["usage-api", "on"]) == 0  # no --agent: Claude, as before
    assert config.load_usage_switches().claude_api is True


def test_install_local_offers_it_once(runtime_env, isolated_home):
    from agentail.install.local import install_local

    (isolated_home / ".gemini" / "antigravity").mkdir(parents=True)
    lines: list[str] = []
    assert install_local(out=lines.append) == 0
    assert ag.OFFER in lines
    config.set_claude_usage_api(False, agent="antigravity")
    lines.clear()
    assert install_local(out=lines.append) == 0
    assert ag.OFFER not in lines and ag.NOTE not in lines
