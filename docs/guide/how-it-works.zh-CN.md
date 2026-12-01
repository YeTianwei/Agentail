# ⚙️ 工作原理

[← README](../../README.zh-CN.md) · [English](how-it-works.md)

```
 your server                                   your desktop
┌──────────────────────────┐                  ┌───────────────────────────────────────┐
│ claude / codex           │                  │ agentail daemon (systemd user unit)   │
│   └─ hook: agentail-hook ├─► Unix socket ──►│   one socket per machine              │
│        (one message,     │   via ssh -R     │   → per-agent adapter → session state │
│         never blocks)    │                  │   → ui.sock ──► GNOME Shell extension │
└──────────────────────────┘                  └───────────────────────────────────────┘
       this desktop's agents use the same hook, straight to a local socket
```

（服务器上的 agent 通过 hook 把事件发到 Unix socket，经 `ssh -R` 隧道到达桌面上的 daemon。本机的 agent 用同一个 hook，
直接发到本地 socket。daemon 按 agent 解析事件、维护会话状态，再通过 `ui.sock` 交给 GNOME Shell 扩展显示。）

- 🪝 **Hook。** `agentail-hook.py` 只依赖标准库（Python 3.6+），读取 agent 传来的 hook 数据，连同白名单里的终端环境变量
  一起发到 Unix socket。出了任何问题都静默退出，退出码为 0。
- 🚇 **隧道。** 每台服务器一条 `ssh -N -R`。端到端 ping 通之后才算连上，断线后逐步拉长间隔重连。断开期间，
  这台服务器的会话会标为「已过时」。
- 🧠 **Daemon。** 事件来自哪台机器，只看它是从哪个 socket 进来的，不看事件内容。会话状态在重启后会保留。
  daemon 由 systemd 启动，拿不到你 shell 里的环境变量，所以在终端里运行 `agentail install-local` 时，
  会把它需要的信息（比如代理设置）记录下来（见[配置](configuration.zh-CN.md)）。
- 🖥️ **面板。** 一个 GNOME Shell 扩展，从 daemon 的 `ui.sock` 读取数据。事件里的文字（prompt、命令、路径）一律当作
  不可信内容，只按纯文本显示，也不会拼进任何 shell 命令。
