"""Command-line parsing and the `--jq` subset for the gh stub.

`Args` keeps flags in order plus positional words. `jq` evaluates the few
filters the stub supports. Standard library only.
"""

from __future__ import annotations

import re
from typing import Any

# A decoded JSON value. Its shape depends on the route.
Json = Any
# A decoded JSON object.
Doc = dict[str, Json]

VALUE = {
    "--repo",
    "--hostname",
    "--header",
    "--json",
    "--jq",
    "--template",
    "--state",
    "--head",
    "--search",
    "--limit",
    "--body",
    "--body-file",
    "--field",
    "--raw-field",
    "--method",
    "--input",
    "--branch",
    "--commit",
    "--job",
    "--title",
    "--base",
    "--match-head-commit",
    "--label",
    "--add-label",
    "--author",
    "--reviewer",
    "--workflow",
    "--event",
    "--user",
}
ALIAS = {
    "-R": "--repo",
    "-H": "--header",
    "-q": "--jq",
    "-t": "--template",
    "-X": "--method",
    "-f": "--raw-field",
    "-F": "--field",
    "-i": "--include",
    "-L": "--limit",
    "-h": "--help",
    "-b": "--body",
    "-S": "--search",
    "-B": "--base",
    "-A": "--author",
    "-s": "--squash",
    "-m": "--merge",
    "-r": "--rebase",
    "-d": "--delete-branch",
    "-a": "--approve",
    "-w": "--web",
}


class Args:
    """Flags in order plus positional words. Short flags map to long names."""

    def __init__(self, argv: list[str]) -> None:
        self.pos: list[str] = []
        self.opts: list[tuple[str, str | None]] = []
        i = 0
        while i < len(argv):
            tok, i = argv[i], i + 1
            if not tok.startswith("-") or tok == "-":
                self.pos.append(tok)
                continue
            name, eq, val = tok.partition("=")
            name = ALIAS.get(name, name)
            if name in VALUE and not eq:
                val, i = (argv[i] if i < len(argv) else ""), i + 1
            self.opts.append((name, val if name in VALUE else None))

    def get(self, *names: str) -> str | None:
        vals = [v for n, v in self.opts if n in names and v is not None]
        return vals[-1] if vals else None

    def has(self, *names: str) -> bool:
        return any(n in names for n, _ in self.opts)


def _spread(v: Json) -> list[Json]:
    return v if isinstance(v, list) else list(v.values()) if isinstance(v, dict) else []


def jq(expr: str, data: Json) -> list[Json] | None:
    """Evaluate `.a`, `.a.b`, `.[].a`, `.[] | .a`, `length`, `.a | length`.

    None means unsupported.

    Returns:
        The selected values, or None when the expression is unsupported.
    """
    vals = [data]
    for stage in (x.strip() for x in expr.split("|")):
        if stage == "length" and all(isinstance(v, (list, dict, str)) for v in vals):
            vals = [len(v) for v in vals]
        elif stage == "." or re.fullmatch(r"\.(?:\[\]|\w+)(?:\.\w+|\[\])*", stage):
            for tok in re.findall(r"\[\]|\w+", stage):
                vals = (
                    [x for v in vals for x in _spread(v)]
                    if tok == "[]"
                    else [v.get(tok) if isinstance(v, dict) else None for v in vals]
                )
        else:
            return None
    return vals
