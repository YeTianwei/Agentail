# Token 消耗统计调研

调研日期:**2026-10-23**。本机 Claude Code 2.1.309、codex-cli 0.164.0。标注同 `usage-notes.md`:**[文档]**、**[实测]**、**[推断]**。

目标:按对话、按天、按周统计 token 消耗。和 0.0.2 的「额度」(百分比)是两件事:额度是服务端给的账号级读数,token 是本地会话文件里的逐次响应计数。

---

## 1. 结论

| agent | 来源 | 粒度 | 可信度 |
|---|---|---|---|
| Claude Code | 会话 transcript `~/.claude/projects/<项目>/<session>.jsonl`,`type == "assistant"` 行的 `message.usage` | 每次 API 响应 | [实测] |
| Codex | `~/.codex/sessions/**/rollout-*.jsonl[.zst]` 的 `token_usage_record` 行 | 每次响应,带 `response_id` | [实测] |
| Qoder | `~/.qoder/logs/sessions/**/segments/*.jsonl` 有 `usage` 字段,但抽样全是 0 | — | [实测],不可用 |
| Antigravity(App、IDE 扩展、`agy`) | 每个对话的 `~/.gemini/<app_data_dir>/brain/<对话 id>/.system_generated/logs/transcript.jsonl`,模型步骤行的 `input_tokens` / `output_tokens` / `cache_read_tokens` / `model` | 每个模型步骤(`step_index`) | [实测] 2026-12-01(App 2.36.0、VS Code 扩展 1.13.0、agy 1.5.21);路径见官方 hooks 文档的 `transcriptPath`,行格式没有文档 |
| Qwen Code / Gemini CLI | 未调研(Gemini CLI 已不支持,见 PLAN) | — | — |

