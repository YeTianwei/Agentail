# ✅ Approvals

[← README](../../README.md) · [中文](approvals.zh-CN.md)

When Claude Code or Codex asks for permission, you can answer from the panel instead of finding
its terminal. Turn it on under Approvals in the panel's settings, or:

```bash
agentail approvals on
```

The session's card then shows the whole command, every line of it, the agent's reason, **Yes**
and **No**, and how long it still waits. Yes allows that one call; No denies it and tells the
agent so. The buttons only answer to a click: Enter never approves, and the panel never opens by
itself.

Nothing is ever approved for you. Whenever the panel cannot answer, the agent asks in its terminal
as it always did: the switch is off, the panel is not running, the screen is locked, nobody has
touched the desktop for 5 minutes, a server's tunnel is down, or nobody answers in time.

- **Claude Code** keeps its own prompt open meanwhile. Answer in either place.
- **Codex** shows its prompt only after the panel has waited, 30 seconds by default. Change it with
  `agentail approvals wait codex 20` (5 to 60).
- **Servers** answer through the same tunnel. After upgrading, run `agentail add-host <alias>`
  again for each server so its hooks wait for the answer.

Codex asks you to trust the changed hook entry once (`/hooks`), on this computer and on each
server.
