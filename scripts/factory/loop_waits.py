"""Find the expired claims with a loop PR that waited for a grade ruling.

A run posts no record while its PR waits, so a long wait lets its claim expire. That claim is not
a stall. The abort streak leaves it out, and the record that ends the wait counts once.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, cast

from scripts.factory import loop_github as github
from scripts.factory.loop_grade import DISPUTE, VERDICTS, answer_to, read_notes
from scripts.factory.loop_streak import CLAIM_WINDOW_FACTOR, orphaned_claims

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.factory.loop_config import Config
    from scripts.factory.loop_core import Issue
    from scripts.factory.loop_grade import Note, Row
    from scripts.factory.loop_ledger import Claim, LedgerRead
    from scripts.github_core.api import RepoInfo


def _was_open(pull: Issue, claim: Claim, expiry: datetime) -> bool:
    """Say whether the PR can hold a comment from the claim window.

    Returns:
        False for a PR from after the window, and for one that nobody touched since it started.
    """
    created = datetime.fromisoformat(pull["created_at"])
    return created < expiry and datetime.fromisoformat(pull["updated_at"]) >= claim.started_at


def _waits_at(expiry: datetime, claim: Claim, notes: Sequence[Note]) -> bool:
    """Say whether the last dispute from the claim window had no ruling when the claim expired.

    Returns:
        True for a wait. An older dispute does not matter: the last one covers the newest text.
        A ruling after the expiry changes nothing: the claim was over by then.
    """
    known = [note for note in notes if datetime.fromisoformat(note.created_at) < expiry]
    rulings = [
        answer_to(note, known).ruling
        for note in known
        if note.kind == DISPUTE and datetime.fromisoformat(note.created_at) >= claim.started_at
    ]
    return any(
        ruling is None or ruling.data.get("verdict") not in VERDICTS for ruling in rulings[-1:]
    )


def mark_waits(repo: RepoInfo, read: LedgerRead, config: Config, now: datetime) -> LedgerRead:
    """Mark the orphaned claims whose PR waited, so that ``orphaned_claims`` leaves them out.

    The link between a claim and a PR is the time of the dispute. The ``Loop claim:`` line in the
    PR body is no link, because a takeover rewrites it. A successor claim starts a full window
    later, so a dispute inside the window also comes before the successor.

    Args:
        repo: The repository.
        read: The ledger read.
        config: The blueprint config.
        now: The current time.

    Returns:
        The read with ``waited`` set. A failed GitHub read raises, so it leaves no claim out.
    """
    window = timedelta(minutes=CLAIM_WINDOW_FACTOR * config["cadence_minutes"])
    claims = [orphan.claim for orphan in orphaned_claims(read, now, config["cadence_minutes"])]
    if not claims:
        return read
    pulls = [
        item
        for item in github.fetch_issues(repo.owner, repo.repo, config["ledger_label"], "all")
        if "pull_request" in item
        and github.is_trusted(item)
        and any(_was_open(item, claim, claim.started_at + window) for claim in claims)
    ]
    threads = [
        read_notes(cast("list[Row]", github.fetch_comments(repo.owner, repo.repo, pull["number"])))
        for pull in pulls
    ]
    waited = frozenset(
        claim.position
        for claim in claims
        if any(_waits_at(claim.started_at + window, claim, notes) for notes in threads)
    )
    return read._replace(waited=waited)
