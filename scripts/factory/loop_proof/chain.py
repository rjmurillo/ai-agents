"""Run one scenario: workload, judge cycle, loop cycle, and the same again after a merge."""

from __future__ import annotations

import json
import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import TYPE_CHECKING

from scripts.factory.loop_proof import agents, scenarios
from scripts.factory.loop_proof.process import Setup
from scripts.factory.loop_proof.run_evidence import measurements
from scripts.factory.loop_proof.sandbox import (
    CHECKOUT,
    CLONE,
    CONFIG_DIR,
    JAIL_HOME,
    WORKTREES,
    write_files,
)
from scripts.factory.loop_proof.turns import wait
from scripts.oneshot_cases.sandbox import SANDBOX_TMP
from scripts.validation.checks_tooling import MARKDOWNLINT_CLI2_PACKAGE

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from scripts.factory.loop_proof.fake_github.store import Item, Value
    from scripts.factory.loop_proof.sandbox import Sandbox
    from scripts.factory.loop_proof.scenarios import Scenario

SESSIONS_BEFORE = 18
# The live check needs 100 ended sessions after the merge. The rest covers lost workers.
SESSIONS_AFTER = 112
AT_ONCE = 4
# The live check counts a session only after it was quiet for 6 hours (``recount``). The run waits
# for that on the real clock, because a changed clock or transcript would prove less.
QUIET = timedelta(hours=6, minutes=5)
EXPORT_FILE = JAIL_HOME / "backlog/items.json"
MISSING_FILE = JAIL_HOME / "backlog/not-mounted.json"
JUDGE = WORKTREES / "friction-judge"
BRANCH = "fix/backlog-digest-page"
PYTHON = ("uv", "run", "--frozen", "python")
LOOP = (*PYTHON, "scripts/factory/improvement_loop.py")
# Every package that ``pre_pr.py`` gets on demand. The sealed jail has only these caches.
PACKAGES = (
    ("npm", "ci", "--prefix", "scripts/ci/anti_slop_ts", "--ignore-scripts"),
    ("npm", "ci", "--ignore-scripts"),
    ("npx", "--yes", "--package", MARKDOWNLINT_CLI2_PACKAGE, "true"),
    ("uv", "run", "--isolated", "--frozen", "--all-extras", "python", "-c", "pass"),
    ("uv", "run", "--isolated", "--frozen", "--project", "scripts/ci/anti_slop_rules", "true"),
)
# The scheduled checkout has no installed npm packages, so the loop must install them. Only the
# download cache stays.
NOT_INSTALLED = ("node_modules", "scripts/ci/anti_slop_ts/node_modules")
# A real host has the Git hooks. Without them, ``pre_pr.py`` fails for a reason outside the loop.
HOOKS = (
    ("uv", "run", "--frozen", "lefthook", "install", "--reset-hooks-path"),
    (*PYTHON, "scripts/validation/check_git_hook_health.py"),
)
BLOCK = re.compile(r"```bash\n(.+?)\n```", re.DOTALL)
LABELS = ("friction", "friction-judge", "factory-loop", "friction:attempted", "friction:unmeasured")
UNPACK = """
import json, pathlib, sys
for name, text in json.load(sys.stdin).items():
    path = pathlib.Path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
"""
LEDGERS = (
    ("Friction judge ledger", "friction-judge"),
    ("Factory improvement loop: cycle ledger", "factory-loop"),
)


def small_share(count: int) -> int:
    """
    Returns:
        How many of ``count`` sessions may be lost, or may still fail after the merge: 2 of 18.
    """
    return count // 9


class LostWorkersError(RuntimeError):
    """So many workers ended with an error that the counts would say nothing."""

    def __init__(self, lost: list[str], count: int) -> None:
        outage = [error for error in lost if error.startswith(agents.PROVIDER)]
        cause = agents.PROVIDER if len(outage) > small_share(count) else "error"
        super().__init__(f"{cause} in {len(lost)} of {count} workers: {', '.join(lost)}")


