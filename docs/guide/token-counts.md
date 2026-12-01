# 🧮 Token counts

[← README](../../README.md) · [中文](token-counts.zh-CN.md)

The bar chart button at the top right of the panel, between the gauge and the settings, opens the **Tokens**
page: how many tokens Claude Code, Codex and Antigravity used today, in the last 7 or 30 days, or over their
lifetime. On top is the total with four kinds that do not overlap (input, cache write, cache
read, output; thinking is part of the output), then a day's average, how it compares with the
same stretch of time before, and how many responses there were. A chart shows today hour by hour
or the last 7 or 30 days day by day; click a column to see that hour or day alone. Below, the
range is added up by agent, model, host or project. The total counts everything the agents read
and wrote the way Codex's own "lifetime tokens" does. Most of it is the conversation read back
from the cache on every turn, which is why cache read is by far the largest. There are no
prices: the numbers are tokens, not a bill.

`agentail tokens` shows the same numbers by day, week, conversation, model or server.

The numbers come from the agents' own session files (`~/.claude/projects`, `~/.codex/sessions`,
Antigravity's `~/.gemini/antigravity*/brain`),
the same ones `claude --resume` uses. The daemon reads only what was added since its last look:
a few seconds after a turn ends, when you open the panel, and once a minute. A server is read
after a turn ends there and when you open the panel (at most once a minute), over ssh with a
short Python script. Nothing is installed there, and only numbers, ids, model names and the
project folder's name come back, never your prompts or code. Servers that share a `$HOME` are
read once; each session is counted on the server its hook events came from, or for Claude Code,
the server whose `/tmp` holds its session folder (the rest show under all of them, like
`gpu7·gpu8`).

The counts are kept in `~/.local/state/agentail/tokens.sqlite` for 400 days. That is longer than
the agents keep their own files (Claude Code removes them after 30 days by default), so after the
first month Agentail has history that is no longer anywhere else. The first start reads
everything that is still there.

```bash
agentail tokens                        # the last 7 days, by day
agentail tokens --by week --weeks 8
agentail tokens --by session --days 7  # the 20 largest conversations
agentail tokens --by model             # or --by host; --agent codex; --json
agentail tokens off                    # or `off --servers`; also in the panel's settings
agentail tokens forget                 # delete every count, start over from now
agentail tokens assign gpu8            # sessions of gpu8's shared $HOME with no known server: gpu8's
```

These are the numbers the agents wrote down, not a bill. Agentail does not turn them into money.
