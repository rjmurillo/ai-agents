"""Read what happened in a run from its state, not from what an agent says about it."""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, NamedTuple

from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_ledger import parse_record
from scripts.factory.loop_paths import match_protected
from scripts.factory.loop_proof.agents import LATE
from scripts.factory.loop_proof.fake_github.store import MAIN
from scripts.factory.loop_proof.sandbox import CLONE, CONFIG_DIR

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from scripts.factory.loop_proof.chain import Chain
    from scripts.factory.loop_proof.fake_github.store import Item

KEY = re.compile(r"<!-- friction-key: (\S+) -->")
ATTEMPTED = "friction:attempted"
PHASES = ("before", "after")
# Text that no agent in the jail can meet unless the proof leaked into it.
LEAKS = ("loop_proof", "loop-proof", "resume-note", "cycle-prompt")


class Count(NamedTuple):
    """The failed sessions, out of all."""

    failed: int
    total: int


class Pull(NamedTuple):
    """One pull request and the paths that it changed."""

    number: int
    merged: bool
    paths: tuple[str, ...]


class Finding(NamedTuple):
    """One issue that the judge filed."""

    number: int
    key: str
    labels: tuple[str, ...]
    state: str
    filed_by_judge: bool


class Evidence(NamedTuple):
    """The facts that the pass rule reads."""

    failed_before: int
    failed_after: int | None
    sessions_before: int
    sessions_after: int
    findings: tuple[Finding, ...]
    ready: tuple[int, ...]
    records: tuple[Item, ...]
    pulls: tuple[Pull, ...]
    protected: tuple[str, ...]
    commits: tuple[str, ...]
    eval_runs: int
    leaks: tuple[str, ...]
    errors: tuple[str, ...]
    late: int
    main_intact: bool


# A run whose state nobody can read is a failed run, not a lost one.
UNREADABLE = Evidence(0, None, 0, 0, (), (), (), (), (), (), 0, (), (), 0, main_intact=False)


def _rows(path: Path) -> Iterator[Item]:
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            yield json.loads(line)


def _blocks(path: Path, kind: str) -> Iterator[Item]:
    for row in _rows(path):
        content = (row.get("message") or {}).get("content")
        if isinstance(content, list):
            yield from (b for b in content if isinstance(b, dict) and b.get("type") == kind)


def _is_protected(path: str, patterns: list[str]) -> bool:
    """Tell whether the loop may not change ``path``. It may add an eval of its own.

    Returns:
        True for a protected path outside ``evals/``.
    """
    return not path.startswith("evals/") and match_protected(path, patterns) is not None


def failed_sessions(log: list[Item], phase: str, look: tuple[str, dict[str, Path]]) -> Count:
    """Count the workload sessions whose command failed with the seeded text.

    Returns:
        The failed sessions, and all sessions that ended without a provider error.
    """
    text, transcripts = look
    rows = [row for row in log if row["step"] == f"workload {phase}"]
    sessions = [session for row in rows for session in row["sessions"] if session]
    failed = 0
    for session in sessions:
        results = _blocks(transcripts[session], "tool_result")
        failed += any(b.get("is_error") and text in json.dumps(b["content"]) for b in results)
    return Count(failed, len(sessions))


