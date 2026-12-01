"""Antigravity token counts: the scanner reads each conversation's transcript.jsonl under
~/.gemini/<app_data_dir>/brain/<id>/.system_generated/logs/ (docs/token-stats-design.md).
Files are synthetic (tests/fixtures/antigravity/transcript-synthetic.jsonl), in temporary
HOMEs."""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from test_token_stats import _start, _until
from test_tokens_scanner import SCANNER, SECRET, by_id, jl, scan, tok

from agentail import paths
from agentail.config import Host, save_host
from agentail.daemon import token_stats
from agentail.daemon.schedule import RemoteSchedule
from agentail.daemon.tokens import AGENTS, clean_record
from agentail.protocol import HookMessage

FIXTURE = Path(__file__).parent / "fixtures" / "antigravity" / "transcript-synthetic.jsonl"
CONV = "2f879e20-30e0-4494-8830-9df0395a9838"


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    h.mkdir()
    monkeypatch.setenv("HOME", str(h))  # never the real ~/.gemini
    return h


def transcript(home: Path, conv: str = CONV, app: str = "antigravity") -> Path:
    return (
        home / ".gemini" / app / "brain" / conv / ".system_generated" / "logs" / "transcript.jsonl"
    )


def put_fixture(home: Path, conv: str = CONV, app: str = "antigravity") -> Path:
    path = transcript(home, conv, app)
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(FIXTURE, path)
    return path


def step(i, out=10, model="gemini-4-hydrogen-high", ts="2026-10-23T09:00:00Z", **kw):
    return {
        "type": "PLANNER_RESPONSE",
        "source": "MODEL",
        "status": "DONE",
        "step_index": i,
        "created_at": ts,
        "model": model,
        "input_tokens": 100,
        "output_tokens": out,
        "cache_read_tokens": 1000,
        "content": SECRET,
        **kw,
    }


def test_model_steps_become_records(home):
    put_fixture(home)
    got = by_id(scan(home, agents=["antigravity"]))
    assert sorted(got) == [f"{CONV}#1", f"{CONV}#3", f"{CONV}#5"]  # no RUNNING step, no text
    # [agent, id, session, ts, model, project, input, cache_write, cache_read, output, reasoning]
    assert got[f"{CONV}#3"] == [
        "antigravity",
        f"{CONV}#3",
        CONV,
        tok._ts("2026-10-23T08:00:11Z"),
        "gemini-4-hydrogen-high",
        None,
        2292,
        0,
        13586,
        101,
        0,
    ]
    assert got[f"{CONV}#5"][4] == "gemini-4-neon-high"
    assert SECRET not in json.dumps(got)
    # The daemon's store takes them as they are.
    assert all(clean_record(r, time.time()) is not None for r in got.values())
    assert "antigravity" in AGENTS and "antigravity" in tok.AGENTS


def test_every_app_data_dir_is_read_and_nothing_else(home):
    put_fixture(home, "a1", "antigravity")
    put_fixture(home, "c1", "antigravity-cli")
    put_fixture(home, "i1", "antigravity-ide")
    full = transcript(home, "a1").with_name("transcript_full.jsonl")
    jl(full, step(9))  # TODO(M0) in the scanner: the full transcript is not read
    jl(home / ".gemini" / "antigravity" / "brain" / "a1" / "scratch" / "x.jsonl", step(8))
    jl(
        home
        / ".gemini"
        / "other"
        / "brain"
        / "o1"
        / ".system_generated"
        / "logs"
        / "transcript.jsonl",
        step(1),
    )
    (home / ".gemini" / "antigravity" / "brain" / "tempmediaStorage").mkdir()
    sessions = {r[2] for r in scan(home, agents=["antigravity"])["records"]}
    assert sessions == {"a1", "c1", "i1"}
    # Without Antigravity in the request nothing under ~/.gemini is opened.
    assert scan(home, agents=["claude", "codex"])["records"] == []


def test_a_repeated_or_rewritten_step_counts_once(home):
    path = transcript(home)
    jl(path, step(1, out=10), step(1, out=30), step(2, out=5))
    first = scan(home, agents=["antigravity"])
    got = by_id(first)
    assert len(got) == 2 and got[f"{CONV}#1"][9] == 30  # merged, the largest count kept
    # Rewritten from the start (a new file): the same steps again, under the same ids.
    path.unlink()
    jl(path, step(1, out=30), step(2, out=5), step(3, out=7))
    again = by_id(scan(home, first["cursor"], agents=["antigravity"]))
    assert sorted(again) == [f"{CONV}#1", f"{CONV}#2", f"{CONV}#3"]
    assert again[f"{CONV}#1"][9] == 30


