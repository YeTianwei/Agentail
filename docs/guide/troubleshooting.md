# 🩺 Troubleshooting

[← README](../../README.md) · [中文](troubleshooting.zh-CN.md)

```bash
agentail doctor
```

checks the daemon, autostart, the hooks (whether the Python they run still exists, and whether
Codex trusts them), what the daemon knows of your shell, every server's tunnel and the panel, and
prints the command that fixes each problem.

| Command | What it does |
|---|---|
| `agentail status` | machines, usage limits and sessions in the terminal |
| `agentail tail` | live session changes |
| `agentail usage on\|off\|status` | usage limits in Agentail at all (on by default; also in the panel's settings) |
| `agentail notifications on\|off\|status [--turn-done\|--attention\|--details]` | desktop notifications: both kinds, one of them, or the prompt and command in them (also in the panel's settings) |
| `agentail approvals on\|off\|status` | answering permission prompts from the panel (off until turned on; also in the panel's settings); `approvals wait codex N` sets how long Codex waits for it |
| `agentail tokens [--by day\|week\|session\|model\|host]` | token counts in the terminal; `tokens on\|off\|status [--servers]` switches them (also in the panel's settings) |
| `agentail usage-api on\|off\|status [--servers\|--all] [--agent antigravity]` | the Claude usage query with Claude Code's login, or with `--agent antigravity` running `agy -p /usage`; this computer's or the servers' switch (all off until turned on; also in the panel's settings) |
| `journalctl --user -u agentail` | daemon log |
| `agentail setup` | redo the automatic setup by hand |

After an upgrade, the panel tells you if GNOME Shell is still running the old version. Press
Alt+F2, `r`, Enter (X11) or log in again.
