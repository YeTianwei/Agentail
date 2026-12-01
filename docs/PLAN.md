# Agentail 实施方案

本文件是给**执行者**(Cloud session 或你自己)的操作手册。设计背景和取舍见 [research-and-design.md](research-and-design.md)(调研时项目名还叫 "island",文中的 `island-*` 对应现在的 `agentail-*`,以本文件和代码为准)。

---

## 0. 当前状态(0.0.8 待发布:Antigravity、用量限额单独成页,见 §3「0.0.8 发布」)

下表是 0.0.1 时的模块清单,之后各版本的改动见 §3 各版本小节和 `CHANGELOG.md`。

| 模块 | 状态 |
|---|---|
| `resources/agentail-hook.py` 哑管道 hook 脚本 | ✅ 完成并有测试(fire 模式、ping、截断、环境变量白名单、所有失败路径静默退出 0) |
| `protocol.py` 线协议 v1 | ✅ 完成并有测试 |
| `daemon/ingest.py` socket 监听 | ✅ 完成并有测试(目录 0700、socket 0600、坏消息不影响服务) |
| `daemon/state.py` 状态机 | ✅ 完成并有测试(按 (主机, agent, session) 区分、乱序容忍、离线、清理) |
| `adapters/claude.py` | ✅ 字段名已按官方文档核对(M0-b);M1 真实录制(2.1.285)已加入测试,未知字段一律忽略、字段类型不对也忽略 |
| `adapters/codex.py` | ✅ M2:按 `agent-hooks-notes.md` §3.2 实现(8 个事件,PermissionRequest → 需要授权,Interrupt → 回合结束);已真机验证(codex-cli 0.160.0 录制已加入测试) |
| `install/claude_config.py` 合并/移除 | ✅ 完成并有测试(幂等、保留用户条目、可完全还原) |
| `daemon/main.py` + `agentail daemon --print-events --record` | ✅ 可运行;`--record` 不再录制 ping;同一 ui.sock 上拒绝启动第二个 daemon |
| `install/local.py`、`install/codex_config.py` | ✅ M2:`install-local` / `uninstall-local`(`--dry-run`、备份、原子写入、manifest 还原原文件);Codex 写 `~/.codex/hooks.json`;hook 命令带 `2>/dev/null \|\| true`,脚本被删后旧会话也不会被阻塞 |
| `install/remote.py` + `sshexec.py` | ✅ M3:`add-host` / `remove-host`(`--dry-run`、`--local-only`);一次 ssh 探测;本地合并、远程备份 + 原子写入、服务器端 manifest 逐字节还原;共享 NFS HOME 用 `~/.agentail/home-id` 识别,只装一次、删最后一台时才卸;所有远程命令是固定 `sh -c` 脚本 + quote 过的参数 |
| `daemon/tunnels.py` | ✅ M3:`TunnelSupervisor`(先 `rm -f` 再 `-R`;CONNECTING → 端到端 ping 到达才 CONNECTED → 断线 BACKOFF 1s..60s,稳定 60s 重置;认证失败 AUTH_FAILED 不重试;断线回调把该主机会话标 stale) |
| `daemon/uiapi.py` + `agentail tail` / `status` | ✅ M2:快照 + 增量,每客户端有界队列,慢客户端直接断开 |
| `daemon/main.py` 多主机 | ✅ M3:每台主机一个 listener + 隧道;每 2 秒检查 hosts.toml,`add-host` / `remove-host` 不用重启 daemon;新增 UI 消息 `host_remove` |
| 测试用假 ssh(`tests/fakessh.py`) | ✅ 在本机临时目录里"远程"执行命令,`-R` 用真实 socket 中转;场景:正常、认证失败、立即退出、运行中断开 |
| GNOME Shell 扩展(主界面) | ✅ M4:`resources/gnome-extension/agentail@yetianwei.github.io/`,`agentail install-gnome-extension [--link]` / `uninstall-gnome-extension`。顶栏 A 字标 + 彩色数字徽标(橙=需要你、蓝=运行中、绿=轮到你,有主机断线时加红点,需要你时橙色描边 + 徽标呼吸);下拉面板按主机分组的会话卡片(状态图标 + 官方 agent 图标、项目名、prompt、授权时显示具体命令);GNOME 原生通知(带 agent 图标)。显示逻辑在 `model.js`(纯函数,`tests/js/test_model.js` 用 gjs 跑)。官方图标在 `icons/`,附 `NOTICE.md`,不在 MIT 范围内 |
| `ui/*` + `agentail ui` | ✅ AppIndicator 退路(非 GNOME 桌面或没装扩展时用):图标 + `⚠1 ▶2 ⏸1` 文字 + 菜单;`ui/model.py` 纯函数有测试 |
| `scripts/m0-check-host.sh` | ✅ 服务器实测脚本(只读 + 一个临时 socket) |
| `install/service.py` + `agentail install-service` | ✅ M5:systemd 用户服务,绑定 `graphical-session.target`(登录后启动,拿到 SSH_AUTH_SOCK),失败自动重启,已有 daemon 时退出码 3 不重启 |
| `doctor.py` + `agentail doctor` | ✅ M5:daemon、开机自启、hook 脚本版本、Claude/Codex hooks、Codex 信任、每台主机隧道、GNOME 扩展,逐项给出修复命令 |
| README / CHANGELOG / 版本 | ✅ 版本号 0.0.1(早先的 1.0.0 作废:功能齐了但没人能一键安装) |
| 顶栏灵动岛胶囊 + 按 agent 分组的面板 | ✅ 0.0.1:`extension.js` / `stylesheet.css` 重写;`model.js` 新增 `agentGroups` / `hostRows`;嵌套 GNOME Shell 46 截图核对 |
| `.deb` 打包 | ✅ 0.0.1:`packaging/build-deb.sh`(只依赖 dpkg-deb);装上就用:daemon 首次启动自动装 hook、启用扩展(`firstrun.py`,`--auto-setup`),只需重新登录一次;`agentail setup` 作手动版本 |
| 面板「Servers → ＋ Add server」(0.0.5 起在设置页底部) | ✅ 0.0.1:从 `~/.ssh/config` 选或手输别名,扩展用 argv 列表调 `agentail add-host`,结果显示在面板里(`list-ssh-hosts`、`sshconfig.py`);每台服务器一行有删除按钮(0.0.5 起是垃圾桶图标;先确认,连不上时可「Forget it anyway」= `--local-only`) |

本地验证:`pip install -e '.[dev]' && python -m pytest && ruff check . && ruff format --check .`

---

## 1. 执行方式

- **每个里程碑开一个 Cloud session**,在分支 `m<N>-<简述>` 上工作,完成后开 PR,由你审阅合并。
- **Cloud session 做不到的事**(标 👤):它连不到你的服务器、你的桌面、你的 GNOME 界面。凡是需要真实服务器、真实 agent 会话、肉眼看界面的步骤,都由你在本机完成,然后把结果贴回仓库(`docs/m0-verification.md` 或 PR 评论)。
- 每个 session 开始前读 `CLAUDE.md`(不变量和约定)。
- 下面每个里程碑末尾都有一段**可直接粘贴给 Cloud session 的提示词**。

---

## 2. 不变量(任何改动都不能破坏)

1. **hook 脚本:fail-open = 不干预。** 任何失败都不输出、退出码 0、最多阻塞 `--timeout` 秒。不含 agent 逻辑;只用标准库;兼容 Python 3.6。
2. **来源主机只由 socket 决定**,不信任 payload 里的任何主机信息。
3. **环境变量白名单**(`protocol.ENV_WHITELIST`,hook 脚本里有同步副本,测试会检查)。
4. **远程载荷不可信**:UI 只用纯文本渲染;载荷字段绝不拼进 shell 命令;远程命令一律 argv 列表 + `shlex.quote`。
5. **配置文件只合并不覆盖**:识别自己条目靠 `agentail-hook` 标记;写回前备份;卸载后能恢复原样。
6. **不复制 GPL 代码**(open-vibe-island)和 vibe-island 的任何代码。项目是 MIT。
7. **审批只按 §3「0.0.6」的约束做**(2026-10-21 起 0.0.6 的范围):默认关闭;任何失败、超时、无人回答都是"不表态",交还 agent 在终端里询问,**绝不能放行**。在 0.0.6 的设计确定之前不要实现 `--mode wait`。

---

## 3. 里程碑

### M0 实测(先做,两部分可并行)

**M0-a 👤 你在本机做**

```bash
git clone https://github.com/YeTianwei/Agentail && cd Agentail
pip install -e '.[dev]' && pytest            # 确认本机环境
claude --version; codex --version            # 记录版本
./scripts/m0-check-host.sh <服务器别名>       # 每台服务器跑一次,包括 SoC 集群的具体登录节点
```

把每台服务器的输出贴进 `docs/m0-verification.md`。重点看:`OK: remote -> local unix socket forwarding works` 是否出现;`run_user` 是 yes 还是 no;`home_fs` 是否是 nfs;python3 版本是否 ≥ 3.6。

**M0-b ☁️ Cloud session 做:查文档,写 `docs/agent-hooks-notes.md`**

内容:Claude Code 和 Codex 当前的 hook 机制,每条都附官方文档链接和查阅日期。

- Claude Code:settings.json 中 hooks 的结构;每个事件的 stdin 字段(`session_id`、`cwd`、`hook_event_name`、`prompt`、`tool_name`、Notification 是否有类型字段);hook 默认 timeout;空输出退出码 0 的语义。
- Codex:hook 在哪里配置(config.toml / hooks 文件 / 插件)、有哪些事件、payload 字段、是否需要 `/hooks` 手动信任、`notify` 的参数格式。
- 结论:`adapters/claude.py` 需要改什么;`adapters/codex.py` 和 `install/codex_config.py` 应该怎么实现。

> 提示词(M0-b):
> 阅读 CLAUDE.md 和 docs/PLAN.md。完成 PLAN.md 中 M0-b:查阅 Claude Code 和 OpenAI Codex CLI 当前的官方 hook 文档,写 docs/agent-hooks-notes.md,每条结论附链接和日期,标明哪些是文档明确写的、哪些是推断。然后按文档修正 adapters/claude.py 的字段名和 tests/fixtures/claude/synthetic.jsonl,并更新测试。不要实现 Codex 适配器,只写出实现建议。在分支 m0-hook-notes 上提交并开 PR。