def test_the_cursor_reads_on_and_waits_for_a_whole_line(home):
    path = transcript(home)
    jl(path, step(1), step(2), end="")  # the second line is still being written
    first = scan(home, agents=["antigravity"])
    assert sorted(by_id(first)) == [f"{CONV}#1"]
    with path.open("a") as fh:
        fh.write("\n")
    second = scan(home, first["cursor"], agents=["antigravity"])
    assert sorted(by_id(second)) == [f"{CONV}#2"]
    assert scan(home, second["cursor"], agents=["antigravity"])["records"] == []


def test_junk_lines_and_values_are_skipped(home):
    path = transcript(home)
    jl(
        path,
        "not an object",
        step("3"),  # a step that is not a number
        step(True),
        step(-1),
        step(4, out="9"),  # a count that is not a number counts as 0; others remain
        {**step(5), "status": "ERROR"},
        {**step(6), "input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0},
        {**step(7), "created_at": "yesterday", "model": 42},
    )
    with path.open("a") as fh:
        fh.write('{"input_tokens": [}\n')
    got = by_id(scan(home, agents=["antigravity"]))
    assert sorted(got) == [f"{CONV}#4", f"{CONV}#7"]
    assert got[f"{CONV}#4"][9] == 0 and got[f"{CONV}#4"][6] == 100
    rec = got[f"{CONV}#7"]
    assert rec[4] is None and isinstance(rec[3], int)  # the file's mtime instead


def test_as_a_program_it_prints_only_numbers_and_ids(home):
    put_fixture(home)
    run = subprocess.run(
        [sys.executable, "-c", SCANNER.read_text()],
        input=json.dumps({"v": 1, "agents": ["antigravity"]}).encode(),
        env={"HOME": str(home), "PATH": "/usr/bin:/bin"},
        capture_output=True,
        timeout=30,
    )
    assert run.returncode == 0 and run.stderr == b""
    assert SECRET.encode() not in run.stdout and str(home).encode() not in run.stdout
    assert len(json.loads(run.stdout)["records"]) == 3


# ---- in the daemon ------------------------------------------------------------------------


@pytest.fixture
def fast(monkeypatch):
    monkeypatch.setattr(token_stats, "LOCAL_DEBOUNCE_S", 0.05)
    monkeypatch.setattr(token_stats, "PANEL_MIN_S", 0.0)
    monkeypatch.setattr(
        token_stats, "RemoteSchedule", lambda: RemoteSchedule(debounce=0.05, interval=0.2)
    )


def _now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _stop(conv):
    payload = {"conversationId": conv, "hookEventName": "Stop", "terminationReason": "NO_TOOL_CALL"}
    return HookMessage(
        agent="antigravity",
        event="Stop",
        mode="fire",
        ts=time.time(),
        ppid=1,
        cwd="/w",
        stdin=json.dumps(payload),
    )


async def test_this_computer_and_a_server_are_scanned(runtime_env, isolated_home, fake_ssh, fast):
    jl(transcript(isolated_home, "l1", "antigravity-cli"), step(1, out=10, ts=_now_iso()))
    server = fake_ssh.add_host("gpu7")
    jl(transcript(server, "r1"), step(1, out=7, ts=_now_iso()))
    save_host(Host("gpu7", agents=("antigravity",), python=sys.executable, home_id="h0me"))
    d, task = await _start(ssh=str(fake_ssh.path))
    try:
        r, w = await asyncio.open_unix_connection(str(paths.ui_sock()))
        snap = json.loads(await r.readline())
        tokens = snap["tokens"]
        if not tokens["today"]:  # the first scan may finish after the snapshot
            tokens = (await _until(r, lambda m: m["type"] == "tokens_update"))["tokens"]
        assert tokens["today"][0]["agent"] == "antigravity"
        assert tokens["today"][0]["counts"]["output"] == 10
        assert tokens["ranges"]["today"]["model"] == [
            ["antigravity", "gemini-4-hydrogen-high", 1110]
        ]

        # A turn ends here: the new step is read.
        jl(transcript(isolated_home, "l1", "antigravity-cli"), step(2, out=5, ts=_now_iso()))
        await d.handle("local", _stop("l1"))
        await _until(
            r,
            lambda m: (
                m["type"] == "tokens_update" and m["tokens"]["today"][0]["counts"]["output"] == 15
            ),
        )

        # The server's entry lists Antigravity: it is scanned once connected.
        d._set_host("gpu7", "connected", "")
        msg = await _until(
            r,
            lambda m: (
                m["type"] == "tokens_update"
                and m["tokens"]["today"]
                and m["tokens"]["today"][0]["counts"]["output"] == 22
            ),
        )
        hosts = dict(map(tuple, msg["tokens"]["ranges"]["today"]["host"]))
        assert hosts == {"local": 1110 + 1105, "gpu7": 1107}
        w.close()
    finally:
        d.stop()
        await asyncio.wait_for(task, 5)
