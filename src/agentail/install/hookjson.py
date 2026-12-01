"""Merge/remove agentail entries in a JSON hooks document.

Claude Code (``settings.json``) and Codex (``hooks.json``) share the same shape:

    {"hooks": {"<Event>": [{"matcher": "...", "hooks": [
        {"type": "command", "command": "...", "timeout": 5}]}]}}

Antigravity's ``hooks.json`` maps hook *names* to their events instead: tool events hold
matcher groups as above, the other events a flat list of handlers
(install/antigravity_config.py):

    {"agentail-hook": {"SessionStart": [{"type": "command", "command": "..."}],
                       "PostToolUse": [{"matcher": "", "hooks": [{...}]}]}}

Our set is the top-level key ``NAMED_SET`` (no Claude or Codex document has it), and the
functions below read and edit it like ``hooks``.

Works on the parsed dict so the same code serves the local machine and remote
hosts. Our entries are recognised by ``paths.HOOK_MARKER`` in the command
string, so install is idempotent and removal never touches the user's hooks.

One machine can feed several receivers: its own daemon (``install-local``) and every
desktop that added it as a server (``add-host``). They share one entry per event whose
command carries one ``--sock`` per receiver. An installer adds its socket and keeps the
others (``merge_hooks``); an uninstaller removes only its own (``drop_socks``), and the
entry goes away with the last socket.

The permission event (``PermissionRequest``) is written in wait mode, with the hook's own
``--timeout`` and the agent's ``timeout`` above it (``wait_events``), so the panel can answer
it (docs/protocol.md, "Waiting for a reply"). It is written whether approvals are on or not:
switching them needs no config change, and Codex needs no new trust.
"""

from __future__ import annotations

import copy
import shlex
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from agentail.paths import HOOK_MARKER

SockFilter = Callable[[str], bool]
Handler = dict[str, Any]

# The top-level key of our hook set in a document that maps hook names to events
# (Antigravity). Its "enabled" key is that set's on/off switch, not an event.
NAMED_SET = HOOK_MARKER
_CONTAINERS = ("hooks", NAMED_SET)

# A waiting hook's entry gives the agent's own timeout this much more than the hook's, so the
# hook always ends first (and with "no opinion" if nobody answered).
WAIT_TIMEOUT_MARGIN_S = 10


def hook_command(
    python: str,
    hook_path: str,
    agent: str,
    event: str,
    socks: str | Iterable[str],
    wait_s: int | None = None,
    keep: Iterable[str] = (),
) -> str:
    """Shell command line for one hook entry.

    Both agents run the string through a shell (Claude: ``sh -c``; Codex:
    ``$SHELL -lc``). The ``2>/dev/null || true`` tail keeps the command
    fail-open when the script or interpreter is missing: a session that started
    before ``uninstall-local`` still runs the old command, and ``python3
    missing.py`` exits 2, which Claude Code treats as "block this tool call".

    ``socks`` are written sorted, so the same receivers always give the same string
    (Codex trusts a hook by a hash of its command). A single socket gives exactly the
    command of earlier versions. ``{uid}`` in a socket is expanded by the hook script
    itself; ``shlex.quote`` single-quotes it, so no shell (sh, bash, csh) touches it.

    ``wait_s`` writes ``--mode wait --timeout <wait_s>`` (hook script version 3 and later:
    add-host and install-local install that script before they write the configs).
    ``keep`` writes ``--keep <key>`` for each: the script forwards only those keys of the
    payload (version 4 and later; Antigravity's status line, install/statusline.py).
    """
    if isinstance(socks, str):
        socks = [socks]
    hp = quote_path(hook_path)
    argv = [shlex.quote(python), hp, "--agent", shlex.quote(agent), "--event", shlex.quote(event)]
    if wait_s is None:
        argv += ["--mode", "fire"]
    else:
        argv += ["--mode", "wait", "--timeout", str(int(wait_s))]
    for key in keep:
        argv += ["--keep", shlex.quote(key)]
    for sock in sorted(set(socks)):
        argv += ["--sock", shlex.quote(sock)]
    return " ".join([*argv, "2>/dev/null", "||", "true"])


def quote_path(path: str) -> str:
    """``path`` quoted for the shell. A home-relative path (``~/...``, add-host's) becomes
    ``"$HOME"/...``, which sh, bash and csh all expand and which survives a space in $HOME;
    an unquoted ``~`` would not."""
    if path.startswith("$HOME/"):
        path = "~" + path[len("$HOME") :]
    if path.startswith("~/"):
        return '"$HOME"' + shlex.quote(path[1:])
    return shlex.quote(path)


