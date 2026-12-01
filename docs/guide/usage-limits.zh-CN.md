# 📊 用量限额

[← README](../../README.zh-CN.md) · [English](usage-limits.md)

面板右上角、Token 按钮左边的仪表盘按钮打开**用量限额**页，显示订阅额度还剩多少。每个 agent 一张卡片，每个时间窗口（5 小时、每周）一条进度条，
标出已用百分比和重置时间。用到 70% 变橙，90% 变红。如果用不上，可以在面板设置（右上角齿轮）里关掉
「显示用量限额」，或者运行 `agentail usage off`。关掉后 Agentail 就完全不收集用量了，仪表盘按钮也会隐藏。

| Agent | 数据来源 | 刷新时机 |
|---|---|---|
| Claude Code（Pro / Max） | 终端里 Claude Code 传给状态栏的数据；开启查询后，还会用 Claude Code 的登录调用 Anthropic 的用量接口 | 终端会话每次回复时；开启查询后，每轮 Claude 对话结束几秒后（每分钟最多一次）和打开面板时也会刷新 |
| Codex | Codex 本身（`codex app-server`），不可用时读它的会话文件 | 打开面板时（每分钟最多一次） |
| Antigravity | 开启后运行 Antigravity 自己的命令行：`agy -p /usage` | 每轮 Antigravity 对话结束几秒后和打开面板时（每分钟最多一次） |

**用 Claude 登录查询（默认关闭，需要手动开启）。** Claude Code 只在终端的交互式会话里把额度传给状态栏，
VS Code 插件和 Claude Desktop 都不会。为此，Agentail 可以像 Claude Code 的 `/usage` 命令那样，
自己去问 `api.anthropic.com`，用的是 `~/.claude/.credentials.json` 里的访问令牌。只有你在面板设置
（右上角，深浅色按钮旁的齿轮）里打开，或者运行 `agentail usage-api on` 之后，它才会这样做，关闭也在同一个地方。
令牌在每次请求时读取，只发往这个地址。它不会被刷新，不会写到别处，也不会进日志，文件里的其他内容也一概不用。
登录过期后，要等你下次运行 `claude` 才会恢复。

访问令牌几个小时就会过期（实测是 8 小时），而且只有在本机运行的 Claude Code（比如终端里的 `claude`）
才会更新这个文件。VS Code Remote 里的 Claude 运行在服务器上，刷新的是服务器上的登录，不是本机的。
Claude Desktop 用的是它自己单独的登录。所以如果你很少在本机运行 `claude`，面板会经常提示
「登录已过期：运行一次 claude」。这种情况下，请打开下面的「服务器」开关。只要你在用服务器，服务器上的登录就一直有效。

开启之前请了解：这个接口 Anthropic 没有公开文档，以后可能会变。请求里会标明来自 Agentail，而不是
Claude Code。Anthropic 怎么对待第三方工具发来的这类请求，由 Anthropic 决定。

**服务器**有自己的开关，就在旁边（命令行是 `agentail usage-api on --servers`）。打开后，如果本机的查询
覆盖不到某台服务器，Agentail 会通过 ssh 用那台服务器自己的登录去查。比如服务器登录的是另一个 Claude 账号，
或者本机开关没开、本机登录已过期。服务器上只临时运行一小段 Python 脚本，不安装任何东西，令牌也不会离开服务器。
`agentail usage-api off --all` 可以同时关掉两个开关。`agentail doctor` 可以查看查询是否正常。
本机开关关着的时候，用量限额页会有一行提示。

**Antigravity（默认关闭，需要手动开启）。** Agentail 运行 Antigravity 自己的命令
`agy -p /usage --output-format json`，它显示额度，不会开启对话，也不消耗额度。Agentail 不读取 Antigravity 的登录。
需要有 `agy`：Antigravity 命令行（`~/.local/bin/agy`），或 VS Code 插件自带的 `~/.gemini/bin/agy`。
在面板设置里打开，或运行 `agentail usage-api on --agent antigravity`；「服务器」开关（`--servers`）通过 ssh
在每台服务器上运行 `agy`。每个模型组（Gemini；Claude 和 GPT）各有 5 小时和每周两行；还没用过的组只占一行。

套餐名（「Antigravity · Pro」）来自 `agy` 的状态栏：Agentail 像对 Claude 那样，在 `~/.gemini/antigravity-cli/settings.json`
里包装状态栏命令。在终端里用过一次 `agy` 之后才会显示（App 和 VS Code 扩展没有状态栏）。hook 只发出套餐名，
不会发出邮箱或状态栏收到的其他内容。

为了让服务器上的终端会话也能上报用量，Agentail 会包装你的状态栏命令。命令的输入和输出都和原来一样，
卸载时会恢复原样。Agentail 不会读取 `~/.codex/auth.json`。

超过 30 分钟没有更新的卡片会变灰。如果某个窗口在这期间已经重置，就不再显示旧的百分比。用量按账号统计，
服务器和桌面用的是同一个账号时，共用一张卡片。
