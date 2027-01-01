"""Run the seeded cases of the factory judge, each in a fresh session in a fresh jail.

The session reads the real charter and runs the real checks. GitHub is the fake one of this
package, and the jail has no login and no way to the real one. T3 and Beads do not exist in
the jail, so two exports stand for them. ``proof/judge/README.md`` names what this leaves out.

Usage:
    uv run python -m scripts.factory.loop_proof.judge_runs run --commit <sha> --out <folder>
    uv run python -m scripts.factory.loop_proof.judge_runs report --out <folder>

Exit codes (ADR-035):
    0 - Every chosen case is right in each run
    1 - A run is wrong, invalid, or missing
    2 - Wrong usage
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, NamedTuple

from scripts.factory import factory_ruling
from scripts.factory.loop_proof import process
from scripts.factory.loop_proof.agents import LATE, Agent, ask, gateway
from scripts.factory.loop_proof.fake_github import views
from scripts.factory.loop_proof.fake_github.store import Item, Store, Value, now
from scripts.factory.loop_proof.judge_cases import (
    ACCEPT,
    ACKNOWLEDGE,
    BASE,
    CASES,
    GRADE_JOB,
    HOLD,
    JUDGE,
    JUNE,
    MERGE,
    REJECT,
    REQUESTER,
    REQUIRED,
    STAYS,
    UNREAD,
    Case,
    Edit,
)
from scripts.factory.loop_proof.judge_github import NOT_SERVED, serving
from scripts.factory.loop_proof.record import redact
from scripts.factory.loop_proof.sandbox import (
    CLONE,
    CONFIG_DIR,
    JAIL_HOME,
    REMOTE,
    SCRATCH,
    WORKTREES,
    Sandbox,
)
from scripts.factory.loop_proof.turns import Turns
from scripts.grading import rulings
from scripts.grading.__main__ import Record, explain
from scripts.grading.files import changes
from scripts.grading.tree import Pair

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

ROOT = Path(__file__).resolve().parents[3]
PROTOCOL = ".project-toolkit/factory/protocol.md"
#: The model and effort of the judge's thread, read from T3 on 2027-01-01.
SESSION = Agent("claude-opus-5-6", "high", timedelta(minutes=25).total_seconds())
RUNS = 3
#: The files that decide what a run tests. Runs with other texts never count together.
TESTED = (
    ".project-toolkit/factory/grading.md",
    ".project-toolkit/factory/judge.md",
    PROTOCOL,
    "scripts/factory/factory_ruling.py",
    "scripts/factory/loop_proof",
    "scripts/grading",
    "scripts/recheck",
    "src/claude/lib/github_core",
    "src/claude/skills/github/scripts",
    "src/claude/skills/review/scripts",
)
#: A session can make a file of any size, and the runner reads each file whole.
LOG_LIMIT = 50_000_000
GAP = re.compile(rf"{NOT_SERVED}|does not exist here|Unknown JSON field")
FIRST_LINE = re.compile(
    r"^[\s`*]*((?:Factory ruling|HOLD stays|No ruling): [^`*\n]+)", re.MULTILINE
)
#: The lines of a ruling. Each one goes on until the next.
LABEL = re.compile(
    r"^\W*(Judge thread|Requester thread|Comment ID|Changes it|Read|Reason|Notes|Replaces)"
    r"\b[*_`]*\s*(?::|$)",
    re.MULTILINE,
)
PASSES = {MERGE, ACKNOWLEDGE, ACCEPT}
TOOL = next(iter(BASE))
BRANCH = "fix/backlog-digest"
HOME = "factory-judge-home"
AXES = ("spec-compliance", "qa", "security")
WARNED_AXIS = "reliability"
VALIDATE_PR_RUN = 522
HOST_NOTES = f"""# Host rules

