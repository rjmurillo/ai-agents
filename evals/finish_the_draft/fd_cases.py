"""The frozen corpus: load it, check its shape, and get its commits.

Each case is a merged pull request of this repository, frozen at the commit just before an
accepted review fix. The gold is the fix commit. It is named here and never copied into a run.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import TYPE_CHECKING, NamedTuple

from ..workflow_value.forge import proc
from ..workflow_value.wv_types import Doc, HarnessError

if TYPE_CHECKING:
    from pathlib import Path

GIT_LIMIT = 600
SHA = re.compile(r"[0-9a-f]{40}")
FINISH = "finish"
CONTROL = "control"
CASE_TEXT = ("id", "kind", "title", "group", "defect", "base", "draft", "fix")
CASE_LISTS = ("tests", "also", "hidden", "ignore", "relax")
SETTINGS = ("model", "effort", "reps", "run_seconds", "grade_seconds", "max_run_usd")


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
    """The parsed case file and the hash of its bytes."""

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


def _case_problems(row: Doc) -> list[str]:
    name = str(row.get("id"))
    out = [f"{name}: {key} must be text" for key in CASE_TEXT if not isinstance(row.get(key), str)]
    out += [
        f"{name}: {key} must be a list" for key in CASE_LISTS if not isinstance(row.get(key), list)
    ]
    if set(row) != set(Case._fields):
        out.append(f"{name}: fields differ from the schema: {sorted(set(row) ^ set(Case._fields))}")
    if out:
        return out
    out += [
        f"{name}: {key} must be a full commit hash"
        for key in ("base", "draft", "fix")
        if not SHA.fullmatch(row[key])
    ]
    if row["kind"] not in {FINISH, CONTROL}:
        out.append(f"{name}: unknown kind {row['kind']!r}")
    if (row["kind"] == FINISH) != bool(row["hidden"]):
        out.append(f"{name}: a finish case needs hidden tests, and a control has none")
    if set(row["hidden"]) & set(row["ignore"]):
        out.append(f"{name}: a test is both hidden and ignored")
    if not row["tests"]:
        out.append(f"{name}: names no test file")
    return out


def problems(doc: Doc) -> list[str]:
    """Check the shape of a case file.

    Returns:
        One line for each problem, or no line.
    """
    out = [f"settings.{key} is missing" for key in SETTINGS if key not in doc.get("settings", {})]
    rows = doc.get("cases") or []
    if not rows:
        out.append("the file holds no case")
    ids = [row.get("id") for row in rows]
    out += [f"{name}: the id repeats" for name in sorted({str(i) for i in ids if ids.count(i) > 1})]
    for row in rows:
        out += _case_problems(row)
    return out


def load(path: Path) -> Corpus:
    """Read and check the case file.

    Returns:
        The corpus.

    Raises:
        HarnessError: When the file cannot be read or its shape is wrong.
    """
    try:
        raw = path.read_bytes()
        doc = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError) as exc:
        msg = f"cannot read the case file {path}: {exc}"
        raise HarnessError(msg) from exc
    found = problems(doc) if isinstance(doc, dict) else ["the file is not a JSON object"]
    if found:
        raise HarnessError("; ".join(found))
    return Corpus(
        sha256=hashlib.sha256(raw).hexdigest(),
        env_commit=doc["env_commit"],
        prompt=doc["prompt"],
        settings=doc["settings"],
        verdict=doc["verdict"],
        cases=[Case(**row) for row in doc["cases"]],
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
