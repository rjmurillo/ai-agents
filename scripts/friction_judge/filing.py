"""Dedupe findings against open issues and file the new ones.

The filer records every decision in a plan. The cycle writes the plan to
``filing.json`` whether the run finishes or GitHub fails part way, so a re-run
does not file a finding twice.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, TypedDict

from scripts.friction_judge import settlements
from scripts.friction_judge.filing_gate import gate, refuse_duplicate_keys, required_labels
from scripts.friction_judge.findings import (
    KEY_MARKER_RE,
    issue_body,
    issue_title,
    key_marker,
    read_findings,
)
from scripts.friction_judge.fix_target import SETTLEMENT_PREFIX
from scripts.friction_judge.github_io import GitHubError, LabelError, identity_marker
from scripts.friction_judge.ledger import find_ledger, ledger_history

if TYPE_CHECKING:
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


def private_file(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    path.chmod(0o600)
    return path


def open_keys(gh: GitHub, label: str) -> dict[str, int]:
    keys: dict[str, int] = {}
    for issue in gh.list_issues(label=label):
        for key in KEY_MARKER_RE.findall(gh.issue_body(int(issue["number"]))):
            keys.setdefault(key, int(issue["number"]))
    return keys


def remembered_duplicates(gh: GitHub, found_ledger: tuple[int, str] | None) -> dict[str, int]:
    """Duplicates an earlier cycle recorded, for issues that are still open.

    The ledger remembers ordinary runner-selected duplicates while they stay
    open. Settlement matches are checked against current issue evidence each cycle.

    Returns:
        The finding key and issue number of each remembered duplicate that is still open.
    """
    known: dict[str, int] = {}
    for entry in ledger_history(gh, found_ledger):
        known.update(
            {
                str(k): int(v)
                for k, v in (entry.get("duplicates") or {}).items()
                if not str(k).startswith(SETTLEMENT_PREFIX)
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
        self.archived_authors: dict[str, bool] = {}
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
            "dry_run": options["dry_run"],
            "complete": False,
        }

    def run(self) -> None:
        """Decide each finding, gate every body to be filed, then create the issues.

        A duplicate key or invalid body raises ``FilingGateError`` before issue creation.
        An existing settlement issue that needs updated evidence or metadata is reported
        as a ``ReviewError`` after the other findings are processed.
        """
        refuse_duplicate_keys(f.key for f in self.found)
        if not self.options["dry_run"]:
            self._repair_labels()
        found_ledger = find_ledger(self.gh, self.config)
        author = (found_ledger[1] if found_ledger else "") or self.config["repo"]["owner"]
        known_keys = (
            open_keys(self.gh, self.config["label"]),
            self.options["duplicates"],
            remembered_duplicates(self.gh, found_ledger),
        )
        to_file = [f for f in self.found if self._is_new(f, known_keys, author)]
        bodies = {f.key: self._body(f) for f in to_file}
        gate(bodies)
        for finding in to_file:
            self._file_or_record(finding, bodies[finding.key])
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

    def _is_new(
        self, finding: Finding, known_keys: tuple[dict[str, int], ...], author: str
    ) -> bool:
        # True when the finding needs an issue. A duplicate or a held finding is
        # recorded in the plan instead, and one an earlier pass filed is skipped.
        if number := self.plan["filed"].get(finding.key):
            if finding.source == settlements.SOURCE:
                self._verify_filed_evidence(finding, number, author)
            return False
        explicit = (
            self.options["duplicates"].get(finding.key)
            if finding.source == settlements.SOURCE
            else None
        )
        known = explicit or next((s[finding.key] for s in known_keys if finding.key in s), None)
        try:
            known = known or self._closed_settlement(finding, author)
        except GitHubError as exc:
            self.lookup_errors.append(exc)
            return False
        if known is not None:
            if finding.source == settlements.SOURCE:
                self._verify_filed_evidence(finding, known, author)
            self.plan["duplicates"][finding.key] = known
            return False
        return not self._held(finding)

    def _verify_filed_evidence(self, finding: Finding, number: int, author: str) -> None:
        try:
            issue = self.gh.issue_context(number)
            trusted = issue.get("state") != "CLOSED" or self._trusted_filer(
                issue.get("author", ""), author
            )
        except GitHubError as exc:
            self.lookup_errors.append(exc)
            return
        if not trusted:
            self.evidence_errors.append(
                f"closed settlement issue #{number} has an untrusted author"
            )
        elif not self._matches_settlement(issue, key_marker(finding.key)):
            self.evidence_errors.append(
                f"restore the settlement key, label, and milestone on #{number}"
            )
        elif not settlements.has_filed_evidence(finding, str(issue.get("body") or "")):
            self.evidence_errors.append(
                f"update settlement issue #{number} with the current evidence"
            )

    def _closed_settlement(self, finding: Finding, author: str) -> int | None:
        if not finding.key.startswith(SETTLEMENT_PREFIX):
            return None
        event = finding.key.removeprefix(SETTLEMENT_PREFIX)
        label = self.config["label"]
        query = f'"{event}" in:body label:"{label}"'
        hits = self.gh.list_issues(search=query, state="closed")
        numbers = (
            issue["number"]
            for issue in hits
            if self._trusted_filer(issue.get("author", ""), author)
        )
        marker = key_marker(finding.key)
        return next(
            (n for n in numbers if self._matches_settlement(self.gh.issue_context(n), marker)), None
        )

    def _trusted_filer(self, candidate: str, current: str) -> bool:
        if not candidate or candidate in {current, self.config["repo"]["owner"]}:
            return bool(candidate)
        try:
            return self.archived_authors[candidate]
        except KeyError:
            archived = self._has_ledger_archive(candidate)
            self.archived_authors[candidate] = archived
            return archived

    def _has_ledger_archive(self, author: str) -> bool:
        ledger = self.config["ledger"]
        archives = self.gh.list_issues(
            search=f'author:{author} "{ledger["title"]}" in:title label:"{ledger["label"]}"',
            state="closed",
        )
        return any(i["title"] == ledger["title"] and i.get("author") == author for i in archives)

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
