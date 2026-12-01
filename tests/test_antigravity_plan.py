"""Antigravity's plan from agy CLI's status line (install/statusline.py): the wrapper in
~/.gemini/antigravity-cli/settings.json, the hook's --keep, the adapter and the daemon.

The status line input also holds the account's e-mail: it must never leave the hook script."""

import json
import socket
import subprocess
import sys
import threading
import time

from agentail import paths, protocol
from agentail.adapters import get_adapter
from agentail.daemon import usage_antigravity as ag
from agentail.daemon.main import Daemon
from agentail.doctor import OK, WARN, run_checks
from agentail.install import antigravity_config, hookjson, statusline
from agentail.install.local import install_local, uninstall_local
from agentail.protocol import HookMessage
from agentail.usage import SOURCE_AGY, UsageKey

HOOK = paths.hook_script_source()
STATUS = {
    "conversation_id": "c1",
    "model": {"id": "Gemini 4 Neon (High)", "display_name": "Gemini 4 Neon (High)"},
    "plan_tier": "Pro",
    "email": "someone@example.com",
    "quota": {"gemini-weekly": {"remaining_fraction": 0.9}},
}
USER_SETTINGS = '{\n  "theme": "dark",\n  "trustedWorkspaces": ["/w"]\n}\n'
USER_LINE = {"command": "~/.gemini/antigravity-cli/statusline.sh", "padding": 1}


def _merge(doc, sock="/run/a.sock", drop=None, python="/usr/bin/python3"):
    return antigravity_config.merge_status_line(
        doc, [], python, "/h/agentail-hook.py", sock, drop=drop
    )


def _serve_once(sock_path, out):
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(sock_path))
    srv.listen(1)
    srv.settimeout(5)

    def run():
        try:
            conn, _ = srv.accept()
            buf = b""
            while chunk := conn.recv(65536):
                buf += chunk
            out.append(buf)
            conn.close()
        finally:
            srv.close()

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


# ---- the hook script's --keep ---------------------------------------------------------------


def test_hook_keep_forwards_only_the_listed_keys(short_tmp):
    sock = short_tmp / "k.sock"
    got: list[bytes] = []
    t = _serve_once(sock, got)
    argv = [sys.executable, str(HOOK), "--agent", "antigravity", "--event", "StatusLine"]
    argv += ["--keep", "plan_tier", "--sock", str(sock)]
    r = subprocess.run(argv, input=json.dumps(STATUS).encode(), capture_output=True, timeout=10)
    t.join(5)
    assert r.returncode == 0 and r.stdout == b"" and r.stderr == b""
    msg = protocol.parse_line(got[0].rstrip(b"\n"))
    assert msg.payload() == {"plan_tier": "Pro"}
    assert b"someone@example.com" not in got[0]


def test_hook_keep_sends_nothing_of_a_payload_that_is_not_an_object(short_tmp):
    for body in (b"not json someone@example.com", b'["someone@example.com"]'):
        sock = short_tmp / "n.sock"
        got: list[bytes] = []
        t = _serve_once(sock, got)
        argv = [sys.executable, str(HOOK), "--agent", "a", "--event", "E", "--keep", "k"]
        r = subprocess.run([*argv, "--sock", str(sock)], input=body, capture_output=True)
        t.join(5)
        assert r.returncode == 0 and r.stdout == b""
        assert protocol.parse_line(got[0].rstrip(b"\n")).stdin == ""
        sock.unlink(missing_ok=True)


# ---- the wrapper in the CLI's settings.json -------------------------------------------------


def test_without_a_status_line_ours_stacks_under_the_built_in_one():
    merged = _merge({"theme": "dark"})
    line = merged["statusLine"]
    assert line["stack_with_default"] is True and line["type"] == "command"
    cmd = line["command"]
    assert statusline.original_command(cmd) == ""
    parsed = hookjson.parse_command(cmd)
    assert parsed is not None
    assert (parsed.agent, parsed.event, parsed.keep) == (
        "antigravity",
        "StatusLine",
        ("plan_tier",),
    )
    assert hookjson.has_hooks(merged)
    assert _merge(merged) == merged  # idempotent
    assert hookjson.remove_hooks(merged) == {"theme": "dark"}


def test_the_users_status_line_is_kept_and_comes_back():
    doc = {"theme": "dark", "statusLine": dict(USER_LINE)}  # "type" is optional for agy
    merged = _merge(doc)
    line = merged["statusLine"]
    assert statusline.original_command(line["command"]) == USER_LINE["command"]
    assert line["padding"] == 1 and "stack_with_default" not in line
    assert hookjson.remove_hooks(merged) == doc


