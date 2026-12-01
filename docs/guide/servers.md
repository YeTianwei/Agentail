# 🌐 Add your servers

[← README](../../README.md) · [中文](servers.zh-CN.md)

1. Open the panel's settings (the gear, top right) and find **Servers** at the bottom.
2. Click **＋ Add server** and pick a host from your `~/.ssh/config` (or type its name).
3. A few seconds later it shows as connected, and its sessions appear next to your local ones.

The settings list every server with its state. The main panel shows a server only while it
cannot be reached, with the reason. The capsule then has a red dot.

The server needs key-based login (`ssh <alias> true` works without a prompt) and Python 3.6+.

To remove one, click the trash can on its row in the settings. Agentail takes this desktop out of
the server's Claude and Codex settings, and puts them back exactly as they were once no desktop is
left in them. Their backups stay in the server's `~/.agentail/backups/` (readable only by you).
Delete that directory when you no longer need them. Removing needs the server reachable, also
when it shares its home with another server you keep. If it cannot be reached,
**Forget it anyway** just stops watching it and leaves the server as it is.

From a terminal:

```bash
agentail add-host gpu7 --dry-run    # probe the server and show the changes
agentail add-host gpu7
agentail remove-host gpu7
```

Agentail recognises servers that share one NFS home. The hook is installed once, each server's own
socket is removed when you remove that server, and the shared settings go back to the original
with the last of them. It works even when your uid differs between them. On each server, run
`codex` once to trust its hooks.

One server can be watched from several desktops, and a desktop can itself be a server for another
one. Each receiver gets its own socket, the hook sends every event to all of them, and removing
one leaves the others working. Codex asks you to approve the hooks again whenever a receiver is
added or removed on a machine.

> **Upgrading from 0.0.3 or earlier:** run `agentail add-host <alias>` once more for each server
> (from every desktop that watches it) to switch it to the new socket name. Then approve the
> changed hooks in `codex` on that server. Until then the old setup keeps working as before.
