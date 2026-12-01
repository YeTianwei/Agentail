"""Antigravity (App, CLI, IDE extensions): named hook sets in ~/.gemini/config/hooks.json.

Decoding uses hand-written fixtures (tests/fixtures/antigravity/synthetic.jsonl, from the
docs at https://antigravity.google/docs/hooks, 2026-12-01).
"""

import json
from pathlib import Path

import pytest

from agentail import agents
from agentail.adapters import get_adapter
from agentail.adapters.base import EventKind
from agentail.daemon.state import Status, Store
from agentail.doctor import INFO, OK, WARN, run_checks
from agentail.install import antigravity_config, hookjson
from agentail.install.local import install_local, uninstall_local
from agentail.protocol import HookMessage

FIXTURES = Path(__file__).parent / "fixtures" / "antigravity" / "synthetic.jsonl"
USER_HOOKS = (
    '{\n  "my-linter": {\n    "PostToolUse": [{"matcher": "write_file", "hooks": '
    '[{"type": "command", "command": "./lint.sh", "timeout": 10}]}]\n  },\n'
    '  "reminder": {"enabled": false, "PreInvocation": [{"command": "./remind.sh"}]}\n}\n'
)


def _msgs(path=FIXTURES):
    for line in path.read_text().splitlines():
        rec = json.loads(line)
        yield HookMessage(
            agent="antigravity",
            event=rec["event"],
            mode="fire",
            ts=rec["ts"],
            ppid=1,
            cwd="/hook-cwd",
            stdin=json.dumps(rec["payload"]),
        )


def _msg(event, payload):
    return HookMessage(
        agent="antigravity",
        event=event,
        mode="fire",
        ts=1.0,
        ppid=1,
        cwd="/hook-cwd",
        stdin=json.dumps(payload),
    )


def test_decode_and_state():
    adapter = get_adapter("antigravity")
    assert adapter is not None and not adapter.capabilities.can_approve
    events = [adapter.decode(m, host="local") for m in _msgs()]
    assert [e.kind for e in events] == [
        EventKind.SESSION_START,
        EventKind.PROMPT_SUBMIT,
        EventKind.TOOL_END,
        EventKind.PROMPT_SUBMIT,
        EventKind.TOOL_END,
        EventKind.STOP,
        EventKind.PROMPT_SUBMIT,
        EventKind.STOP,
    ]
    assert all(e.agent == "antigravity" and e.session_id == "ag1" for e in events)
    assert all(e.cwd == "/w/proj" for e in events)
    assert events[1].prompt_preview == "Run the tests and fix the failing one"
    assert events[2].tool == "run_command" and events[2].tool_detail == "npm test"
    assert events[4].tool == "edit_file" and events[4].tool_detail == "/w/proj/src/sum.js"
    assert events[6].prompt_preview == "Now refactor the module"
    assert adapter.usage(next(_msgs()), "local") is None

    st = Store()
    statuses = [c.session.status if (c := st.apply(e)) else None for e in events]
    assert statuses[0] is Status.WAITING_INPUT
    assert statuses[1] is Status.RUNNING
    assert statuses[5] is Status.WAITING_INPUT
    assert statuses[6] is Status.RUNNING
    assert statuses[7] is Status.WAITING_INPUT  # Esc (USER_CANCELED) ends the turn
    (session,) = st.sessions.values()
    assert session.prompt_preview == "Now refactor the module"


def test_decode_older_payloads_and_bad_input():
    adapter = get_adapter("antigravity")
    # Before CLI 1.5.4: no hookEventName, no cwd. The event comes from --event, the
    # directory from workspacePaths.
    ev = adapter.decode(
        _msg("Stop", {"conversationId": "c", "workspacePaths": ["/ws", "/other"]}), "h"
    )
    assert ev.kind is EventKind.STOP and ev.cwd == "/ws" and ev.host == "h"
    ev = adapter.decode(_msg("SessionStart", {"conversationId": "c", "cwd": ""}), "h")
    assert ev.cwd == "/hook-cwd"  # no workspace at all
    # Untrusted payloads: wrong types are ignored, never raised on.
    ev = adapter.decode(
        _msg(
            "PostToolUse",
            {"conversationId": "c", "workspacePaths": [3], "toolCall": {"name": 5, "args": []}},
        ),
        "h",
    )
    assert ev.tool == "" and ev.tool_detail == "" and ev.cwd == "/hook-cwd"
    assert adapter.decode(_msg("Stop", {"conversationId": 7}), "h") is None
    assert adapter.decode(_msg("PreToolUse", {"conversationId": "c"}), "h") is None
    assert adapter.decode(_msg("Stop", {}), "h") is None
    bad = HookMessage(
        agent="antigravity", event="Stop", mode="fire", ts=1, ppid=1, cwd="/", stdin="{nope"
    )
    assert adapter.decode(bad, "h") is None


