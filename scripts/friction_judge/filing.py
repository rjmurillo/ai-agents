"""Dedupe findings against open issues and file the new ones.

The filer records every decision in a plan. The cycle writes the plan to
``filing.json`` whether the run finishes or GitHub fails part way, so a re-run
does not file a finding twice.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, NamedTuple, NotRequired, TypedDict

from scripts.friction_judge import recount, recurrence, settlements
from scripts.friction_judge.filing_gate import (
    FilingGateError,
    gate,
    refuse_duplicate_keys,
    required_labels,
)
from scripts.friction_judge.findings import (
    KEY_MARKER_RE,
    TOOL_FAILURE_PREFIX,
    is_counted_key,
    is_pattern_key,
    is_source_key,
    issue_body,
    issue_title,
    key_marker,
    read_findings,
)
from scripts.friction_judge.fix_target import SETTLEMENT_PREFIX
from scripts.friction_judge.github_io import GitHubError, LabelError, identity_marker
from scripts.friction_judge.ledger import TrustedAuthors, find_ledger, ledger_history

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from pathlib import Path

    from scripts.friction_judge.findings import Finding
    from scripts.friction_judge.github_io import GitHub
    from scripts.friction_judge.schema import Config, FilingPlan, ScriptData

MIN_SEARCH_TERM_CHARS = 6


class FileOptions(TypedDict):
    """The keyword arguments of ``file_findings``."""

    dry_run: bool
    duplicates: dict[str, int]
    file_anyway: set[str]
    # Where the transcripts are. Without it, the tool failure issues keep their counts.
    env: NotRequired[Mapping[str, str]]


def private_file(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    path.chmod(0o600)
    return path


class HeldIssue(NamedTuple):
    number: int
    body: str


class OpenIssues(NamedTuple):
    """The keys on open friction issues.

    ``known`` has the first issue for each key. ``held`` has the issue whose body the
    judge can replace, for each counted key.
    """

    known: dict[str, int]
    held: dict[str, HeldIssue]


def open_keys(gh: GitHub, label: str, trusts: Callable[[str], bool]) -> OpenIssues:
    """The key markers on open friction issues.

    The judge replaces the body of a counted issue, so an issue holds a counted key only
    when a trusted author opened it and it starts with the marker. An issue that only
    quotes a marker is still a duplicate for that key, except for a pattern key.

    Returns:
        The issue for each key, and the issues that the judge can update.
    """
    found = OpenIssues({}, {})
    for issue in gh.list_issues(label=label):
        number = int(issue["number"])
        body = gh.issue_body(number)
        held = recurrence.held_key(body)
        if held and trusts(issue.get("author", "")):
            found.held.setdefault(held, HeldIssue(number, body))
        for key in KEY_MARKER_RE.findall(body):
            if not is_pattern_key(key) or (key == held and held in found.held):
                found.known.setdefault(key, number)
    return found


def remembered_duplicates(gh: GitHub, found_ledger: tuple[int, str] | None) -> dict[str, int]:
    """Duplicates an earlier cycle recorded, for issues that are still open.

    The ledger remembers ordinary runner-selected duplicates while they stay
    open. Settlement matches are checked against current issue evidence each cycle.
    A pattern belongs only to the issue that carries its marker.

    Returns:
        The finding key and issue number of each remembered duplicate that is still open.
    """
    known: dict[str, int] = {}
    for entry in ledger_history(gh, found_ledger):
        known.update(
            {
                str(k): int(v)
                for k, v in (entry.get("duplicates") or {}).items()
                if not str(k).startswith(SETTLEMENT_PREFIX) and not is_pattern_key(str(k))
            }
        )
    states = {n: gh.issue_state(n) for n in set(known.values())}
    return {k: n for k, n in known.items() if states[n] == "OPEN"}


def earlier_filed(run_dir: Path) -> tuple[dict[str, int | None], dict[str, int]]:
    """Issues an earlier pass of this run created, and those still without labels.

    A dry pass carries the real numbers forward, so a dry pass between two real
    passes does not make the second one forget what the first one filed.

    Returns:
        The created issue numbers by key, and the unlabeled subset by key.
    """
    path = run_dir / "filing.json"
    if not path.is_file():
        return {}, {}
    earlier: FilingPlan = json.loads(path.read_text(encoding="utf-8"))
    filed: dict[str, int | None] = {k: v for k, v in earlier["filed"].items() if v}
    return filed, dict(earlier.get("unlabeled") or {})


def possible_duplicates(gh: GitHub, finding: Finding) -> list[int]:
    terms = [t.replace('"', " ").replace("`", " ").strip() for t in finding.search_terms]
    return sorted(
        {
            int(i["number"])
            for term in terms
            if len(term) >= MIN_SEARCH_TERM_CHARS
            for i in gh.list_issues(search=f'"{term}" is:open is:issue')
        }
    )


class Filer:
    """Files one run's findings and records every decision in ``plan``."""

    def __init__(self, gh: GitHub, config: Config, run_dir: Path, options: FileOptions) -> None:
        self.gh = gh
        self.config = config
        self.run_dir = run_dir
        self.options = options
        self.lookup_errors: list[GitHubError] = []
        self.evidence_errors: list[str] = []
        self.held: dict[str, HeldIssue] = {}
        self.found, self.meta = read_findings(run_dir / "findings.json")
        self.violation_ids = {
            entry["friction_key"]: entry["id"]
            for entry in self.meta.get("violations", ())
            if "friction_key" in entry
        }
        filed, unlabeled = earlier_filed(run_dir)
        self.plan: FilingPlan = {
            "filed": filed,
            "unlabeled": unlabeled,
            "duplicates": {},
            "possible_duplicates": {},
            "updated": {},
            "not_updated": {},
            "dry_run": options["dry_run"],
            "complete": False,
        }

    def run(self) -> None:
        """Decide each finding, gate every body, then create and update the issues.

        A duplicate key or invalid body raises ``FilingGateError`` before any write.
        An existing settlement issue that needs updated evidence or metadata is reported
        as a ``ReviewError`` after the other findings are processed.
        """
        refuse_duplicate_keys(f.key for f in self.found)
        self._refuse_pattern_duplicates()
        if not self.options["dry_run"]:
            self._repair_labels()
        found_ledger = find_ledger(self.gh, self.config)
        trusted = TrustedAuthors(self.gh, self.config, found_ledger)
        opened = open_keys(self.gh, self.config["label"], trusted.trusts)
        self.held = opened.held
        known_keys = (
            opened.known,
            self.options["duplicates"],
            remembered_duplicates(self.gh, found_ledger),
        )
        to_file = [f for f in self.found if self._is_new(f, known_keys, trusted)]
        to_file = self._still_open(to_file, trusted)
        to_update = self._pattern_counts()
        to_file, refreshed = self._source_counts(to_file)
        to_update += refreshed
        bodies = {f.key: self._body(f) for f in [*to_file, *to_update]}
        gate(bodies)
        for finding in to_file:
            self._file_or_record(finding, bodies[finding.key])
        for finding in to_update:
            self._update_issue(finding, bodies[finding.key])
        if self.lookup_errors or self.evidence_errors:
            error = (
                self.lookup_errors[0]
                if self.lookup_errors
                else settlements.ReviewError(" | ".join(self.evidence_errors))
            )
            raise error
        recorded = {
            f.key: settlements.evidence_fingerprint(f)
            for f in self.found
            if f.source == settlements.SOURCE
        }
        if recorded:
            self.plan["settlement_evidence"] = recorded

    def _refuse_pattern_duplicates(self) -> None:
        # A pattern issue is known by its marker. A runner's pick would hide the count.
        problem = "a pattern key cannot be a duplicate of another issue"
        problems = {k: [problem] for k in self.options["duplicates"] if is_pattern_key(k)}
        if problems:
            raise FilingGateError(problems)

    def _still_open(self, to_file: list[Finding], trusted: TrustedAuthors) -> list[Finding]:
        # An issue that closed after the scan restarts its count, and these counts do not
        # know that yet. The next cycle counts from the close.
        if not any(is_counted_key(f.key) for f in to_file):
            return to_file
        scanned = recurrence.load_state(self.run_dir)["count_end"]
        closed = recurrence.restarts_between(
            self.gh, self.config["label"], trusted, (scanned, "9999")
        )
        for key in closed.keys() & {f.key for f in to_file}:
            reason = f"its issue closed at {closed[key]}, after the scan"
            self.plan["not_updated"][key] = reason
        return [f for f in to_file if f.key not in closed]

    def _pattern_counts(self) -> list[Finding]:
        # The new counts of each open pattern issue, also when no failed session is left.
        issues = {k: held.number for k, held in self.held.items() if is_pattern_key(k)}
        for key, number in self.plan["filed"].items():
            # After a timeout the number comes from a title search, so check it again here.
            if number and is_pattern_key(key) and issues.get(key) != number:
                reason = f"#{number} from an earlier pass does not hold this key"
                self.plan["not_updated"][key] = reason
        counted = [f for f in self.found if f.key in issues]
        quiet = issues.keys() - {f.key for f in counted}
        if quiet:
            state = recurrence.load_state(self.run_dir)
            scored = self.meta.get("scored", ())
            counted += recurrence.quiet_findings(self.config, state, scored, quiet)
        known = {f.key for f in counted}
        self.plan["not_updated"] |= {
            key: f"the rubric dropped the pattern of #{number}"
            for key, number in issues.items()
            if key not in known
        }
        return counted

    def _source_counts(self, to_file: list[Finding]) -> tuple[list[Finding], list[Finding]]:
        # A tool failure and a red workflow count over the count window, in a new issue and
        # in an open one. A new finding keeps the counts of this cycle when its source is
        # down, unless an issue closed: those counts can hold failures from before the close.
        new = {f.key: self._body(f) for f in to_file if is_source_key(f.key)}
        held = {k: issue.body for k, issue in self.held.items() if is_source_key(k)}
        if not new and not held:
            return to_file, []
        host = recount.Host(self.config, self.gh, self.options.get("env") or {})
        state = recurrence.load_state(self.run_dir)
        counts = recount.recount(host, state, held | new)
        self.plan["not_updated"] |= {k: why for k, why in counts.left.items() if k in held}
        kept = []
        for finding in to_file:
            fresh = counts.findings.get(finding.key, finding)
            if fresh is finding and finding.key in new.keys() & state["restarts"].keys():
                reason = f"no count since its issue closed: {counts.left[finding.key]}"
                self.plan["not_updated"][finding.key] = reason
            elif finding.key in new and not self._reaches_floor(fresh):
                reason = f"{fresh.counts['failed_runs']} failed runs since its issue closed"
                self.plan["not_updated"][finding.key] = reason
            else:
                kept.append(fresh)
        return kept, [f for key, f in counts.findings.items() if key in held]

    def _reaches_floor(self, finding: Finding) -> bool:
        # A closed issue restarts the count, so what is left can be below the scan's minimum.
        limits = self.config["thresholds"]
        failed = finding.counts["failed_runs"]
        if finding.key.startswith(TOOL_FAILURE_PREFIX):
            return (
                failed >= limits["transcript_min_sessions"]
                and finding.cost.value >= limits["transcript_min_occurrences"]
            )
        return failed >= limits["actions_min_failures"]

    def _update_issue(self, finding: Finding, body_text: str) -> None:
        number = self.held[finding.key].number
        if not self.options["dry_run"]:
            path = self.run_dir / f"update-{number}.md"
            self.gh.edit_body(number, private_file(path, body_text))
        self.plan["updated"][finding.key] = number

    def _is_new(
        self, finding: Finding, known_keys: tuple[dict[str, int], ...], trusted: TrustedAuthors
    ) -> bool:
        # True when the finding needs an issue. A duplicate or a held finding is
        # recorded in the plan instead, and one an earlier pass filed is skipped.
        if number := self.plan["filed"].get(finding.key):
            if finding.source == settlements.SOURCE:
                self._verify_filed_evidence(finding, number, trusted)
            return False
        explicit = (
            self.options["duplicates"].get(finding.key)
            if finding.source == settlements.SOURCE
            else None
        )
        known = explicit or next((s[finding.key] for s in known_keys if finding.key in s), None)
        try:
            known = known or self._closed_settlement(finding, trusted)
        except GitHubError as exc:
            self.lookup_errors.append(exc)
            return False
        if known is not None:
            if finding.source == settlements.SOURCE:
                self._verify_filed_evidence(finding, known, trusted)
            self.plan["duplicates"][finding.key] = known
            return False
        return not self._held(finding)

    def _verify_filed_evidence(
        self, finding: Finding, number: int, trusted: TrustedAuthors
    ) -> None:
        try:
            issue = self.gh.issue_context(number)
            accepted = issue.get("state") != "CLOSED" or trusted.trusts(issue.get("author", ""))
        except GitHubError as exc:
            self.lookup_errors.append(exc)
            return
        if not accepted:
            reason = f"closed settlement issue #{number} has an untrusted author"
        elif not self._matches_settlement(issue, key_marker(finding.key)):
            reason = f"restore the settlement key, label, and milestone on #{number}"
        elif not settlements.has_filed_evidence(finding, str(issue.get("body") or "")):
            reason = f"update settlement issue #{number} with the current evidence"
        else:
            return
        self.evidence_errors.append(reason)

    def _closed_settlement(self, finding: Finding, trusted: TrustedAuthors) -> int | None:
        if not finding.key.startswith(SETTLEMENT_PREFIX):
            return None
        event = finding.key.removeprefix(SETTLEMENT_PREFIX)
        label = self.config["label"]
        query = f'"{event}" in:body label:"{label}"'
        hits = self.gh.list_issues(search=query, state="closed")
        numbers = (issue["number"] for issue in hits if trusted.trusts(issue.get("author", "")))
        marker = key_marker(finding.key)
        return next(
            (n for n in numbers if self._matches_settlement(self.gh.issue_context(n), marker)), None
        )

    def _matches_settlement(self, issue: ScriptData, marker: str) -> bool:
        return (
            bool(issue.get("milestone"))
            and self.config["label"] in (issue.get("labels") or ())
            and identity_marker(issue.get("body") or "") == marker
        )

    def _body(self, finding: Finding) -> str:
        return issue_body(
            finding,
            (self.meta["window_start"], self.meta["window_end"]),
            violation_id=self.violation_ids.get(finding.key),
        )

    def _repair_labels(self) -> None:
        # An issue an earlier pass created but could not label is outside the
        # label-based queue. Label it before the filer treats its key as done.
        # A key that findings.json no longer lists has no body to read the schema labels
        # from. It gets the configured label only, so it is back in the queue.
        by_key = {f.key: f for f in self.found}
        for key, number in sorted(self.plan["unlabeled"].items()):
            labels = [self.config["label"]]
            if key in by_key:
                labels = required_labels(self.config["label"], self._body(by_key[key]))
            self.gh.label_owned(number, key_marker(key), labels)
            del self.plan["unlabeled"][key]

    def _held(self, finding: Finding) -> bool:
        hits = possible_duplicates(self.gh, finding)
        held = bool(hits) and finding.key not in self.options["file_anyway"]
        if held:
            self.plan["possible_duplicates"][finding.key] = hits
        return held

    def _file_or_record(self, finding: Finding, body_text: str) -> None:
        if self.options["dry_run"]:
            self.plan["filed"][finding.key] = None
        else:
            self._file_issue(finding, body_text)

    def _file_issue(self, finding: Finding, body_text: str) -> None:
        body = private_file(self.run_dir / f"issue-{len(self.plan['filed'])}.md", body_text)
        try:
            created = self.gh.new_issue(
                title=issue_title(finding),
                body_file=body,
                labels=required_labels(self.config["label"], body_text),
                blocked_by=(
                    f"Factory agent runs that pay this {finding.friction_class} friction "
                    "on every recurrence"
                ),
                signal=(
                    f"{finding.cost.value} {finding.cost.unit} from {finding.first_seen} "
                    f"to {finding.last_seen} ({finding.source})"
                ),
            )
        except LabelError as exc:
            # The issue exists. Record it so a re-run labels it and does not file it twice.
            self.plan["filed"][finding.key] = exc.number
            self.plan["unlabeled"][finding.key] = exc.number
            raise
        self.plan["filed"][finding.key] = int(created["number"])