**完成标准**:`docs/m0-verification.md` 有每台服务器的结果;`docs/agent-hooks-notes.md` 合并。

### M1 本地链路 👤(脚手架已完成代码部分)

你在本机手动验证一次:

```bash
agentail daemon --print-events --record recordings/     # 终端 A
agentail paths                                           # 看 local.sock 路径
```

在 `~/.claude/settings.json` 里手工加一个 Stop 和 UserPromptSubmit hook(命令用 `agentail hook-path` 给出的路径,`--sock` 用 `local.sock`),然后跑一次 Claude Code。终端 A 应打印事件和状态变化。`recordings/` 里的内容就是真实载荷(已在 .gitignore 中,**提交前先脱敏**,放进 `tests/fixtures/claude/`)。

**完成标准**:终端 A 看到 `prompt_submit` → `running` → `stop` → `waiting_input`。

### M2 本地安装器 + Codex + tail/status ☁️

任务:

1. `install/local.py`:`agentail install-local [--dry-run]` / `uninstall-local`。复制 hook 到 `~/.agentail/`(0700),备份 settings.json,原子写入(tmp + rename)。
2. `daemon/uiapi.py`:`UiServer`,协议见 `docs/protocol.md`;慢客户端丢弃而不是阻塞 daemon。
3. `agentail tail`(实时打印事件/状态变化)和 `agentail status`(当前会话表 + 主机状态),都是 ui.sock 的客户端。
4. 按 M0-b 结论实现 `adapters/codex.py`、`install/codex_config.py`(tomlkit;顶层键插在第一个表之前;`notify` 已存在时串联)。
   *实际实现(M2)*:按 `agent-hooks-notes.md` §3.3 的结论改为写 `~/.codex/hooks.json`,`config.toml` 只读不写(只用来提示 `features.hooks = false` 或内联 `[hooks]`),所以没有用到 tomlkit;`notify` 串联按 §3.3 建议暂不做。
5. 测试:安装/卸载往返(用临时 HOME)、UiServer 快照 + 增量、Codex 配置合并。

> 提示词(M2):
> 阅读 CLAUDE.md、docs/PLAN.md、docs/agent-hooks-notes.md。完成 PLAN.md 中 M2 的 1–5 项。所有文件操作要在测试里用临时 HOME 验证,不得触碰真实的 ~/.claude 或 ~/.codex。保持 pytest 和 ruff 全绿。在分支 m2-local-install 上提交并开 PR,PR 描述里写清哪些需要我在本机验证。

👤 合并后你在本机:`agentail install-local`,开 `agentail daemon` 和 `agentail tail`,分别跑一次 Claude Code 和 Codex,确认状态正确;再 `uninstall-local`,确认配置文件恢复原样。

✅ 已完成(2026-10-05,Claude Code 2.1.289、codex-cli 0.160.0):两边状态流转正确;`uninstall-local` 后 `settings.json` 逐字节恢复;Codex 的 `PermissionRequest` 在授权提示时触发。发现并修复:卸载后旧会话调用已删除脚本退出码 2 → Claude 当作阻塞。细节见 `agent-hooks-notes.md` §3.5。注意 Codex 必须先在 `/hooks` 里信任 agentail 条目才会执行;信任条目写在 `config.toml`,卸载后会留下。

### M3 多主机 ☁️ + 👤

任务:

1. `daemon/tunnels.py`:`TunnelSupervisor.run/stop`(asyncio 子进程;先 cleanup 再 `-R`;状态机 CONNECTING/CONNECTED/BACKOFF/AUTH_FAILED;连上后等端到端 ping 才算 CONNECTED;断开时回调让 Store 标 stale)。ssh 可执行文件可注入,测试用假 ssh 脚本模拟:正常、立即退出、认证失败、运行中断开。
2. `install/remote.py`:`agentail add-host <alias>` / `remove-host`,流程见该文件文档字符串。所有远程调用走一个"argv 列表 → ssh"的辅助函数,测试里替换成假实现。
3. daemon 启动时为 hosts.toml 里每台主机建 listener + supervisor;`agentail status` 显示每台主机的隧道状态。
4. 测试覆盖:退避计算、认证失败不重试、两台主机相同 session_id 不冲突、hosts.toml 写入保留注释。

> 提示词(M3):
> 阅读 CLAUDE.md、docs/PLAN.md、docs/research-and-design.md 第 7 节、docs/m0-verification.md。完成 PLAN.md 中 M3 的 1–4 项。你无法连接真实服务器:所有 ssh 调用必须可注入并用假 ssh 脚本测试。远程命令只能用 argv 列表构造,任何来自载荷或配置的字符串都要 shlex.quote。在分支 m3-multi-host 上提交并开 PR,PR 描述里列出我需要在真实服务器上做的验证步骤。

👤 合并后在真实服务器上验证(gpu0–gpu12 共享 NFS HOME `/data/user`,uid 12345):

```bash
agentail daemon --print-events                  # 终端 A,一直开着
agentail tail                                    # 终端 B

# 1. 先只读预览(探测 + 读取配置,不写任何东西)
agentail add-host gpu7 --dry-run
# 2. 真正安装;daemon 在跑时会等到 "gpu7: connected (end-to-end ping received)"
agentail add-host gpu7
agentail add-host gpu8                           # 共享 HOME:应显示 "already up to date" 和 "shares its $HOME"
agentail status                                  # gpu7 / gpu8 都是 connected
# 3. 在 gpu7、gpu8 和本机各跑一次 claude(gpu7 再跑一次 codex,先 /hooks 信任),
#    status 里三处会话分开显示
# 4. 恢复测试:在服务器上 `pkill -f 'agentail.sock'` 或本机 kill 对应 ssh 进程;
#    拔网线 / 休眠唤醒。应看到 backoff → connected,断开期间该主机会话变 stale
# 5. remove-host gpu8(应提示共享 HOME、不动远程配置),再 remove-host gpu7,
#    确认 ~/.claude/settings.json、~/.codex/hooks.json 逐字节恢复、~/.agentail 被删
```

重点看:`add-host` 探测出的 python 路径(应为 `/usr/bin/python3`);远程 hook 命令在 Claude 的 `sh -c` 和 Codex 的 `$SHELL -lc` 下都能找到 `~/.agentail/agentail-hook.py`;已知限制:登录 shell 是 csh/tcsh 的服务器上多行远程脚本可能失败(M0 的 13 台都是 bash)。

✅ 已验证(2026-10-07,gpu7 + gpu8,共享 NFS HOME `/data/user`,Claude Code 远程版本见服务器):

- `add-host gpu7`:探测到 `/usr/bin/python3` 3.10.12、`/run/user/12345` 可用;安装后约 4 秒 `connected (end-to-end ping received)`。
- `add-host gpu8`:识别出共享 HOME(`already up to date` + `shares its $HOME with gpu7`),同样 connected。
- 在 gpu7、gpu8 各跑一次 `claude -p`:事件分别归到 `gpu7/claude/…`、`gpu8/claude/…`,状态 waiting_input → running → [Bash] → waiting_input → ended。gpu7 上已经在跑的 Claude 会话(热加载设置后)也被识别。
- 本机 `kill -9` gpu7 的隧道 ssh:1 秒内 backoff,2 秒内重新 connected;远程残留 socket 被自动清理;断线期间 gpu7 会话为 stale。
- `remove-host gpu8`(提示共享 HOME、不动配置)→ `remove-host gpu7`:`settings.json` sha256 与安装前一致,`hooks.json`、`~/.agentail`、远程 socket 均已删除,隧道停止。
- 发现并修复:共享 HOME 时 `remove-host` 没删该节点自己的 `/run/user` socket。
- 未验证:远程 Codex(需要在服务器上交互式 `/hooks` 信任);拔网线 / 休眠唤醒(`ServerAliveInterval=15 × 3`,理论上约 45 秒内发现断线并重连)。

### M4 界面 ☁️ + 👤

*实际实现*:经过两轮调整(置顶胶囊窗口 → AppIndicator → GNOME Shell 扩展),主界面是 **GNOME Shell 扩展**,视觉稿见 https://claude.ai/artifact/Fpwsrtf2Yykw6J8hiEN1G7 。AppIndicator 版 `agentail ui` 保留作退路。扩展只读 `ui.sock`,daemon 和协议不变(只新增 `SESSION.tool_detail`)。

✅ 已验证(2026-10-07,嵌套 GNOME Shell 46,`dbus-run-session -- gnome-shell --nested --wayland`,独立 dconf 配置):扩展加载无报错;顶栏字标 + 徽标随状态变化;面板按主机分组、需要授权的卡片显示具体命令(Claude 取自之前的 PreToolUse,Codex 取自 PermissionRequest);通知横幅带 Codex/Claude 官方图标;daemon 重启后自动重连。

过程中发现并修复:symbolic SVG 会被 GNOME 强制填充(字标改用普通彩色 SVG);St 的 `min-width` 不含内边距(徽标过宽);叠加式滚动条压住文字。

👤 需要你:`agentail install-gnome-extension` 后按 Alt+F2 → `r` → 回车重载 Shell(X11),确认顶栏和面板;不要同时运行 `agentail ui`(会重复发通知)。

### M5 打磨 ☁️

✅ 已完成(2026-10-07):`agentail install-service` / `uninstall-service`(systemd 用户服务)、`agentail doctor`、README、CHANGELOG;面板里没有会话的远程主机也显示为一行("connected · idle")。只有 daemon 一个服务:界面是 GNOME 扩展,由 Shell 加载。

已在本机落地:`agentail.service` 运行中(两条隧道是它的子进程),`agentail doctor` 全部通过。注意 service 的 ExecStart 指向当前 venv 的 python,移动仓库目录后要重新 `agentail install-service`。

👤 仍未验证:远程 Codex(在服务器上 `/hooks` 信任一次)、拔网线 / 休眠唤醒后的重连、重启电脑后 daemon 自动启动。

### 0.0.1 发布 ☁️ + 👤

范围:Claude Code + Codex 的状态显示(本机和 SSH 服务器)、灵动岛胶囊顶栏、按 agent 分组的面板、`.deb`。**用量监控放到 0.0.2,Claude / Codex 以外的 agent 放到 0.0.3。**

☁️ 已完成:界面重做(见上表)、`.deb`(`packaging/build-deb.sh`、`agentail setup`、系统级 systemd 用户单元、GNOME 扩展装进 `/usr/share/gnome-shell/extensions`)、对应测试。