def test_receivers_are_added_and_dropped_like_hook_commands():
    both = _merge(_merge({}, "/run/a.sock"), "/run/b.sock")
    assert hookjson.configured_socks(both) == {"/run/a.sock", "/run/b.sock"}
    one = hookjson.drop_socks(both, lambda s: s == "/run/a.sock")
    assert hookjson.configured_socks(one) == {"/run/b.sock"}
    assert hookjson.parse_command(one["statusLine"]["command"]).keep == ("plan_tier",)
    assert one["statusLine"]["stack_with_default"] is True
    assert hookjson.drop_socks(one, lambda s: True) == {}


def test_wrapper_shows_the_users_line_and_forwards_only_the_plan(short_tmp, tmp_path):
    sock = short_tmp / "w.sock"
    got: list[bytes] = []
    t = _serve_once(sock, got)
    user = "python3 -c \"import sys,json;print(json.load(sys.stdin)['model']['display_name'])\""
    doc = _merge({"statusLine": {"command": user}}, str(sock), python=sys.executable)
    doc = json.loads(json.dumps(doc).replace("/h/agentail-hook.py", str(HOOK)))
    res = subprocess.run(
        ["sh", "-c", doc["statusLine"]["command"]],
        input=json.dumps(STATUS),
        capture_output=True,
        text=True,
        timeout=20,
    )
    t.join(5)
    assert res.returncode == 0 and res.stdout == "Gemini 4 Neon (High)\n"
    assert protocol.parse_line(got[0].rstrip(b"\n")).payload() == {"plan_tier": "Pro"}


# ---- install-local / add-host ---------------------------------------------------------------


def _checks():
    return {c.name: c for c in run_checks(lambda argv: (127, ""), snapshot=None)}


def test_install_uninstall_restores_the_cli_settings(isolated_home, runtime_env):
    cli = isolated_home / ".gemini" / "antigravity-cli"
    cli.mkdir(parents=True)
    settings = cli / "settings.json"
    for original in (USER_SETTINGS, json.dumps({"statusLine": USER_LINE}, indent=2) + "\n"):
        settings.write_text(original)
        lines: list[str] = []
        assert install_local(out=lines.append) == 0, lines
        doc = json.loads(settings.read_text())
        assert hookjson.parse_command(doc["statusLine"]["command"]).keep == ("plan_tier",)
        assert _checks()["antigravity plan"].status == OK
        assert install_local(out=lines.append) == 0, lines  # nothing changes
        assert sum("antigravity-cli" in ln and "updated" in ln for ln in lines) == 1
        assert uninstall_local(out=lines.append) == 0, lines
        assert settings.read_text() == original  # byte for byte


def test_cli_settings_are_created_and_removed(isolated_home, runtime_env):
    cli = isolated_home / ".gemini" / "antigravity-cli"
    cli.mkdir(parents=True)
    lines: list[str] = []
    assert install_local(out=lines.append) == 0, lines
    assert json.loads((cli / "settings.json").read_text())["statusLine"]["stack_with_default"]
    assert uninstall_local(out=lines.append) == 0, lines
    assert not (cli / "settings.json").exists()


def test_without_agy_the_cli_settings_are_left_alone(isolated_home, runtime_env):
    (isolated_home / ".gemini" / "antigravity").mkdir(parents=True)  # the App only
    lines: list[str] = []
    assert install_local(out=lines.append) == 0, lines
    assert not (isolated_home / ".gemini" / "antigravity-cli").exists()
    assert "antigravity plan" not in _checks()
    assert install_local(agents=["antigravity"], out=lines.append) == 0, lines
    assert not (isolated_home / ".gemini" / "antigravity-cli").exists()


def test_settings_with_comments_are_refused(isolated_home, runtime_env):
    cli = isolated_home / ".gemini" / "antigravity-cli"
    cli.mkdir(parents=True)
    text = '{\n  // mine\n  "theme": "dark"\n}\n'
    (cli / "settings.json").write_text(text)
    lines: list[str] = []
    assert install_local(out=lines.append) == 1
    assert any("error" in ln and "settings.json" in ln for ln in lines), lines
    assert (cli / "settings.json").read_text() == text


def test_doctor_warns_when_the_status_line_is_missing(isolated_home, runtime_env):
    cli = isolated_home / ".gemini" / "antigravity-cli"
    cli.mkdir(parents=True)
    lines: list[str] = []
    assert install_local(out=lines.append) == 0, lines
    (cli / "settings.json").write_text("{}")  # the user removed it with /statusline delete
    assert _checks()["antigravity plan"].status == WARN


