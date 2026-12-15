"""The start checks of a run: build the arm assets and print each error."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from . import wv_arms, wv_attempts, wv_observe

if TYPE_CHECKING:
    import argparse

    from .wv_run_plan import Slot
    from .wv_types import Doc

REPO = wv_observe.REPO


def _build(args: argparse.Namespace, cfg: Doc, slots: list[Slot]) -> wv_arms.Assets:
    wv_arms.provider()
    lean = any(s.arm == "lean" for s in slots)
    return wv_arms.build_assets(
        REPO, cfg["arm_commit"], args.cache, with_lean=lean, lean_digest=cfg.get("lean_digest")
    )


def _start(args: argparse.Namespace, cfg: Doc, slots: list[Slot]) -> wv_arms.Assets | None:
    """Run the start checks and build the assets. Print each error.

    Returns:
        The assets, or None when a check failed.
    """
    paths = wv_attempts.StartPaths(REPO, args.out, args.cache, args.protocol)
    harnesses = sorted({s.harness for s in slots})
    errors = wv_attempts.start_errors(paths, cfg, harnesses)
    assets = None
    if not errors:
        try:
            assets = _build(args, cfg, slots)
        except wv_attempts.CAUGHT as exc:
            errors = [str(exc)]
    for line in errors:
        print(f"error: {line}", file=sys.stderr)
    return assets
