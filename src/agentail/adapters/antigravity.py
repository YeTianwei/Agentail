"""Antigravity adapter (App, CLI ``agy``, IDE extensions): status only.

Antigravity has its own hook events and camelCase payloads (https://antigravity.google/docs/hooks,
checked 2026-12-01; docs/agent-hooks-notes.md section 6):

* Common fields: ``conversationId`` (the session), ``workspacePaths``, ``transcriptPath``,
  ``modelName``, ``lastUserInput`` (the latest prompt), and since CLI 1.5.4
  ``hookEventName`` and ``cwd`` (empty without a workspace).
* ``PreInvocation`` fires before every model call (``invocationNum``). It is the only sign of
  a prompt: every one marks the session running and carries ``lastUserInput``. TODO(M0):
  whether ``invocationNum`` restarts at 0 with each prompt is not documented, so no event
  relies on it.
* ``PostToolUse`` carries ``toolCall{id,name,args}`` (``args`` keys are Antigravity's own:
  ``CommandLine``, ``Path``, ...). ``PreToolUse`` is not installed (its hooks must print a
  decision), so a tool shows only once it has finished.
* ``Stop`` ends a turn (``terminationReason``, ``USER_CANCELED`` for Esc; ``fullyIdle``
  false while background tasks still run). TODO(M0): that Esc fires it.
* ``StatusLine`` (not a hook: agy CLI's status line, wrapped by install/statusline.py) carries
  the plan, ``plan_tier``; the installer has the hook script forward that key alone (the
  status line input also holds the account's e-mail). ``plan()`` reads it; ``decode`` drops
  the message.
* There is **no "needs you" signal**: no event fires when a permission prompt is shown, so
  a session waiting for approval stays "running". There is no session end either: a session
  stays until the retention rules drop it.
"""

from __future__ import annotations

from typing import Any

from agentail.adapters.base import (
    TOOL_DETAIL_CHARS,
    AgentEvent,
    ApprovalRequest,
    Capabilities,
    EventKind,
    preview,
    prompt_preview,
    str_field,
    tool_preview,
)
from agentail.protocol import HookMessage
from agentail.usage import UsageReading, clean_plan

STATUS_LINE = "StatusLine"  # install/statusline.EVENT

_KINDS = {
    "SessionStart": EventKind.SESSION_START,
    "PreInvocation": EventKind.PROMPT_SUBMIT,
    "PostToolUse": EventKind.TOOL_END,
    "Stop": EventKind.STOP,
}

# Keys of ``toolCall.args`` that best describe a call, most specific first (tool list in the
# hooks doc): run_command, the file tools, read_resource, search_web, schedule.
_ARG_KEYS = ("CommandLine", "Path", "Uri", "query", "Prompt")


def tool_detail(args: Any) -> str:
    if not isinstance(args, dict):
        return ""
    for key in _ARG_KEYS:
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            return preview(val, TOOL_DETAIL_CHARS)
    return tool_preview(args)


def _outside_config(cwd: str) -> str:
    """The hook's own working directory, unless it is inside ``~/.gemini``: the App runs its
    hooks in ``~/.gemini/config`` (recorded 2026-12-01, App 2.36.0), so a conversation without a
    workspace would be titled "config". It is shown as the home directory instead, as an agy
    session started there is."""
    head, sep, _ = cwd.partition("/.gemini/")
    if sep:
        return head
    return cwd[: -len("/.gemini")] if cwd.endswith("/.gemini") else cwd


class AntigravityAdapter:
    name = "antigravity"
    capabilities = Capabilities(can_approve=False)

    def hook_events(self) -> list[str]:
        return list(_KINDS)

    def decode(self, msg: HookMessage, host: str) -> AgentEvent | None:
        payload = msg.payload() or {}
        event_name = str_field(payload, "hookEventName") or msg.event
        kind = _KINDS.get(event_name)
        if kind is None:
            return None
        session_id = str_field(payload, "conversationId")
        if not session_id:
            return None
        workspaces = payload.get("workspacePaths")
        first_workspace = workspaces[0] if isinstance(workspaces, list) and workspaces else ""
        cwd = (
            str_field(payload, "cwd")
            or (first_workspace if isinstance(first_workspace, str) else "")
            or _outside_config(msg.cwd)
        )
        call = payload.get("toolCall")
        call = call if isinstance(call, dict) else {}
        return AgentEvent(
            kind=kind,
            agent=self.name,
            host=host,
            session_id=session_id,
            ts=msg.ts,
            cwd=cwd,
            tool=str_field(call, "name"),
            tool_detail=tool_detail(call.get("args")),
            prompt_preview=prompt_preview(payload.get("lastUserInput")),
            env=dict(msg.env),
            raw_event=event_name,
        )

    def usage(self, msg: HookMessage, host: str) -> UsageReading | None:
        return None  # the limits come from `agy /usage` (daemon/usage_antigravity.py)

    def plan(self, msg: HookMessage) -> str | None:
        """The plan in agy's status line input, or None: "Pro" -> "pro", and agy 1.5.21's
        "Google AI Pro" -> "pro" too (verified 2026-12-01 on gpu8): the card says
        "Antigravity · Pro", as Codex says "Plus". Nothing else of that input is read.
        TODO(M0): other values than these two."""
        if msg.event != STATUS_LINE:
            return None
        tier = (msg.payload() or {}).get("plan_tier")
        if not isinstance(tier, str):
            return None
        words = tier.lower().split()
        if words[:2] == ["google", "ai"] and len(words) > 2:
            words = words[2:]
        return clean_plan("_".join(words))

    def approval(self, msg: HookMessage) -> ApprovalRequest | None:
        return None

    def decision_output(self, allow: bool) -> str:
        return ""