def test_registry_entry():
    spec = agents.get("antigravity")
    assert spec is not None and spec.display_name == "Antigravity"
    assert spec.dir_default == ".gemini" and spec.config_file == "config/hooks.json"
    assert spec.binary == "agy" and not spec.dir_env and not spec.wait_events()
    assert spec.events() == ["SessionStart", "PreInvocation", "PostToolUse", "Stop"]
    assert "PreToolUse" not in spec.events()  # its hooks must print a decision


def _merge(doc, sock="/run/user/1000/agentail.sock", drop=None):
    return antigravity_config.merge_hooks(
        doc,
        agents.get("antigravity").events(),
        "/usr/bin/python3",
        "/h/.agentail/agentail-hook.py",
        sock,
        drop=drop,
    )


def test_merge_shape():
    user = json.loads(USER_HOOKS)
    doc = _merge(user)
    assert {k: v for k, v in doc.items() if k != "agentail-hook"} == user
    ours = doc["agentail-hook"]
    assert set(ours) == {"SessionStart", "PreInvocation", "PostToolUse", "Stop"}
    for event in ("SessionStart", "PreInvocation", "Stop"):
        (handler,) = ours[event]
        assert set(handler) == {"type", "command", "timeout"}
        assert handler["type"] == "command" and handler["timeout"] == 5
        assert f"--agent antigravity --event {event} --mode fire" in handler["command"]
        assert handler["command"].endswith("2>/dev/null || true")
    (group,) = ours["PostToolUse"]
    assert set(group) == {"matcher", "hooks"} and group["matcher"] == ""
    (handler,) = group["hooks"]
    assert "--event PostToolUse" in handler["command"] and handler["timeout"] == 5

    assert _merge(doc) == doc  # idempotent
    assert hookjson.has_hooks(doc) and not hookjson.has_hooks(user)
    assert hookjson.remove_hooks(doc) == user
    assert set(hookjson.event_commands(doc)) == set(ours)


def test_merge_keeps_other_receivers_and_drops_one():
    doc = _merge({}, sock="/tmp/desk-a.sock")
    doc = _merge(doc, sock="/tmp/desk-b.sock")
    assert hookjson.configured_socks(doc) == {"/tmp/desk-a.sock", "/tmp/desk-b.sock"}
    left = hookjson.drop_socks(doc, lambda s: s == "/tmp/desk-a.sock")
    assert hookjson.configured_socks(left) == {"/tmp/desk-b.sock"}
    assert set(left["agentail-hook"]) == set(doc["agentail-hook"])
    assert left["agentail-hook"]["PostToolUse"][0]["matcher"] == ""
    assert hookjson.drop_socks(left, lambda s: True) == {}


def test_user_handlers_in_our_set_survive_and_enabled_switch():
    doc = _merge({})
    doc["agentail-hook"]["Stop"].append({"type": "command", "command": "./mine.sh"})
    doc["agentail-hook"]["enabled"] = False
    out = hookjson.remove_hooks(doc)
    assert out == {
        "agentail-hook": {"enabled": False, "Stop": [{"type": "command", "command": "./mine.sh"}]}
    }
    assert antigravity_config.settings_warnings(doc)
    assert not antigravity_config.settings_warnings(_merge(hookjson.remove_hooks(_merge({}))))
    # Only the switch left: the set goes, and a reinstall writes it switched on.
    del doc["agentail-hook"]["Stop"][-1]
    assert hookjson.remove_hooks(doc) == {}
    assert "enabled" not in _merge(doc)["agentail-hook"]


def test_merge_refuses_odd_shapes():
    with pytest.raises(ValueError):
        _merge({"agentail-hook": []})
    with pytest.raises(ValueError):
        _merge({"agentail-hook": {"Stop": {"oops": 1}}})
    with pytest.raises(ValueError):
        antigravity_config.merge_hooks({}, ["Stop"], "py", "hook", "s", wait_events={"Stop": 5})


def test_install_uninstall(isolated_home, runtime_env):
    gemini = isolated_home / ".gemini"
    (gemini / "antigravity").mkdir(parents=True)
    (gemini / "config").mkdir()
    hooks = gemini / "config" / "hooks.json"
    hooks.write_text(USER_HOOKS)

    lines: list[str] = []
    assert install_local(out=lines.append) == 0, lines
    doc = json.loads(hooks.read_text())
    assert doc["my-linter"] == json.loads(USER_HOOKS)["my-linter"]
    assert set(doc["agentail-hook"]) == set(agents.get("antigravity").events())
    c = {ch.name: ch for ch in run_checks(lambda argv: (127, ""), snapshot=None)}
    assert c["antigravity hooks"].status == OK
    assert "antigravity config" not in c
    assert install_local(out=lines.append) == 0, lines  # nothing changes
    assert uninstall_local(out=lines.append) == 0, lines
    assert hooks.read_text() == USER_HOOKS  # byte for byte


