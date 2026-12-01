"""Wrap an agent's ``statusLine`` command so Agentail sees what its input carries: Claude
Code's rate limits, Antigravity CLI's plan.

Claude Code hands the status line command a JSON document that includes
``rate_limits`` (Pro/Max subscribers, after the first response); hook payloads do not
carry it (https://code.claude.com/docs/en/statusline, checked 2026-10-08;
docs/usage-notes.md section 2). ``statusLine`` is a single command, so we wrap the user's
instead of replacing it:

    agentail_orig=<the user's command, quoted> ; in=$(cat)
    { printf '%s' "$in" | <agentail-hook ... StatusLine> ; } >/dev/null
    [ -n "$agentail_orig" ] && printf '%s' "$in" | sh -c "$agentail_orig"

``<agentail-hook ... StatusLine>`` is ``hookjson.hook_command`` with the same receivers
(``--sock``) as the hook entries; ``drop_socks`` removes receivers like it does for them.

The hook gets the JSON first (fail-open, prints nothing), then the user's command gets the
same JSON and its output is the status line, unchanged. The user's command is kept as the
first word of the wrapper, so it can be recovered from the document alone, even after the
user edited the rest of the file. Only ``type: command`` status lines are wrapped; anything
else is left alone.

Antigravity CLI (``~/.gemini/antigravity-cli/settings.json``, the same ``statusLine`` block;
https://antigravity.google/docs/cli/statusline, checked 2026-12-01) runs the command with
``sh -c`` and hands it JSON with ``plan_tier`` and also the account's ``email``. Its hook
command carries ``--keep plan_tier``, so the hook script forwards that key alone and the
e-mail never leaves the machine. Without a status line of the user's, ours is added with
``stack_with_default: true``: a command of its own replaces the built-in status line, and the
wrapper prints nothing. TODO(M0): that the empty output adds no blank line under it.
"""

from __future__ import annotations

import shlex
from collections.abc import Callable, Iterable
from typing import Any

from agentail.install.hookjson import hook_command, parse_command
from agentail.paths import HOOK_MARKER

EVENT = "StatusLine"
# Per agent: the only payload keys the hook forwards (none listed: all of them), and the keys
# a status line we add, where the user has none, starts with.
_KEEP = {"antigravity": ("plan_tier",)}
_NEW = {"antigravity": {"stack_with_default": True}}
_PREFIX = "agentail_orig="
# The user's command ran in whatever Claude Code starts status lines with; a one-liner written
# for bash must not break under the wrapper's sh (dash on Debian), so it runs under bash when
# there is one. TODO(M0): which shell Claude Code itself uses for statusLine is not documented.
_ORIG_SHELL = '"$(command -v bash || echo sh)"'


def _wrapper(
    python: str, hook_path: str, socks: str | Iterable[str], original: str, agent: str
) -> str:
    hook = hook_command(python, hook_path, agent, EVENT, socks, keep=_KEEP.get(agent, ()))
    return (
        f"{_PREFIX}{shlex.quote(original)} ; in=$(cat); "
        f"{{ printf '%s' \"$in\" | {hook} ; }} >/dev/null; "
        f'[ -n "$agentail_orig" ] && printf \'%s\' "$in" | {_ORIG_SHELL} -c "$agentail_orig"; true'
    )


def original_command(command: str) -> str | None:
    """The user's command stored in one of our wrappers, or None if ``command`` is not one."""
    if not command.startswith(_PREFIX) or HOOK_MARKER not in command:
        return None
    lexer = shlex.shlex(command[len(_PREFIX) :], posix=True)
    lexer.whitespace_split = True
    try:
        return lexer.get_token() or ""
    except ValueError:
        return None


def wrapper_command(doc: dict[str, Any]) -> str | None:
    """The status line command of ``doc`` if it is one of our wrappers."""
    current = doc.get("statusLine")
    command = current.get("command") if isinstance(current, dict) else None
    if isinstance(command, str) and original_command(command) is not None:
        return command
    return None


def wrap(
    doc: dict[str, Any],
    python: str,
    hook_path: str,
    socks: str | Iterable[str],
    agent: str = "claude",
) -> dict[str, Any]:
    """``doc`` (not modified) with its status line wrapped. Call on a document that has
    been through ``unwrap``."""
    out = dict(doc)
    current = out.get("statusLine")
    if current is None:
        out["statusLine"] = {
            "type": "command",
            "command": _wrapper(python, hook_path, socks, "", agent),
            **_NEW.get(agent, {}),
        }
    elif (
        isinstance(current, dict)
        # Antigravity's "type" is optional, "command" by default.
        and current.get("type", "command" if agent in _NEW else None) == "command"
        and isinstance(current.get("command"), str)
    ):
        out["statusLine"] = {
            **current,
            "command": _wrapper(python, hook_path, socks, current["command"], agent),
        }
    return out


def unwrap(doc: dict[str, Any]) -> dict[str, Any]:
    """``doc`` (not modified) with our wrapper removed and the user's status line back."""
    current = doc.get("statusLine")
    if not isinstance(current, dict) or not isinstance(current.get("command"), str):
        return doc
    original = original_command(current["command"])
    if original is None:
        return doc
    out = dict(doc)
    if original:
        out["statusLine"] = {**current, "command": original}
    else:
        del out["statusLine"]
    return out


def drop_socks(doc: dict[str, Any], drop: Callable[[str], bool]) -> dict[str, Any]:
    """``doc`` (not modified) with the sockets ``drop`` selects removed from our wrapper;
    unwrapped when no socket is left."""
    command = wrapper_command(doc)
    if command is None:
        return doc
    parsed = parse_command(command)
    left = [s for s in parsed.socks if not drop(s)] if parsed else []
    if parsed is not None and len(left) == len(parsed.socks):
        return doc
    out = unwrap(doc)
    if not left:
        return out
    assert parsed is not None
    return wrap(out, parsed.python, parsed.hook_path, left, parsed.agent)