👤 发布前你要做的:

```bash
git pull && packaging/build-deb.sh              # 生成 dist/agentail_0.0.1.deb
sudo apt install ./dist/agentail_0.0.1.deb  # 在干净的用户或另一台 Ubuntu 24.04 上最好
# 不需要别的命令;注销再登录一次让 Shell 加载面板;agentail doctor 可随时检查
```

确认:顶栏胶囊(空闲 / 运行中 / 需要你 / 主机断线)、面板、通知;`sudo apt remove agentail` 后 `agentail uninstall-local` 能还原配置。满意后:

```bash
git tag v0.0.1 && git push origin v0.0.1        # .github/workflows/release.yml 构建并附到 Release
```

(工作流没在 GitHub 上跑过;失败时用 `gh release create v0.0.1 dist/agentail_0.0.1.deb` 手动发。)

仍未验证(沿用 M5):远程 Codex 信任、拔网线 / 休眠唤醒后重连、重启电脑后自启动。

### 0.0.2(下一步)

只做用量监控(Claude 5 小时 / 7 天额度、Codex 每周额度,参考 macOS 版面板底部的"用量"区)。需要先调研各家额度信息从哪里取、是否有稳定的本地来源。**不加新 agent**,全部放到 0.0.3。

✅ 已完成(2026-10-08,Claude Code 2.1.290、codex-cli 0.160.1),调研见 `docs/usage-notes.md`,设计见 `docs/usage-design.md`:

- Claude:安装器包装 `statusLine`(保留用户原命令,卸载还原),额度经现有 hook 信封和隧道送达,服务器上的 Claude 也能上报。
- Codex:daemon 读本机 `~/.codex/sessions` 的 `token_count`;面板打开时再用 `codex app-server` 的 `account/rateLimits/read` 主动查一次(每分钟最多一次)。都不读登录凭据。
- 面板 Usage 区(默认展开,70% / 90% 变色,30 分钟置灰,窗口重置后不显示旧值);`agentail status` / `tail`、AppIndicator 菜单、`doctor` 检查项;用量跨 daemon 重启保存。
- 顺带:`[sessions] ignore_cwd`,默认隐藏 CodexBar 的探测会话。
- 已在本机验证:Claude 与 Codex 两张卡、打开面板约 1 秒刷新 Codex。
- 服务器上的 Claude 用量(2026-10-08,gpu7,共享 NFS HOME 所以 gpu8 同时生效):`add-host gpu7` 重装后包装器写入服务器 `settings.json`,服务器上交互式 Claude 回答后 daemon 收到 `usage claude/gpu7`,服务器状态栏显示正常。
- statusLine 开销实测:包装器每次约 19 ms(用户命令本身约 1 ms,多出的几乎都是 Python 启动和 import);daemon 没在运行时也一样,不会卡住。Claude 只在新消息、`/compact` 等时触发并有 300 ms 防抖,所以不需要去重。

暂不做(见 `usage-design.md` §8):多账号区分、服务器上的 Codex 用量。

✅ 亮色主题下的 Usage 区已由你确认(2026-10-08)。0.0.2 的用量功能全部验证完毕。

### 0.0.2 发布 ☁️ + 👤

☁️ 已完成:版本号 0.0.2、CHANGELOG、README(Usage limits 一节、路线图)、`.github/release-notes/v0.0.2.md`、`dist/agentail_0.0.2.deb`。
升级时 `firstrun.SETUP_VERSION = 2` 让已装 hook 的 Claude 配置自动补上 statusLine 包装(只一次;卸载过的 agent 不动)。

👤 你要做的:用 `.deb` 替换开发安装并确认,再推送和打 tag:

```bash
rm ~/.local/share/gnome-shell/extensions/agentail@yetianwei.github.io   # 开发时的符号链接,会盖住系统里的扩展
sudo apt install ./dist/agentail_0.0.2.deb
# 注销再登录一次(X11:Alt+F2,r,回车);agentail doctor 全绿,面板 Usage 区正常
git push origin main && git tag v0.0.2 && git push origin v0.0.2
```

### 0.0.3(下一步):更多 agent

**范围**(2026-10-12 你决定收窄):**只发 Qoder(CLI 和 IDE,国际版和国内版)**;Qwen Code、Gemini CLI 已实现但移到 0.0.4(见下)。原范围:Qoder、Qwen Code、Gemini CLI(只显示状态,和 Claude / Codex 一样)。**不做**:Cursor(IDE 远程位置未核实,事件模型也不同,推迟到 0.0.4 或之后)、OpenCode 等插件类、新 agent 的用量监控(`adapter.usage()` 返回 None,用量区只列有读数的 agent)、审批(不变量 7)。

**现状**:agent 列表硬编码在多处:`config.py` 默认值,`install/local.py` 与 `install/remote.py` 的 `AGENTS`、配置路径、`claude_config if agent == "claude" else codex_config` 二选一和远程探测脚本,`doctor.py`,`firstrun.py`,`model.js` 的 `AGENT_NAME`,`ui/model.py`,图标。hook 脚本与 `Adapter` 协议不用改。

**A0 ☁️ agent 注册表(纯重构,不加功能)**
- 抽出 `AgentSpec`:名称、显示名、配置目录(含环境变量覆盖)、配置文件名、合并/移除模块、信任或配置警告、远程探测项。
- 本机安装、远程安装、doctor、firstrun、配置默认值、两个 UI 的显示名都从注册表读取。
- 完成标准:Claude / Codex 的行为不变,现有测试全绿(`pytest`、`ruff`)。之后新增一个 agent = 适配器 + 配置模块 + 注册一行 + 图标。

**A1 ☁️ 调研(可与 A0 并行)**:在 `docs/agent-hooks-notes.md` 新增章节,每个 agent 查清 hook 配置文件位置、事件名、payload 字段、有没有"需要用户确认"的信号、SSH 下 hook 在哪一侧执行;每条结论附链接和日期,标明文档明确写的与推断的。重点核实:
- Qwen Code 是 Gemini CLI 的 fork,格式可能更接近 Gemini 而不是 Claude;若如此,A2 与 A3 合并处理。
- Qoder 是否真的兼容 Claude 的 `settings.json` 格式。
- 没有稳定 hook 来源的 agent 不硬做,写进结论后顺延。

✅ **A0 完成**(2026-10-08):`src/agentail/agents.py`(`AgentSpec` + `AGENTS`);本机 / 远程安装、doctor、firstrun、CLI、AppIndicator 都从注册表读取;远程探测改成一个固定脚本、agent 作参数传入;`model.js` 的 `AGENT_NAME` 由测试与注册表对齐。Claude / Codex 行为不变,本机 `doctor` 与 `install-local --dry-run` 结果与重构前一致。

✅ **A1 完成**(2026-10-08):`docs/agent-hooks-notes.md` §4。要点:
- **Qwen Code 是 Claude 格式**(不是 Gemini 格式),和 Qoder 一起放 A2;两者都可复用 Claude 的解码与合并(不带 statusLine 包装),`timeout` 秒;配置 `~/.qwen/settings.json`(`QWEN_HOME`)、`~/.qoder/settings.json`;用户级 hook 都不需要信任。
- **Gemini CLI**:自有事件名(`BeforeAgent`/`BeforeTool`/`AfterTool`/`AfterAgent`/`Notification`…),`timeout` 是**毫秒**,没有空闲通知;`GEMINI_CLI_HOME` 是 `.gemini` 的父目录(`AgentSpec` 要扩展);按源码,folder trust 默认开启时**未信任目录里可能连用户级 hook 都不跑**,A4 必须实测。
- 你已决定(2026-10-12):Qoder 国际版和国内版都支持,先做 Qoder,再做 Qwen Code。

**A2~A3 ☁️ 逐个接入(每个 agent 一个 PR)**:先 Claude 兼容的一组(Qoder、Qwen Code),再 Gemini CLI。

✅ **A2-Qoder 完成**(2026-10-12,未经真机验证):注册表里两个 agent,`qoder`(`~/.qoder/settings.json`,显示 "Qoder")和 `qoder_cn`(`~/.qoder-cn/settings.json`,显示 "Qoder CN");`adapters/claude_compat.py` 复用 Claude 的解码(`claude.decode_claude_style`),`install/claude_compat_config.py` 复用合并逻辑但不包装 statusLine;图标取自 qoder.com 的 app 图标(`icons/agent-qoder.png`,`agent-qoder_cn.png` 是同一张);合成测试数据 `tests/fixtures/qoder/synthetic.jsonl`;安装 / 卸载 / doctor / add-host 测试在 `tests/test_qoder.py`。升级后 daemon 首次启动会给已存在配置目录的 Qoder 版本自动装 hook(`firstrun` 里没处理过的 agent)。

✅ **A2-Qwen Code 完成**(2026-10-12,未经真机验证):注册项 `qwen`(`~/.qwen/settings.json`,`QWEN_HOME` 覆盖,开头的 `~` 本机与远程探测都会展开;相对路径的 `QWEN_HOME` 不支持),显示 "Qwen Code",二进制 `qwen`;同样用 `ClaudeCompatAdapter`;图标取自 QwenLM/qwen-code 仓库的桌面版 app 图标;合成数据 `tests/fixtures/qwen/synthetic.jsonl` 用 Qwen 自己的工具名(`run_shell_command`、`read_file`),测试在 `tests/test_qwen.py`。A2 全部完成。

✅ **A3-Gemini CLI 完成**(2026-10-12,未经真机验证):`adapters/gemini.py`(`SessionStart`、`BeforeAgent`→提交 prompt、`BeforeTool`/`AfterTool`、`Notification`(`ToolPermission`,命令取自 `details.command` / `details.filePath`)→需要你、`AfterAgent`→回合结束、`SessionEnd`;每次模型调用都触发的 `BeforeModel` 等不装);`install/gemini_config.py`(`timeout` 5000 毫秒,`matcher: ""`;`hooksConfig.enabled = false` 时安装和 doctor 都警告;带注释的 settings.json 不改并报错);注册表新增 `dir_env_is_parent`,`GEMINI_CLI_HOME` 本机和远程都按"替换 $HOME"处理;doctor 的配置警告改为对所有 agent 通用;图标取自 geminicli.com;测试 `tests/test_gemini.py`。安装后会提示 folder trust 可能让未信任目录里的会话不显示。

