"""The agent registry and the generic remote probe built from it."""

import subprocess

from agentail import agents
from agentail.adapters import all_adapters, get_adapter
from agentail.agents import AgentSpec
from agentail.install import local
from agentail.install.remote import PROBE_SCRIPT, config_files, parse_probe, probe_args
from agentail.sshexec import sh_script


def test_every_agent_has_an_adapter_and_events():
    assert len(set(agents.names())) == len(agents.AGENTS)
    for spec in agents.AGENTS:
        assert get_adapter(spec.name) is not None
        assert spec.events()
        assert spec.name.isidentifier()  # used as a key prefix in the probe output
    assert {a.name for a in all_adapters()} == set(agents.names())


def test_home_and_env_override(isolated_home, monkeypatch):
    codex = agents.get("codex")
    assert codex is not None
    assert codex.config_path() == isolated_home / ".codex" / "hooks.json"
    monkeypatch.setenv("CODEX_HOME", str(isolated_home / "elsewhere"))
    assert codex.home() == isolated_home / "elsewhere"
    assert agents.get("claude").home() == isolated_home / ".claude"
    assert agents.get("nope") is None and agents.display_name("nope") == "nope"


def test_local_targets_follow_registry(isolated_home):
    targets = local.targets("/usr/bin/python3", "/h/agentail-hook.py", "/s.sock")
    hook_files = [t for t in targets if not t.requires]
    assert [t.agent for t in hook_files] == agents.names()
    for spec, t in zip(agents.AGENTS, hook_files, strict=True):
        assert t.path == spec.config_path()
    # Then each agent's extra files (Antigravity CLI's settings.json for its status line).
    extras = [(t.agent, t.path, t.requires) for t in targets if t.requires]
    assert extras == [
        (a.name, a.home() / x.file, x.requires) for a in agents.AGENTS for x in a.extra_configs
    ]


def _run_probe(home, env):
    argv = sh_script(PROBE_SCRIPT, *probe_args())
    full = {"PATH": "/usr/bin:/bin", "HOME": str(home), **env}  # no real agents on it
    res = subprocess.run(argv, capture_output=True, text=True, env=full, timeout=30)
    assert res.returncode == 0, res.stderr
    return parse_probe(res.stdout)


def test_probe_script_reports_every_agent(isolated_home):
    (isolated_home / ".claude").mkdir()
    custom = isolated_home / "codex-here"
    custom.mkdir()
    bin_dir = isolated_home / ".local" / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "codex").write_text("#!/bin/sh\n")
    (bin_dir / "codex").chmod(0o755)

    probe = _run_probe(isolated_home, {"CODEX_HOME": str(custom)})
    assert probe.agent_dirs == ("claude", "codex")
    assert probe.agent_homes["codex"] == str(custom)
    assert probe.agent_bins["codex"] == str(bin_dir / "codex")
    files = config_files(probe)
    assert files["codex"] == f"{custom}/hooks.json"
    assert files["claude"] == f"{isolated_home}/.claude/settings.json"

    probe = _run_probe(isolated_home, {})
    assert probe.agent_dirs == ("claude",)
    assert probe.agent_homes["codex"] == f"{isolated_home}/.codex"


def _spec(**kw):
    base = dict(name="x", display_name="X", dir_default=".x", config_file="c.json", binary="x")
    return AgentSpec(merge=lambda *a: {}, **{**base, **kw})


def test_dir_env_expansion_and_parent(isolated_home, monkeypatch):
    monkeypatch.setenv("X_HOME", "~/state")
    assert _spec(dir_env="X_HOME").home() == isolated_home / "state"
    assert _spec(dir_env="X_HOME", dir_env_is_parent=True).home() == isolated_home / "state" / ".x"
    monkeypatch.setenv("X_HOME", "")  # empty means unset
    assert _spec(dir_env="X_HOME").home() == isolated_home / ".x"


def test_probe_script_env_kinds(isolated_home):
    def homes(env):
        args = [
            "/run/user",
            "a", "A_DIR", ".a", "a", "dir", "", "",
            "b", "B_HOME", ".b", "b", "parent", "", "",
        ]  # fmt: skip
        full = {"PATH": "/usr/bin:/bin", "HOME": str(isolated_home), **env}
        res = subprocess.run(
            sh_script(PROBE_SCRIPT, *args), capture_output=True, text=True, env=full, timeout=30
        )
        return {
            k: v
            for k, _, v in (ln.partition("=") for ln in res.stdout.splitlines())
            if k in ("a_home", "b_home")
        }

    h = str(isolated_home)
    assert homes({}) == {"a_home": f"{h}/.a", "b_home": f"{h}/.b"}
    assert homes({"A_DIR": "~/x", "B_HOME": "~"}) == {"a_home": f"{h}/x", "b_home": f"{h}/.b"}
    assert homes({"B_HOME": "/srv/u"})["b_home"] == "/srv/u/.b"


def test_markers_decide_whether_a_shared_dir_is_used(isolated_home):
    plain = _spec()
    marked = _spec(markers=("tool-a", "conf/a.json"))
    assert not plain.used() and not marked.used()
    (isolated_home / ".x").mkdir()
    assert plain.used()
    assert not marked.used()  # the dir alone (another agent's files) is not enough
    (isolated_home / ".x" / "other-agent.json").write_text("{}")
    assert not marked.used()
    (isolated_home / ".x" / "conf").mkdir()
    (isolated_home / ".x" / "conf" / "a.json").write_text("{}")
    assert marked.used()
    target = local.Target("x", marked.config_path(), marked.home(), lambda d: d, marked.markers)
    assert target.used()
    gone = local.Target("x", marked.config_path(), isolated_home / "no", lambda d: d, ("a",))
    assert not gone.used()


def test_probe_script_markers(isolated_home):
    shared = isolated_home / ".shared"
    shared.mkdir()
    (shared / "b-state").mkdir()

    def used():
        args = [
            "/run/user",
            "a", "", ".shared", "a", "dir", "a.json:a-cache", "a-cli:a-ide",
            "b", "", ".shared", "b", "dir", "b-state", "",
            "c", "", ".shared", "c", "dir", "", "",
            "d", "", ".missing", "d", "dir", "", "",
        ]  # fmt: skip
        full = {"PATH": "/usr/bin:/bin", "HOME": str(isolated_home)}
        res = subprocess.run(
            sh_script(PROBE_SCRIPT, *args), capture_output=True, text=True, env=full, timeout=30
        )
        assert res.returncode == 0, res.stderr
        used.extras = [ln for ln in res.stdout.splitlines() if ln.startswith("a_extras=")]
        return sorted(ln.split("_dir=")[0] for ln in res.stdout.splitlines() if "_dir=yes" in ln)

    assert used() == ["b", "c"]
    assert used.extras == ["a_extras="]
    (shared / "a-cache").write_text("")
    (shared / "a-ide").mkdir()  # an extra config's dir: only an existing dir counts
    (shared / "a-cli").write_text("")
    assert used() == ["a", "b", "c"]
    assert used.extras == ["a_extras=a-ide"]


def test_probe_args_carry_markers():
    args = probe_args()
    assert len(args) - 1 == 7 * len(agents.AGENTS)
    for i, spec in enumerate(agents.AGENTS):
        assert args[1 + 7 * i] == spec.name
        assert args[6 + 7 * i] == ":".join(spec.markers)
        assert args[7 + 7 * i] == ":".join(x.requires for x in spec.extra_configs)
    assert args[7 + 7 * agents.names().index("antigravity")] == "antigravity-cli"