@dataclass(frozen=True)
class HookCommand:
    python: str
    hook_path: str
    agent: str
    event: str
    socks: tuple[str, ...]
    wait_s: int | None = None  # --mode wait: its --timeout
    keep: tuple[str, ...] = ()  # --keep: the payload keys forwarded


def parse_command(command: str) -> HookCommand | None:
    """The parts of a command written by ``hook_command`` (also when it is embedded in the
    status line wrapper), or None if it does not look like one."""
    try:
        argv = shlex.split(command)
    except ValueError:
        return None
    try:
        i = argv.index("--agent")
        agent, event = argv[i + 1], argv[argv.index("--event", i) + 1]
    except (ValueError, IndexError):
        return None
    if i < 2 or HOOK_MARKER not in argv[i - 1]:
        return None
    flags = {argv[j]: argv[j + 1] for j in range(i, len(argv) - 1) if argv[j].startswith("--")}
    socks = tuple(argv[j + 1] for j in range(i, len(argv) - 1) if argv[j] == "--sock")
    keep = tuple(argv[j + 1] for j in range(i, len(argv) - 1) if argv[j] == "--keep")
    wait_s = None
    if flags.get("--mode") == "wait":
        try:
            wait_s = int(flags.get("--timeout", ""))
        except ValueError:
            return None
    hook_path = argv[i - 1]
    if hook_path.startswith("$HOME/"):  # written by quote_path: back to the ~ form
        hook_path = "~" + hook_path[len("$HOME") :]
    return HookCommand(argv[i - 2], hook_path, agent, event, socks, wait_s, keep)


def socks_of(command: str) -> tuple[str, ...]:
    """The ``--sock`` values of one of our commands, as written (``{uid}`` not expanded)."""
    parsed = parse_command(command)
    return parsed.socks if parsed else ()


def _our_command(handler: Any) -> str | None:
    cmd = handler.get("command") if isinstance(handler, dict) else None
    return cmd if isinstance(cmd, str) and HOOK_MARKER in cmd else None


def _event_lists(doc: dict[str, Any]) -> Iterable[tuple[str, list[Any]]]:
    """(event, its list) in ``hooks`` and in our named set."""
    for key in _CONTAINERS:
        container = doc.get(key)
        for event, items in container.items() if isinstance(container, dict) else []:
            if isinstance(items, list):
                yield event, items


def _handlers(item: Any) -> list[Any]:
    """The handlers of one item of an event's list: a matcher group's ``hooks``, or the
    item itself when it is a handler (Antigravity's events without a matcher)."""
    if not isinstance(item, dict):
        return []
    handlers = item.get("hooks")
    if isinstance(handlers, list):
        return handlers
    return [item] if "command" in item else []


def _is_ours(entry: Any) -> bool:
    """An item of an event's list (matcher group or handler) that holds one of our commands."""
    return any(_our_command(h) is not None for h in _handlers(entry))


def event_commands(doc: dict[str, Any]) -> dict[str, str]:
    """event -> our hook command for it (the last one, if there are several)."""
    out: dict[str, str] = {}
    for event, items in _event_lists(doc):
        for item in items:
            for h in _handlers(item):
                cmd = _our_command(h)
                if cmd is not None:
                    out[event] = cmd
    return out


def our_commands(doc: dict[str, Any]) -> list[str]:
    """Every agentail command in the document: hook handlers and the status line wrapper."""
    from agentail.install import statusline

    out = [
        cmd
        for _, items in _event_lists(doc)
        for item in items
        for h in _handlers(item)
        if (cmd := _our_command(h)) is not None
    ]
    wrapper = statusline.wrapper_command(doc)
    if wrapper is not None:
        out.append(wrapper)
    return out


def configured_socks(doc: dict[str, Any]) -> set[str]:
    """The receivers our entries in ``doc`` send to, as written."""
    return {s for cmd in our_commands(doc) for s in socks_of(cmd)}


def has_hooks(doc: dict[str, Any]) -> bool:
    """True if the document contains at least one agentail entry."""
    return remove_hooks(doc) != doc


def remove_hooks(doc: dict[str, Any]) -> dict[str, Any]:
    """``doc`` without any agentail entry, whatever receivers they send to."""
    from agentail.install import statusline  # imports hook_command from here

    return _rewrite(statusline.unwrap(copy.deepcopy(doc)), lambda h: None)