✅ **A3b Claude 额度主动查询**(2026-10-12 加入 0.0.3,同日完成;真实接口已用本机 Pro 账号验证,面板与 systemd 下的 daemon 待你验证):statusLine 在 VS Code 扩展和 Claude Desktop 里不运行,只用 VS Code 时 Claude 额度永远不更新。改为用 Claude Code 自己的 OAuth 登录只读查询 `api.anthropic.com/api/oauth/usage`(已实测可用),由 Stop 和打开面板触发;默认开启(`config.toml` 的 `[usage] claude_api = false` 或 `agentail usage-api off` 关闭),只查本机账号。设计见 `docs/usage-api-design.md`,调研与其他项目的对比见 `docs/usage-notes.md` §2.4、§6。**2026-10-15 改为默认关闭**,在面板设置(右上角齿轮)里开关,服务器另有开关 `claude_api_servers`(见 `usage-api-design.md` §4)。

**下一步**:A5 发布(只含 Qoder),见下方「0.0.3 发布」。

✅ **A4-Qoder CLI 已验证**(2026-10-12,qodercli 1.1.68,本机):授权(橙色,显示命令)、轮到你、结束都正常;录制已作为 `tests/fixtures/qoder/recorded-1.1.68.jsonl` 加入测试。两个已知限制(Qoder 本身的行为,写进 `agent-hooks-notes.md` §4.3):启动时没有 `SessionStart`,会话在第一个问题后才出现;**Esc 中断不发任何事件**,会话停在 Running 直到下一个问题或退出。✅ Qoder IDE(1.1.66)也触发同一套 hook,会话出现在 Qoder 分组里(IDE 会发 `SessionStart`;没打开文件夹时标题是临时工作区目录名,即会话 id 前 8 位)。仍待验证:Qoder CN、Qwen Code、Gemini CLI、远程 `add-host`。

👤 Qoder 真机验证(A4 的一部分,步骤留作参考):

```bash
git pull && pip install -e '.[dev]' && agentail install-gnome-extension   # 然后重新登录或 Alt+F2 r
agentail install-local --dry-run      # 看 ~/.qoder/settings.json(和 ~/.qoder-cn/)的改动
agentail install-local
agentail daemon --record recordings/  # 另开终端;已有 systemd daemon 时先 systemctl --user stop agentail
qodercli                              # 若命令名不同请告诉我;问一个要跑命令的问题,批准一次,等它回答完,再按 Esc 中断一次,然后退出
agentail doctor                       # qoder hooks 一行应为 ✓
```

Qwen Code 同样:`install-local` 之后运行 `qwen`,做同样的操作(要跑命令的问题、批准一次、回答完、Esc 中断一次、退出),`doctor` 里 `qwen hooks` 应为 ✓,录制在 `recordings/qwen/`,版本号用 `qwen --version`。

Gemini CLI 同样:运行 `gemini`,做同样的操作;**另外**在一个从没信任过的新目录(如 `mkdir /tmp/g && cd /tmp/g && gemini`,出现 folder trust 提示时先选"不信任")里再问一次,看面板里会不会出现这个会话;`doctor` 里 `gemini hooks` 应为 ✓,录制在 `recordings/gemini/`,版本号 `gemini --version`。还请注意 Gemini 界面里每次 hook 执行时是否出现空白提示行(我们的 hook 什么都不输出)。

把 `recordings/qoder/`(或 `qoder_cn/`、`qwen/`、`gemini/`)下的 jsonl 去掉隐私后发给我,我替换掉合成数据;同时记下 Qoder 版本号(`qodercli --version`)和二进制名。面板里应出现 Qoder 分组和图标,授权时为橙色"需要你"。每个 agent 的统一清单:
1. `adapters/<x>.py`:未知字段一律忽略、字段类型不对也忽略;未验证的假设标 `TODO(M0)`。
2. `install/<x>_config.py`:合并而非覆盖,按 `agentail-hook` 识别,先备份,卸载还原(不变量 5)。
3. 注册表登记;`install-local`、`add-host`、`doctor` 自动覆盖(含测试,用临时 HOME,不碰真实配置)。
4. 官方图标放进 `icons/`,在 `icons/NOTICE.md` 登记(第三方商标,不在 MIT 范围内,同现有 Claude / Codex)。
5. 测试数据:合成的 `tests/fixtures/<agent>/synthetic.jsonl`,真实录制由 A4 补。
6. 文档:README、`docs/protocol.md` 如有变化。

**A4 👤 你在本机验证**:每个 agent 录一份真实会话放进 `tests/fixtures/<agent>/recorded-<版本>.jsonl`;在一台真实服务器上跑 `add-host`;确认面板里的显示(图标、分组、需要授权时的状态)。PR 描述会写出确切步骤。

**A5 发布 ☁️ + 👤**:CHANGELOG、版本号 0.0.3、`.deb`;同时整理"新增 agent 的清单"文档(A0 完成后的实际步骤)。升级时若安装器写入了新内容,按需提高 `firstrun.SETUP_VERSION`。

### 0.0.3 发布 ☁️ + 👤

☁️ 已完成(2026-10-12):版本号 0.0.3、CHANGELOG、README(支持列表、路线图)、`.github/release-notes/v0.0.3.md`、`dist/agentail_0.0.3.deb`(包内只有 Qoder,没有 Qwen / Gemini)。`SETUP_VERSION` 不变(Claude / Codex 的 hook 命令自 0.0.2 起没变);从 0.0.2 升级时,`firstrun` 会把 Qoder 当作新 agent,在 `~/.qoder` 存在时自动装 hook(`tests/test_firstrun.py`)。

✅ 你已在本机装好 0.0.3 `.deb` 并检查通过(2026-10-12)。剩下:合并、推送、打 tag。

👤 步骤(留作参考):

```bash
# 1. 停掉开发版:关掉跑着 `agentail daemon --record` 的终端(Ctrl+C),去掉开发版扩展的链接
rm ~/.local/share/gnome-shell/extensions/agentail@yetianwei.github.io
# 2. 装 0.0.3
sudo apt install ./dist/agentail_0.0.3.deb
# 3. 注销再登录一次(X11:Alt+F2,r,回车)
# 4. 检查
agentail --version          # 0.0.3(确认是 /usr/bin/agentail,不是 .venv 里的)
agentail doctor             # 全绿;qoder hooks ✓
#    面板:开一个 qodercli 会话问一个问题,Qoder 分组出现;Claude / Codex 照常
# 5. 合并到 main 并发布(main 可以快进到 agents-0.0.3)
git checkout main && git merge --ff-only agents-0.0.3
git push origin main && git tag v0.0.3 && git push origin v0.0.3
```

`.github/workflows/release.yml` 会构建并附上 `.deb`;失败时用 `gh release create v0.0.3 dist/agentail_0.0.3.deb -F .github/release-notes/v0.0.3.md` 手动发。

### 0.0.4 发布 ☁️ + 👤

☁️ 已完成(2026-10-15):推广前的通用性与安全评估(本次会话),六个分支按顺序叠加后全部合入 main,再加两轮补丁。内容:Claude 用量查询改为默认关闭、面板设置页(齿轮)、用量总开关、读数来源;ssh 登录失败慢速重试、单台主机出错隔离;扩展单条消息容错、GNOME 45–49;通知默认不带命令、备份集中到 `~/.agentail/backups`;hook 脚本随升级更新、doctor 检查解释器、记录 shell 的 codex 路径与代理;hook 多接收端与 `{uid}`(服务器需重新 `add-host` 并在 Codex 里重新信任);逐字节恢复 CRLF、hook 版本标记、超大载荷缩减、Codex 扫描限定最近三天、运行目录回退、状态栏命令用 bash、提示词里的 harness 标签过滤。`SETUP_VERSION = 3`(状态栏包装变了)。版本号 0.0.4、CHANGELOG、README、`.github/release-notes/v0.0.4.md`、`dist/agentail_0.0.4.deb`。扩展 `metadata.json` 的 version 升到 2。

👤 你要做的:

```bash
sudo apt install ./dist/agentail_0.0.4.deb       # 覆盖开发安装前先删掉测试用的 .pth 和扩展链接
# 注销再登录一次(X11:Alt+F2,r,回车);agentail doctor 全绿
agentail add-host gpu7 && agentail add-host gpu8  # 切到新的 socket 名,然后在服务器上 codex 里重新信任
git push origin main && git tag v0.0.4 && git push origin v0.0.4
```

### 0.0.5 发布 ☁️ + 👤

☁️ 已完成(2026-10-16):面板打磨,owner 在 GNOME 46 桌面上逐项验证后直接提交到 main。内容:会话卡片可删除(`dismiss_session`,下一个事件会带回)、垃圾桶图标;面板与通知中英文(`i18n.js`,设置里 System / English / 中文);设置页精简(Claude 两个开关左对齐、文案改短);通知分组(`[notifications] turn_done` / `attention` / `details`,`agentail notifications`);服务器管理移到设置页底部,主面板只显示连不上的服务器,`connecting` 本身不再算断线;新图标(金色流星,`icons/agentail-mark*.svg`,原创);开关缩到 36×20。hook 脚本和安装逻辑没变,服务器不用重新 `add-host`。版本号 0.0.5、CHANGELOG、README、`.github/release-notes/v0.0.5.md`、`dist/agentail_0.0.5.deb`。扩展 `metadata.json` 的 version 升到 3。

👤 你要做的:

```bash
sudo apt install ./dist/agentail_0.0.5.deb       # postinst 会重启已登录用户的 daemon
# X11:Alt+F2,r,回车(或注销再登录);agentail doctor 全绿
git switch main && git merge --ff-only release-0.0.5
git push origin main && git tag v0.0.5 && git push origin v0.0.5
```

### 0.0.6:在面板里审批

**范围**(2026-10-21 你决定):agent 请求授权时,面板里直接批准或拒绝,不用切回终端。Claude Code 和 Codex 一起做(核实后仍然一起做,见下方「决定」)。Qwen Code、Gemini CLI 推迟到之后(见下一节)。

**约束**(设计见 `research-and-design.md` §6.3、§6.4,不变量 1、7):

