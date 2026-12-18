"""The ``claim`` subcommand: one run holds a cycle at a time.

The claim is a comment on the ledger issue. After posting it, the run reads the ledger
again and keeps the claim only when its own comment is the first active one.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from scripts.factory import loop_github as github
from scripts.factory import loop_ledger as ledger
from scripts.factory.loop_config import load_blueprint
from scripts.factory.loop_core import EXIT_EXTERNAL, EXIT_LOGIC, EXIT_OK, JsonObject, LoopError
from scripts.factory.loop_streak import active_claims

if TYPE_CHECKING:
    import argparse

    from scripts.factory.loop_config import Config
    from scripts.factory.loop_ledger import LedgerView


def _confirm_claim(view: LedgerView, config: Config, posted: JsonObject) -> None:
    """Refetch the ledger and keep the claim only when this run's comment owns the cycle.

    The lease is judged at the time of confirmation, not at the time the claim was
    posted: a claim that expired while the run waited no longer holds the cycle.

    Raises:
        LoopError: Exit 3 when GitHub returned no comment id, exit 1 when another
            run's claim came first.
    """
    if not posted["comment_id"]:
        raise LoopError(EXIT_EXTERNAL, "GitHub did not return the id of the claim comment")
    owner, repo = view.repo.owner, view.repo.repo
    comments = github.fetch_comments(owner, repo, cast("int", posted["issue"]))
    read = ledger.read_ledger(comments, config["cycle_marker"])
    first = active_claims(read, ledger.utc_now(), config["cadence_minutes"])[:1]
    if not first or first[0].comment_id != posted["comment_id"]:
        message = "another run claimed this cycle first; skip this cycle"
        raise LoopError(EXIT_LOGIC, message)


def _confirm_ledger_issue(view: LedgerView, config: Config, posted: JsonObject) -> None:
    """After a run created the ledger issue, check that its issue is the one runs will read.

    Two first runs can each create a ledger issue. ``find_ledger_issue`` reads the
    lowest-numbered open one, so the run whose issue is not that one lost the race.

    Raises:
        LoopError: Exit 1 when the ledger issue the runs will read is not this run's.
    """
    if not posted["created_issue"]:
        return
    owner, repo = view.repo.owner, view.repo.repo
    winner = ledger.find_ledger_issue(owner, repo, config)
    if not winner or winner["number"] != posted["issue"]:
        message = "another run created the ledger issue first; skip this cycle"
        raise LoopError(EXIT_LOGIC, message)


def cmd_claim(args: argparse.Namespace) -> tuple[int, JsonObject]:
    config = load_blueprint(args.blueprint)["config"]
    now = ledger.utc_now()
    view = ledger.open_ledger(config, now)
    if view.state["claim_active"]:
        message = f"a claim from {view.state['claimed_at']} is still active; skip this cycle"
        raise LoopError(EXIT_LOGIC, message)
    comment = ledger.render_claim_comment(now)
    if args.dry_run:
        return EXIT_OK, {
            "dry_run": True,
            "would_create_issue": view.issue is None,
            "comment": comment,
        }
    posted = ledger.post_to_ledger(view, config, args.blueprint, comment)
    _confirm_ledger_issue(view, config, posted)
    _confirm_claim(view, config, posted)
    return EXIT_OK, {"claimed": True, "started_at": now.isoformat(timespec="seconds"), **posted}
