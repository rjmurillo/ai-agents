"""The frozen corpus: load it, check its shape, and get its commits.

Each case is a merged pull request of this repository, frozen at the commit just before an
accepted review fix. The gold is the fix commit. It is named here and never copied into a run.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from typing import TYPE_CHECKING, NamedTuple

from ..workflow_value.forge import proc
from ..workflow_value.wv_types import Doc, HarnessError, Json

if TYPE_CHECKING:
    from pathlib import Path

GIT_LIMIT = 600
SHA = re.compile(r"[0-9a-f]{40}")
FINISH = "finish"
CONTROL = "control"
CASE_TEXT = ("id", "kind", "title", "group", "defect", "base", "draft", "fix")
CASE_LISTS = ("tests", "also", "hidden", "ignore", "relax")
NUMBERS = ("reps", "run_seconds", "grade_seconds", "max_run_usd")
SETTINGS = ("model", "effort", *NUMBERS)


class Case(NamedTuple):
    """One pull request to finish. `README.md` in this folder defines each field."""

    id: str
    kind: str
    pr: int
    title: str
    group: str
    defect: str
    base: str
    draft: str
    fix: str
    tests: list[str]
    also: list[str]
    hidden: list[str]
    ignore: list[str]
    guard: int
    relax: list[Doc]
    ships: bool


class Corpus(NamedTuple):
    """The parsed corpus folder and the hash of all its files."""

    sha256: str
    env_commit: str
    prompt: str
    settings: Doc
    verdict: Doc
    cases: list[Case]


def git(where: Path, *args: str, stdin: str = "") -> str:
    """Run git in `where` with hooks and user settings off.

    Returns:
        The standard output.

    Raises:
        HarnessError: When git exits with a non-zero code.
    """
    argv = ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false"]
    argv += ["-c", "user.name=eval", "-c", "user.email=eval@example.invalid", *args]
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/nonexistent"}
    env |= {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"}
    done = proc.run(argv, where, env, limit=GIT_LIMIT, stdin_text=stdin)
    if done.returncode != 0:
        msg = f"git {' '.join(args[:3])}: exit {done.returncode}: {done.stderr.strip()[-300:]}"
        raise HarnessError(msg)
    out: str = done.stdout
    return out


def is_positive(value: Json) -> bool:
    """Say whether `value` is a finite number above zero. NaN and infinity are not.

    Returns:
        True for a number that can be a limit.
    """
    return isinstance(value, int | float) and 0 < value < math.inf


def _shape_problems(row: Doc) -> list[str]:
    name = str(row.get("id"))
    out = [f"{name}: {key} must be text" for key in CASE_TEXT if not isinstance(row.get(key), str)]
    out += [
        f"{name}: {key} must be a list" for key in CASE_LISTS if not isinstance(row.get(key), list)
    ]
    if set(row) != set(Case._fields):
        out.append(f"{name}: fields differ from the schema: {sorted(set(row) ^ set(Case._fields))}")
    return out


def _content_problems(row: Doc) -> list[str]:
    checks = [
        (row["kind"] not in {FINISH, CONTROL}, f"unknown kind {row['kind']!r}"),
        (
            (row["kind"] == FINISH) != bool(row["hidden"]),
            "a finish case needs hidden tests, and a control has none",
        ),
        (bool(set(row["hidden"]) & set(row["ignore"])), "a test is both hidden and ignored"),
        (not row["tests"], "names no test file"),
    ]
    checks += [
        (not SHA.fullmatch(row[key]), f"{key} must be a full commit hash")
        for key in ("base", "draft", "fix")
    ]
    return [f"{row['id']}: {text}" for bad, text in checks if bad]


def problems(doc: Doc, rows: dict[str, Doc]) -> list[str]:
    """Check the shape of a corpus. `rows` maps a file name without its suffix to its case.

    Returns:
        One line for each problem, or no line.
    """
    settings: Doc = doc.get("settings") or dict[str, str]()
    out = [f"settings.{key} is missing" for key in SETTINGS if key not in settings]
    out += [
        f"settings.{key} must be a positive number"
        for key in NUMBERS
        if key in settings and not is_positive(settings[key])
    ]
    if not rows:
        out.append("the corpus holds no case")
    out += [
        f"{name}.json holds the case {row.get('id')}"
        for name, row in rows.items()
        if row.get("id") != name
    ]
    for row in rows.values():
        out += _shape_problems(row) or _content_problems(row)
    return out


def load(folder: Path) -> Corpus:
    """Read and check a corpus: `corpus.json`, and one file for each case under `cases`.

    Returns:
        The corpus, with its cases in the order of their file names.

    Raises:
        HarnessError: When a file cannot be read or its shape is wrong.
    """
    try:
        shared = (folder / "corpus.json").read_bytes()
        files = {path.stem: path.read_bytes() for path in sorted(folder.glob("cases/*.json"))}
        doc = json.loads(shared)
        rows = {name: json.loads(raw) for name, raw in files.items()}
    except (OSError, ValueError) as exc:
        msg = f"cannot read the corpus in {folder}: {exc}"
        raise HarnessError(msg) from exc
    if not all(isinstance(value, dict) for value in (doc, *rows.values())):
        msg = f"a file of the corpus in {folder} is not a JSON object"
        raise HarnessError(msg)
    if found := problems(doc, rows):
        raise HarnessError("; ".join(found))
    parts = {"corpus": shared} | files
    lines = [f"{name} {hashlib.sha256(raw).hexdigest()}\n" for name, raw in parts.items()]
    return Corpus(
        sha256=hashlib.sha256("".join(lines).encode()).hexdigest(),
        env_commit=doc["env_commit"],
        prompt=doc["prompt"],
        settings=doc["settings"],
        verdict=doc["verdict"],
        cases=[Case(**row) for row in rows.values()],
    )


def commits(corpus: Corpus) -> list[str]:
    """Return every commit the corpus needs, without repeats.

    Returns:
        The sorted commit hashes.
    """
    return sorted({sha for case in corpus.cases for sha in (case.base, case.draft, case.fix)})


def missing(repo: Path, shas: list[str]) -> list[str]:
    """Name the commits that `repo` does not hold.

    Returns:
        The missing commit hashes.
    """
    lines = git(repo, "cat-file", "--batch-check", stdin="\n".join(shas) + "\n").splitlines()
    return [sha for sha, line in zip(shas, lines, strict=True) if line.split()[1:2] != ["commit"]]
