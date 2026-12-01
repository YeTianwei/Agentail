"""Merge/remove agentail hooks in Antigravity's ``~/.gemini/config/hooks.json``.

One global file serves the Antigravity App, the CLI (``agy``), the IDE extensions and the
standalone IDE (https://antigravity.google/docs/hooks, checked 2026-12-01;
docs/agent-hooks-notes.md section 6). It maps hook *names* to their events:

    {"agentail-hook": {
        "SessionStart": [{"type": "command", "command": "...", "timeout": 5}],
        "PostToolUse": [{"matcher": "", "hooks": [{"type": "command", ...}]}]}}

``PreToolUse`` / ``PostToolUse`` take matcher groups (``""`` matches every tool); the other
events a flat list of handlers. ``timeout`` is in seconds (default 30). Our set is the
top-level key ``agentail-hook`` (``hookjson.NAMED_SET``); the user's sets are never touched.
A set may carry ``"enabled": false``; reinstalling writes ours without it.

``PreToolUse`` is not installed: its hooks must print a ``decision`` and ours prints nothing
(invariant 1). The App and the CLI's ``/hooks`` screen edit this same file.

``~/.gemini`` is shared with Gemini CLI, so its presence says nothing: Antigravity counts as
used when one of ``MARKERS`` exists (``<app_data_dir>`` per product, from the hooks doc).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agentail.install import hookjson, statusline
from agentail.install.hookjson import NAMED_SET, SockFilter

HOOK_TIMEOUT_S = 5  # the script itself gives up after ~1 s
# Events whose lists hold matcher groups; every other event takes handlers directly.
TOOL_EVENTS = ("PreToolUse", "PostToolUse")
CONFIG_FILE = "config/hooks.json"
# Inside ~/.gemini: the App's, the CLI's and the standalone IDE's data dirs, and the hooks
# file itself. The VS Code extension runs its own ~/.gemini/bin/agy as
# `agy --hub --app_data_dir=antigravity`, so it uses the App's dir (verified on 2026-12-01 with
# extension 1.13.0, App 2.36.0, agy 1.5.21).
MARKERS = ("antigravity", "antigravity-cli", "antigravity-ide", CONFIG_FILE)
# The CLI's own settings, inside ~/.gemini: its statusLine input is the only place that names
# the plan (``plan_tier``; no `agy -p` command does). Written only where the CLI is used.
CLI_DIR = "antigravity-cli"
CLI_SETTINGS = f"{CLI_DIR}/settings.json"


def merge_hooks(
    doc: dict[str, Any],
    events: list[str],
    python: str,
    hook_path: str,
    sock: str,
    drop: SockFilter | None = None,
    wait_events: dict[str, int] | None = None,
) -> dict[str, Any]:
    """``doc`` with our set holding exactly one handler per event, sending to ``sock`` and the
    receivers already configured that ``drop`` does not select (as ``hookjson.merge_hooks``).
    No event waits: Antigravity is status only."""
    if wait_events:
        raise ValueError(f"{CONFIG_FILE}: Antigravity hooks cannot wait for an answer")
    socks = hookjson.merged_socks(doc, sock, drop)
    out = hookjson.remove_hooks(doc)
    ours = out.setdefault(NAMED_SET, {})
    if not isinstance(ours, dict):
        raise ValueError(f"{CONFIG_FILE}: {NAMED_SET!r} is not an object; refusing to modify")
    for event in events:
        handler: dict[str, Any] = {
            "type": "command",
            "command": hookjson.hook_command(python, hook_path, "antigravity", event, socks),
            "timeout": HOOK_TIMEOUT_S,
        }
        item = {"matcher": "", "hooks": [handler]} if event in TOOL_EVENTS else handler
        existing = ours.setdefault(event, [])
        if not isinstance(existing, list):
            raise ValueError(
                f"{CONFIG_FILE}: {NAMED_SET}.{event} is not a list; refusing to modify"
            )
        existing.append(item)
    return out


def merge_status_line(
    doc: dict[str, Any],
    events: list[str],
    python: str,
    hook_path: str,
    sock: str,
    drop: SockFilter | None = None,
    wait_events: dict[str, int] | None = None,
) -> dict[str, Any]:
    """The CLI's settings.json (``CLI_SETTINGS``) with its status line wrapped
    (install/statusline.py): the hook gets ``plan_tier`` alone, the user's status line, if any,
    shows as before. Receivers as ``merge_hooks``; ``events`` and ``wait_events`` do not apply."""
    socks = hookjson.merged_socks(doc, sock, drop)
    return statusline.wrap(statusline.unwrap(doc), python, hook_path, socks, "antigravity")


def settings_warnings(doc: Any) -> list[str]:
    """Settings that stop our hooks from running."""
    ours = doc.get(NAMED_SET) if isinstance(doc, dict) else None
    if isinstance(ours, dict) and ours.get("enabled") is False:
        return [
            f"hooks.json turns {NAMED_SET} off (enabled: false); agentail install-local turns "
            "it back on"
        ]
    return []


def local_warnings(home: Path) -> list[str]:
    try:
        doc = json.loads((home / CONFIG_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []  # missing, or unreadable: install / doctor already report that
    return settings_warnings(doc)
