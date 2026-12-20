"""The run plan: the slot record, the run config, and the plan builder.

A slot is one cell of the plan. `plan_slots` crosses the filters of the command
line with the protocol and rotates the arm order from task to task.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    import argparse

    from . import wv_attempts
    from .wv_types import Doc


class Slot(NamedTuple):
    """One cell of the run plan."""

    harness: str
    arm: str
    fixture: str
    track: str
    rep: int

    def name(self) -> str:
        """Return the slot name, which is also the prefix of its run folders.

        Returns:
            Harness, arm, fixture, track, and rep joined with hyphens.
        """
        return f"{self.harness}-{self.arm}-{self.fixture}-{self.track}-r{self.rep}"


class RunConfig(NamedTuple):
    """The protocol and the task table that every run of a plan reads."""

    cfg: Doc
    tasks: Doc
    protocol_sha256: str = ""
    breaker: wv_attempts.Breaker | None = None


def plan_slots(args: argparse.Namespace, cfg: Doc, tasks: Doc) -> list[Slot]:
    """Build the run plan: task by task, with the arm order rotated per task.

    Returns:
        The slots in run order.
    """
    slots: list[Slot] = []
    fixtures = args.fixtures or tasks["scored_fixtures"]
    tracks = args.tracks or sorted(tasks["tracks"])
    turn = 0
    for rep in range(1, (args.reps or int(cfg["reps"])) + 1):
        for fixture in fixtures:
            for track in tracks:
                for harness in args.harness or sorted(cfg["harnesses"]):
                    arms = [
                        a
                        for a in cfg["harnesses"][harness]["arms"]
                        if not args.arms or a in args.arms
                    ]
                    shift = turn % len(arms) if arms else 0
                    slots += [
                        Slot(harness, arm, fixture, track, rep)
                        for arm in arms[shift:] + arms[:shift]
                    ]
                turn += 1
    return slots
