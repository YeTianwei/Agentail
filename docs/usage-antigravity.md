# Antigravity 额度:运行 `agy -p /usage`(设计)

日期:2026-12-01。前置:[usage-api-design.md](usage-api-design.md)(Claude 的做法,开关、调度、失败处理都照它)、[agent-hooks-notes.md](agent-hooks-notes.md) §6(Antigravity 的 hook)。实现:`src/agentail/daemon/usage_antigravity.py`。

---

## 1. 为什么只运行 agy

Antigravity 的 FAQ(<https://antigravity.google/docs/faq>,2026-12-01 查阅)写明:不得在第三方软件里直接使用 Antigravity 的登录凭据(OAuth 令牌等);**允许**无头运行未修改的官方 CLI,或把它当作工具调用。所以:

- daemon **只运行** `agy -p /usage --output-format json`;
- 不读任何令牌或凭据文件,不调 `cloudcode-pa.googleapis.com`,不连 App / 语言服务器的本地端口(社区工具常用后两种,都不用)。

`-p "/usage"` 由 CLI 自己回答:不开对话回合、不消耗额度、不留下会话(更新日志 CLI 1.1.11)。用 API key 登录的账号没有额度可显示,agy 以退出码 2 结束(更新日志)。

## 2. 实测 [实测]

2026-12-01,你的桌面,agy 1.5.21(`~/.local/bin/agy`),stdin 为 `/dev/null`,在一个空目录里运行:退出码 0,stderr 为空,没有工作区信任提示,立即返回。完整输出见 `tests/fixtures/antigravity/usage-agy-1.5.21.json`,与额度有关的部分:

```json
{"status": "SUCCESS",
 "command": {"name": "usage", "data": {"groups": [
   {"name": "Gemini Models", "buckets": [
     {"id": "gemini-weekly", "window": "weekly", "remaining_fraction": 0.98, "reset_time": "2026-12-08T08:36:33Z"},
     {"id": "gemini-5h", "window": "5h", "remaining_fraction": 0.96, "reset_time": "2026-12-01T13:36:33Z"}]},
   {"name": "Claude and GPT models", "buckets": [
     {"id": "3p-weekly", "window": "weekly", "remaining_fraction": 1, "reset_time": "1970-01-01T00:00:00Z"},
     {"id": "3p-5h", "window": "5h", "remaining_fraction": 1, "reset_time": "1970-01-01T00:00:00Z"}]}]}}}
```

- 每个模型组一个 5 小时窗口、一个每周窗口。没用过的桶 `remaining_fraction` 为 1、`reset_time` 为 1970 年:当作"没有重置时间",不是"已经重置"。
- 输出里**没有套餐名**(`plan_tier` 只在 statusLine 的输入里有),卡片上只写 "Antigravity"。
- `response` 是同样内容的制表符文本,不读。

agy 的位置:CLI 安装器装在 `~/.local/bin/agy`;VS Code 扩展(1.13.0)自带一份 `~/.gemini/bin/agy`,以 `agy --hub ... --app_data_dir=antigravity` 运行。只装了扩展的机器上只有后者。

## 3. 设计原则

1. **默认关闭,在面板设置里打开。** 两个开关:`[usage] antigravity_agy`(本机)、`antigravity_agy_servers`(服务器,经 ssh)。只有 `true` 才算打开;关闭时**从不启动任何进程**。`[usage] enabled = false` 时两者都不算。
2. **只运行官方 agy**(§1)。参数固定,argv 列表,不经 shell;stdin 关闭,stderr 丢弃;在 `~/.agentail/agy-cwd`(空目录,0700)里运行,不让它看到任何工作区。
3. **输出当作不可信输入**:只取 `window`、`remaining_fraction`、`reset_time`(及 `disabled`),数值走 `usage.make_window` 校验夹紧;组名变成 24 个字符以内的纯文本标签("Gemini Models" → "Gemini","Claude and GPT models" → "Claude and GPT");`status` 不是 `SUCCESS` 时只报"agy reported an error",不转述 agy 的文字;stdout 上限 1 MiB,从不写日志。
4. **找 agy**:`install-local` 从 shell 记下的路径(`~/.agentail/shell-env.json` 的 `agy`,仍可执行时),然后 PATH、`~/.local/bin`、`~/.gemini/bin`。systemd 下的 daemon 的 PATH 往往没有 `~/.local/bin`,所以后两个是写死的。
5. **服务器**:一段固定的 Python 3.6 脚本(`SCRIPT`,用 add-host 记下的解释器 `python3 -c` 运行),按同样顺序找 agy、在 `~/.agentail/agy-cwd` 里运行、只回传退出码和 stdout;解析在本机做。服务器上不读任何凭据。
6. **超时**:agy 30 秒,服务器整体 50 秒;超时时杀掉 agy 的整个进程组(它的子进程会占着输出管道)。

## 4. 何时运行(与 Claude 相同)

| 触发 | 本机 | 服务器 |
|---|---|---|
| 开关打开 / daemon 启动 | 立即一次 | 不查(等 Stop 或打开面板) |
| Antigravity 的 Stop | 任何主机的 Stop 都算(假定同一账号),最后一个 Stop 之后 15 秒 | 只算这台服务器的 Stop,15 秒后 |
| 打开面板 | 读数超过 60 秒就查 | 在这台服务器见过 Antigravity(事件或读数)且距上次 60 秒以上 |
| 两次之间 | 至少 60 秒 | 至少 60 秒 |

失败:

| 结果 | 状态(`usage_api_status`) | 处理 |
|---|---|---|
| 找不到 agy | `missing` | 停止后台运行,直到打开面板 |
| 退出码 2,或输出里没有任何额度 | `no_quota` | 同上 |
| 没有登录 | `needs_login`,"run agy once" | 同上 |
| 其他错误、超时、不是 JSON | `error` | 指数退避:60 秒起,最多 15 分钟 |

服务器的失败只写日志(doctor 看不到每台的状态),按 `RemoteSchedule` 退避:5 分钟起,最多 1 小时。

关掉开关:取消正在跑的查询,删掉这个开关得到的读数(和 Claude 一样,有其他来源时换成其他来源的读数)。

## 5. 界面

- 设置页 "Usage limits" 组里,Claude 那组下面一组 "Antigravity's limits from agy":一行说明何时运行,开关 "This computer" / "Servers"(没有服务器时服务器开关灰色)。只在本机或某台服务器装了 Antigravity(daemon 报 `used`),或某个开关已打开时显示。本机开关下显示上次运行时间,或为什么没有结果(没装 agy、没有额度、没登录、失败)。
- 额度卡片和其他 agent 一样:多个模型组时按组分段("Gemini" 下 5h / Week,没用过的组一行 "not used yet")。登录失效时写 "sign-in expired · run agy once"。
- **套餐名**(2026-12-01 你决定:和 Claude、Codex 一致,标题写 "Antigravity · Pro"):`agy -p` 的只读命令都不给套餐名(`/usage`、`/credits`、`/model`、`/help` 实测,agy 1.5.21),只有 agy CLI 的 statusLine 输入有 `plan_tier` [文档:cli/statusline]。所以安装器像 Claude 那样包装 `~/.gemini/antigravity-cli/settings.json` 的 `statusLine`(只在 `~/.gemini/antigravity-cli` 存在的机器上,本机和服务器都是):用户自己的状态栏命令照常运行、输出不变;用户没有时我们加一个 `stack_with_default: true` 的,内置状态栏保留,我们的命令什么都不输出。
  - statusLine 输入里还有账号的 `email`。hook 命令带 `--keep plan_tier`(hook 脚本的通用参数,`HOOK_VERSION` 4):脚本只把 `plan_tier` 发出去,邮箱不离开这台机器;daemon 的 `--record` 对这条消息也只写 plan(共享 HOME 上若还是旧 hook 脚本,也不会落盘)。
  - daemon 按主机记住最新的套餐名,放到这台主机的 agy 读数上;读数存进 `usage.json`,所以重启后还在。先到的套餐名等第一份读数。只有在终端里用过 `agy` 才会有:App 和 VS Code 扩展不运行 statusLine。
  - statusLine 的 `quota` 不用:额度仍只来自 `agy -p /usage`,默认关闭。
- CLI:`agentail usage-api on|off|status [--servers|--all] --agent antigravity`(不带 `--agent` 仍是 Claude)。
- doctor:`antigravity usage`(本机,关闭 / 上次运行 / 没装 agy / 没有额度 / 没登录 / 失败)、`antigravity usage servers`(有装了 Antigravity 的服务器时)。
- `install-local`:Antigravity 在本机用过、两个键都没写过时打印一行提示;打开后打印完整说明。

## 6. 待实测 `TODO(M0)`

- 没登录时 agy 的退出码和输出(现在按 `status` 不是 `SUCCESS` 且 `error` 里有 sign in / login / auth 判断为 `needs_login`)。
- 企业账号(没有按模型的额度)和 API key 账号的真实输出。
- 服务器:只装了 VS Code 扩展时 `~/.gemini/bin/agy` 是否存在、能否在 ssh 下直接运行并共用登录;App 的 "Connect over SSH" 装的 `~/.antigravity-hub-server` 里有没有 agy。
- `remaining_amount`(没有总量时算不出百分比)会不会出现;现在只认 `remaining_fraction`。
- `plan_tier` 的取值:文档例子是 "Pro",agy 1.5.21 在 gpu8 上实际给的是 "Google AI Pro"(2026-12-01)。按你的决定只显示 "Pro":开头的 "Google AI" 去掉,其余小写、空格换成 `_`,面板首字母大写("Google AI Ultra" → "Ultra")。免费账号的取值仍未知 `TODO(M0)`。
- 用户没有自己的状态栏时,我们加的空输出命令(`stack_with_default`)会不会在内置状态栏下多出一个空行。
