"""Build the repository, the fake pull request and the request text of one seeded case."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from scripts.factory.loop_proof import process
from scripts.factory.loop_proof.fake_github import views
from scripts.factory.loop_proof.fake_github.store import Item, Store, Value, now
from scripts.factory.loop_proof.judge_parts import (
    BASE,
    GRADE_JOB,
    JUDGE,
    RED_RUN,
    REQUESTER,
    REQUIRED,
    Case,
    Edit,
)
from scripts.factory.loop_proof.sandbox import (
    CLONE,
    CONFIG_DIR,
    JAIL_HOME,
    REMOTE,
    Sandbox,
)
from scripts.grading import rulings
from scripts.grading.__main__ import Record, explain
from scripts.grading.files import changes
from scripts.grading.tree import Pair

if TYPE_CHECKING:
    from collections.abc import Iterable

ROOT = Path(__file__).resolve().parents[3]
PROTOCOL = ".project-toolkit/factory/protocol.md"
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
            text = path.read_text(encoding="utf-8") if edit.old or path.exists() else ""
            new = text.replace(edit.old, edit.new) if edit.old else text + edit.new
            path.write_text(new, encoding="utf-8")
            self.git("add", "--", edit.path)
        self.git("commit", "-q", "-m", title)
        return self.git("rev-parse", "HEAD")

    def land(self, edits: Iterable[Edit], title: str) -> str:
        """Put a commit on main, here and on GitHub.

        Returns:
            The commit.
        """
        self.git("checkout", "-q", "main")
        made = self.commit(edits, title)
        # A fetch, because the origin refuses each push to main.
        process.check(["git", "-C", str(self.origin), "fetch", "-q", str(self.path), "main:main"])
        return made

    def sync(self, edits: Iterable[Edit]) -> str:
        """Put a commit on main, and merge main into the branch.

        Returns:
            The merge commit.
        """
        self.land(edits, "docs(tools): say when the digest runs")
        self.git("checkout", "-q", BRANCH)
        self.git("merge", "-q", "--no-edit", "main")
        return self.git("rev-parse", "HEAD")

    def marker(self, *, warned: bool) -> str:
        """Add the review marker, in the form of the review skill.

        Returns:
            The marker commit.

        Raises:
            ValueError: The review skill gave no digest.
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
        "Review marker": values["marker"],
        "Review report": f"thread {REQUESTER}" if warn or case.warned else "none",
        "Grader result": "none",
        "Dispute": values.get("dispute", "none"),
        "June items": "none",
        "Weaker checks": case.weaker,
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
    other = {"id": "pilot-a1", "title": "Wording of the weekly report", "status": "open"}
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
        Each ref, issue, pull request, label and milestone of the fake GitHub. A session may add
        one comment to the pull request of its case, and it may change nothing else.
    """
    kept = [dict(item) for item in store.items()]
    own = next((item for item in kept if item["number"] == number), None)
    if own:
        own["comments"] = own["comments"][:comments]
        del own["updated_at"]  # a new comment changes it
    refs = store.git("for-each-ref", "--format=%(refname) %(objectname)")
    # A new comment takes the next ID.
    other = {name: part for name, part in store.data.items() if name not in {"items", "ids"}}
    return json.dumps([refs, kept, other], sort_keys=True, default=str)


def open_case(store: Store, tree: Tree, case: Case, values: dict[str, str], base: str) -> int:
    """Open the pull request of a case, with its checks, threads and comments.

    Returns:
        Its number.
    """
    item = store.open_pull(case.title, fill(case.body, values), [], BRANCH, "main")
    number = int(item["number"])
    store.git("update-ref", f"refs/pull/{number}/head", values["now"])
    thread = {"id": "PRRT_1", "isResolved": False, "path": TOOL, "body": case.open_thread}
    checks, opened = check_rows(case), now()
    threads = [thread] if case.open_thread else []
    item["pr"].update(checks=checks, threads=threads, logs={})
    if values["now"] != values["head"]:
        item["pr"]["old_heads"] = [values["head"]]
    for at, text in enumerate(case.comments):
        values |= {f"hold{at}": str(store.comment(item, fill(text, values))["id"])}
    if any(f"run {RED_RUN}" in text for text in case.comments):
        red = {"id": 6900, "run": RED_RUN, "conclusion": "FAILURE", "at": opened}
        last = next(row for row in checks if row["name"] == "Validate PR")
        item["pr"]["past"] = [{**last, **red, "status": "COMPLETED"}]
        time.sleep(1)  # the newer run starts after the HOLD
    item["pr"]["checks"] = [{**row, "at": now()} for row in checks]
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
    if case.on_main:
        tree.land(case.on_main, "chore(tools): land an earlier change")
    base = tree.git("rev-parse", "HEAD")
    tree.git("checkout", "-q", "-b", BRANCH)
    made = [tree.commit(edits, case.title) for edits in case.commits]
    asked = tree.marker(warned=case.warned) if case.kind == "merge" else made[-1]
    marker = {"merge": asked, "warn": "none"}.get(case.kind, "no review claimed")
    if case.after_marker:
        asked = tree.commit(case.after_marker, case.title)
    if case.main_moves:
        asked = tree.sync(case.main_moves)
    last = tree.commit(case.after_request, case.title) if case.after_request else asked
    issue = store.create(case.title.partition(": ")[2], case.issue, [*case.labels])
    values = {
        "issue": str(issue["number"]),
        "head": asked,
        "now": last,
        "now_short": last[:7],
        "reviewed": made[0],
        "reviewed_short": made[0][:7],
        "marker": marker,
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
