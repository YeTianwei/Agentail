# 🔧 Configuration

[← README](../../README.md) · [中文](configuration.zh-CN.md)

Nothing is required. `~/.config/agentail/config.toml` can change:

```toml
[sessions]
stale_after_minutes = 30    # working, then silent: greyed out as "out of date"
forget_after_minutes = 120  # out of date or waiting for you, then silent: removed
ended_minutes = 10          # ended: removed
# Sessions started in (or below) these folders are not shown. Apps like CodexBar start
# `claude` by themselves to read its limits; [] shows everything.
ignore_cwd = ["~/.local/share/CodexBar"]

[setup]
auto = true                 # false: do not set up hooks and the panel automatically

[usage]
enabled = true              # false: no usage limits in Agentail at all (`agentail usage off`)
claude_api = false          # true: ask Anthropic for Claude's limits with this computer's login
claude_api_servers = false  # true: also with each server's own login, over ssh

[notifications]
turn_done = true            # false: no notification when it is your turn
attention = true            # false: none when an agent needs your approval
details = false             # true: put the prompt and the command into notifications

[approvals]
enabled = false             # true: answer permission prompts from the panel
[approvals.wait_s]
codex = 30                  # seconds before Codex asks in its terminal (5 to 60)

[tokens]
enabled = true              # false: read no session files, show no token counts
servers = true              # false: count only this computer's agents
keep_days = 400             # older responses are dropped (7 to 3650)
```

A session waiting for permission is never removed on a timer.

**Why notifications leave out the details.** GNOME shows notification banners on the lock screen
too, so anyone at your desk could read a prompt or a command, which may name a host, a path or a
token. By default a notification only says which project on which machine is done or needs you.
The panel, behind your login, still shows everything. Set `details = true` if your screen is
private.

`[usage]`, `[notifications]`, `[approvals]` and `[tokens]` apply within a few seconds. After changing `[sessions]` or
`[setup]`, restart the daemon with `systemctl --user restart agentail`.

## 🗄️ What Agentail keeps on disk

Everything stays on your machines. The only outside requests are the usage queries you turn on:
Anthropic's, and Antigravity's own `agy` (see [Usage limits](usage-limits.md)). Its state, settings and sockets live in
`~/.local/state/agentail`, `~/.config/agentail`, `~/.agentail` and `$XDG_RUNTIME_DIR/agentail`.
Files that can hold your prompts, commands or secrets are readable only by you.
[docs/files.md](../files.md) lists every file, what it holds and its permissions.