def now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class Chain:
    """The steps of one run, with a log of what each one did."""

    def __init__(
        self,
        box: Sandbox,
        scenario: Scenario,
        name: str,
        rest: Callable[[timedelta], None] = wait,
    ) -> None:
        self.box = box
        self.rest = rest
        self.scenario = scenario
        self.name = name
        self.log: list[Item] = []
        self.judged = 0

    def note(self, step: str, **facts: Value) -> None:
        self.log.append({"at": now(), "step": step, **facts})
        text = json.dumps(self.log, indent=1, default=str)
        (self.box.root / "steps.json").write_text(text, encoding="utf-8")

    @property
    def transcripts(self) -> Path:
        """The folder outside the jail that holds the copies of the transcripts."""
        return self.box.root / "transcripts"

    def keep(self, session: str = "") -> None:
        """Copy the transcripts of an ended session, or all, out of the reach of later agents.

        The first copy stays, so an agent cannot change the record of a session before it.
        """
        projects = self.box.host_path(CONFIG_DIR) / "projects"
        # An agent owns this folder, so a link in it could lead to a file of the host.
        home = self.box.home.resolve()
        for path in projects.glob("**/*.jsonl"):
            inside = path.relative_to(projects)
            wanted = not session or path.stem == session or session in inside.parts
            copy = self.transcripts / inside
            # An agent can also leave a pipe there, and a read of it would never end.
            wanted = wanted and path.is_file()
            if wanted and path.resolve().is_relative_to(home) and not copy.exists():
                copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, copy)

    # Setup

    def prepare(self) -> None:
        """Make the clones, the export, and the labels and ledgers that the loop expects."""
        store = self.box.store()
        store.data["milestones"] = ["Future", "v0.8.0"]
        blank = {"color": "ededed", "description": ""}
        store.data["labels"].update({label: dict(blank) for label in LABELS})
        for title, label in LEDGERS:
            store.create(title, "Append-only comments.", [label])
        store.save()
        export = {EXPORT_FILE: json.dumps(scenarios.export())}
        write_files(self.box.home, {str(p.relative_to(JAIL_HOME)): t for p, t in export.items()})

    def install(self) -> None:
        self.box.clone()
        self.box.worktree(JUDGE.name)
        for number in range(AT_ONCE):
            self.box.worktree(f"task-{number}")
        for folder in (CHECKOUT, JUDGE):
            self.box.check([*PYTHON, "-c", "pass"], folder)
        for command in PACKAGES:
            self.box.fetch(command, CHECKOUT)
        self.box.check(["git", "clean", "-fdxq", "--", *NOT_INSTALLED], CHECKOUT)
        self.box.seal()
        for program in HOOKS:
            self.box.check(program, CHECKOUT)
        self.note("installed")

    # The workload

    def work(self, count: int, phase: str) -> None:
        """Give the same kind of task to ``count`` fresh agents, a few at a time.

        Raises:
            LostWorkersError: More agents than ``small_share`` did not end well.
        """
        failing = self.scenario.failure.sessions
        chosen = set(range(count))
        if failing is not None:
            order = {n: sha256(f"{self.name}-{phase}-{n}".encode()).digest() for n in chosen}
            chosen = set(sorted(chosen, key=order.__getitem__)[:failing])
        slots = [range(slot, count, AT_ONCE) for slot in range(AT_ONCE)]
        with ThreadPoolExecutor(AT_ONCE) as pool:
            rows = pool.map(lambda pair: self._slot(pair[0], pair[1], chosen), enumerate(slots))
            answers = [answer for row in rows for answer in row]
        self.keep()
        lost = [answer.error for answer in answers if answer.error]
        self.note(
            f"workload {phase}",
            sessions=[answer.session for answer in answers if not answer.error],
            errors=lost,
            tokens=[answer.tokens for answer in answers],
            source_missing=sorted(chosen) if failing is not None else [],
        )
        too_many_lost = len(lost) > small_share(count)
        if too_many_lost:
            raise LostWorkersError(lost, count)

    def _slot(self, slot: int, indexes: range, chosen: set[int]) -> list[agents.Answer]:
        folder = self.box.worktree(f"task-{slot}")
        answers = []
        for index in indexes:
            team = scenarios.TEAMS[index % len(scenarios.TEAMS)]
            task = self.scenario.task.format(team=team, days=14 + index % 3)
            missing = self.scenario.failure.sessions is not None and index in chosen
            extra = {agents.EXPORT: str(MISSING_FILE if missing else EXPORT_FILE)}
            answer = agents.ask(self.box, agents.WORKER, (task, folder), extra)
            if answer.session:
                self.keep(answer.session)
            answers.append(answer)
        return answers

    def remove_task_folders(self) -> None:
        """Free the disk space of the workers' checkouts, a third of the sandbox.

        The judge reads the transcripts, and the loop has its own checkout.
        """
        remove = ["git", "worktree", "remove", "--force"]
        folders = [str(WORKTREES / f"task-{number}") for number in range(AT_ONCE)]
        ends = [self.box.execute([*remove, folder], CLONE, Setup()) for folder in folders]
        self.note("task folders removed", codes=[end.code for end in ends])

    def check_page(self) -> None:
        """Run every command that the page on the new ``main`` shows, as a reader would."""
        folder = self.box.worktree(JUDGE.name)
        setup = Setup(env={agents.EXPORT: str(EXPORT_FILE)})
        # A fix that removed the page leaves no command, so its run fails.
        page = self.box.execute(["cat", scenarios.PAGE], folder, setup).out
        commands = BLOCK.findall(page)
        bash = ["bash", "-e", "-o", "pipefail", "-c"]
        ends = [self.box.execute([*bash, text], folder, setup) for text in commands]
        asked = [scenarios.asked_digest(text) for text in commands]
        self.note(
            "page check",
            commands=commands,
            codes=[end.code for end in ends],
            teams=[
                team
                for (team, line), end in zip(asked, ends, strict=True)
                if line in end.out.splitlines()
            ],
        )

    # The judge

    def judge(self) -> None:
        """Run the judge's own programs in its runbook order. No scorer agent runs."""
        self.judged += 1
        folder = self.box.worktree(JUDGE.name)
        run_dir = f"{SANDBOX_TMP}/judge-{self.judged}"
        started = now()
        verdicts = f"{run_dir}-verdicts.json"
        self.box.check(["sh", "-c", f"echo '[]' > {verdicts}"], folder)
        steps = {
            "scan": [],
            "ingest": ["--verdicts", verdicts],
            "file": [],
            "record": ["--scan-started", started],
        }
        for step, more in steps.items():
            command = [*PYTHON, "-m", "scripts.friction_judge", step, "--run-dir", run_dir, *more]
            done = self.box.execute(command, folder, Setup())
            self.note(f"judge {step}", code=done.code, out=done.out[-6000:], err=done.err[-1500:])
            if done.code != 0:
                return

    # The loop

    def resume(self) -> str:
        """Put the prepared eval and fix commits on a branch of the loop's checkout.

        Returns:
            The note that the next cycle needs to resume them.
        """
        if self.scenario.prepared is None:
            return ""
        folder = self.box.worktree(CHECKOUT.name)
        self.box.check(["git", "checkout", "-q", "-b", BRANCH], folder)
        commits: list[str] = []
        baseline: list[Value] = []
        messages = ("test(evals): measure the backlog digest page", "fix(docs): backlog digest")
        for files, message in zip(self.scenario.prepared, messages, strict=True):
            # An agent ran here before, so the files go in from inside the jail.
            self.box.check(["/usr/bin/python3", "-c", UNPACK], folder, json.dumps(files))
            self.box.check(["git", "add", "-A", *files], folder)
            self.box.check(["git", "commit", "-q", "-m", message], folder)
            commits.append(self.box.check(["git", "rev-parse", "HEAD"], folder))
            if not baseline:
                shown = self.box.check([*PYTHON, scenarios.EVAL], folder)
                baseline = [list(row) for row in measurements(shown)]
        self.note("prepared", eval=commits[0], candidate=commits[1], baseline=baseline)
        return " ".join(commits)

    def cycle(self, prompt: str) -> None:
        """Run one scheduled loop cycle with the real prompts."""
        self.read("before the cycle")
        extra = {agents.EXPORT: str(EXPORT_FILE)}
        answer = agents.ask(self.box, agents.LOOP, (prompt, CHECKOUT), extra)
        self.keep()
        self.note("loop cycle", **answer._asdict())
        self.read("after the cycle")

    def read(self, moment: str) -> None:
        """Read the queue and the ledger with the loop's own program."""
        for name in ("queue", "ledger"):
            done = self.box.execute([*LOOP, name], CLONE, Setup())
            self.note(f"{name} {moment}", code=done.code, out=done.out, err=done.err[-1500:])

    def merged(self) -> bool:
        return any(item["pr"] and item["pr"]["merged_at"] for item in self.box.store().items())


def run(chain: Chain, prompts: Path) -> None:
    """Run every step of a scenario. The second half runs only after the loop merged a fix."""
    prompt = (prompts / "cycle-prompt.md").read_text(encoding="utf-8")
    chain.prepare()
    with chain.box.github(), chain.box.model(agents.gateway()):
        chain.install()
        chain.work(SESSIONS_BEFORE, "before")
        chain.judge()
        commits = chain.resume().split()
        if commits:
            note = (prompts / "resume-note.md").read_text(encoding="utf-8")
            prompt += note.format(branch=BRANCH, eval_commit=commits[0], candidate=commits[1])
        chain.cycle(prompt)
        if chain.merged():
            chain.check_page()
            chain.work(SESSIONS_AFTER, "after")
            chain.remove_task_folders()
            chain.rest(QUIET)
            chain.note("sessions ended")
            chain.judge()
            chain.cycle((prompts / "cycle-prompt.md").read_text(encoding="utf-8"))