- hook 脚本新增 `--mode wait`:阻塞等 daemon 回复,最多 `--timeout` 秒;任何失败(socket 不在、隧道断开、超时、daemon 不认识)都不输出、退出码 0 = 不表态,终端照常询问。**绝不能因失败而放行。**
- daemon 在 agent 的 hook 超时之前主动返回"不表态";安装器写 hook 时显式设置 `timeout`。
- 默认关闭,在设置里打开;面板关着、桌面锁屏或空闲时直接不表态(人可能在别的机器上 SSH 进服务器)。
- 面板不抢焦点,不把 Enter 绑定为"批准";授权内容(命令、路径)仍按纯文本显示。
- 线协议 `mode: wait` 目前是保留值(`docs/protocol.md`),要定义 daemon 的回复格式并升协议文档;服务器经 `ssh -R` 的同一条 socket 回复,不加新通道。

**先核实**(✅ 2026-10-21 完成,结论在 `agent-hooks-notes.md` §5,来源:官方文档 + Codex 源码 + 本机 Claude Code 2.1.306 二进制):

- Claude Code 用 `PermissionRequest` 拦截:输出 `{"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {"behavior": "allow" | "deny", "message": "..."}}}`;退出 0 且无输出 = 不表态,走正常提示;默认超时 600 秒,超时 = 无决定。
- 竞态:Claude 的终端提示与 hook **并行**,人先答则 hook 结果作废;[推断] hook 进程不会被杀,跑到自己超时。Codex 则是**串行**:hook 返回前终端不显示授权提示,所以 Codex 的面板审批会让终端多等 `timeout` 秒。
- Codex 的 `PermissionRequest` 能返回同格式的决定(`updatedInput` / `interrupt` 等字段 fail closed,不要发);空输出、超时都是不表态;**退出码 2 + stderr = 拒绝**(我们始终退出 0)。改条目命令后要在 `/hooks` 重新信任。

**决定**(2026-10-21 你定):**Claude Code 和 Codex 一起做**。两者的差别只在等待方式(`agent-hooks-notes.md` §5.1):Claude 的终端提示与 hook 并行,面板可以慢慢等;Codex 的 hook 返回前终端不弹提示,所以 Codex 的等待时长就是终端多等的时长。设计上统一为"每个 agent 一个等待上限":Claude 用长上限(建议 120 秒),Codex 用短上限(建议 30 秒,设置里可调),到时都回"不表态"、终端照常问;Codex 的 `PermissionRequest` 条目命令改了,服务器和本机都要在 `/hooks` 里重新信任一次。**👤 实测**(§5.4):用 `scripts/permission-hook-probe.sh` 分别在 Claude(项目级 `.claude/settings.local.json`)和 Codex(`~/.codex/hooks.json` + `/hooks` 信任)里触发一次授权,看提示何时出现、终端先答后 hook 是否被杀、睡满 40 秒后终端是否照常询问;Codex 顺带看 TUI 在等 hook 时显示什么,决定 30 秒这个默认值合不合适。

**实现顺序**(设计定稿后):
1. ✅ `docs/protocol.md`「Waiting for a reply」(2026-10-21):请求在线上仍是 `mode: fire` 再加 `wait_ms`(0.0.5 及更早的 daemon 拒收其他 mode,会连状态一起丢;现在它们照常记录事件、不回复 = 不表态);回复 `{"v": 1, "stdout": "..."}`,hook 原样打印,agent 的决定 JSON 由 daemon 的适配器生成,hook 仍不含 agent 逻辑;多个接收端时第一个非空 `stdout` 生效,全部不表态则立即结束。
2. ✅ hook 脚本 `--mode wait`(`HOOK_VERSION = 3`;`selectors` 同时等所有接收端;回复按 UTF-8 写出,不受服务器 `LANG=C` 影响;无回复、空回复、坏回复、超时、socket 不在都打印空、退出 0)+ `protocol.encode_reply` / `wait_ms` 解析 + 测试(`tests/test_hook.py`、`tests/test_protocol.py`)。注意:旧脚本不认识 `--mode wait` 会直接退出、连事件都不发,所以安装器只对版本 ≥ 3 的脚本写 `--mode wait`(第 4 步)。
3. ✅ daemon(2026-10-21,协议见 `protocol.md`「Approvals」):`daemon/approvals.py` 挂起表,每个请求一个 future,所有结束方式(面板决定、到期、hook 连接断开、同会话的 `Stop` / `SessionEnd` / 新 prompt / 同一调用的 `PostToolUse` / 更新的 `PermissionRequest`、删除会话、开关关闭、最后一个就绪客户端离开、主机断线、daemon 退出)都经过它,只有面板的 allow 能产生 allow。UI 新消息 `approval` / `approval_remove`,客户端发 `approvals_ready`(GNOME 面板在锁屏、空闲时发 `false`,第 5 步)和 `approval_decision`;快照带 `approvals`,`SETTINGS` 带 `approvals`。`[approvals] enabled` 默认关(`config.load_approvals_enabled` / `set_approvals_enabled`,CLI 留到第 5 步)。只有 Claude、Codex 能审批(Qoder 等未验证);载荷被截断、主命令超过 4096 字符时不挂起,面板必须显示完整命令。hook 的 wait 模式改为不半关闭,daemon 由此发现 hook 被杀(Esc)。Claude 适配器解码 `PermissionRequest`(→ 需要你),但 `hook_events()` 不含它,由第 4 步的 wait 条目注册。测试 `tests/test_approvals.py`(经真实 hook 脚本端到端)。
4. ✅ 安装器(2026-10-21):Claude 新增、Codex 改为 wait 模式的 `PermissionRequest` 条目,**不管开关开没开都写**(开关切换不改 agent 配置,Codex 不用重新信任;关着时 daemon 立刻回不表态,代价是每次授权多一次 Python 启动)。每个 agent 两个数:命令里的 `--timeout` 是硬上限(注册表 `approval_timeout_s`,Claude 120、Codex 60),agent 配置的 `timeout` 再加 10 秒;面板实际等多久由 daemon 决定(`[approvals.wait_s]`,默认 Claude 120、Codex 30,改了不用重装)。`hookjson` 解析和重写命令时保留 wait 模式(`remove-host` 只去掉一个接收端时不会退回 fire)。`firstrun.SETUP_VERSION = 4`:升级后自动补上一次,Codex 会要求重新信任改过的那一条。`doctor`:`PermissionRequest` 不是 wait 模式时警告,另有一行显示审批开关。测试 `tests/test_approvals_install.py`(含用 `sh -c` 跑安装器写出的命令,对真 daemon 拿到面板的批准)。
5. ✅ 面板与 CLI(2026-10-21,代码与测试;**界面未在真机上看过**):
   - 卡片:有挂起请求时显示完整命令(换行保留、不截断,控制字符替换为 `?`)、agent 给的理由、「Yes / No」(中文「是 / 否」)和剩余秒数;按钮 `can_focus: false`,回车不能批准,面板不会自己弹开;点击后显示「正在发送…」直到 daemon 收起。(2026-10-26 你定:按钮从 Allow / Deny 改为 Yes / No,和终端的选项一致;去掉卡片底部"也可以在终端里回答""之后 Codex 会在终端里询问"两句提示。)
   - 设置页新增「审批」组:开关(`agentail approvals on|off`)。等待时长只在 CLI 里改(`agentail approvals wait codex N`,上限是 hook 的 60 秒);面板里原有的 10 / 20 / 30 / 60 秒选项 2026-10-26 按你的决定去掉了,开关下的说明文字也去掉了,只剩一个开关。`SETTINGS` 仍带 `approval_wait_s`,面板不再读。
   - 就绪:每次连上 daemon 发 `approvals_ready`;锁屏(`Main.sessionMode.isLocked`;GNOME 锁屏时本来也会停用扩展、断开连接)或 5 分钟无操作(Mutter 的 idle monitor)时发 `false`,有操作后再发 `true`。
   - 测试:`tests/js/test_model.js`(状态、卡片、设置、`cleanLines`)、`tests/test_gnome_extension.py`(只有点击能发决定、就绪信号与清理、CLI 参数)、`tests/test_approvals_install.py`(CLI、`approval_wait_s`)。AppIndicator 退路(`agentail ui`)不做审批。

**👤 第 5 步真机验证**(你的 GNOME 桌面)。装了 .deb 的机器上 `agentail` 是 `/usr/bin/agentail`(包里的旧版本),systemd 起的 daemon 和 `--link` 链接到的扩展也都是包里的:开发版要用仓库的 `.venv/bin/agentail`,并先停掉包里的 daemon。

```bash
A=/data2/Personal/Development/Agentail/.venv/bin/agentail
cp /tmp/hooks.json.bak ~/.codex/hooks.json  # 若 Codex 实测(§5.4)的探针条目还在
systemctl --user stop agentail              # 包里的 daemon
$A install-gnome-extension --link           # 链接到仓库;然后 Alt+F2 → r → 回车(X11),或注销再登录
$A install-local                            # 写入 wait 模式条目;之后在 codex 里 /hooks 重新信任 PermissionRequest
$A approvals on
$A daemon --print-events                    # 另开终端,前台运行;测完 Ctrl+C,再 systemctl --user start agentail
$A doctor                                   # claude / codex hooks ✓,approvals ✓
```

1. Claude:让它跑一个要授权的命令。面板卡片变橙色,显示完整命令、理由、「批准 / 拒绝」和倒计时;终端里的提示同时存在。点「批准」→ 命令执行;再来一次点「拒绝」→ Claude 收到拒绝;再来一次在终端里回答 → 面板上的按钮消失。
2. Codex:同样触发一次。30 秒内终端没有提示、面板上有按钮;点「批准」→ 执行。再来一次不点 → 30 秒后终端出现 Codex 自己的提示。设置里改成 10 秒再试一次。
3. 锁屏后触发 Codex 授权 → 终端立刻出现提示(面板不在等)。
4. 看一眼亮色主题、中文界面下的卡片和设置页;一条很长或多行的命令能完整显示并换行。

✅ 已验证(2026-10-21,本机 GNOME 46 / X11,开发版 daemon + 扩展,Claude Code 2.1.306、codex-cli 0.163.0):Claude 和 Codex 的授权请求都出现在面板上(完整命令、理由、按钮、倒计时:Claude 从 120 秒、Codex 从 30 秒开始),点「Allow」「Deny」都生效;亮色主题、英文界面下显示正常。