def _rewrite(out: dict[str, Any], fn: Callable[[Handler], Handler | None]) -> dict[str, Any]:
    """``out`` (changed in place) with each of our handlers ``h`` replaced by ``fn(h)``, or
    removed when that is None. A matcher group, an event, the ``hooks`` object and our named
    set go when we leave them empty (a named set left with only its ``enabled`` switch goes
    too); the user's handlers are never touched."""

    def handler(h: Any) -> Any:
        return h if _our_command(h) is None else fn(h)

    for key in _CONTAINERS:
        container = out.get(key)
        if not isinstance(container, dict):
            continue
        for event in list(container):
            items = container[event]
            if not isinstance(items, list):
                continue
            kept = []
            for item in items:
                group = item.get("hooks") if isinstance(item, dict) else None
                if isinstance(group, list):
                    handlers = [n for h in group if (n := handler(h)) is not None]
                    if handlers == group:
                        kept.append(item)
                    elif handlers:
                        kept.append({**item, "hooks": handlers})
                elif (n := handler(item)) is not None:
                    kept.append(n)
            if kept:
                container[event] = kept
            else:
                del container[event]
        if key == NAMED_SET:
            if all(k == "enabled" for k in container):
                del out[key]
        elif not container:
            del out[key]
    return out


def without_socks(command: str, drop: SockFilter) -> str | None:
    """``command`` without the sockets ``drop`` selects: unchanged if none is selected,
    None if no socket is left (or the command cannot be parsed)."""
    parsed = parse_command(command)
    if parsed is None:
        return None
    left = [s for s in parsed.socks if not drop(s)]
    if len(left) == len(parsed.socks):
        return command
    if not left:
        return None
    return hook_command(
        parsed.python,
        parsed.hook_path,
        parsed.agent,
        parsed.event,
        left,
        parsed.wait_s,
        parsed.keep,
    )


def drop_socks(doc: dict[str, Any], drop: SockFilter) -> dict[str, Any]:
    """A copy of ``doc`` whose agentail commands no longer send to the sockets ``drop``
    selects. A command left without a socket is removed, with its entry if that was the
    entry's only handler; nothing else changes."""
    from agentail.install import statusline

    def fn(h: Handler) -> Handler | None:
        new = without_socks(h["command"], drop)
        return None if new is None else {**h, "command": new}

    return _rewrite(statusline.drop_socks(copy.deepcopy(doc), drop), fn)


def merged_socks(doc: dict[str, Any], sock: str, drop: SockFilter | None) -> set[str]:
    """The receivers after an install: ``sock`` and those in ``doc`` that ``drop`` leaves."""
    return {s for s in configured_socks(doc) if not (drop and drop(s))} | {sock}


def merge_hooks(
    doc: dict[str, Any],
    *,
    agent: str,
    events: list[str],
    python: str,
    hook_path: str,
    sock: str,
    timeout: int,
    matcher: str | None,
    filename: str,
    drop: SockFilter | None = None,
    wait_events: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Return a copy of ``doc`` with exactly one agentail entry per event, sending to
    ``sock`` and to every receiver already configured in ``doc`` that ``drop`` does not
    select (an installer drops its own earlier sockets).

    ``wait_events`` maps events to write in wait mode to the hook's ``--timeout`` (seconds);
    their entries get that plus ``WAIT_TIMEOUT_MARGIN_S`` as the agent's ``timeout``. They
    are added to ``events`` if missing. ``matcher=None`` leaves the key out. ``filename`` is
    only used in errors.
    """
    wait_events = wait_events or {}
    events = [*events, *(e for e in wait_events if e not in events)]
    socks = merged_socks(doc, sock, drop)
    out = remove_hooks(doc)
    hooks = out.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ValueError(f"{filename}: 'hooks' is not an object; refusing to modify")
    for event in events:
        entry: dict[str, Any] = {} if matcher is None else {"matcher": matcher}
        wait_s = wait_events.get(event)
        entry["hooks"] = [
            {
                "type": "command",
                "command": hook_command(python, hook_path, agent, event, socks, wait_s),
                "timeout": timeout if wait_s is None else wait_s + WAIT_TIMEOUT_MARGIN_S,
            }
        ]
        existing = hooks.setdefault(event, [])
        if not isinstance(existing, list):
            raise ValueError(f"{filename}: hooks.{event} is not a list; refusing to modify")
        existing.append(entry)
    return out