def test_add_host_wraps_the_servers_status_line(fake_ssh, short_tmp, monkeypatch):
    from agentail.install.remote import add_host, remove_host

    home = fake_ssh.add_host("gpu1")
    cli = home / ".gemini" / "antigravity-cli"
    cli.mkdir(parents=True)
    (cli / "settings.json").write_text(USER_SETTINGS)
    monkeypatch.setattr(paths, "remote_sock_preferred", lambda desktop: str(short_tmp / "r1.sock"))
    lines: list[str] = []
    assert add_host("gpu1", ssh=str(fake_ssh.path), out=lines.append, wait=False) == 0, lines
    doc = json.loads((cli / "settings.json").read_text())
    cmd = doc["statusLine"]["command"]
    assert "--keep plan_tier" in cmd and '"$HOME"/.agentail/agentail-hook.py' in cmd
    assert doc["theme"] == "dark"
    assert remove_host("gpu1", ssh=str(fake_ssh.path), out=lines.append) == 0, lines
    assert (cli / "settings.json").read_text() == USER_SETTINGS


def test_add_host_without_agy_leaves_the_cli_settings_alone(fake_ssh, short_tmp, monkeypatch):
    from agentail.install.remote import add_host

    home = fake_ssh.add_host("gpu2")
    (home / ".gemini" / "antigravity").mkdir(parents=True)  # the VS Code extension only
    monkeypatch.setattr(paths, "remote_sock_preferred", lambda desktop: str(short_tmp / "r2.sock"))
    lines: list[str] = []
    assert add_host("gpu2", ssh=str(fake_ssh.path), out=lines.append, wait=False) == 0, lines
    assert (home / ".gemini" / "config" / "hooks.json").exists()
    assert not (home / ".gemini" / "antigravity-cli").exists()


# ---- adapter and daemon ---------------------------------------------------------------------


def _status_msg(payload=STATUS):
    return HookMessage(
        agent="antigravity",
        event="StatusLine",
        mode="fire",
        ts=time.time(),
        ppid=1,
        cwd="/w",
        stdin=json.dumps(payload),
    )


def test_adapter_reads_the_plan_and_nothing_else():
    adapter = get_adapter("antigravity")
    msg = _status_msg()
    assert adapter.plan(msg) == "pro"
    assert adapter.decode(msg, "local") is None  # no session state from the status line
    assert adapter.usage(msg, "local") is None  # the limits come from agy /usage
    assert adapter.plan(_status_msg({"plan_tier": "Google AI Pro"})) == "pro"  # agy 1.5.21
    assert adapter.plan(_status_msg({"plan_tier": "Google AI Ultra"})) == "ultra"
    assert adapter.plan(_status_msg({"plan_tier": "Google AI"})) == "google_ai"
    for junk in ({"plan_tier": 3}, {"plan_tier": "x" * 40}, {}, {"plan_tier": "a;b"}):
        assert adapter.plan(_status_msg(junk)) is None
    stop = HookMessage("antigravity", "Stop", "fire", 1.0, 1, "/w", stdin='{"plan_tier": "Pro"}')
    assert adapter.plan(stop) is None


def _reading(host="local"):
    body = json.loads(
        (paths.Path(__file__).parent / "fixtures/antigravity/usage-agy-1.5.21.json").read_text()
    )
    reading = ag.parse_usage(body, host, time.time(), SOURCE_AGY)
    assert reading is not None and reading.plan is None
    return reading


async def test_daemon_puts_the_plan_on_the_readings_and_keeps_it(runtime_env, tmp_path):
    d = Daemon(record_dir=tmp_path / "rec")
    await d.handle("local", _status_msg())  # before any reading: it waits
    assert UsageKey("local", "antigravity") not in d.usage.readings
    d._on_agy_usage(_reading())
    assert d.usage.readings[UsageKey("local", "antigravity")].plan == "pro"
    # A newer plan wins, at once.
    await d.handle("local", _status_msg({**STATUS, "plan_tier": "Ultra"}))
    assert d.usage.readings[UsageKey("local", "antigravity")].plan == "ultra"
    # Another host's reading takes its own plan, not this one's.
    d._on_agy_usage(_reading("gpu1"))
    assert d.usage.readings[UsageKey("gpu1", "antigravity")].plan is None
    # The recording holds the plan only, whatever the hook sent.
    recorded = (tmp_path / "rec" / "antigravity" / "local.jsonl").read_text()
    assert "someone@example.com" not in recorded and "Gemini 4 Neon" not in recorded
    assert json.loads(json.loads(recorded.splitlines()[0])["stdin"]) == {"plan_tier": "pro"}

    d._save_usage()
    again = Daemon()
    again._load_usage()
    again._on_agy_usage(_reading())  # after a restart, before agy's status line ran again
    assert again.usage.readings[UsageKey("local", "antigravity")].plan == "ultra"