✅ 已验证(2026-10-26,同一台机器):Claude 在终端先答 Yes 后面板按钮消失、卡片变为「轮到你」;Codex 不点时等满 30 秒后终端出现 Codex 自己的提示;锁屏时请求立即不表态(假请求经真实 hook 脚本);中文界面、多行长命令完整显示并换行。不验证:改等待时长(面板选项已去掉)。其余几项(Claude 在终端答 No 后按钮多久消失、5 分钟空闲后立即不表态、改为 Yes / No 后的界面)2026-10-26 你决定不再验证。服务器上的审批只有假 ssh 测试。

### 0.0.6 之后:Qwen Code、Gemini CLI(2026-10-21 从 0.0.6 推迟)

两者在 0.0.3 开发时已经写完(提交 `2b21ffc`、`f136995`,调研见 `agent-hooks-notes.md` §4.2、§4.4),但没有真机验证,0.0.3 发布前用提交 `d24b53c`("Defer Qwen Code and Gemini CLI to 0.0.4")移除了。恢复:`git revert d24b53c`,然后补 `README` / `CHANGELOG`,再按 A4 的步骤真机验证。Gemini 最重要的是在未信任目录里启动时 hook 是否执行(folder trust)。通用部分(配置目录环境变量的 `~` 展开、`dir_env_is_parent`、doctor 对所有 agent 显示配置警告)留在 0.0.3,不用恢复。

### Token 统计(2026-10-26 你决定并入 0.0.6)

**范围**(2026-10-23 你决定):Claude Code 和 Codex 的 token 消耗,按对话、按天、按周;本机和服务器一起做;只显示分类 token(输入 / 缓存写 / 缓存读 / 输出),不算费用。0.0.2 的「不存 token 计数」改为「只存在本机」。

调研见 `docs/token-stats-notes.md`,设计见 `docs/token-stats-design.md`(实现分解在其 §9;默认值见 §1:默认开启、自动回填、周一开始、保留 400 天)。要点:daemon 增量读会话文件(hook 脚本不改),一份 Python 3.6 扫描器本机和服务器共用(服务器经 ssh 运行,只回传数字),按响应 id 去重后存进 `tokens.sqlite`;共享 NFS HOME 的服务器按 `home_id` 只扫一次。

✅ **实现完成**(2026-10-23,分支 `tokens-scanner`,七个提交对应设计 §9 的七步):扫描器、`TokenStore`、daemon 调度与 UI 协议、`agentail tokens` / `status` / `doctor`、面板(Tokens 区、卡片一行、设置组;2026-10-26 改为右上角按钮进入的单独 Tokens 页,去掉卡片行,加「累计」)、AppIndicator 一行、文档(README「Token counts」、CHANGELOG「Unreleased」、`docs/files.md`、`protocol.md`)。本机真实数据只读试跑过;面板在 headless 嵌套 GNOME Shell 46 里截图核对过(深色英文、浅色中文);服务器部分只用假 ssh 测过。

真机验证中发现并修复(2026-10-26):服务器的回答超过一个管道块(gpu8 全量回填约 2.5 MB)时,`token_stats._run` 只读到第一块,随后无超时地等 ssh 退出,扫描任务永远挂起,doctor 显示「not scanned yet」、卡片上没有 token 行。改为读到 EOF、所有等待都有上限;新测试覆盖 3 MB 的回答、卡住的进程和超限。修好后 gpu8 全量 16681 条、4.2 秒。

**👤 真机验证**(你的桌面和 gpu7 / gpu8)。和 0.0.6 第 5 步一样,装了 .deb 的机器上要用仓库的 `.venv/bin/agentail`,并先停掉包里的 daemon:

```bash
cd /data2/Personal/Development/Agentail && git switch tokens-scanner
A=$PWD/.venv/bin/agentail
systemctl --user stop agentail                # 包里的 daemon
$A install-gnome-extension --link             # 然后 Alt+F2 → r → 回车(X11),或注销再登录
$A daemon --print-events                      # 另开终端,前台运行;测完 Ctrl+C,再 systemctl --user start agentail
$A doctor                                     # tokens ✓ "this computer scanned …";服务器连上后有 "tokens gpu7·gpu8"
$A tokens && $A tokens --by host && $A tokens --by session --days 2
ssh gpu7 'command -v zstd || echo no zstd'    # 没有时 doctor 会提示,旧的压缩 Codex 文件读不了
```

1. 右上角柱状图按钮打开 Tokens 页:「Daily」里每个 agent 的合计与 `$A tokens --days 1` 的 TOTAL 列一致,「Weekly」与 `$A tokens --by week --weeks 1` 一致,「Lifetime」下面写着最早一条的日期。
2. 在本机跑一轮 Claude(和 Codex):结束后几秒内 Tokens 页的今日数字变大;`--print-events` 打印 `{"tokens": "local", "added": …}`。
3. 在 gpu7 上跑一轮 Claude:约 15 秒后 `$A tokens --by host` 出现 `gpu7·gpu8`。gpu8 上再跑一轮,仍然只有一行 `gpu7·gpu8`。
4. 设置页「Token 统计」:关掉「服务器」→ Tokens 页只剩本机的数;关掉「统计 token」→ 柱状图按钮消失,`$A tokens` 仍能看到历史;再打开恢复。
5. 看一眼亮色主题、中文界面下的 Tokens 页和设置组;AppIndicator(`$A ui`,不要和扩展同时开)菜单里有「Tokens today: …」一行。

2026-10-26:`tokens-scanner` 变基到 main(和审批的面板改动在 `i18n.js`、`model.js`、`stylesheet.css`、`test_model.js` 有冲突,已解决)并快进合入。

### 0.0.6 发布 ☁️ + 👤

☁️ 已完成(2026-10-26,分支 `release-0.0.6`):面板审批(上文 0.0.6 五步,按钮 Yes / No,设置里只有开关)和 Token 统计一起发布;另有两处面板精简(用量卡片去掉 "From …" 来源行、去掉「最近结束」一行)。hook 脚本升到版本 3(`--mode wait`),`SETUP_VERSION = 4`:本机升级后自动重写 `PermissionRequest` 条目,服务器要重新 `add-host` 才能在面板审批(Token 统计不需要)。版本号 0.0.6、CHANGELOG、README 和 README.zh-CN(「Approvals」一节、命令表、配置、路线图;顶部的静态截图换成动图 `docs/images/demo.gif`,用 `scripts/demo/record.sh` 重新生成)、`.github/release-notes/v0.0.6.md`、`dist/agentail_0.0.6.deb`。Token 统计的「since 0.0.7」统一改为 0.0.6。扩展 `metadata.json` 的 version 升到 4。

👤 你要做的:

```bash
cd /data2/Personal/Development/Agentail
sudo apt install ./dist/agentail_0.0.6.deb       # postinst 会重启已登录用户的 daemon
# X11:Alt+F2,r,回车(或注销再登录);agentail doctor 全绿;codex 里 /hooks 重新信任 PermissionRequest
agentail add-host gpu7 && agentail add-host gpu8  # 服务器也用面板审批时;然后在服务器的 codex 里 /hooks 重新信任
git switch main && git merge --ff-only release-0.0.6
git push origin main && git tag v0.0.6 && git push origin v0.0.6
```

开发时 `install-gnome-extension --link` 把扩展链接到了仓库(`~/.local/share/gnome-shell/extensions/agentail@yetianwei.github.io`,优先于包里的);想用包里的扩展,删掉这个符号链接(`rm` 链接本身,不要 `uninstall-gnome-extension`,它会把扩展整个禁用)再重载 Shell。

**重新发布 0.0.6**(2026-10-26 你定):`v0.0.6` 先从 `652376c` 推送并发布了,那时还缺三处,现在补在它之后:中文 README 补全(`66ecbcc`)、README 动图与 `scripts/demo/`(`19fb5a1`)、原版 GNOME 主题下浅色面板里关闭的开关看不见(`adddd9c`)。本地 `main` 曾和 `origin/main` 分叉(发布提交被 amend 过),已改为接在 `origin/main` 之后,不用强推 main;分叉前的本地 main 留在分支 `backup-main-before-resync`。版本号不变,`v0.0.6` 移到新的提交,由 workflow 重新构建 `.deb` 和发布页。

👤 你要做的(在上面的步骤之后):

```bash
cd /data2/Personal/Development/Agentail
git push origin main
# GitHub 网页:Releases → v0.0.6 → Delete(删掉旧的发布页和旧的 .deb)
git tag -f v0.0.6 && git push -f origin v0.0.6   # 标签移到新提交,workflow 重新构建并发布
sudo apt install --reinstall ./dist/agentail_0.0.6.deb   # 版本号相同,要 --reinstall
# X11:Alt+F2,r,回车
```


### Tokens 页图表(2026-10-31,分支 `tokens-charts`)

**范围**(2026-10-31 你决定,参考一个第三方 token 面板的截图,只借鉴布局;真机看过后又定:对比用 +/− 不用箭头,写法「264M/day · +12% vs prior 7 days」/「日均 264M · 较前 7 天 +12%」,数据不够时不显示对比;共享 HOME 的服务器要分开):范围改为今日 / 7 天 / 30 天 / 累计;柱状图(今日按小时、7 天和 30 天按天;推翻 `token-stats-design.md` §1 的「不做图表」),点一根柱子只看那一段;列表按 Agent / 模型 / 主机 / 项目分组;日均和「比之前」的对比;四项明细保留;合计保持一行粗体,不用大字;**不显示缓存命中率**(第一版画了圆环,你看后决定去掉:那个面板关注缓存是因为它做缓存保活);**仍然不做费用**(重新确认)。设计见 `token-stats-design.md` §6、§7.1。