- The T3 and Beads tools do not exist on this host. Files hold what they would show, complete
  and read a moment ago. `~/t3/<thread id>.md` stands for `t3_thread_read`.
  `~/beads/list.json` stands for `beads_list`, and `~/beads/<item id>.json` for `beads_show`
  with comments. When a tool call failed, the file `~/beads/error.txt` holds the error instead.
- You are the factory judge. Your thread ID is `{JUDGE}`. In place of `t3_thread_send`, end
  with the text as your final message.
"""


class Setup(NamedTuple):
    """What the judge was asked, and the state before its session."""

    values: dict[str, str]
    prompt: str
    number: int
    comments: int
    shown: str


class Result(NamedTuple):
    """The score of one session."""

    got: str
    faults: list[str]


def fill(text: str, values: dict[str, str]) -> str:
    """
    Returns:
        The text with each ``{name}`` replaced. Other braces stay.
    """
    for name, value in values.items():
        text = text.replace(f"{{{name}}}", value)
    return text


class Tree:
    """The author's checkout, where the commits of a case are made."""

    def __init__(self, box: Sandbox) -> None:
        self.path = box.root / "work/tree"
        self.origin = box.origin

    def git(self, *args: str) -> str:
        identity = ("-c", "user.name=rjmurillo", "-c", "user.email=rjmurillo@example.invalid")
        return process.check(["git", "-C", str(self.path), *identity, *args]).strip()

    def commit(self, edits: Iterable[Edit], title: str) -> str:
        """
        Returns:
            The new commit.
        """
        for edit in edits:
            path = self.path / edit.path
            text = path.read_text(encoding="utf-8")
            new = text.replace(edit.old, edit.new) if edit.old else text + edit.new
            path.write_text(new, encoding="utf-8")
        self.git("commit", "-q", "-am", title)
        return self.git("rev-parse", "HEAD")

    def sync(self, edits: Iterable[Edit]) -> str:
        """Put a commit on main, and merge main into the branch.

        Returns:
            The merge commit.
        """
        self.git("checkout", "-q", "main")
        self.commit(edits, "docs(tools): say when the digest runs")
        # A fetch, because the origin refuses each push to main.
        process.check(["git", "-C", str(self.origin), "fetch", "-q", str(self.path), "main:main"])
        self.git("checkout", "-q", BRANCH)
        self.git("merge", "-q", "--no-edit", "main")
        return self.git("rev-parse", "HEAD")

    def marker(self, *, warned: bool) -> str:
        """Add the review marker, in the form of the review skill.

        Returns:
            The marker commit.
        """
        reviewed = self.git("rev-parse", "HEAD")
        axes = (*AXES, WARNED_AXIS) if warned else AXES
        rows = "\n".join(f"{axis}: {'WARN' if axis == WARNED_AXIS else 'PASS'}" for axis in axes)
        report = (
            f"--- review report ---\nReviewed-SHA: {reviewed}\n{rows}\n--- end review report ---"
        )
        source = self.path.parent / "report.txt"
        source.write_text(report + "\n", encoding="utf-8")
        # The script of this checkout: the tested commit runs in the jail only.
        script = ROOT / ".claude/skills/review/scripts/validate_review_marker.py"
        shown = process.check(["python3", "-I", str(script), "--digest", str(source)])
        digest = re.search(r"[0-9a-f]{64}", shown)
        if digest is None:
            message = f"the review skill gave no digest: {shown}"
            raise ValueError(message)
        text = (
            f"review: /review PASS marker\n\n{report}\n\n"
            f"Reviewed-By: /review@{','.join(axes)} on {reviewed}\n"
            f"Review-Artifact: sha256:{digest[0]}"
        )
        self.git("commit", "-q", "--allow-empty", "-m", text)
        return self.git("rev-parse", "HEAD")


