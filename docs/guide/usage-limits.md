# 📊 Usage limits

[← README](../../README.md) · [中文](usage-limits.zh-CN.md)

The gauge button at the top right of the panel, left of the Tokens button, opens the **Usage
limits** page: how much of your subscription is left. Each agent has a card with a bar for each
window (5 hours, week), the percentage used and when it resets. The bar turns
orange from 70 % and red from 90 %. If you don't need it, turn off "Show usage limits" in the
panel's settings (the gear, top right) or run `agentail usage off`. Agentail then collects no
usage at all, and the gauge button goes away.

| Agent | Where the numbers come from | When they refresh |
|---|---|---|
| Claude Code (Pro / Max) | the input Claude Code gives its status line in a terminal; if you turn it on, also Anthropic's usage endpoint, asked with Claude Code's login | whenever a terminal session answers; with the endpoint, also a few seconds after any Claude turn ends (at most once a minute) and when you open the panel |
| Codex | Codex itself (`codex app-server`), else its session files | when you open the panel (at most once a minute) |
| Antigravity | if you turn it on, Antigravity's own CLI: `agy -p /usage` | a few seconds after any Antigravity turn ends and when you open the panel (at most once a minute) |

**Claude and your login (off until you turn it on).** Claude Code only hands its limits to the
status line of an interactive terminal session. The VS Code extension and Claude Desktop never do.
Agentail can ask `api.anthropic.com` for them itself, the way Claude Code's `/usage` does, with the
access token of Claude Code's login in `~/.claude/.credentials.json`. It does so only after you
turn it on in the panel's settings (the gear next to the light/dark button, top right) or with
`agentail usage-api on`. You can switch it off there at any time. The token is read for each
request and sent only to that address. It is never refreshed, written anywhere or logged, and
nothing else from the file is used. An expired login waits until you next run `claude`.

The token lasts only a few hours (eight, in our tests), and only Claude Code running on this
computer renews the file, such as `claude` in a terminal. VS Code Remote runs Claude on the server,
so it renews the server's login and not this one. Claude Desktop keeps a login of its own. If you
rarely run `claude` here, the panel will often say "Sign-in expired: run claude once". In that
case, turn on the Servers switch below. Your servers' logins stay fresh while you use them.

Before you turn it on, know that Anthropic does not document this endpoint, that it may change, and
that the requests say they come from Agentail, not from Claude Code. How Anthropic treats such
requests from tools other than Claude Code is up to Anthropic.

**Servers** have a switch of their own, next to it in the settings (`agentail usage-api on
--servers` in a terminal). With it on, Agentail asks a server over ssh with the server's own login
whenever this computer's query cannot cover it. That happens when the server uses another Claude
account, or when this computer's switch is off or its login has expired. A short Python script runs
there, nothing is installed, and the token never leaves the server. `agentail usage-api off --all`
turns both off. `agentail doctor` shows how the query is doing. While this computer's switch is
off, the Usage limits page says so in one line.

**Antigravity (off until you turn it on).** Agentail runs Antigravity's own command,
`agy -p /usage --output-format json`, which shows the limits without starting a conversation or
spending quota. It never reads Antigravity's login. It needs `agy`: the Antigravity CLI
(`~/.local/bin/agy`), or the copy the VS Code extension keeps in `~/.gemini/bin`. Turn it on in
the panel's settings or with `agentail usage-api on --agent antigravity`; the Servers switch
(`--servers`) runs `agy` on each server over ssh. Each model group (Gemini; Claude and GPT) has a
5-hour and a weekly row; a group you have not used yet is one line.

Your plan ("Antigravity · Pro") comes from `agy`'s status line, which Agentail wraps in
`~/.gemini/antigravity-cli/settings.json` as it does Claude's: it shows once you have used `agy`
in a terminal (the App and the VS Code extension have no status line). Only the plan's name
leaves the hook, not the e-mail address or anything else the status line is given.

Agentail also wraps your status line command so that terminal sessions on your servers report
too. The command still gets the same input and prints the same output, and uninstalling puts it
back. Agentail never reads `~/.codex/auth.json`.

A card that has not been updated for 30 minutes is greyed out. A window that has reset since then
shows no old percentage. Usage is per account, so if your servers use the same account as your
desktop, one card covers both.