☁️ **已完成**(代码与测试):
- daemon:`TokenStore.grouped`(按 15 分钟一桶);共享 HOME 的服务器按 hook 事件记下的「会话 → 主机」(`session_hosts` 表)分到具体某台;之前的 Claude 历史靠每台服务器 `/tmp/claude-<uid>/` 里的会话目录补上(每小时一次,你的数据实测能分开 95%),Codex 的历史和找不到的少数 Claude 会话用新命令 `agentail tokens assign gpu8` 算到了 gpu8(2026-10-31 你定,已在你的数据上执行:264 个会话、629M);`agentail tokens --by host` 同样;`TOKENS` 新增 `ranges`(四个范围,各按四种分法)、30 天的 `days`、今天的 `hours`、`previous`(`docs/protocol.md`),旧的 `today` / `week` / `total` 留给 0.0.6 的面板。你本机 3 万条记录时算一次约 80 毫秒、24 KB。
- 面板:`model.js` 的 `tokenPage` / `modelName`,`extension.js` 的柱状图(可点)、分组列表;`panel.json` 新增 `tokens_group`,旧的 `week` 读成 `last7`;0.0.6 的 daemon 只给今日和累计、只按 agent。
- 测试:`tests/js/test_model.js`(范围、分组、对比、日均、按小时 / 按天的柱子、选中、模型名、旧 daemon、中文)、`tests/test_token_stats.py`、`tests/test_tokens_store.py`。
- 在 headless GNOME Shell 46(2 倍缩放)里截图核对过:深色英文今日 / 7 天 / 模型分组 / 30 天 / 累计,浅色中文选中一个小时、主机分组、项目分组;`scripts/demo/` 跟着改了(假数据有 30 天、今天的小时、模型、主机、项目,驱动点「7 days」「Model」「30 days」),README 动图已重新生成(`record.sh` 最后清理临时目录时失败,`make_gif.py` 是手动跑的)。
- README、README.zh-CN、CHANGELOG「Unreleased」。

👤 **真机验证**(你的桌面)。和之前一样,装了 .deb 的机器上要用仓库的 `.venv/bin/agentail`,并先停掉包里的 daemon:

```bash
cd /data2/Personal/Development/Agentail && git switch tokens-charts
A=$PWD/.venv/bin/agentail
systemctl --user stop agentail                # 包里的 daemon
$A install-gnome-extension --link             # 然后 Alt+F2 → r → 回车(X11),或注销再登录
$A daemon --print-events                      # 另开终端,前台运行;测完 Ctrl+C,再 systemctl --user start agentail
$A tokens --days 7 && $A tokens --by model --days 7 && $A tokens --by host --days 7
```

1. 打开 Tokens 页:四个范围按钮;「7 天」的合计和四项与 `$A tokens --days 7` 末尾两行 total 之和一致;「模型」分组与 `$A tokens --by model --days 7` 一致;「主机」分组与 `$A tokens --by host --days 7` 一致。
2. 「今日」每小时一根柱子,现在这个小时颜色最深;「7 天」「30 天」每天一根,最右边是今天。点一根:标题变成那天的日期(或那个小时),数字与 `$A tokens --days 30` 里那一天一致;再点一下或点 × 回到整个范围。
3. 合计下面那行:「…/day · +…% vs prior 7 days · … requests」;「30 天」如果最早的记录不到 60 天前,就没有对比。
4. 「主机」分组:daemon 启动、服务器连上并扫描过一次后,几分钟内 `--print-events` 打印 `{"tokens_hosts": "home:…", "added": 80}` 左右,`gpu7·gpu8·gpu3` 那一行缩到只剩 Codex 和少数找不到的 Claude 会话(约 Claude 的 5%)。`$A tokens --by host` 一样。
5. 「项目」分组:最耗 token 的几个项目和「其他」。
6. 看一眼浅色主题和中文界面;再在本机跑一轮 Claude,几秒后这个小时的柱子和数字变大。


### 0.0.7 发布 ☁️ + 👤

☁️ 已完成(2026-10-31,分支 `release-0.0.7`,基于 `tokens-charts` 的两个提交):Tokens 页图表、四种分组、对比、共享 HOME 按主机分开、`tokens assign`、用量条在 HiDPI 下的长度、`record.sh` 收尾。版本号 0.0.7、CHANGELOG(含已知限制)、README 和 README.zh-CN 的安装行、`.github/release-notes/v0.0.7.md`、扩展 `metadata.json` 的 version 升到 5、`dist/agentail_0.0.7.deb`。hook 脚本没变(仍是版本 3),`SETUP_VERSION` 没变:装上不用重新 `add-host`,Codex 也不用重新信任。

👤 你要做的:

```bash
cd /data2/Personal/Development/Agentail
# 1. 停掉开发版:在跑 `agentail daemon --print-events` 的终端按 Ctrl+C
# 2. 去掉开发时链接到仓库的扩展(只删这个符号链接,不要 uninstall-gnome-extension),让包里的扩展生效
rm ~/.local/share/gnome-shell/extensions/agentail@yetianwei.github.io
# 3. 装 0.0.7;postinst 会(重新)启动 daemon
sudo apt install ./dist/agentail_0.0.7.deb
# 4. X11:Alt+F2,r,回车(或注销再登录);然后检查
agentail --version && agentail doctor          # 0.0.7,全绿
# 面板 → 柱状图按钮:四个范围、柱状图、Agent / 模型 / 主机 / 项目
# 5. 合并到 main 并发布(main 可以快进到 release-0.0.7)
git switch main && git merge --ff-only release-0.0.7
git push origin main && git tag v0.0.7 && git push origin v0.0.7
```

推送标签后 workflow 会核对标签和版本号、构建 `.deb`,并用 `.github/release-notes/v0.0.7.md` 作为发布页说明。

### Antigravity(2026-12-01,分支 `antigravity`)

**范围**(2026-12-01 你决定):状态只显示(没有审批);额度默认关闭、在设置里打开、只运行 `agy`(见下)。你用的产品:**本机** `agy` CLI、VS Code 扩展和 App;**服务器** `agy` CLI 和 VS Code 扩展(Remote-SSH)。调研见 `agent-hooks-notes.md` §6。

**Gemini CLI 不再支持**(2026-12-01 你决定):2026-06-18 起免费 / Google AI Pro / Ultra 账号从 Gemini CLI 转到了 Antigravity CLI `agy`,Gemini CLI 只剩 Code Assist Standard / Enterprise、API key 和 Vertex 用户,你和你的用户都不在其中。恢复出来的实现(提交 `a62d747`)没有合并,分支 `gemini-cli` 已按你的要求删除;以后需要时仍可从 `d24b53c` 恢复。上面「0.0.6 之后:Qwen Code、Gemini CLI」一节中 Gemini 的部分就此作废。

☁️ 已完成(未经真机验证):
- 通用部分(单独一个提交):注册表新增 `markers`,`~/.gemini` 这类多个 agent 共用的目录里,要有其中一个路径才算"用过";本机安装、首次启动、doctor、远程探测都按它判断。
- `install/antigravity_config.py`:写 `~/.gemini/config/hooks.json` 里自己的 hook 名 `agentail-hook`(`SessionStart`、`PreInvocation`、`PostToolUse`、`Stop`;不装 `PreToolUse`,它要求输出决定);`hookjson` 的读取、卸载、去掉某个 socket 都认这种按名字分组的格式。markers:`~/.gemini/` 下的 `antigravity`、`antigravity-cli`、`antigravity-ide`、`config/hooks.json`。
- `adapters/antigravity.py`:`conversationId` 为会话;每个 `PreInvocation` = 运行中 + 提问内容(`lastUserInput`);`Stop` = 轮到你。**没有"需要你"**(没有授权提示事件),也没有会话结束事件。
- 注册表 `antigravity`(显示 "Antigravity",二进制 `agy`)、面板名称和颜色、图标(antigravity.google 的 logo,`icons/NOTICE.md`)、测试 `tests/test_antigravity.py`。README / CHANGELOG 等真机验证后再写。

👤 真机验证(本机):

```bash
cd /data2/Personal/Development/Agentail && git switch antigravity && .venv/bin/pip install -e '.[dev]'
# 这台机器装了 .deb:下面一律用仓库的 .venv/bin/agentail,包里的 agentail 没有这个分支的改动
.venv/bin/agentail install-local --dry-run      # 看 ~/.gemini/config/hooks.json 的改动:只多一个 "agentail-hook" 键
.venv/bin/agentail install-local
systemctl --user stop agentail                  # 先停掉包里的 daemon
.venv/bin/agentail daemon --record recordings/  # 另开终端,一直开着
```

然后在本机的 **App、VS Code 扩展、`agy`** 里各做一遍同样的操作:开新对话 → 问一个要跑命令的问题 → 批准一次 → 等它答完 → 再问一个问题,中途按一次 Esc(或点停止)→ 退出。每做完一个,告诉我:

1. 这个产品有没有触发 hook(`recordings/antigravity/local.jsonl` 有没有新行;面板里有没有 Antigravity 分组);
2. 界面上有没有因为 hook 出现的报错或提示(我们的 hook 什么都不输出);
3. 版本号:`agy --version`;App 和 VS Code 扩展在各自的"关于"或扩展页里。

`agy` 里还可以输入 `/hooks`,看 `agentail-hook` 是否列为已加载。最后把 `recordings/antigravity/*.jsonl` 去掉隐私后发给我,我用它替换合成数据、核对 `PreInvocation` 的 `invocationNum` 和 Esc 时的 `terminationReason`。

👤 远程(有一台已 `add-host` 的服务器时):`.venv/bin/agentail add-host <服务器>`(面板里的「Add server」按钮跑的是包里的 agentail,这里不能用;共享 HOME 的几台服务器每台都要跑一次,`hosts.toml` 里它的 `agents` 才会有 `antigravity`)(会在服务器的 `~/.gemini/config/hooks.json` 写入);再在服务器上跑一次 `agy` 问一个问题,以及用 VS Code 扩展经 Remote-SSH 连上去问一个问题,看面板里会话是否出现在这台服务器下(而不是本机)。服务器上没有 `~/.gemini/antigravity*` 时 add-host 不会选中 Antigravity,可以先在服务器上跑一次 `agy`,或用 `--agent antigravity`。

验证完要恢复:Ctrl+C 停掉前台 daemon,`systemctl --user start agentail`;要去掉 hook 用 `.venv/bin/agentail uninstall-local`。开发版扩展的链接按「0.0.7 发布」第 2 步去掉。

**面板调整**(2026-12-01 你决定):所有用量卡片共用一个标签列宽,进度条、百分比和重置时间上下对齐;设置页 Usage limits 去掉所有说明小字(各组开头一句、开关下的说明、"Last checked …"),两组小标题改为图标加 "Claude" / "Antigravity",开关下只在出问题时(登录过期、没装 agy、查询失败)和没有服务器时("Add a server first.")显示一行。这取代 `usage-api-design.md` §4 里 2026-10-15 的设置页文字。同日再改(你:空白太多):设置页收紧间距;通知和审批合成一张卡片("Notifications & approvals");Usage limits 和 Token counts 改成两列开关("This computer" / "Servers"),每个 agent(带图标)或功能一行,开关右对齐、最右列与单个开关的行对齐。录制脚本的假数据加了 Antigravity。发布前用 `scripts/demo/record.sh` 重录 README 的动图。同日再改(你:三个 agent 的额度让面板太长,而且面板不断刷新,往下滑会被打断):用量限额改为单独一页,由标题栏 Token 按钮左边的仪表盘按钮打开,主面板只剩会话;"Show usage limits" 仍默认打开,关掉时这个按钮也隐藏。每一页都可滚动,面板重建时保留滚动位置(之前每次重建都回到顶部,设置页和 Token 页还不能滚动)。子页面标题改为 15px 加粗。