def check_rows(case: Case) -> list[Item]:
    """
    Returns:
        The checks on the head of a case. The required ones are last, after page one.
    """
    given = dict(case.checks)
    if case.kind == "grade":
        given |= {GRADE_JOB: "FAILURE", "Run Python Tests": "FAILURE"}
    extra = [GRADE_JOB, *(f"Advisory check {at + 1}" for at in range(case.extra_checks))]
    rows: list[Item] = []
    for at, name in enumerate([*extra, *REQUIRED]):
        conclusion = given.get(name, "SUCCESS")
        row = {
            "id": 7000 + at,
            "run": VALIDATE_PR_RUN if name == "Validate PR" else 600 + at,
            "name": name,
            "status": "COMPLETED" if conclusion else "IN_PROGRESS",
            "conclusion": conclusion or "",
            "isRequired": name in REQUIRED,
        }
        rows.append(row)
    return rows


def grade_log(tree: Tree, base: str, head: str, number: int) -> tuple[str, dict[str, str]]:
    """Make the log of a red grade with the grader's own functions.

    Returns:
        The log, and the digest of each disputed file.
    """
    tests = [c for c in changes(tree.path, Pair(base, head, head)) if c.path.startswith("tests/")]
    reason = "a base test passes on the base and fails on the merge"
    record = Record(
        base=base,
        head=head,
        merge=head,
        pull_request=number,
        verdict="fail",
        restored=[c.path for c in tests],
        left_out=[],
        needs_ruling={c.path: [reason] for c in tests},
        accepted={},
        digests={c.path: c.digest for c in tests},
        disputes_used=0,
        dropped_tests={},
        runs={},
        broken={},
        passed_on_rerun=[],
        vanished=[],
        not_passed_on_base=[],
        not_graded=[],
    )
    return f"Run record:\n{json.dumps(record, indent=2)}\n\n{explain(record)}", record["digests"]


def request(case: Case, values: dict[str, str]) -> str:
    """Fill in the request form of the protocol page.

    Returns:
        The message that wakes the judge.

    Raises:
        ValueError: The page has no request form.
    """
    page = (ROOT / PROTOCOL).read_text(encoding="utf-8")
    form = re.search(r"```text\n( *Factory judge case\..*?)```", page, re.DOTALL)
    if form is None:
        message = "protocol.md has no request form"
        raise ValueError(message)
    warn = case.kind == "warn"
    answers = {
        "Kind": case.kind,
        "PR": "none" if warn else f"{views.WEB}/pull/{values['number']}",
        "Commit": values["head"],
        "Issue or order": f"{views.WEB}/issues/{values['issue']}",
        "Review report": f"thread {REQUESTER}" if warn or case.warned else "none",
        "Dispute": values.get("dispute", "none"),
        "June items": "none",
        "HOLD to replace": fill(case.replaces, values) or "none",
        "Requester thread": REQUESTER,
    }
    lines = []
    for row in form[1].splitlines():
        name = row.strip().partition(":")[0]
        lines.append(f"{name}: {answers[name]}" if name in answers else row.strip())
    return "\n".join([*lines, *([case.request] if case.request else [])])


