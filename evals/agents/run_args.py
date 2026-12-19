"""Argument checks for `evals/agents/run.py`: the pass mode and the host flags.

The skills runner (`evals/skills/run.py`) sends its `host_args` positional to the host. That
positional takes the first run of bare tokens, which can come before `--` as well as after it,
and the runner refuses a second run. So the host flag check parses the arguments the way that
parser does and checks every token it would forward, not only the ones after `--`.
"""

from __future__ import annotations

import argparse

# The skills runner options that take a value. `test_agent_cases_host_flags.py` pins this list
# to the `add_argument` calls in `evals/skills/run.py`, so a new runner option fails a test
# instead of passing as a host flag.
RUNNER_VALUE_OPTIONS = (
    "--out",
    "--max-cost-usd",
    "--judge-model",
    "--stage",
    "--kind",
    "--note",
    "--skill",
    "--only",
)
RUNNER_BARE_OPTIONS = ("--dry-run",)
# Host flags an agent or trust pass may send. An allowlist, not a denylist: a later host
# release can add a flag that widens tools, scaffold, or permissions, and a denylist would
# pass it. A value-taking flag needs a value that does not start with `-`.
HOST_VALUE_FLAGS = frozenset({"--runs", "--ablation", "--case", "--model", "--concurrency", "-j"})
HOST_BARE_FLAGS = frozenset({"--keep-temp"})
# Claude plugin eval treats an empty allowed_tools list as its default tool set.
# Remove the defaults on the trust pass. The host wants Agent, not the trace alias Task.
# The live canary checks the full inventory observed on Claude Code 2.1.351.
TRUST_TOOL_DENY = (
    "--disallow-tools",
    "Agent",
    "Glob",
    "Grep",
    "Read",
    "Skill",
    "TaskStop",
    "ToolSearch",
)


def mode_problem(agent: str | None, *, trust: bool, probe: bool) -> str:
    """Check the `--agent`, `--trust`, and `--probe` mix.

    Returns:
        The reason the mix is invalid, or an empty string.
    """
    if bool(agent) == trust:
        return "pass exactly one of --agent NAME or --trust"
    if probe and trust:
        return "--probe does not combine with --trust"
    return ""


def forwarded(rest: list[str]) -> tuple[list[str], list[str], list[str]]:
    """Parse *rest* as the skills runner does.

    The parser has the runner options, so it takes their values. The runner's `host_args`
    positional gets the first run of other bare tokens, and a later run lands with the arguments
    the parser does not know. The runner also sends the `--judge-model` value to the host as its
    own argument.

    Returns:
        The host arguments in order without the first `--`, every `--judge-model` value, and
        the arguments the runner does not know.
    """
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    for name in RUNNER_VALUE_OPTIONS:
        parser.add_argument(name, action="append")
    for name in RUNNER_BARE_OPTIONS:
        parser.add_argument(name, action="store_true")
    parser.add_argument("host_args", nargs="*")
    known, unknown = parser.parse_known_args(rest)
    return known.host_args, known.judge_model or [], unknown


def host_flag_problem(rest: list[str]) -> str:
    """The reason to refuse the host flags in *rest*, or an empty string.

    Only `HOST_VALUE_FLAGS` (with a value, as the next argument or as `--name=value`) and
    `HOST_BARE_FLAGS` pass. Any other flag, and any token that is no allowed flag's value, is
    refused by name, before or after `--`, so a pass cannot widen the host tools, scaffold, or
    permissions. A `--judge-model` value that starts with `-` is refused for the same reason.

    Returns:
        The reason, without the `config error:` prefix.
    """
    host, judges, unknown = forwarded(rest)
    if unknown:
        first = _first_stray(rest, unknown)
        return f"argument {first!r} is not a runner option written in full; host flags go after --"
    for judge in judges:
        if judge.startswith("-"):
            return f"--judge-model value {judge!r} starts with '-'"
    index = 0
    while index < len(host):
        token = host[index]
        if token in HOST_BARE_FLAGS or _has_inline_value(token):
            index += 1
        elif token in HOST_VALUE_FLAGS:
            if index + 1 == len(host) or host[index + 1].startswith("-"):
                return f"host flag {token} needs a value"
            index += 2
        else:
            allowed = " ".join(sorted(HOST_VALUE_FLAGS | HOST_BARE_FLAGS))
            return f"host argument {token!r} is not allowed; allowed: {allowed}"
    return ""


def _first_stray(rest: list[str], unknown: list[str]) -> str:
    """The first argument before `--` that is no runner option or option value.

    A bare token before the runner options fills `host_args` early, so the parser puts a later
    `--` in *unknown*. A scan by position names the token the caller wrote, not that `--`.

    Returns:
        That argument, or the first of *unknown* when the scan finds none.
    """
    index = 0
    while index < len(rest) and rest[index] != "--":
        token = rest[index]
        if token in RUNNER_VALUE_OPTIONS:
            index += 2
        elif token in RUNNER_BARE_OPTIONS or token.partition("=")[0] in RUNNER_VALUE_OPTIONS:
            index += 1
        else:
            return token
    return unknown[0]


def _has_inline_value(token: str) -> bool:
    """Tell whether *token* is `--name=value` of an allowed long option.

    The `-j` short form takes no `=`. A value that starts with `-` is refused, as it is for
    the next-argument form.

    Returns:
        True for an allowed long option with a nonempty inline value.
    """
    name, _, value = token.partition("=")
    return bool(value) and not value.startswith("-") and name in HOST_VALUE_FLAGS and name != "-j"


def with_keep_temp(rest: list[str]) -> list[str]:
    """Add `--keep-temp` after the host argument separator, once.

    Returns:
        *rest* with the separator and one `--keep-temp` after it.
    """
    rest = rest if "--" in rest else [*rest, "--"]
    if "--keep-temp" not in rest[rest.index("--") + 1 :]:
        rest.append("--keep-temp")
    return rest


def with_pass_flags(rest: list[str], *, trust: bool) -> list[str]:
    """Add the host flags for the selected pass after caller arguments pass validation.

    Returns:
        Runner arguments followed by the host flags.
    """
    if not trust:
        return with_keep_temp(rest)
    rest = rest if "--" in rest else [*rest, "--"]
    return [*rest, *TRUST_TOOL_DENY]
