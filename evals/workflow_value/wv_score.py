"""Score runs, pair arms, and read verdicts. Pure functions, no I/O.

Terms:

  accepted outcome   every deterministic check passes and the judge passes
                     every rubric item. No judge result means every rubric
                     item fails.
  rework items       the count of failed checks plus failed rubric items. It
                     is the registered proxy for human correction. Minutes
                     are not measured.
  cost               total tokens: input, output, cache read, cache creation.
  cost per accepted  the arm's total cost on a track divided by its accepted
  outcome (CPAO)     outcomes on that track. With zero accepted outcomes there
                     is no quotient.

Verdict for an arm against base in one cell (a track, or a tag on one
harness), with band (lo, hi), floor min_accepted, and count_alpha:

  1. both arms have fewer than min_accepted accepted outcomes   no reading
  2. one arm has fewer than min_accepted accepted outcomes: the
     count rule. A two-sided Fisher exact test compares accepted
     against not accepted in the two arms.
       p >= count_alpha                                         no reading
       p < count_alpha, the low arm has zero accepted outcomes  the low arm loses
       p < count_alpha, the ratio is outside the band against
       the low arm                                              the low arm loses
       otherwise                                                no reading
  3. a cost of zero on either side (no usage record in the
     cell)                                                      no reading
  4. otherwise ratio = arm CPAO / base CPAO: ratio <= lo wins,
     ratio >= hi loses, else ties

"The low arm loses" reads `loses` when the arm is low and `wins` when base is
low. A ratio decides alone only when both arms have min_accepted accepted
outcomes or more: the A/A band was set with that floor on both sides. Below
the floor the counts must differ beyond noise first, and the verdict can only
go against the arm with fewer accepted outcomes.

A/A control on one harness: it holds when every registered track has an A/A
reading and each reading is ties or no reading. A registered track with no
A/A runs or no base runs breaks the control.

A run with no usage record (a timeout) enters the cost twice: once as zero
and once as the largest cost of a run in the same arm and track. When the two
readings give different verdicts, the one less favorable to the arm stands and
the verdict is flagged.
"""

from __future__ import annotations

from .wv_score_read import aa_control, aa_passes, fisher_exact, read_pair, read_tracks
from .wv_score_runs import (
    attempts_by_slot,
    cost_of,
    discarded,
    expected_slots,
    missing_slots,
    score_run,
    scored_runs,
    slot_of,
    track_costs,
)
from .wv_score_types import (
    LOSES,
    NO_READING,
    TIES,
    WINS,
    Band,
    Key,
    Reading,
    Slot,
    TrackCost,
    band_of,
)

__all__ = (
    "LOSES",
    "NO_READING",
    "TIES",
    "WINS",
    "Band",
    "Key",
    "Reading",
    "Slot",
    "TrackCost",
    "aa_control",
    "aa_passes",
    "attempts_by_slot",
    "band_of",
    "cost_of",
    "discarded",
    "expected_slots",
    "fisher_exact",
    "missing_slots",
    "read_pair",
    "read_tracks",
    "score_run",
    "scored_runs",
    "slot_of",
    "track_costs",
)
