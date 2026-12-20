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


def plan_errors(args: argparse.Namespace, slots: list[Slot], tasks: Doc) -> list[str]:
    """Find a plan that a run must not start.

    A plan must not start with a rep count below 1, a `--fixtures` or `--tracks` name that
    `tasks.json` does not list, or a slot named two times. `plan_slots` reads `--reps 0` as
    no `--reps` and plans every registered rep. It plans an unknown fixture or track name as
    a slot, and a later step fails on it after the plan counted it. It crosses each selector
    value as given, so a harness, fixture, or track that is named two times gives each of
    its slots two times. Each such attempt costs tokens.

    Args:
        args: The parsed command line.
        slots: The planned slots.
        tasks: The task table that the plan was built from.

    Returns:
        One line per problem, with up to five slot names. Empty for a plan that can start.
    """
    errors = []
    if args.reps is not None and args.reps < 1:
        errors.append(f"--reps {args.reps}: the number of reps must be 1 or more")
    errors += _task_name_errors(args, tasks)
    twice = [slot.name() for slot, count in Counter(slots).items() if count > 1]
    if twice:
        subject = "1 slot is" if len(twice) == 1 else f"{len(twice)} slots are"
        shown = ", ".join(twice[:SHOWN])
        errors.append(f"{subject} in the plan more than one time, for example {shown}")
    return errors


def _task_name_errors(args: argparse.Namespace, tasks: Doc) -> list[str]:
    """Find a `--fixtures` or `--tracks` name that `tasks.json` does not list.

    Returns:
        One line for each flag with an unknown name, in the form of `selector_errors`.
    """
    fixtures = {*tasks["scored_fixtures"]}
    if "pilot_fixtures" in tasks:
        fixtures.update(tasks["pilot_fixtures"])
    registered = {
        "fixtures": sorted(fixtures),
        "tracks": sorted(tasks["tracks"]),
    }
    errors = []
    for flag, known in registered.items():
        unknown = [name for name in getattr(args, flag, None) or [] if name not in known]
        if unknown:
            errors.append(
                f"--{flag} {', '.join(unknown)}: not a {flag[:-1]} of the task table "
                f"(use {', '.join(known)})"
            )
    return errors


def selector_errors(args: argparse.Namespace, cfg: Doc) -> list[str]:
    """Find a `--harness` or `--arms` name that the protocol does not register.

    `plan_slots` reads `cfg["harnesses"][name]`, so a harness it does not know raised a
    bare `KeyError`. An arm name that no harness lists selected no slot and gave no error,
    so a typo ran a smaller plan than the person meant. A run checks the names before it
    plans.

    Returns:
        One line for each flag with an unknown name, with the registered names, or an
        empty list.
    """
    known = sorted(cfg["harnesses"])
    arms = sorted({arm for harness in cfg["harnesses"].values() for arm in harness["arms"]})
    lines: list[str] = []
    for flag, given, registered, noun in (
        ("--harness", args.harness, known, "a harness"),
        ("--arms", args.arms, arms, "an arm"),
    ):
        unknown = [name for name in given or [] if name not in registered]
        if unknown:
            lines.append(
                f"{flag} {', '.join(unknown)}: not {noun} of the protocol "
                f"(use {', '.join(registered)})"
            )
    return lines


def print_errors(errors: list[str]) -> None:
    """Print each error on its own line to stderr, with the `error: ` prefix."""
    for line in errors:
        print(f"error: {line}", file=sys.stderr)


def dry_run(args: argparse.Namespace, slots: list[Slot], tasks: Doc) -> int:
    """Print the plan, or the plan errors that a real run refuses.

    Returns:
        0 for a plan that can start, 2 for a plan with an error.
    """
    errors = plan_errors(args, slots, tasks)
    if errors:
        print_errors(errors)
        return 2
    for slot in slots:
        print(slot.name())
    print(f"{len(slots)} slots")
    return 0


def _build(args: argparse.Namespace, cfg: Doc, slots: list[Slot]) -> wv_arms.Assets:
    wv_arms.provider()
    lean = any(s.arm == "lean" for s in slots)
    return wv_arms.build_assets(
        REPO, cfg["arm_commit"], args.cache, with_lean=lean, lean_digest=cfg.get("lean_digest")
    )


def start(
    args: argparse.Namespace, cfg: Doc, slots: list[Slot], tasks: Doc
) -> wv_arms.Assets | None:
    """Check the plan, run the start checks, and build the assets. Print each error.

    A plan error stops the start before the start checks, so it writes nothing to `--out`.

    Returns:
        The assets, or None when a check failed.
    """
    paths = wv_attempts.StartPaths(
        REPO, args.out, args.cache, args.protocol, getattr(args, "protocol_sha256", None)
    )
    harnesses = sorted({s.harness for s in slots})
    errors = plan_errors(args, slots, tasks) or wv_attempts.start_errors(paths, cfg, harnesses)
    assets = None
    if not errors:
        try:
            assets = _build(args, cfg, slots)
        except wv_attempts.CAUGHT as exc:
            errors = [str(exc)]
    print_errors(errors)
    return assets
