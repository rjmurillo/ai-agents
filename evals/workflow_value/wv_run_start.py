"""The start checks of a run: check the plan, build the arm assets, and print each error."""

from __future__ import annotations

import sys
from collections import Counter
from typing import TYPE_CHECKING

from . import wv_arms, wv_attempts, wv_observe

if TYPE_CHECKING:
    import argparse

    from .wv_run_plan import Slot
    from .wv_types import Doc

REPO = wv_observe.REPO
SHOWN = 5


def plan_errors(args: argparse.Namespace, slots: list[Slot]) -> list[str]:
    """Find a plan that a run must not start: a rep count below 1, or a slot named two times.

    `plan_slots` reads `--reps 0` as no `--reps` and plans every registered rep. It also
    crosses each selector value as given, so a harness, fixture, or track that is named
    two times gives each of its slots two times. Each such attempt costs tokens.

    Returns:
        One line per problem, with up to five slot names. Empty for a plan that can start.
    """
    errors = []
    if args.reps is not None and args.reps < 1:
        errors.append(f"--reps {args.reps}: the number of reps must be 1 or more")
    twice = [slot.name() for slot, count in Counter(slots).items() if count > 1]
    if twice:
        subject = "1 slot is" if len(twice) == 1 else f"{len(twice)} slots are"
        shown = ", ".join(twice[:SHOWN])
        errors.append(f"{subject} in the plan more than one time, for example {shown}")
    return errors


def _build(args: argparse.Namespace, cfg: Doc, slots: list[Slot]) -> wv_arms.Assets:
    wv_arms.provider()
    lean = any(s.arm == "lean" for s in slots)
    return wv_arms.build_assets(
        REPO, cfg["arm_commit"], args.cache, with_lean=lean, lean_digest=cfg.get("lean_digest")
    )


def _start(args: argparse.Namespace, cfg: Doc, slots: list[Slot]) -> wv_arms.Assets | None:
    """Check the plan, run the start checks, and build the assets. Print each error.

    A plan error stops the start before the start checks, so it writes nothing to `--out`.

    Returns:
        The assets, or None when a check failed.
    """
    paths = wv_attempts.StartPaths(REPO, args.out, args.cache, args.protocol)
    harnesses = sorted({s.harness for s in slots})
    errors = plan_errors(args, slots) or wv_attempts.start_errors(paths, cfg, harnesses)
    assets = None
    if not errors:
        try:
            assets = _build(args, cfg, slots)
        except wv_attempts.CAUGHT as exc:
            errors = [str(exc)]
    for line in errors:
        print(f"error: {line}", file=sys.stderr)
    return assets
