"""Score runs, pair arms, and read verdicts. Pure functions, no I/O.

Terms:

  gated outcome      every deterministic check passes and the run is not
                     void, did not time out, and has no isolation hit. No
                     judge term (ADR-132 rule 2.1). See `wv_score_gate`.
  accepted outcome   the judged reading, the stored field `accepted`: the gated
                     terms and the judge passes every rubric item. No judge
                     result means every rubric item fails.
  acceptance         `gated` or `judged`. Every function that counts accepted
                     outcomes takes it as an argument, and a cost records it.
  rework items       the count of failed checks plus failed rubric items. It
                     is the registered proxy for human correction. Minutes
                     are not measured.
  cost               total tokens: input, output, cache read, cache creation.
                     A run costs `provider_tokens` when the row holds an
                     integer there, else `tokens` (ADR-132 rule 4.2).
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

A/A control on one harness (ADR-132 rule 2.5, read in the gated acceptance): it
holds when every registered track has an A/A reading and no reading is wins or
loses. A registered track with no A/A runs or no base runs breaks the control.
A track whose A/A cell reads `no reading` does not break the control and gets no
verdict: `verdict_ok(control)` says per track whether a report may print its
verdict, so a report can withhold the verdict of that track only.

A run with no usage record (a timeout) enters the cost twice: once as zero
and once as the largest cost of a run in the same arm and track. When the two
readings give different verdicts, the one less favorable to the arm stands and
the verdict is flagged.
"""

from __future__ import annotations

from .wv_score_gate import (
    ACCEPTANCES,
    GATED,
    JUDGED,
    accepted_under,
    check_acceptance,
    cost_tokens,
    gated_of,
    token_differences,
)
from .wv_score_read import (
    aa_control,
    aa_passes,
    fisher_exact,
    read_pair,
    read_tracks,
    verdict_ok,
    withhold_verdicts,
)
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
    Rule,
    Slot,
    TrackCost,
    band_of,
)

__all__ = (
    "ACCEPTANCES",
    "GATED",
    "JUDGED",
    "LOSES",
    "NO_READING",
    "TIES",
    "WINS",
    "Band",
    "Key",
    "Reading",
    "Rule",
    "Slot",
    "TrackCost",
    "aa_control",
    "aa_passes",
    "accepted_under",
    "attempts_by_slot",
    "band_of",
    "check_acceptance",
    "cost_of",
    "cost_tokens",
    "discarded",
    "expected_slots",
    "fisher_exact",
    "gated_of",
    "missing_slots",
    "read_pair",
    "read_tracks",
    "score_run",
    "scored_runs",
    "slot_of",
    "token_differences",
    "track_costs",
    "verdict_ok",
    "withhold_verdicts",
)
