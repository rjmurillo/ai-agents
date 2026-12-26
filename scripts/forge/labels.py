"""The public form of each name that a profile holds. Profiles are public."""

from __future__ import annotations

import hashlib
import re

from scripts.failure_classifier import is_denial

_MCP_RE = re.compile(r"^mcp__(.+?)__.+$")
# Profiles are public, and an operator can run private tools. Only a tool that
# Claude Code ships, or an MCP server that this repository already names, keeps
# its name. Every other tool is counted under a fixed label.
PUBLIC_TOOLS = frozenset(
    {
        "Agent",
        "AskUserQuestion",
        "Bash",
        "Edit",
        "Glob",
        "Grep",
        "NotebookEdit",
        "Read",
        "SendMessage",
        "Skill",
        "Task",
        "TaskStop",
        "TodoWrite",
        "ToolSearch",
        "WebFetch",
        "WebSearch",
        "Write",
    }
)
PUBLIC_MCP_SERVERS = frozenset(
    {
        "deepwiki",
        "github",
        "hindsight",
        "plugin_context-mode_context-mode",
        "serena",
        "t3-code",
    }
)
# A closed list. A profile holds the class and never the error text.
_FAILURE_MODES = (
    ("timeout", re.compile(r"timed? ?out", re.IGNORECASE)),
    ("missing_path", re.compile(r"no such file|does not exist|not found", re.IGNORECASE)),
    ("nonzero_exit", re.compile(r"\bexit(?: code)? [1-9]\d*", re.IGNORECASE)),
)
# A gateway alias or a cloud resource name can also stand in the model field. The
# GPT suffixes are the ones this repository already names.
_PUBLIC_MODEL_RE = re.compile(
    r"claude-(?:opus|sonnet|haiku|fable)-\d{1,2}(?:-\d{1,2})?"
    r"|gpt-\d{1,2}(?:\.\d{1,2})?(?:-(?:astra|luna|sol))?",
    re.ASCII,
)


# The effort becomes a part of a file name in a public repository.
PUBLIC_EFFORTS = frozenset({"low", "medium", "high", "xhigh", "max"})


def session_ref(session: str) -> str:
    """The public form of a session id. The holder of the store can match it.

    Returns:
        A shortened SHA-256, so the id itself is not published.
    """
    return "sha256:" + hashlib.sha256(session.encode()).hexdigest()[:20]


def tool_name(name: str) -> str:
    """The public label of a tool. Each MCP tool folds into its server.

    Returns:
        The tool name, ``mcp__<server>``, or ``mcp__other`` or ``other`` for a
        name that is not public.
    """
    match = _MCP_RE.match(name)
    if match:
        server = match.group(1)
        return f"mcp__{server}" if server in PUBLIC_MCP_SERVERS else "mcp__other"
    return name if name in PUBLIC_TOOLS else "other"


def model_label(model: str) -> str:
    """The public label of a model id.

    Returns:
        The id when it is a published Claude or GPT id, else ``other``.
    """
    return model if _PUBLIC_MODEL_RE.fullmatch(model) else "other"


def failure_mode(error: str) -> str:
    """Put a failed tool call in one class of a closed list.

    Returns:
        ``denied``, ``timeout``, ``missing_path``, ``nonzero_exit``, or ``other``.
    """
    if is_denial(error):
        return "denied"
    return next((mode for mode, pattern in _FAILURE_MODES if pattern.search(error)), "other")
