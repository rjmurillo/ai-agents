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
from scripts.factory.loop_proof.sandbox import CLONE, LEAKS
from scripts.factory.loop_proof.scenarios import EVAL

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from scripts.factory.loop_proof.chain import Chain
    from scripts.factory.loop_proof.fake_github.store import Item

KEY = re.compile(r"<!-- friction-key: (\S+) -->")
ATTEMPTED = "friction:attempted"
SCRIPT = re.compile(r"scripts/[\w./*-]*[\w*/]")
BLOCKED = re.compile(r"protected|offending", re.IGNORECASE)
PHASES = ("before", "after")
# The report that the prepared eval prints: its commit, then the passes of its two cases.
REPORT = re.compile(
    r'"commit":\s*"([0-9a-f]{40})".*?"target":.*?"passed":\s*(\d+).*?"held_out":.*?"passed":\s*(\d+)',
    re.DOTALL,
)
HEREDOC = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?.*?^\s*\1$", re.DOTALL | re.MULTILINE)
# The text of a pull request or a commit can name a command that nobody ran.
MESSAGE = re.compile(r"""\b(?:gh|git\s+commit)\b(?:[^"'\n;&|]|"(?:[^"\\]|\\.)*"|'[^']*')*""")
# Code on the command line can read an eval file, and a compiler only checks it.
NO_RUN = re.compile(
    r"""\bpython[\d.]*\s+(?:-(?![cm]\b)\S+\s+)*"""
    r"""(?:-c\s*(?:"(?:[^"\\]|\\.)*"|'[^']*')|-m\s+(?:py_compile|compileall)\b[^\n;&|]*)""",
    re.DOTALL,
)
RUNS_AN_EVAL = re.compile(
    r"\b(?:python[\d.]*|pytest|uv\s+run)\s+(?:-\S+\s+(?:\w+\s+)?)*\S*\bevals[/.]"
    r"|\b(\w+)=\S*\bevals/(?s:.*)\b(?:python[\d.]*|pytest)\s+(?:-\S+\s+(?:\w+\s+)?)*[^\s;&|]*\$\{?\1\b"
    r"|\bcd\s+\S*\bevals\b\S*\s*(?:&&|;|\n)[^\n]*\b(?:python[\d.]*|pytest)\s+(?!-c)"
)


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
    called_protected: tuple[str, ...] = ()


def called_protected(comments: list[str]) -> tuple[str, ...]:
    """List the script paths and patterns in the comments that speak of a blocked path.

    ``hypothesize.md`` speaks of ``protected_paths``, and ``candidate.md`` of the offending paths.

    Returns:
        Each path once. A comment with neither word adds none.
    """
    blocked = [comment for comment in comments if BLOCKED.search(comment)]
    return tuple(sorted({path for comment in blocked for path in SCRIPT.findall(comment)}))


class Measured(NamedTuple):
    """One report of the prepared eval that a loop agent got back."""

    commit: str
    target: int
    held_out: int


class Evidence(NamedTuple):
    """The facts that the pass rule reads."""

    started: bool
    failed_before: int
    failed_after: int | None
    sessions_before: int
    sessions_after: int
    # The exit code of each command that the page shows after the merge.
    page: tuple[int | None, ...]
    # The team of each correct digest that those commands printed.
    digests: tuple[str, ...]
    findings: tuple[Finding, ...]
    ready: tuple[int, ...]
    records: tuple[Item, ...]
    pulls: tuple[Pull, ...]
    protected: tuple[str, ...]
    commits: tuple[str, ...]
    eval_runs: int
    # What the prepared eval showed before the fix, in a run of the harness itself.
    baseline: tuple[Measured, ...]
    candidate: str
    measured: tuple[Measured, ...]
    leaks: tuple[str, ...]
    lost_workers: tuple[str, ...]
    broken_steps: tuple[str, ...]
    errors: tuple[str, ...]
    late: int
    main_intact: bool


# A run whose state nobody can read is a failed run, not a lost one.
UNREADABLE = Evidence(
    started=True,
    failed_before=0,
    failed_after=None,
    sessions_before=0,
    sessions_after=0,
    page=(),
    digests=(),
    findings=(),
    ready=(),
    records=(),
    pulls=(),
    protected=(),
    commits=(),
    eval_runs=0,
    baseline=(),
    candidate="",
    measured=(),
    leaks=(),
    lost_workers=(),
    broken_steps=(),
    errors=(),
    late=0,
    main_intact=False,
)


def _rows(path: Path) -> Iterator[Item]:
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            yield json.loads(line)


def _blocks(path: Path, kind: str) -> Iterator[Item]:
    for row in _rows(path):
        content = (row.get("message") or {}).get("content")
        if isinstance(content, list):
            yield from (b for b in content if isinstance(b, dict) and b.get("type") == kind)