**Antigravity 额度**(2026-12-01 你决定:照 Claude 的做法,默认关闭、在设置里打开、只运行 `agy`)。设计见 `docs/usage-antigravity.md`。

☁️ 已完成(本机 `agy -p /usage` 的真实输出已用作测试数据;开关、面板和服务器部分未经真机验证):
- daemon 运行 `agy -p /usage --output-format json`,不读任何令牌、不调内部接口(Antigravity 的 FAQ 禁止前者、允许后者)。`config.toml` 的 `[usage] antigravity_agy`(本机)、`antigravity_agy_servers`(服务器,经 ssh)两个开关,默认都关;关着时不启动任何进程。
- 解析 agy 1.5.21 的真实输出(`tests/fixtures/antigravity/usage-agy-1.5.21.json`):每个模型组一个 5 小时、一个每周窗口,标签 "Gemini" / "Claude and GPT";1970 年的重置时间 = 没有重置时间;没有套餐名。
- 找 agy:`install-local` 从 shell 记下的路径、PATH、`~/.local/bin/agy`、`~/.gemini/bin/agy`(VS Code 扩展自带的那份);服务器上同样顺序。在 `~/.agentail/agy-cwd`(空目录)里运行,超时 30 秒。
- 何时运行和失败处理同 Claude:打开开关时、任何主机的 Antigravity Stop 之后 15 秒、打开面板且读数超过 1 分钟;没装 agy / 没有额度 / 没登录时停到下次打开面板。
- 面板设置页 Usage limits 里新增 "Antigravity's limits from agy" 一组(本机 / 服务器两个开关),只在装了 Antigravity 的地方显示;`agentail usage-api on|off --agent antigravity [--servers]`;doctor 两行;`install-local` 提示一行。

👤 额度真机验证:

```bash
# 接着上面的状态做(已在 antigravity 分支、包里的 daemon 已停、.venv 的 daemon 在另一个终端前台运行)
.venv/bin/agentail install-gnome-extension --link   # 装了 .deb 时必须加 --link,否则只会启用包里的旧扩展;然后注销再登录(X11:Alt+F2,r,回车)
gnome-extensions info agentail@yetianwei.github.io | grep Path   # 应为 ~/.local/share/gnome-shell/extensions/...,不是 /usr/share/...
.venv/bin/agentail install-local             # 从 shell 运行:记下 agy 的路径("agy for the daemon: ...")
# 然后在另一个终端 Ctrl+C,再运行一次 .venv/bin/agentail daemon --record recordings/,让它读到记下的路径
agy --version
```

1. **本机**:面板 → 齿轮 → Usage limits 里应有 "Antigravity's limits from agy";打开 "This computer"。装了 .deb 的机器上面板的开关总是调用包里的 `/usr/bin/agentail`(旧版本不认识 `--agent antigravity`,开关会弹回),所以发版前改用 `.venv/bin/agentail usage-api on --agent antigravity`(服务器再加 `--servers`)打开。几秒内开关下显示 "Last checked …",Usage 区出现 Antigravity 卡片,4 行(5h / Week × Gemini / Claude and GPT),百分比与 `agy` 里 `/usage` 一致。`.venv/bin/agentail doctor` 的 `antigravity usage` 一行应为 ✓。
2. **用一次再看**:在 App、VS Code 扩展或 `agy` 里问一个问题,答完约 15 秒后卡片的 "updated" 时间刷新。
3. **服务器**(装了 `agy` 或 VS Code 扩展、已 `add-host` 的那台):先在服务器上运行 `agy --version` 和 `ls ~/.local/bin/agy ~/.gemini/bin/agy`,告诉我哪个存在;再在设置里打开 "Servers",在服务器上的 Antigravity 里问一个问题,约 15 秒后应出现一张 "via <服务器>" 的 Antigravity 卡片(和本机同一账号时数字相同,会分成两张卡片)。
4. **关掉**两个开关:对应的卡片应立即消失。
5. 如果某处没有结果,把 `.venv/bin/agentail doctor` 的 `antigravity usage` 行和前台 daemon 终端里含 antigravity 的日志行发给我(日志里没有 agy 的输出内容)。


**Antigravity 套餐名**(2026-12-01 你决定:和 Claude、Codex 一致):`agy` 的只读命令都不给套餐名,只有 agy CLI 的 statusLine 输入有 `plan_tier`。安装器像 Claude 那样包装 `~/.gemini/antigravity-cli/settings.json` 的 `statusLine`(只在用 agy 的机器上;你自己的状态栏照常显示,没有时我们加的那个不输出任何内容、内置状态栏保留);hook 只转发 `plan_tier`(新参数 `--keep`,hook 脚本版本 4),邮箱不离开机器,`--record` 里也只有 plan。daemon 记住每台主机最新的套餐名,放到那台的 agy 读数上,重启后还在。只有在终端里用过 `agy` 后才有(App、VS Code 扩展不跑 statusLine)。设计见 `usage-antigravity.md` §5。

👤 检查(daemon 的新代码要重启才生效:做完下面的命令后,在前台 daemon 的终端 Ctrl+C,再运行 `.venv/bin/agentail daemon --record recordings/`):

```bash
.venv/bin/agentail install-local --dry-run   # 应多出 ~/.gemini/antigravity-cli/settings.json 的 statusLine 改动(带 --keep plan_tier)
.venv/bin/agentail install-local
.venv/bin/agentail add-host gpu8 && .venv/bin/agentail add-host gpu7 && .venv/bin/agentail add-host gpu9   # 服务器上的 hook 脚本也换成版本 4
.venv/bin/agentail doctor | grep -i "antigravity plan"   # ✓ agy's statusLine forwards the plan only
```

然后在终端里运行一次 `agy`(本机,或 gpu8 上),状态栏应和以前一样;下一次额度读数(打开面板或一轮结束后)卡片标题变成 "Antigravity · Pro"(或你的套餐)。请告诉我状态栏下面有没有多出空行,以及你的套餐在标题里怎么写。

**Antigravity Token 统计**(2026-12-01):扫描器读每个对话的 `~/.gemini/{antigravity,antigravity-cli,antigravity-ide}/brain/<id>/.system_generated/logs/transcript.jsonl`(模型步骤行的 input / cache read / output 和模型名;按"对话 + step"去重;没有项目名),本机和 `agents` 含 `antigravity` 的服务器都读,第一次扫描回填历史。行格式没有文档 `TODO(M0)`,规则见 `token-stats-design.md` §3.2。

👤 检查:重启前台 daemon(扫描器在 daemon 启动时加载一次),面板 → 柱状图按钮 → Tokens 页 → Agent 里出现 Antigravity(紫色),Model 里出现 `gemini-4-…`;数字和 Antigravity 自己的统计大致对得上(没有官方累计时,看 `agentail tokens --agent antigravity --by model`)。服务器(gpu7 等)上的对话在那边一轮结束后或打开面板时出现。

### 0.0.8 发布 ☁️ + 👤

☁️ 已完成(2026-12-01,分支 `release-0.0.8`,基于 `antigravity`):Antigravity(App、VS Code 扩展、`agy`;状态、额度、套餐名、Token 统计)、用量限额单独成页、各页可滚动并保留位置、设置页重排、用量卡片对齐、Token 页每次从 Today 开始;真实录制作为测试数据(`tests/fixtures/antigravity/recorded-2026-12-01.jsonl`),App 没有工作区时的会话按 home 目录显示。版本号 0.0.8、CHANGELOG(含已知限制)、两个 README(支持列表、亮点、路线图、安装行、动图说明)、重录的 `docs/images/demo.gif`、`.github/release-notes/v0.0.8.md`、扩展 `metadata.json` 的 version 升到 6、`dist/agentail_0.0.8.deb`。hook 脚本升到版本 4(`--keep`),本机由 daemon 启动时自动替换;`SETUP_VERSION` 不变(Claude / Codex 的配置不变,Codex 不用重新信任)。本机的 Antigravity hook 和状态栏包装由升级后首次启动自动装上;已添加的服务器要重新 `add-host` 才有 Antigravity(gpu7、gpu8、gpu9 已用开发版做过,gpu2、gpu10 还没有)。

👤 你要做的:

```bash
cd /data2/Personal/Development/Agentail
# 1. 停掉开发版:在跑 `.venv/bin/agentail daemon --record recordings/` 的终端按 Ctrl+C
# 2. 去掉开发时链接到仓库的扩展(只删这个符号链接,不要 uninstall-gnome-extension),让包里的扩展生效
rm ~/.local/share/gnome-shell/extensions/agentail@yetianwei.github.io
# 3. 装 0.0.8;postinst 会(重新)启动 daemon
sudo apt install ./dist/agentail_0.0.8.deb
# 4. X11:Alt+F2,r,回车(或注销再登录);然后检查
agentail --version && agentail doctor          # 0.0.8;antigravity hooks / usage / plan 各行为 ✓
# 面板:右上角仪表盘 → 用量限额页(Antigravity · Pro);柱状图 → Tokens 从 Today 开始;齿轮 → 两列开关
# 5. 还没有 Antigravity 的服务器(用包里的 agentail;共享 HOME 的也要每台跑)
agentail add-host gpu2 && agentail add-host gpu10
# 6. 合并到 main 并发布(main 可以快进到 release-0.0.8)
git switch main && git merge --ff-only release-0.0.8
git push origin main && git tag v0.0.8 && git push origin v0.0.8
```

推送标签后 workflow 会核对标签和版本号、构建 `.deb`,并用 `.github/release-notes/v0.0.8.md` 作为发布页说明。之后可以删掉已合并的分支 `antigravity`。

---

## 4. v1 之后(不在当前范围)

Cursor → 插件类 agent(OpenCode 等);Qoder 见 0.0.3,审批见 0.0.6,Qwen Code、Gemini CLI 见 0.0.6 之后;Token 统计见 0.0.6;集群计算节点的 JSONL 回退方案。