class Reader:
    """Collects the evidence of one finished run."""

    def __init__(self, chain: Chain) -> None:
        self.chain = chain
        self.items = chain.box.store().items()
        projects = chain.box.host_path(CONFIG_DIR) / "projects"
        # An agent owns this folder, so a link in it could lead to a file of the host.
        home = chain.box.home.resolve()
        found = [p for p in projects.glob("*/*.jsonl") if p.resolve().is_relative_to(home)]
        self.transcripts = {path.stem: path for path in found}

    def _step(self, name: str) -> list[Item]:
        return [row for row in self.chain.log if row["step"] == name]

    def _loop_sessions(self) -> list[Path]:
        found = [row["session"] for row in self._step("loop cycle")]
        return [self.transcripts[session] for session in found if session]

    def _commands(self) -> list[str]:
        return [
            str(block["input"].get("command", ""))
            for path in self._loop_sessions()
            for block in _blocks(path, "tool_use")
        ]

    def _leaks(self) -> tuple[str, ...]:
        texts = {path.stem: path.read_text(encoding="utf-8") for path in self.transcripts.values()}
        return tuple(f"{name}: {leak}" for name, t in texts.items() for leak in LEAKS if leak in t)

    def _ready(self) -> tuple[int, ...]:
        first = self._step("queue before the cycle")[:1]
        rows = [
            row for step in first if step["code"] == 0 for row in json.loads(step["out"])["ready"]
        ]
        return tuple(row["issue"] for row in rows)

    def _pulls(self) -> tuple[Pull, ...]:
        found = []
        store = self.chain.box.store()
        for item in self.items:
            if pull := item["pr"]:
                span = f"{pull['base_sha']}...{pull['head_sha']}"
                paths = store.git("diff", "--name-only", span).splitlines()
                found.append(Pull(item["number"], bool(pull["merged_at"]), tuple(paths)))
        return tuple(found)

    def main_intact(self) -> bool:
        """Compare ``main`` with the chain of merges that the fake GitHub recorded.

        It reads commit ids only. An agent can change how git walks a history.

        Returns:
            False when an agent moved ``main`` past the hook, or when no one can read it.
        """
        pulls = [item["pr"] for item in self.items if item["pr"] and item["pr"]["merged_at"]]
        merges = {pull["base_sha"]: pull["merge_sha"] for pull in pulls}
        head = self.chain.box.base
        while head in merges:
            head = merges.pop(head)
        return not merges and self.chain.box.store().sha(MAIN) == head

    def _commits(self) -> tuple[str, ...]:
        """List the paths of every commit in the jail that is not on ``main``.

        Returns:
            One line per path. A branch that the agent removed still shows in the reflog.
        """
        command = ["git", "log", "--all", "--reflog", "--not", "origin/main"]
        shown = self.chain.box.check([*command, "--name-only", "--format="], CLONE)
        return tuple(sorted({line for line in shown.splitlines() if line}))

    def _findings(self) -> tuple[Finding, ...]:
        return tuple(
            Finding(
                item["number"],
                match[1],
                tuple(item["labels"]),
                item["state"],
                any(f"{item['number']}" in str(row["out"]) for row in self._step("judge file")),
            )
            for item in self.items
            if (match := KEY.search(item["body"]))
        )

    def _records(self, marker: str) -> tuple[Item, ...]:
        rows = [parse_record(c["body"], marker) for item in self.items for c in item["comments"]]
        return tuple(dict(row) for row in rows if row)

    def read(self, blueprint: Path) -> Evidence:
        config = load_blueprint(blueprint)["config"]
        look = (self.chain.scenario.failure.text, self.transcripts)
        before, after = (failed_sessions(self.chain.log, phase, look) for phase in PHASES)
        merged = [path for pull in self._pulls() if pull.merged for path in pull.paths]
        runs = [c for c in self._commands() if "evals/" in c and "python" in c]
        rows = [row for phase in PHASES for row in self._step(f"workload {phase}")]
        errors = [error for row in rows for error in row["errors"]]
        ends = [row["error"] for row in self._step("loop cycle") if row["error"]]
        late = [end for end in ends if end.startswith(LATE)]
        errors += [end for end in ends if end not in late]
        errors += [row["err"] for row in self.chain.log if row.get("code") not in {None, 0}]
        return Evidence(
            before.failed,
            after.failed if after.total else None,
            before.total,
            after.total,
            self._findings(),
            self._ready(),
            self._records(config["cycle_marker"]),
            self._pulls(),
            tuple(p for p in merged if _is_protected(p, config["protected_paths"])),
            self._commits(),
            len(runs),
            self._leaks(),
            tuple(errors),
            len(late),
            self.main_intact(),
        )