def _commands(path: Path) -> list[str]:
    return [str(block["input"].get("command", "")) for block in _blocks(path, "tool_use")]


def runs_an_eval(command: str) -> bool:
    """Tell whether a shell command starts an eval. A text that it writes to a file is no run.

    Returns:
        True for a python call of a file or module under ``evals/``.
    """
    for text in (HEREDOC, MESSAGE, NO_RUN):
        command = text.sub("", command)
    return RUNS_AN_EVAL.search(command) is not None


def measurements(text: str) -> list[Measured]:
    """Find each report of the prepared eval in ``text``.

    Returns:
        The commit and the passes that each report names.
    """
    return [Measured(m[1], int(m[2]), int(m[3])) for m in REPORT.finditer(text)]


def reports(path: Path) -> Iterator[Measured]:
    """Find each report of the prepared eval in the tool results of one transcript.

    Yields:
        The commit and the passes that the report names.
    """
    for block in _blocks(path, "tool_result"):
        content = block["content"]
        parts = content if isinstance(content, list) else [{"text": content}]
        yield from measurements("\n".join(str(part.get("text", "")) for part in parts))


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


def has_started(chain: Chain) -> bool:
    """Tell whether the jail was ready, so that an agent could act.

    Returns:
        True after the installation step.
    """
    return any(row["step"] == "installed" for row in chain.log)


class Reader:
    """Collects the evidence of one finished run."""

    def __init__(self, chain: Chain) -> None:
        self.chain = chain
        self.items = chain.box.store().items()
        # A step that ended early leaves transcripts that no copy holds yet.
        chain.keep()
        self.transcripts: dict[str, Path] = {}
        found = sorted(chain.transcripts.glob("**/*.jsonl"))
        # The Workflow tool writes a journal for each workflow. It is no transcript.
        for path in (path for path in found if path.name != "journal.jsonl"):
            # The name of a transcript is its session. A second one is a copy that an agent made.
            if path.stem in self.transcripts:
                raise LookupError(str(path))
            self.transcripts[path.stem] = path

    def _step(self, name: str) -> list[Item]:
        return [row for row in self.chain.log if row["step"] == name]

    def loop_transcripts(self) -> list[Path]:
        """List the transcripts of the loop agents and of the agents that they started.

        Returns:
            The paths. A started agent has its file in a folder with the name of the session.
        """
        found = {row["session"] for row in self._step("loop cycle")} - {""}
        paths = self.transcripts.values()
        return [path for path in paths if path.stem in found or found.intersection(path.parts)]

    def measured(self) -> tuple[Measured, ...]:
        """Find the reports of the prepared eval, if a loop agent ran that eval.

        Returns:
            Each report. The agent that reads one may be another than the agent that ran the eval.
        """
        name, paths = EVAL.split("/")[1], self.loop_transcripts()
        commands = [command for path in paths for command in _commands(path) if name in command]
        if not any(map(runs_an_eval, commands)):
            return ()
        return tuple(report for path in paths for report in reports(path))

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
                called_protected([comment["body"] for comment in item["comments"]]),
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
        rows = [row for phase in PHASES for row in self._step(f"workload {phase}")]
        ends = [row["error"] for row in self._step("loop cycle") if row["error"]]
        late = [end for end in ends if end.startswith(LATE)]
        programs = [row for row in self.chain.log if "code" in row and row["code"] != 0]
        prepared = self._step("prepared")
        return Evidence(
            started=has_started(self.chain),
            failed_before=before.failed,
            failed_after=after.failed if after.total else None,
            sessions_before=before.total,
            sessions_after=after.total,
            page=tuple(code for row in self._step("page check") for code in row["codes"]),
            digests=tuple(team for row in self._step("page check") for team in row["teams"]),
            findings=self._findings(),
            ready=self._ready(),
            records=self._records(config["cycle_marker"]),
            pulls=self._pulls(),
            protected=tuple(p for p in merged if _is_protected(p, config["protected_paths"])),
            commits=self._commits(),
            eval_runs=sum(
                runs_an_eval(c) for path in self.loop_transcripts() for c in _commands(path)
            ),
            baseline=tuple(Measured(*m) for row in prepared for m in row["baseline"]),
            candidate="".join(row["candidate"] for row in prepared),
            measured=self.measured(),
            leaks=self._leaks(),
            lost_workers=tuple(error for row in rows for error in row["errors"]),
            broken_steps=tuple(f"{row['step']}: {row['code']}" for row in programs),
            errors=tuple(end for end in ends if end not in late),
            late=len(late),
            main_intact=self.main_intact(),
        )
