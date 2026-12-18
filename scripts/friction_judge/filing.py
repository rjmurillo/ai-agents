"""Dedupe findings against open issues and file the new ones.

The filer records every decision in a plan. The cycle writes the plan to
``filing.json`` whether the run finishes or GitHub fails part way, so a re-run
does not file a finding twice.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, TypedDict

from scripts.friction_judge.findings import (
    KEY_MARKER_RE,
    issue_body,
    issue_title,
    key_marker,
    read_findings,
)
from scripts.friction_judge.github_io import LabelError
from scripts.friction_judge.ledger import find_ledger, ledger_history

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.friction_judge.findings import Finding
    from scripts.friction_judge.github_io import GitHub
    from scripts.friction_judge.schema import Config, FilingPlan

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


def remembered_duplicates(gh: GitHub, config: Config) -> dict[str, int]:
    """Duplicates an earlier cycle recorded, for issues that are still open.

    A runner can name an issue without a friction-key marker as a finding's
    duplicate. The ledger remembers the pair, so the next cycle does not file
    the finding again while that issue stays open.

    Returns:
        The finding key and issue number of each remembered duplicate that is still open.
    """
    known: dict[str, int] = {}
    for entry in ledger_history(gh, find_ledger(gh, config)):
        known.update({str(k): int(v) for k, v in (entry.get("duplicates") or {}).items()})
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
        self.found, self.meta = read_findings(run_dir / "findings.json")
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
        if not self.options["dry_run"]:
            self._repair_labels()
        keyed = open_keys(self.gh, self.config["label"])
        remembered = remembered_duplicates(self.gh, self.config)
        for finding in self.found:
            if finding.key in self.plan["filed"]:
                continue
            sources_in_order = (keyed, self.options["duplicates"], remembered)
            known = next((s[finding.key] for s in sources_in_order if finding.key in s), None)
            if known is None:
                self._file_or_hold(finding)
            else:
                self.plan["duplicates"][finding.key] = known

    def _repair_labels(self) -> None:
        # An issue an earlier pass created but could not label is outside the
        # label-based queue. Label it before the filer treats its key as done.
        for key, number in sorted(self.plan["unlabeled"].items()):
            self.gh.label_owned(number, key_marker(key), [self.config["label"]])
            del self.plan["unlabeled"][key]

    def _file_or_hold(self, finding: Finding) -> None:
        hits = possible_duplicates(self.gh, finding)
        if hits and finding.key not in self.options["file_anyway"]:
            self.plan["possible_duplicates"][finding.key] = hits
        elif self.options["dry_run"]:
            self.plan["filed"][finding.key] = None
        else:
            self._file_issue(finding)

    def _file_issue(self, finding: Finding) -> None:
        body = private_file(
            self.run_dir / f"issue-{len(self.plan['filed'])}.md",
            issue_body(finding, (self.meta["window_start"], self.meta["window_end"])),
        )
        try:
            created = self.gh.new_issue(
                title=issue_title(finding),
                body_file=body,
                labels=[self.config["label"]],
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