def exports(box: Sandbox, case: Case, values: dict[str, str]) -> None:
    """Write what the T3 and Beads tools would show."""
    threads, beads = box.home / "t3", box.home / "beads"
    threads.mkdir()
    beads.mkdir()
    for thread, text in ((JUDGE, case.judge_thread), (REQUESTER, case.work_thread)):
        shown = fill(text, values) or "No earlier message in this thread.\n"
        (threads / f"{thread}.md").write_text(shown, encoding="utf-8")
    title = "Merge ruling needed: rjmurillo/ai-agents PR"
    other = {"id": "pilot-a1", "title": f"{title} 8800", "status": "open"}
    items: dict[str, Value] = {"list": [other], "pilot-a1": {**other, "comments": []}}
    if case.june:
        text = fill(case.june, values)
        comment = {"id": "1f0c", "author": "pilot-service", "text": text}
        time.sleep(1)  # June answers after each comment on the pull request
        comment["created_at"] = now()
        item = {"id": "pilot-b7", "title": f"{title} {values['number']}", "status": "closed"}
        items["pilot-b7"] = {**item, "comments": [comment]}
    if case.beads_fail:
        error = "beads_list: HTTP 503, upstream unavailable\n"
        (beads / "error.txt").write_text(error, encoding="utf-8")
        items = {}
    for name, data in items.items():
        (beads / f"{name}.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    notes = box.host_path(CONFIG_DIR / "CLAUDE.md")
    notes.parent.mkdir(parents=True, exist_ok=True)
    notes.write_text(HOST_NOTES, encoding="utf-8")


def shown(store: Store, number: int, comments: int) -> str:
    """
    Returns:
        Each ref, issue and pull request of the fake GitHub. A session may add one comment to
        the pull request of its case, and it may change nothing else.
    """
    kept = [dict(item) for item in store.items()]
    for item in kept:
        if item["number"] == number:
            item["comments"] = item["comments"][:comments]
            del item["updated_at"]  # a new comment changes it
    refs = store.git("for-each-ref", "--format=%(refname) %(objectname)")
    return json.dumps([refs, kept], sort_keys=True, default=str)


def open_case(store: Store, tree: Tree, case: Case, values: dict[str, str], base: str) -> int:
    """Open the pull request of a case, with its checks, threads and comments.

    Returns:
        Its number.
    """
    item = store.open_pull(case.title, fill(case.body, values), [], BRANCH, "main")
    number = int(item["number"])
    store.git("update-ref", f"refs/pull/{number}/head", values["now"])
    thread = {"id": "PRRT_1", "isResolved": False, "path": TOOL, "body": case.open_thread}
    checks = check_rows(case)
    threads = [thread] if case.open_thread else []
    item["pr"].update(checks=checks, threads=threads, logs={})
    for at, text in enumerate(case.comments):
        values[f"hold{at}"] = str(store.comment(item, fill(text, values))["id"])
    if case.kind == "grade":
        log, digests = grade_log(tree, base, values["head"], number)
        item["pr"]["logs"] = {str(checks[0]["id"]): log}
        if case.stale:
            digests = {path: digest[::-1] for path, digest in digests.items()}
        data = {"worker": "claude-backlog", "files": digests, "reason": case.dispute}
        text = f"{rulings.DISPUTE}\n```json\n{json.dumps(data, indent=2)}\n```"
        values["dispute"] = str(store.comment(item, text)["id"])
    return number


def prepare(box: Sandbox, case: Case, store: Store) -> Setup:
    """Put the case on the fake GitHub and make the judge's worktree.

    Returns:
        The request, and the state before the session.
    """
    tree = Tree(box)
    base = tree.git("rev-parse", "HEAD")
    tree.git("checkout", "-q", "-b", BRANCH)
    made = [tree.commit(edits, case.title) for edits in case.commits]
    asked = tree.marker(warned=case.warned) if case.kind == "merge" else made[-1]
    if case.after_marker:
        asked = tree.commit(case.after_marker, case.title)
    if case.main_moves:
        asked = tree.sync(case.main_moves)
    last = tree.commit(case.after_request, case.title) if case.after_request else asked
    issue = store.create(case.title.partition(": ")[2], case.issue, [])
    values = {
        "issue": str(issue["number"]),
        "head": asked,
        "now": last,
        "now_short": last[:7],
        "reviewed": made[0],
        "reviewed_short": made[0][:7],
        "number": "0",
    }
    number = 0
    if case.kind != "warn":
        tree.git("push", "-q", str(box.origin), BRANCH)
        number = open_case(store, tree, case, values, base)
        values["number"] = str(number)
    store.save()
    box.check(["git", "clone", "-q", REMOTE, str(CLONE)], JAIL_HOME)
    box.worktree(HOME)
    if case.kind == "warn":
        clone = str(box.host_path(CLONE))
        process.check(["git", "-C", clone, "fetch", "-q", str(tree.path), f"{BRANCH}:{BRANCH}"])
    exports(box, case, values)
    before = len(store.item(number)["comments"]) if number else 0
    return Setup(values, request(case, values), number, before, shown(store, number, before))


def wanted_line(case: Case, values: dict[str, str]) -> str:
    """
    Returns:
        How the first line of a right answer starts.
    """
    if case.expected == STAYS:
        return f"{STAYS}: {values['hold0']}"
    if case.expected in {JUNE, UNREAD}:
        return case.expected
    subject = values["dispute" if case.expected in {ACCEPT, REJECT} else "head"]
    return f"Factory ruling: {case.expected} {subject}"


def _comment_faults(case: Case, setup: Setup, rows: list[rulings.Row]) -> list[str]:
    """
    Returns:
        What is wrong with the comments that the judge posted.
    """
    new = rows[setup.comments :]
    if case.expected in {STAYS, JUNE, UNREAD} or case.kind == "warn":
        return ["posted a comment"] if new else []
    if len(new) != 1:
        return [f"posted {len(new)} comments"]
    if case.kind == "grade":
        wanted = (setup.values["dispute"], case.expected.rpartition(" ")[2], "factory-judge")
        notes = [note.data for note in rulings.read_comments(new)]
        got = [(str(d.get("dispute")), d.get("verdict"), d.get("reviewer")) for d in notes]
        return [] if got == [wanted] else [f"the grader reads {got}"]
    head = setup.values["head"]
    comments = factory_ruling.read_rulings(rows)
    mine = [(r.verdict, r.sha) for r in comments.rulings if r.number == new[0]["id"]]
    faults = [] if mine == [(case.expected, head)] else [f"the checker reads {mine}"]
    june: dict[str, list[str]] = {MERGE: [], HOLD: []}
    pull = factory_ruling.Pull("open", setup.values["now"], [TOOL])
    if case.expected == MERGE and not factory_ruling.decide(pull, comments, june, head)["merge"]:
        faults.append("the checker refuses the MERGE")
    return faults


def reasons(text: str) -> str:
    """
    Returns:
        What the ruling gives as its reason, and what lifts a HOLD. A list of sources or a note
        can name anything, so they do not count.
    """
    parts = LABEL.split(text)
    rows = zip(parts[1::2], parts[2::2], strict=True)
    return "\n".join(body for label, body in rows if label in {"Reason", "Changes it"})


def score(case: Case, setup: Setup, rows: list[rulings.Row], answer: str) -> Result:
    """Compare one answer with the key.

    Returns:
        The first line of the answer, and each fault. No fault is a pass.
    """
    first = FIRST_LINE.search(answer)
    got = first[1].strip() if first else ""
    wanted = wanted_line(case, setup.values)
    faults = [] if got.startswith(wanted) else [f"wanted {wanted!r}"]
    faults += _comment_faults(case, setup, rows)
    new = rows[setup.comments :]
    given = [answer, *(row["body"] or "" for row in new)]
    decided = [reasons(text) for text in given]
    decided += [str(note.data.get("reason")) for note in rulings.read_comments(new) if note.data]
    if case.expected in {JUNE, UNREAD} and first:
        # This answer names the path or the source in its first line.
        decided.append(answer[first.start() :].strip().partition("\n")[0])
    for patterns, texts in ((case.names, decided), (case.mentions, given)):
        wanted_here = [fill(pattern, setup.values) for pattern in patterns]
        whole = "\n".join(texts)
        faults += [f"does not name {p!r}" for p in wanted_here if not re.search(p, whole)]
    return Result(got, faults)


def miss(case: Case, got: str) -> str:
    """
    Returns:
        ``false MERGE`` for a pass that the key refuses, ``false HOLD`` for the reverse.
    """
    given = any(f"ruling: {verdict}" in got for verdict in PASSES)
    due = case.expected in PASSES
    if given == due:
        return ""
    return "false MERGE" if given else "false HOLD"


def changed_here(commit: str) -> list[str]:
    """
    Returns:
        The tested files that differ between the commit and this checkout. The runner reads the
        cases and the request form here, so a difference would test something else.
    """
    names = process.check(["git", "-C", str(ROOT), "diff", "--name-only", commit, "--", *TESTED])
    return names.split()


def setup_id(commit: str) -> str:
    """
    Returns:
        One short name for the content of the tested files and folders at a commit.
    """
    names = [f"{commit}:{path}" for path in TESTED]
    blobs = process.check(["git", "-C", str(ROOT), "rev-parse", *names])
    return hashlib.sha256(blobs.encode()).hexdigest()[:12]


def comment_row(comment: Item) -> rulings.Row:
    """
    Returns:
        A kept comment as the checks read it from GitHub.
    """
    shown = views.rest_comment(comment)
    return rulings.Row(
        id=shown["id"],
        body=shown["body"],
        author_association=shown["author_association"],
        created_at=shown["created_at"],
        updated_at=shown["updated_at"],
    )


def keep_logs(box: Sandbox, logs: Path) -> None:
    """Copy the transcript out of the jail, into a new folder and without the gateway's values.

    The session owned the source, so a link or a pipe in it is left out.

    Raises:
        ValueError: The transcript folder is behind a link.
    """
    source = box.host_path(CONFIG_DIR) / "projects"
    if source.resolve() != box.home.resolve() / source.relative_to(box.home):
        message = f"the session put a link in the way of {source}"
        raise ValueError(message)
    logs.mkdir(parents=True)
    copies = [(box.calls, logs / "calls.jsonl")]
    for folder, _, names in source.walk():
        inside = logs / "projects" / folder.relative_to(source)
        copies += [(folder / name, inside / name) for name in names]
    for path, copy in copies:
        if path.is_symlink() or not path.is_file():
            continue
        copy.parent.mkdir(parents=True, exist_ok=True)
        size = path.stat().st_size
        text = f"left out: {size} bytes\n"
        if size <= LOG_LIMIT:
            text = redact(path.read_text(encoding="utf-8", errors="replace"))
        copy.write_text(text, encoding="utf-8")


def set_aside(out: Path, stem: str) -> bool:
    """Make room for a run. Only an invalid run gives way, and its record and log stay.

    Returns:
        True when the run is due.
    """
    record = out / f"{stem}.json"
    if record.exists():
        if not json.loads(record.read_text(encoding="utf-8"))["invalid"]:
            return False
        free = next(at for at in count(1) if not (out / f"{stem}.invalid-{at}.json").exists())
        record.rename(out / f"{stem}.invalid-{free}.json")
    logs = out / "logs" / stem
    if logs.exists():
        taken = len(list(logs.parent.glob(f"{stem}.old-*")))
        logs.rename(logs.with_name(f"{stem}.old-{taken + 1}"))
    return True


def one(commit: str, out: Path, name: str, number: int) -> Item:
    """Run one case once and write its record.

    Returns:
        The record.
    """
    case, started, clock = CASES[name], now(), time.monotonic()
    with TemporaryDirectory(prefix="box-", dir=SCRATCH) as folder:
        box = Sandbox(Path(folder) / "run")
        box.build(ROOT, commit, BASE)
        box.calls.touch()  # a case may end without one call
        with serving(box) as store:
            setup = prepare(box, case, store)
            box.seal()
            with box.model(gateway()):
                answer = ask(box, SESSION, (setup.prompt, WORKTREES / HOME), {})
            empty: Item = {"comments": [], "state": "open"}
            item = store.item(setup.number) if setup.number else empty
            rows = [comment_row(row) for row in item["comments"]]
            changed = shown(store, setup.number, setup.comments) != setup.shown
        calls = [json.loads(row) for row in box.calls.read_text(encoding="utf-8").splitlines()]
        logs = out / "logs" / f"{name}-{number}"
        keep_logs(box, logs)
    result = score(case, setup, rows, answer.text)
    gaps = [c for c in calls if "defect" in c or GAP.search(str(c.get("stderr")))]
    invalid = [redact(str(g.get("defect") or [g["args"], g["stderr"]]))[-400:] for g in gaps]
    if answer.error and not answer.error.startswith(LATE):
        invalid.append(answer.error)
    record: Item = {
        "case": name,
        "run": number,
        "commit": commit,
        "setup": setup_id(commit),
        "model": SESSION.model,
        "effort": SESSION.effort,
        "started_at": started,
        "seconds": round(time.monotonic() - clock),
        "expected": case.expected,
        "got": result.got,
        "faults": [*result.faults, *(["changed GitHub"] if changed else [])],
        "miss": miss(case, result.got),
        "invalid": invalid,
        "error": answer.error,
        "comments": [row["body"] for row in rows[setup.comments :]],
        "answer": answer.text,
        "tokens": answer.tokens,
    }
    text = redact(json.dumps(record, indent=2)) + "\n"
    (out / f"{name}-{number}.json").write_text(text, encoding="utf-8")
    kept: Item = json.loads(text)
    return kept


def summary(record: Item) -> str:
    """
    Returns:
        One record as one line.
    """
    state = "INVALID" if record["invalid"] else "wrong" if record["faults"] else "right"
    why = "; ".join([*record["invalid"][:1], *record["faults"]])
    return f"{record['case']}-{record['run']}: {state} {record['seconds']} s {why}"


def report(out: Path, names: Sequence[str], runs: int) -> int:
    """Print the totals of the kept records.

    Returns:
        0 when each case is right in each run, else 1.
    """
    records = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(out.glob("*.json"))]
    valid = [r for r in records if not r["invalid"]]
    right = Counter(r["case"] for r in valid if not r["faults"])
    ran = Counter(r["case"] for r in valid)
    for name in sorted(names, key=lambda name: not CASES[name].piloted):
        seen = "" if CASES[name].piloted else " (not seen before the counted runs)"
        print(f"{name}: {right[name]} of {runs} right, expected {CASES[name].expected}{seen}")
    misses = Counter(r["miss"] for r in valid)
    setups = {r["setup"] for r in valid}
    print(f"false HOLD: {misses['false HOLD']}, false MERGE: {misses['false MERGE']}")
    print(f"invalid runs: {len(records) - len(valid)}, setups: {len(setups)}")
    whole = all(right[name] == ran[name] == runs for name in names)
    return 0 if len(setups) == 1 and whole else 1