hook 载荷里没有 token 计数;Claude 的 statusLine 有 `cost.total_cost_usd`(会话累计),但 `context_window.*` 是**当前上下文**而不是累计消耗 [文档](<https://code.claude.com/docs/en/statusline>),且 statusLine 在 VS Code / Desktop 里不运行。所以只能读会话文件。

和额度功能一样**不碰凭据**,也不联网。

---

## 2. Claude Code [实测]

### 2.1 字段

每个 `assistant` 行的 `message.usage`:

```json
{"input_tokens": 2, "cache_creation_input_tokens": 25759, "cache_read_input_tokens": 41811,
 "output_tokens": 526, "output_tokens_details": {"thinking_tokens": 122},
 "cache_creation": {"ephemeral_1h_input_tokens": 25759, "ephemeral_5m_input_tokens": 0},
 "service_tier": "standard", "speed": "standard", ...}
```

同一行还有 `message.id`、`requestId`、`message.model`、`sessionId`、`timestamp`(UTC ISO)、`cwd`、`isSidechain`。`input_tokens` **不含**缓存。

### 2.2 去重(必须做)

- 一次响应的多个 content block 各占一行,`usage` 重复出现:本机 8867 行只有 4263 次响应。按 `(message.id, requestId)` 去重。
- 其中 45 次响应的各行 `output_tokens` 不同(流式中途的值):取最大值。
- 29 个 `message.id` 出现在不止一个文件里(resume / fork 会把历史复制进新文件):去重必须跨文件。
- 子代理在 `<项目>/<session>/subagents/*.jsonl`,`sessionId` 是父会话(3051/3051 行),所以直接计入父对话。
- 文件里另有 `type == "cost-state"` 行:Claude Code 自己算的会话累计 `totalCostUSD` 和按模型的 `modelUsage`(含 `costUSD`)。不是每个会话都有,无时间分布,只能作参考。

### 2.3 保留期 [文档]

<https://code.claude.com/docs/en/data-usage>(2026-10-23 阅读):transcript 默认在 `~/.claude/projects/` 保留 **30 天**,用 `cleanupPeriodDays` 调整;在 Claude Desktop 或 Cowork 里开始或最近继续过的会话默认不受这个限制。要看「上个月」就必须由 Agentail 自己存记录,不能每次现算。

---

## 3. Codex [实测]

- 新版本每次响应写一行 `token_usage_record`,`payload` 有 `response_id`(去重键)、`thread_id` / `session_id`、`turn_id`、`usage`(`input_tokens`、`cached_input_tokens`、`cache_write_input_tokens`、`output_tokens`、`reasoning_output_tokens`、`total_tokens`),另有 `turn_token_usage`、`thread_token_usage` 累计值。模型在 `turn_context.model`。
- Codex 的 `input_tokens` **包含** `cached_input_tokens`,和 Claude 口径不同,入库前要换算成同一口径。
- 旧文件会被压缩成 `.jsonl.zst`(本机 42 个文件里 30 个,10-08 及以前的都是),`~/.codex/archived_sessions/` 下也是 `.zst`。Python 3.12 标准库没有 zstd:可调用系统 `zstd -dc`(本机有),或只统计开始监控之后的新文件,旧的作一次性回填。
- 更早的版本只有 `token_count`(`info.total_token_usage` 是累计值,`info.last_token_usage` 是这一次)。本机文件按 `session_meta.cli_version` 统计:0.147–0.150 只有 `token_count`,**0.153 起**两者都有,数量基本一一对应。

---

## 4. 本机样本 [实测]

全量扫描(不做增量):Claude 212 MB 用 0.3 秒(先按子串 `"usage"` 过滤再解析),Codex 93 MB(含解压)0.6 秒。增量读取后开销可以忽略。

2026-10-23 一天的 Claude:fresh input 3 千、cache write 946 万、**cache read 3.3 亿**、output 228 万。cache read 占总数约 97%。

**直接显示「总 token」会严重误导**:必须分类显示,或者换算成估算费用(cache read 的单价约为输入的十分之一)。

---

## 5. 方案草图

### 5.1 数据流

```
本机:  Stop / SessionEnd 事件 (去抖) + 60 秒兜底
        └▶ daemon/tokens_scan.py  增量读 transcript(记住每个文件读到的字节偏移)
            └▶ 规范化 + 按响应 id 去重
                └▶ ~/.local/state/agentail/tokens.sqlite  (标准库 sqlite3)
                    └▶ ui.sock:tokens_summary(今日 / 本周 / 当前会话)
                    └▶ agentail tokens --by day|week|session|model
服务器:ssh 上运行固定的 Python 3.6 脚本(同 usage_claude_remote 的做法),在服务器上聚合,只回传数字
```

### 5.2 存储

每次响应一行:`host, agent, session_id, response_id, ts(UTC), model, input, cache_write, cache_read, output, reasoning`,主键 `(host, agent, response_id)`。按天 / 周 / 会话都是 SQL 查询;日界按桌面本地时区。另存 `cwd` 的末级目录名用于显示项目名(和会话卡片一致)。

体量估计:本机两周约 4800 行,一年几十万行,sqlite 毫无压力。

### 5.3 界面

- 面板:会话卡片上显示本对话消耗(如 `↑1.2M ↓48k`);Usage 区下加「Tokens」:今日 / 本周,按 agent 分行。
- CLI:`agentail tokens`(默认最近 7 天按天),`--by session` 列出最耗的对话。
- 柱状图之类留到后面。

### 5.4 服务器

transcript 在服务器上,daemon 读不到。沿用 `usage_claude_remote.py` 的模式:argv + 常量脚本,脚本在服务器上读 `~/.claude/projects` / `~/.codex/sessions` 并聚合,只返回数字和 session id,不返回任何对话内容或路径。共享 NFS HOME 的服务器(gpu7/gpu8)用 `home-id` 只扫一次。hook 脚本不改(不变量 1)。

---

## 5.5 官方统计与其他项目(2026-10-26)

### Codex 官方的 Token activity [实测]

ChatGPT / Codex 设置里的个人资料页(Lifetime tokens、Peak tokens、Longest task、streak、按天热力图)和 Codex CLI 的 `/usage` 用的是同一份**服务端**数据。本机 codex-cli 0.164.0 的 `codex app-server` 提供 JSON-RPC 方法 `account/usage/read`(和 Agentail 已经在用的 `account/rateLimits/read` 同一个进程、同一套登录):

```json
{"summary": {"lifetimeTokens": 1640085512, "peakDailyTokens": 174923573,
             "longestRunningTurnSec": 8741, "currentStreakDays": 54, "longestStreakDays": 54},
 "dailyUsageBuckets": [{"startDate": "2026-07-02", "tokens": 887597}, ...],   // 94 天
 "threadUsage": null}
```

数字和截图完全一致(1.6B、174.9M、2h 26m、54 天)。与 Agentail 从会话文件算出的每天合计对比(本机 + gpu7·gpu8):

- 服务端每天只有**一个总数**,不分类别。它**包含缓存读**:Agentail 的「四类合计」大多是服务端的 0.6–0.9 倍,而去掉缓存后只有约 5%。
- 服务端更多,因为它包含 Agentail 看不到的地方:别的电脑、Codex 云端任务、IDE / 桌面 app 等。10-17、10-18 两天服务端有 1650 万和 134 万,Agentail 是 0。
- 有一天(10-24)Agentail 比服务端多 45%,很可能是日界不同:服务端的 `startDate` 不一定按北京时间切天(`TODO(M0)`)。
- 服务端从账号开始用 Codex 起一直保留(这里最早是 2026-07-02),不受本地文件删除或压缩的影响。

**Claude 没有对应的服务端接口**:Claude Code 的 `/stats`(2.0.64 起,热力图、streak、总 token)是在本机从 `~/.claude/projects` 的 transcript 算的(第三方分析),和 Agentail 是同一个来源,也一样受 30 天清理的限制。

来源:[Classmethod 关于 `/usage`](https://dev.classmethod.jp/en/articles/codex-cli-usage-token-activity/)、[AlphaSignal](https://alphasignal.ai/news/openai-s-codex-gains-a-personal-dashboard-tracking-your-token-usage)、[Claude Code `/stats` 说明](https://claudelog.com/faqs/what-is-stats-command-in-claude-code/)、本机 `codex app-server` 实测。

### 开源项目的做法

| 项目 | 数据来源 | 处理 | 备注 |
|---|---|---|---|
| [ccusage](https://github.com/ryoppippi/ccusage)(MIT,约 1.9 万星) | 本机会话文件,18 种 agent(Claude Code、Codex、Gemini CLI、Qwen 等) | 日 / 周 / 月 / 会话报表;Claude 的 5 小时窗口(`blocks`);缓存读写分开;按 LiteLLM 价格表估算美元(可离线、可覆盖) | 事实上的标准;多台机器要自己同步文件 |
| [CodexBar](https://github.com/steipete/CodexBar)(MIT,macOS) | 本机日志做「cost-usage 扫描」(Codex + Claude);Codex 额度用 OAuth 或本机 CLI;OpenAI / Claude Admin API 等用官方 API | 菜单栏显示额度与花费 | 110 个 provider |
| [Claude-Code-Usage-Monitor](https://www.sourcepulse.org/projects/5962823) | 本机 Claude transcript | 按最近消耗速度预测 5 小时窗口何时用完 | 终端实时界面 |
| TokenTracker、codexU、code-meter、[claude-usage](https://github.com/topics/token-usage) 等 | 都是读 `~/.claude`、`~/.codex` 的本地文件 | 菜单栏 / 终端 / 本地网页 | |
| Claude Code 官方 OpenTelemetry | `CLAUDE_CODE_ENABLE_TELEMETRY=1`,指标 `claude_code.token.usage`(`type`:input / output / cacheRead / cacheCreation,带 model、session.id)和 `claude_code.cost.usage` | 每 60 秒导出到 OTLP / Prometheus | 要自己搭收集端;[文档](https://code.claude.com/docs/en/monitoring-usage) |

共同点:几乎都只读本地会话文件,和 Agentail 相同;差别主要在**是否折算成美元**(大多数会)以及**是否只看一台机器**(几乎都是)。Agentail 的不同之处是服务器上的会话也算进来。没有一个项目读 Codex 的 `account/usage/read`(`codex-usage-analyzer` 读的是同类的私有接口,自称不稳定)。

## 6. 决定(2026-10-23)

第一版本机和服务器一起做,只显示分类 token,不算费用(2026-10-31 你重新确认仍然不做价格表;当时没有记下理由)。「不存 token 计数」的原则改为「只存在本机」。设计见 [token-stats-design.md](token-stats-design.md),默认值(默认开启、自动回填、周一开始、保留 400 天)见该文 §1。

## 7. 待核实

- `cleanupPeriodDays` 是否也删除 `subagents/` 目录。
- 旧版 `token_count` 在 resume、compact 时的边界情况。
- Codex 的 `cache_write_input_tokens` 是否包含在 `input_tokens` 里(本机样本一直是 0)。
- Qwen Code、Gemini CLI 的会话文件里有没有 token 计数;Qoder 的全 0 是不是因为没有上报。
