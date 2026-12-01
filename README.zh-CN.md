<div align="center">

# <img src="src/agentail/resources/gnome-extension/agentail@yetianwei.github.io/icons/agentail-mark.svg" alt="" height="40" align="center"> Agentail

**Linux 上的 AI 编程 agent 状态灵动岛。**

本机和每台 SSH 服务器上的 Claude Code、Codex、Antigravity 和 Qoder，都汇总在 GNOME 顶栏里，
额度和 Token 消耗点一下就能看到。

[English](README.md) · 简体中文

[![Release](https://img.shields.io/github/v/release/YeTianwei/Agentail?include_prereleases)](https://github.com/YeTianwei/Agentail/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Linux](https://img.shields.io/badge/Linux-GNOME%2045%E2%80%9349-orange?logo=linux&logoColor=white)
![Ubuntu](https://img.shields.io/badge/Ubuntu-24.04-E95420?logo=ubuntu&logoColor=white)

<img src="docs/images/demo.gif" alt="Agentail 面板：点「Yes」批准一条授权请求，打开用量限额页，查看今日、7 天、30 天和累计的 Token 统计，再切换到浅色和中文" width="452">

</div>

## 💡 Agentail 是什么？

一个终端里开着 Claude Code，另一个开着 Codex，GPU 服务器上还跑着两个。等你切去忙别的事，
偏偏是那个已经等你授权十分钟的 agent，你一直没顾上看。

盯 agent 的工具大多做在 macOS 的刘海上。**Agentail 是为 Linux 桌面做的**，也照顾到你 SSH 上去的服务器，
毕竟长任务大多跑在那里。GNOME 顶栏上有一个小胶囊，显示每个 agent 在做什么。有 agent 需要你时，
胶囊会变成橙色，并显示是哪个项目。点开后每个会话一张卡片，写着在哪台机器、哪个项目、正在做什么。
如果是授权请求，卡片上会显示它要运行的命令。打开[审批](docs/guide/approvals.zh-CN.md)后，直接在卡片上点「是」或「否」；
不打开的话，照旧回到 agent 自己的终端里处理。

## ✨ 亮点

- 🐧 **Linux 优先。** 原生 GNOME Shell 扩展，用 `.deb` 安装，不是从 Mac 应用移植过来的。
- 🌐 **服务器和本机一样好用。** 远程机器上的会话通过 `ssh -R` 隧道传到桌面。在面板里点两下就能添加服务器，
  服务器上只多一个很小的 hook 脚本。
- 📦 **装好就不用管。** `apt install`，重新登录，完事。hook、daemon 和面板都会自动配置好。
- 🛡️ **不拖累 agent。** hook 发出一条消息就退出。桌面端没在监听时，它立刻返回，什么都不输出，
  不会卡住工具调用，也不会让它失败。
- 📊 **额度一目了然。** Claude Code 的 5 小时和每周额度、Codex 和 Antigravity 的额度，以及各自的重置时间。
  只有你同意后才会用到你的 Claude 登录。
- ✅ **在面板里处理授权请求。** 卡片上列出完整命令，点「是」或「否」即可。默认关闭；面板处理不了的时候，
  agent 照旧在终端里询问。
- 🧮 **Token 统计。** 你的 agent 今天、最近 7 天或 30 天以及累计用了多少 token，可按 agent、模型、主机或项目查看，本机和服务器都算，还有柱状图。
- 🔒 **本地运行，保护隐私。** 各台机器通过 SSH 和 Unix socket 与桌面通信。不用注册账号，没有云服务，也没有遥测。
  Agentail 不会主动连接任何在线服务，唯一的例外是你手动开启的 Claude 用量查询（Codex 的额度由 Codex 自己去查；
  打开 Antigravity 的开关后，额度由 Antigravity 自己的 `agy` 去查）。
- 🌗 **浅色和深色。** 面板右上角一键切换。
- 🌐 **中文和英文。** 面板和通知默认跟随系统语言，也可以在面板设置里指定。
- 🆓 **开源。** MIT 协议，代码全部自己编写。

## 👀 一眼看懂

| 胶囊上显示 | 含义 |
|---|---|
| ⚪ 一个小圆点 | 没有会话在运行 |
| 🔵 agent 图标、转圈和数字 | 正在运行的会话数 |
| 🟢 绿点和数字 | 等你输入下一条指令的会话数 |
| 🟠 橙色，显示"*项目* 需要你" | 有 agent 在请求授权 |
| 🔴 角上有红点 | 有服务器连不上 |

一轮对话结束，或者有 agent 请求授权时，还会弹出桌面通知。通知里只有项目名和机器名，
不包含你的 prompt 和命令（原因见[配置](docs/guide/configuration.zh-CN.md)）。

## 📊 用量限额

面板右上角的仪表盘按钮打开**用量限额**页：Claude Code、Codex 和 Antigravity 每个 5 小时和每周窗口用了多少、
什么时候重置。Codex 的额度由 Codex 自己提供，终端里的 Claude Code 也会通过状态栏上报。用 Claude Code 的登录
向 Anthropic 查询、运行 Antigravity 自己的 `agy`，都要在设置里打开后才会进行。

→ [用量限额](docs/guide/usage-limits.zh-CN.md)：每个数字从哪里来、读取和发送了什么、各个开关。

## 🧮 Token 统计

柱状图按钮打开 **Token 消耗**页：Claude Code、Codex 和 Antigravity 今天、最近 7 天或 30 天、累计用了多少 token，
带柱状图，可按 agent、模型、主机或项目查看。数字来自 agent 自己的会话文件（本机和服务器），在本机保存 400 天；
终端里用 `agentail tokens` 查看。只算 token，不算费用。

→ [Token 统计](docs/guide/token-counts.zh-CN.md)

## ✅ 审批

默认关闭（在设置里打开，或运行 `agentail approvals on`）：Claude Code 或 Codex 请求授权时，卡片上显示完整命令和
「是」「否」。不会替你批准任何东西：面板处理不了的时候，agent 照旧在终端里询问。

→ [审批](docs/guide/approvals.zh-CN.md)：Claude Code 和 Codex 怎么等待、服务器、Codex 的信任。

## 🤖 支持情况

| Agent | 状态 | 能看到什么 |
|---|---|---|
| Claude Code | ✅ | 运行中、轮到你、需要授权（带命令）、已结束；Pro / Max 的用量 |
| Codex CLI（0.155 及以上） | ✅ | 同上，也有用量；需要先用 `/hooks` 信任一次 hook |
| Qoder CLI 和 Qoder IDE（国际版和国内版） | ✅ 0.0.3 起支持（测试版本：CLI 1.1.68、IDE 1.1.66） | 运行中、轮到你、需要授权（带命令）、已结束；没有用量 |
| Antigravity：App、VS Code 扩展和 `agy` CLI | ✅ 0.0.8 起支持（测试版本：App 2.36.0、VS Code 扩展 1.13.0、agy 1.5.21） | 运行中（工具运行完才显示）、轮到你；通过 `agy` 显示用量和套餐。Antigravity 请求授权时不发事件，所以这时会话显示为运行中 |
| Qwen Code、Cursor、OpenCode 等 | 🗓️ 计划中 | |

| 运行环境 | 状态 |
|---|---|
| Ubuntu 24.04，GNOME 46（X11 和 Wayland） | ✅ 实测可用 |
| 其他 GNOME 45–49 桌面 | 👍 应该可用（45、47–49 只对照上游源码检查过） |
| 其他 Linux 桌面 | 使用 AppIndicator 备用界面：`agentail ui` |
| 远程服务器 | 任意 Linux，需要 Python 3.6+ 和 SSH 密钥登录 |

## 🚀 快速开始

从 [Releases](https://github.com/YeTianwei/Agentail/releases) 下载 `agentail_<版本号>.deb`，然后安装：

```bash
sudo apt install ./agentail_0.0.8.deb
```

**注销并重新登录一次**（X11 下按 Alt+F2，输入 `r` 回车也行），顶栏上就会出现胶囊。

安装包会在后台启动 daemon。daemon 会找出你装了哪些 agent，先把它们的配置文件备份到 `~/.agentail/backups/`，
再把 hook 合并进去（`~/.claude/settings.json`、`~/.codex/hooks.json`、`~/.qoder/settings.json` 或
`~/.qoder-cn/settings.json`），最后启用面板。

> **Codex** 只运行经过信任的 hook。运行一次 `codex`，批准 `agentail-hook` 相关的条目就行（也可以用 `/hooks`）。

<details>
<summary>🛠️ 从源码安装（开发用）</summary>

```bash
git clone https://github.com/YeTianwei/Agentail && cd Agentail
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -e '.[dev]'
export PATH="$PWD/.venv/bin:$PATH"

agentail install-local              # 合并 hook（加 --dry-run 只预览不修改）
agentail install-service            # 让 daemon 随桌面会话启动
agentail install-gnome-extension    # 安装面板（加 --link 则用符号链接指向源码）
```

用 `packaging/build-deb.sh` 打包，输出在 `dist/`。同一台机器上不要混用源码安装和安装包，
`install-service` 生成的 unit 会覆盖安装包里的那个。

</details>

## 🌐 添加服务器

1. 打开面板设置（右上角齿轮），「服务器」在最下面。
2. 点「＋ 添加服务器」，从 `~/.ssh/config` 里选一台主机，或者直接输入主机名。
3. 几秒后显示已连接，服务器上的会话就会和本机的会话显示在一起。

服务器需要能用 SSH 密钥免密登录（`ssh <别名> true` 不弹任何提示），并装有 Python 3.6 或更高版本。

```bash
agentail add-host gpu7 --dry-run    # 探测服务器，显示会做哪些修改
agentail add-host gpu7
agentail remove-host gpu7
```

→ [服务器](docs/guide/servers.zh-CN.md)：移除服务器、共享 HOME 的服务器、多台桌面同时看一台服务器。

## 🧹 卸载

```bash
agentail remove-host gpu7      # 每台服务器各执行一次，恢复它的配置文件
agentail uninstall-local       # 恢复 ~/.claude/settings.json 和 ~/.codex/hooks.json
                               # （本机上其他桌面的条目会保留，直到它们自己移除）
sudo apt remove agentail
```

前两条要在卸载安装包之前执行，卸载后就没有 `agentail` 命令了。万一有 hook 残留也没关系，没有 daemon 时它们什么都不做。

这两条命令都会保留 `~/.agentail/backups/` 里的配置备份（服务器上也是），作为最后的退路，并会提示你。
所以 `~/.agentail` 目录不会被删除。确认不需要后，可以运行 `rm -r ~/.agentail` 删掉，每台服务器上也一样
（如果还有别的 Agentail 桌面在用这台服务器，就先别删）。`~/.local/state/agentail/` 里的会话、用量和 token 数据、
`~/.config/agentail/` 里的设置，也可以这样删除。

## 📚 文档

- [用量限额](docs/guide/usage-limits.zh-CN.md)：数字从哪里来、各个开关
- [Token 统计](docs/guide/token-counts.zh-CN.md)：Token 消耗页和 `agentail tokens`
- [审批](docs/guide/approvals.zh-CN.md)：在面板里处理授权请求
- [服务器](docs/guide/servers.zh-CN.md)：添加、移除、共享 HOME、多台桌面
- [工作原理](docs/guide/how-it-works.zh-CN.md)：hook、隧道、daemon、面板
- [配置](docs/guide/configuration.zh-CN.md)：`config.toml`、通知、数据存放在哪里
- [排查问题](docs/guide/troubleshooting.zh-CN.md)：`agentail doctor` 和其他命令
- [更新日志](CHANGELOG.md)（英文）

## 🗺️ 路线图

已发布版本的改动见[更新日志](CHANGELOG.md)（英文）。接下来的计划：

- **之后**：Qwen Code，然后是 Cursor 和 OpenCode 这类插件形式的 agent。
- 不打算支持 Gemini CLI：2026 年 6 月起，Google 的免费和 AI Pro / Ultra 账号改用 Antigravity 的 `agy`，Agentail 已经支持。

## 📄 许可证

MIT。扩展 `icons/` 目录里的 Claude 和 OpenAI 图标是其所有者的商标，不适用 MIT 许可（见 `icons/NOTICE.md`）。