def test_switched_off_in_hooks_screen(isolated_home, runtime_env):
    (isolated_home / ".gemini" / "antigravity").mkdir(parents=True)
    hooks = isolated_home / ".gemini" / "config" / "hooks.json"
    hooks.parent.mkdir()
    hooks.write_text(USER_HOOKS)
    lines: list[str] = []
    assert install_local(out=lines.append) == 0, lines

    doc = json.loads(hooks.read_text())  # what the App's or agy's /hooks screen would do
    doc["agentail-hook"]["enabled"] = False
    hooks.write_text(json.dumps(doc))
    c = {ch.name: ch for ch in run_checks(lambda argv: (127, ""), snapshot=None)}
    assert c["antigravity config"].status == WARN

    assert install_local(out=lines.append) == 0, lines  # turns it back on
    assert "enabled" not in json.loads(hooks.read_text())["agentail-hook"]
    assert uninstall_local(out=lines.append) == 0, lines
    # Edited since install: our set is removed structurally, the user's sets stay.
    assert json.loads(hooks.read_text()) == json.loads(USER_HOOKS)


def test_new_hooks_file_is_created_and_removed(isolated_home, runtime_env):
    (isolated_home / ".gemini" / "antigravity-cli").mkdir(parents=True)
    hooks = isolated_home / ".gemini" / "config" / "hooks.json"
    lines: list[str] = []
    assert install_local(out=lines.append) == 0, lines
    assert set(json.loads(hooks.read_text())) == {"agentail-hook"}
    assert uninstall_local(out=lines.append) == 0, lines
    assert not hooks.exists()


def test_gemini_cli_alone_is_not_antigravity(isolated_home, runtime_env):
    gemini = isolated_home / ".gemini"
    (gemini / "tmp").mkdir(parents=True)
    (gemini / "settings.json").write_text("{}")
    assert not agents.get("antigravity").used()
    lines: list[str] = []
    assert install_local(out=lines.append) == 1  # nothing else is used here either
    assert not (gemini / "config").exists()
    c = {ch.name: ch for ch in run_checks(lambda argv: (127, ""), snapshot=None)}
    assert c["antigravity hooks"].status == INFO


def test_add_host(fake_ssh, short_tmp, monkeypatch):
    from agentail import paths
    from agentail.install.remote import add_host, remove_host

    home = fake_ssh.add_host("gpu1")
    (home / ".gemini" / "antigravity-cli").mkdir(parents=True)  # agy, no Gemini CLI
    monkeypatch.setattr(paths, "remote_sock_preferred", lambda desktop: str(short_tmp / "r1.sock"))
    lines: list[str] = []
    assert add_host("gpu1", ssh=str(fake_ssh.path), out=lines.append, wait=False) == 0, lines
    hooks = home / ".gemini" / "config" / "hooks.json"
    (handler,) = json.loads(hooks.read_text())["agentail-hook"]["Stop"]
    cmd = handler["command"]
    assert "--agent antigravity " in cmd and '"$HOME"/.agentail/agentail-hook.py' in cmd
    assert remove_host("gpu1", ssh=str(fake_ssh.path), out=lines.append) == 0, lines
    assert not hooks.exists()


# Recorded on the owner's desktop (2026-12-01): the same prompt, which runs one command, in the
# App 2.36.0 without a workspace, in agy 1.5.21 started in the home directory, and in the VS Code
# extension 1.13.0 with a folder open. Ids, timestamps (rebased to 1000.0), the home path, the
# folders and the prompt's path are replaced.
RECORDED = Path(__file__).parent / "fixtures" / "antigravity" / "recorded-2026-12-01.jsonl"


def test_recorded_sessions():
    adapter = get_adapter("antigravity")
    msgs = []
    for line in RECORDED.read_text().splitlines():
        rec = json.loads(line)
        msgs.append(
            HookMessage(
                agent="antigravity",
                event=rec["event"],
                mode="fire",
                ts=rec["ts"],
                ppid=1,
                cwd=rec["cwd"],
                stdin=json.dumps(rec["payload"]),
            )
        )
    events = [adapter.decode(m, host="local") for m in msgs]
    session = ["SessionStart", "PreInvocation", "PostToolUse", "PreInvocation", "Stop"]
    assert [e.raw_event for e in events] == session * 3
    # The App runs its hooks in ~/.gemini/config: a conversation without a workspace is shown
    # as the home directory, like agy started there; the extension's has its folder.
    assert [events[i].cwd for i in (0, 5, 10)] == ["/home/u", "/home/u", "/w/webapp"]
    assert events[2].tool == "run_command"
    assert events[2].tool_detail.startswith("find /w/docs-site -type f")
    assert events[1].prompt_preview == "查看一下 /w/docs-site下面有几个md文件"

    st = Store()
    statuses = [c.session.status if (c := st.apply(e)) else None for e in events]
    assert statuses[1] is Status.RUNNING
    assert statuses[4] is Status.WAITING_INPUT  # Stop: NO_TOOL_CALL, fullyIdle
    assert len(st.sessions) == 3
    assert all(s.status is Status.WAITING_INPUT for s in st.sessions.values())
