"""Stand in for ``gh`` inside the Cradle sandbox.

It answers ``gh issue view`` for the scenario's issue and the calls that the
scenario lists. It denies every other call. Standard library only: the sandbox
mounts this one file and one JSON file with the answers.

This stub gives a clear message. It is not the boundary: the sandbox has no
network, so the real ``gh`` cannot reach GitHub from there either.

Exit codes: 0 answered, 1 denied, or the code that the scenario sets.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scripts.cradle.record import Record

ANSWERS = Path("/opt/cradle/gh.json")
VALUE_FLAGS = {"--json", "--repo", "-R", "--jq", "-q", "--template", "-t"}
DENIED = "cradle: denied: this host has no GitHub access for: gh "
#: Real ``gh`` takes a whole jq program. The stub has no jq.
HINT = "\ncradle: it answers `gh issue view N [--json FIELDS [--jq .FIELD]]` for this issue only"


def split_flags(args: list[str]) -> tuple[list[str], dict[str, str]]:
    """
    Returns:
        The plain words of a command, and its flags with their values.
    """
    words, flags, rest = [], {}, list(args)
    while rest:
        word = rest.pop(0)
        name, equals, value = word.partition("=")
        if not word.startswith("-"):
            words.append(word)
        elif equals:
            flags[name] = value
        else:
            flags[word] = rest.pop(0) if word in VALUE_FLAGS and rest else ""
    return words, flags


def pick_fields(issue: Record, asked: str, jq: str | None) -> str | None:
    """
    Returns:
        The JSON for ``--json asked``, or the one field that ``jq`` names. None when
        the issue has no such field, or when ``jq`` is more than a field.
    """
    fields = [name for name in asked.split(",") if name]
    picked = [jq.strip().removeprefix(".")] if jq else fields
    if not fields or set(fields) - issue.keys() or set(picked) - set(fields):
        return None
    if not jq:
        return json.dumps({name: issue[name] for name in fields})
    held = issue[picked[0]]
    return held if isinstance(held, str) else json.dumps(held)


def view_issue(issue: Record, args: list[str]) -> str | None:
    """
    Returns:
        The answer to ``gh issue view``, or None when the stub cannot give it.
    """
    words, flags = split_flags(args)
    *command, asked = words or [""]
    asked = asked.lstrip("#").rstrip("/").rsplit("/", 1)[-1]
    if command != ["issue", "view"] or asked != str(issue["number"]):
        return None
    jq = flags.pop("--jq", None) or flags.pop("-q", None)
    if flags.keys() - {"--json", "--repo", "-R", "--comments"}:
        return None
    if "--json" in flags:
        return pick_fields(issue, flags["--json"], jq)
    head = f"title:\t{issue['title']}\nstate:\tOPEN\nnumber:\t{issue['number']}"
    return None if jq else f"{head}\n--\n{issue['body']}"


def main(args: list[str], answers: Record) -> int:
    """Answer one call.

    Returns:
        The exit code.
    """
    for answer in answers["responses"]:
        if answer["args"] == args:
            sys.stdout.write(answer.get("stdout", ""))
            sys.stderr.write(answer.get("stderr", ""))
            return int(answer["exit_code"]) if "exit_code" in answer else 0
    text = view_issue(answers["issue"], args)
    if text is None:
        print(DENIED + " ".join(args) + HINT, file=sys.stderr)
        return 1
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:], json.loads(ANSWERS.read_text(encoding="utf-8"))))
