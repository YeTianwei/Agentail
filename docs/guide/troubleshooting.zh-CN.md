# 🩺 排查问题

[← README](../../README.zh-CN.md) · [English](troubleshooting.md)

```bash
agentail doctor
```

会检查 daemon、开机自启、hook（它用的 Python 是否还在、Codex 是否已信任）、daemon 记录的 shell 信息、
每台服务器的隧道和面板，发现问题时会给出修复命令。

| 命令 | 作用 |
|---|---|
| `agentail status` | 在终端里查看机器、用量和会话 |
| `agentail tail` | 实时查看会话变化 |
| `agentail usage on\|off\|status` | 是否显示用量（默认开启；面板设置里也能改） |
| `agentail notifications on\|off\|status [--turn-done\|--attention\|--details]` | 桌面通知：两类一起开关、只开关其中一类，或通知里是否带 prompt 和命令（面板设置里也能改） |
| `agentail approvals on\|off\|status` | 是否在面板里处理授权请求（默认关闭；面板设置里也能改）；`approvals wait codex N` 设置 Codex 等面板多久 |
| `agentail tokens [--by day\|week\|session\|model\|host]` | 在终端里查看 token 统计；`tokens on\|off\|status [--servers]` 开关统计（面板设置里也能改） |
| `agentail usage-api on\|off\|status [--servers\|--all] [--agent antigravity]` | 用 Claude Code 的登录查询 Claude 用量；加 `--agent antigravity` 则运行 `agy -p /usage` 查 Antigravity 用量。分本机和服务器两个开关（默认都关闭；面板设置里也能改） |
| `journalctl --user -u agentail` | 查看 daemon 日志 |
| `agentail setup` | 手动重新执行一遍自动配置 |

升级后如果 GNOME Shell 还在运行旧版扩展，面板会提示你。X11 下按 Alt+F2，输入 `r` 回车，或者重新登录一次。