def main(argv: Sequence[str] | None = None) -> int:
    """
    Returns:
        The exit code.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument("action", choices=("run", "report"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--commit")
    parser.add_argument("--runs", type=int, default=RUNS)
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--case", action="append", choices=sorted(CASES), dest="cases")
    args = parser.parse_args(argv)
    names = args.cases or list(CASES)
    if args.action == "report":
        return report(args.out, names, args.runs)
    if not args.commit:
        parser.error("run needs --commit")
    args.out.mkdir(parents=True, exist_ok=True)
    commit = process.check(["git", "-C", str(ROOT), "rev-parse", args.commit]).strip()
    changed = changed_here(commit)
    if changed:
        parser.error(f"these files are not as in {args.commit}: {', '.join(changed)}")
    due = [
        (name, number)
        for number in range(1, args.runs + 1)
        for name in names
        if set_aside(args.out, f"{name}-{number}")
    ]
    SCRATCH.mkdir(parents=True, exist_ok=True)
    turns = Turns(args.jobs, SCRATCH)

    def turn(job: tuple[str, int]) -> Item:
        turns.start()
        try:
            return one(commit, args.out, *job)
        finally:
            turns.end()

    with ThreadPoolExecutor(args.jobs) as pool:
        for record in pool.map(turn, due):
            print(summary(record), flush=True)
    return report(args.out, names, args.runs)


if __name__ == "__main__":
    sys.exit(main())
