# 🔧 配置

[← README](../../README.zh-CN.md) · [English](configuration.md)

不做任何配置也能正常使用。需要调整的话，编辑 `~/.config/agentail/config.toml`：

```toml
[sessions]
stale_after_minutes = 30    # 运行中的会话多久没动静后变灰，标为「已过时」
forget_after_minutes = 120  # 已过时或在等你的会话多久没动静后移除
ended_minutes = 10          # 已结束的会话多久后移除
# 在这些目录（含子目录）里启动的会话不显示。CodexBar 之类的应用会自己启动
# `claude` 来读取额度；设为 [] 则全部显示。
ignore_cwd = ["~/.local/share/CodexBar"]

[setup]
auto = true                 # false：不自动配置 hook 和面板

[usage]
enabled = true              # false：完全不显示用量（同 `agentail usage off`）
claude_api = false          # true：用本机的 Claude 登录向 Anthropic 查询额度
claude_api_servers = false  # true：同时通过 ssh 用每台服务器自己的登录查询

[notifications]
turn_done = true            # false：轮到你时不发通知
attention = true            # false：agent 请求授权时不发通知
details = false             # true：通知里带上 prompt 和命令

[approvals]
enabled = false             # true：在面板里处理授权请求
[approvals.wait_s]
codex = 30                  # Codex 等面板多少秒后在终端里询问（5 到 60）

[tokens]
enabled = true              # false：不读会话文件，不统计 token
servers = true              # false：只统计本机的 agent
keep_days = 400             # 更早的记录会被删除（7 到 3650）
```

等待授权的会话不会因为超时被移除。

**通知为什么默认不带细节。** GNOME 的通知在锁屏界面上也会显示，旁人可能看到你的 prompt 或命令，
而里面可能有主机名、路径甚至令牌。所以通知默认只说哪台机器上的哪个项目完成了或需要你处理。
详细内容在面板里看，那需要先登录桌面。如果你的屏幕不会被别人看到，可以设置 `details = true`。

修改 `[usage]`、`[notifications]`、`[approvals]` 和 `[tokens]` 后几秒内生效。修改 `[sessions]` 或 `[setup]` 后需要重启 daemon：
`systemctl --user restart agentail`。

## 🗄️ 数据存放在哪里

所有数据都留在你自己的机器上，对外请求只有你打开的用量查询：向 Anthropic 查询，以及 Antigravity 自己的 `agy`
（见[用量限额](usage-limits.zh-CN.md)）。
状态、设置和 socket 分别在 `~/.local/state/agentail`、`~/.config/agentail`、`~/.agentail` 和
`$XDG_RUNTIME_DIR/agentail`。可能包含 prompt、命令或密钥的文件只有你自己能读。
完整的文件清单、内容和权限见 [docs/files.md](../files.md)（英文）。
