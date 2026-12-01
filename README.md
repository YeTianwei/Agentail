<div align="center">

# <img src="src/agentail/resources/gnome-extension/agentail@yetianwei.github.io/icons/agentail-mark.svg" alt="" height="40" align="center"> Agentail

**The AI coding agent status island for Linux.**

Claude Code, Codex, Antigravity and Qoder — on your desktop and on every SSH server — in the
GNOME top bar, with usage limits and token counts one click away.

English · [简体中文](README.zh-CN.md)

[![Release](https://img.shields.io/github/v/release/YeTianwei/Agentail?include_prereleases)](https://github.com/YeTianwei/Agentail/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Linux](https://img.shields.io/badge/Linux-GNOME%2045%E2%80%9349-orange?logo=linux&logoColor=white)
![Ubuntu](https://img.shields.io/badge/Ubuntu-24.04-E95420?logo=ubuntu&logoColor=white)

<img src="docs/images/demo.gif" alt="The Agentail panel: a permission request answered with Yes, the Usage limits page, the Tokens page for today, 7 days, 30 days and lifetime, then light colours and the panel in Chinese" width="452">

</div>

## 💡 What is Agentail?

You start Claude Code in one terminal, Codex in another, and two more on the GPU server. Then you
switch to something else, and the agent that has been waiting ten minutes for your permission is
the one you never look at.

Most tools that watch coding agents live in the macOS notch. **Agentail is made for the Linux
desktop**, and for the servers you SSH into, where the long runs actually happen. A small capsule
in the GNOME top bar shows what every agent is doing. When one of them needs you, it turns orange
and names the project. Click it to see a card for each session with the machine, the project and
what the agent is doing. For a permission prompt, the card shows the command it wants to run.
Turn on [approvals](docs/guide/approvals.md) and you answer Yes or No right there; otherwise you answer in the
agent's own terminal, as always.

## ✨ Highlights

- 🐧 **Linux first.** A native GNOME Shell extension and a `.deb`, not a port of a Mac app.
- 🌐 **Your servers are first class.** Sessions on remote machines reach your desktop through an
  `ssh -R` tunnel. Add a server from the panel in two clicks. Nothing runs on it but one small
  hook script.
- 📦 **Install and forget.** `apt install`, log in again, done. The hooks, the daemon and the panel
  set themselves up.
- 🛡️ **Never in the agent's way.** The hook sends one message and exits. If your desktop is not
  listening, it returns at once, prints nothing, and never blocks or fails a tool call.
- 📊 **Usage limits at a glance.** Claude Code's 5-hour and weekly limits, Codex's and
  Antigravity's, with when each one resets. Your Claude login is used only if you say yes.
- ✅ **Answer permission prompts from the panel.** Yes or No on the card, with the whole command
  in front of you. Off until you turn it on; whenever the panel cannot answer, the agent asks in
  its terminal as before.
- 🧮 **Token counts.** How many tokens your agents used today, in the last 7 or 30 days and over
  their lifetime, by agent, model, host or project, here and on your servers, with a chart.
- 🔒 **Local and private.** Your machines talk to your desktop over SSH and Unix sockets. No
  account, no cloud, no telemetry. Agentail contacts no online service on its own. The one
  exception is the Claude usage query, and only if you turn it on (Codex asks for its own limits,
  and so does Antigravity's `agy` when you turn its switch on).
- 🌗 **Light and dark.** One click, top right of the panel.
- 🌐 **English and Chinese.** The panel and its notifications follow your desktop's language. You
  can pick another one in the panel's settings.
- 🆓 **Open source.** MIT licensed, written from scratch.

## 👀 At a glance

| The capsule shows | Meaning |
|---|---|
| ⚪ a small dot | nothing is running |
| 🔵 agent logos + a spinner and a number | that many sessions are working |
| 🟢 a green dot and a number | that many sessions are waiting for your next prompt |
| 🟠 orange, "*project* needs you" | an agent is asking for permission |
| 🔴 a red dot in the corner | a server is unreachable |

You also get a desktop notification when a turn finishes or an agent asks for permission. It
names the project and the machine only, not your prompt or the command (see
[Configuration](docs/guide/configuration.md)).

## 📊 Usage limits

The gauge button at the top right of the panel opens the **Usage limits** page: for Claude Code,
Codex and Antigravity, how much of each 5-hour and weekly window is used and when it resets. Codex
reports its own limits, and Claude Code does in a terminal through its status line. Asking
Anthropic with Claude Code's login, and running Antigravity's own `agy`, happen only after you turn
them on in the settings.

→ [Usage limits](docs/guide/usage-limits.md): where each number comes from, what is read and sent,
and the switches.

## 🧮 Token counts

The bar chart button opens the **Tokens** page: how many tokens Claude Code, Codex and
Antigravity used today, in the last 7 or 30 days or over their lifetime, with a chart, by agent,
model, host or project. The numbers come from the agents' own session files, here and on your
servers, and stay on this computer for 400 days; `agentail tokens` shows them in a terminal.
Tokens, not prices.

→ [Token counts](docs/guide/token-counts.md)

## ✅ Approvals

Off until you turn it on (in the settings, or `agentail approvals on`): when Claude Code or Codex
asks for permission, its card shows the whole command with **Yes** and **No**. Nothing is ever
approved for you: whenever the panel cannot answer, the agent asks in its terminal as before.

→ [Approvals](docs/guide/approvals.md): how Claude Code and Codex wait, servers, Codex's trust.

## 🤖 Supported

| Agent | Status | What you see |
|---|---|---|
| Claude Code | ✅ | working, your turn, needs permission (with the command), ended; usage limits on Pro / Max |
| Codex CLI (0.155+) | ✅ | the same, and usage limits; trust the hooks once with `/hooks` |
| Qoder CLI and Qoder IDE (international and China editions) | ✅ from 0.0.3 (tested: CLI 1.1.68, IDE 1.1.66) | working, your turn, needs permission (with the command), ended; no usage limits |
| Antigravity: the App, the VS Code extension and the `agy` CLI | ✅ from 0.0.8 (tested: App 2.36.0, VS Code extension 1.13.0, agy 1.5.21) | working (the tool shows once it has run), your turn; usage limits and plan through `agy`. Antigravity sends no event when it asks for permission, so such a session shows as working |
| Qwen Code, Cursor, OpenCode, … | 🗓️ planned | |

| Where | Status |
|---|---|
| Ubuntu 24.04, GNOME 46 (X11 and Wayland) | ✅ tested |
| Other GNOME 45–49 desktops | 👍 should work (45, 47–49 checked against upstream sources only) |
| Other Linux desktops | AppIndicator fallback: `agentail ui` |
| Remote servers | any Linux with Python 3.6+ and key-based SSH |

## 🚀 Quick start

Download `agentail_<version>.deb` from
[Releases](https://github.com/YeTianwei/Agentail/releases), then:

```bash
sudo apt install ./agentail_0.0.8.deb
```

**Log out and back in once** (on X11, Alt+F2, `r`, Enter is enough) and the capsule appears.

Behind the scenes, the package starts the daemon. The daemon merges the hooks into
`~/.claude/settings.json`, `~/.codex/hooks.json` and `~/.qoder/settings.json` /
`~/.qoder-cn/settings.json` for the agents you have, backs each file up to
`~/.agentail/backups/` first, and enables the panel.

> **Codex** only runs hooks you trust. Start `codex` once and approve the `agentail-hook` entries
> (or use `/hooks`).

<details>
<summary>🛠️ From source (development)</summary>

```bash
git clone https://github.com/YeTianwei/Agentail && cd Agentail
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -e '.[dev]'
export PATH="$PWD/.venv/bin:$PATH"

agentail install-local              # merge the hooks (add --dry-run to preview)
agentail install-service            # run the daemon with your desktop session
agentail install-gnome-extension    # the panel (--link for a symlink to the source)
```

Build the package with `packaging/build-deb.sh` (output in `dist/`). Do not mix a source install
with the package on one machine. A unit from `install-service` overrides the packaged one.

</details>

## 🌐 Add your servers

1. Open the panel's settings (the gear, top right) and find **Servers** at the bottom.
2. Click **＋ Add server** and pick a host from your `~/.ssh/config` (or type its name).
3. A few seconds later it shows as connected, and its sessions appear next to your local ones.

The server needs key-based login (`ssh <alias> true` works without a prompt) and Python 3.6+.

```bash
agentail add-host gpu7 --dry-run    # probe the server and show the changes
agentail add-host gpu7
agentail remove-host gpu7
```

→ [Servers](docs/guide/servers.md): removing a server, servers that share a home, several
desktops watching one server.

## 🧹 Uninstall

```bash
agentail remove-host gpu7      # for each server: restores its config files
agentail uninstall-local       # restores ~/.claude/settings.json and ~/.codex/hooks.json
                               # (other desktops' entries on this machine stay until they remove it)
sudo apt remove agentail
```

Run the first two before removing the package, while the `agentail` command is still there.
Hooks left behind are harmless. Without the daemon they do nothing.

Both keep the backups of your agent configs in `~/.agentail/backups/` (on each server too) as a
last way back, and say so. `~/.agentail` then stays. When you no longer need the backups, run
`rm -r ~/.agentail` (and the same on each server, unless another Agentail desktop uses it). The
session, usage and token files in `~/.local/state/agentail/` and your settings in
`~/.config/agentail/` can be removed the same way.

## 📚 Documentation

- [Usage limits](docs/guide/usage-limits.md): where the numbers come from, the switches
- [Token counts](docs/guide/token-counts.md): the Tokens page and `agentail tokens`
- [Approvals](docs/guide/approvals.md): answering permission prompts from the panel
- [Servers](docs/guide/servers.md): adding, removing, shared homes, several desktops
- [How it works](docs/guide/how-it-works.md): hook, tunnel, daemon, panel
- [Configuration](docs/guide/configuration.md): `config.toml`, notifications, what is kept on disk
- [Troubleshooting](docs/guide/troubleshooting.md): `agentail doctor` and the other commands
- [Changelog](CHANGELOG.md)

## 🗺️ Roadmap

What each release brought is in the [changelog](CHANGELOG.md). Next:

- **Later**: Qwen Code, then Cursor and plugin-based agents such as OpenCode.
- Gemini CLI is not planned: since June 2026 Google's free and AI Pro / Ultra accounts use
  Antigravity's `agy` instead, which Agentail supports.

## 📄 License

MIT. The Claude and OpenAI logos in the extension's `icons/` directory are trademarks of their
owners and are not covered by the MIT license (see `icons/NOTICE.md`).
