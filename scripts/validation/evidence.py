# taste-lint: ignore file-size. One type contract, with a large share of the
# file given to docstrings and rationale rather than code; re-derive the split
# with tokenize rather than trusting a number here, which drifts on every edit.
# Splitting this module is SAFE, not forbidden. An earlier version of this
# comment claimed otherwise; the module docstring below records the correction
# and the measurement behind it. The escape is taken because the two halves
# would be a contract and its one caller's licence list, which read better
# adjacent, not because a split would break anything.
"""Typed evidence states for repository validators.

A validator that returns ``bool`` can say only "clean" or "dirty". Every other
outcome has to borrow one of those two words, and in this tree it has always
borrowed ``True``: a base ref that would not resolve, a ``git diff`` that
exited non-zero, a linter that is not installed, and a script an install does
not ship all returned the same value as a check that ran and proved its
contract. The caller cannot tell them apart, so the gate reports success for a
check that never looked (issue #5635).

Five states replace the two:

``PASS``
    Ran against the intended revision and scope, and proved the contract. The
    only state a blocking gate accepts by default.
``FAIL``
    Ran, and found a violation.
``SKIP``
    Intentionally did not apply, and says why in a reason code.
``BLOCKED``
    Could not run: a required dependency or external service was unavailable.
``UNKNOWN``
    Ran, or tried to, but the evidence was incomplete, malformed, stale, or
    truncated.

``BLOCKED`` and ``UNKNOWN`` differ by who is at fault for the missing evidence.
``BLOCKED`` means a precondition was absent, so nothing was observed and the
reader should go install or authenticate something. ``UNKNOWN`` means an
observation was attempted and what came back could not be trusted, so the
reader should go look at the output. Collapsing them costs the reader the first
diagnostic step, the same defect the ``ai-agents-validation-and-qa`` skill's
``references/rule-ci-scripts.md`` MUST 14 records for the count ratchets.

Prior art this mirrors rather than reinvents:

- ``scripts/eval/_harness_capability.py`` (issue #5630) proved the shape on the
  capability probes: a typed status, a separate evidence kind, a restrictive
  default, and worst-wins aggregation over an explicit precedence tuple.
- ``scripts/ai_review_common/verdict.py`` established that an empty set of
  child verdicts aggregates to ``UNKNOWN``, not to ``PASS``.
- ``scripts/ci/merge_tree_ratchet_check.py`` established that the ways a
  measurement fails to happen are separate states, because they share no
  remedy.

A correction, because the first version of this file got it wrong. That version
claimed the module could not be split, on the grounds that ``scripts/validation``
is imported both flat and as a package, so a split would fork ``EvidenceState``
into two enum classes and break every ``is`` comparison across the seam.

The mechanism is real. The constraint is not, and the difference matters to
anyone deciding whether to refactor this file. The fork happens when the file
DEFINING the enum is reached under two names, which is a property of the import
PATH, not the module COUNT. Measured on this tree: running ``pre_pr.py`` as
``__main__``, with its flat ``sys.path`` insert active, binds this file to
exactly one name, ``scripts.validation.evidence``; five siblings do load flat
(``checks_common``, ``checks_mypy``, ``checks_tooling``, ``pre_pr_sequence``,
``subprocess_runner``), and a flat-loaded ``checks_tooling`` still satisfies
``checks_tooling.CheckOutcome is scripts.validation.evidence.CheckOutcome``.
No flat ``import evidence`` exists anywhere in the repository.

So the guard is the package-path import convention every consumer already
follows, and it protects two files exactly as well as one. Keeping this as one
module is a readability preference, not a safety requirement. Do not cite the
trap as a reason to decline a split. Issue #3073 is a real trap for ``pre_pr``,
which genuinely is loaded under two names; this file is not.

Import discipline: standard library only, so a step invoking a script with bare
``python3`` can use it (``ci-scripts.md`` MUST 18), and nothing from this
package, so ``pre_pr_sequence`` can use it without a back-reference to
``pre_pr``.

Related: issue #5635. Callers: ``scripts/validation/pre_pr.py``,
``scripts/validation/pre_pr_sequence.py``, ``scripts/validation/checks_*.py``.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Any, Final

__all__ = [
    "AggregateOutcome",
    "CheckOutcome",
    "EvidenceState",
    "GatePolicy",
    "GateResult",
    "PolicyException",
    "REASON_ADVISORY_FINDINGS",
    "REASON_ALREADY_RUN",
    "REASON_AUTH_UNAVAILABLE",
    "REASON_BASE_REF_UNRESOLVED",
    "REASON_BRANCH_UNDETERMINED",
    "REASON_CI_OWNED",
    "REASON_DIFF_FAILED",
    "REASON_ENTRIES_UNREADABLE",
    "REASON_ENV_BYPASS",
    "REASON_INCOMPLETE_EVIDENCE",
    "REASON_LEGACY_BOOLEAN",
    "REASON_LISTING_FAILED",
    "REASON_LOOKUP_FAILED",
    "REASON_MALFORMED_OUTPUT",
    "REASON_MERGE_IN_PROGRESS",
    "REASON_NO_OUTCOMES",
    "REASON_NOT_SELECTED",
    "REASON_POLICY_EXEMPT",
    "REASON_PROCESS_SETUP_FAILED",
    "REASON_PROCESS_SIGNALED",
    "REASON_PR_UNRESOLVED",
    "REASON_QUICK_MODE",
    "REASON_SCOPE_EMPTY",
    "REASON_SCRIPT_ABSENT",
    "REASON_SCRIPT_FAILED",
    "REASON_TIMEOUT",
    "REASON_TOOL_ABSENT",
    "REASON_TREE_ABSENT",
    "REASON_VALIDATOR_RAISED",
    "REASON_VIOLATIONS_FOUND",
    "WORKING_TREE",
    "aggregate",
    "coerce_outcome",
    "default_pre_pr_policy",
    "exit_code_for",
    "pre_pr_policy",
    "worst_state",
]


class EvidenceState(str, Enum):
    """What a validator actually observed.

    Inherits ``str`` so a state serializes to its own name in JSON and compares
    equal to the bare string this tree already writes in many places.
    """

    PASS = "PASS"
    FAIL = "FAIL"
    SKIP = "SKIP"
    BLOCKED = "BLOCKED"
    UNKNOWN = "UNKNOWN"


#: Aggregation precedence, worst first. ``FAIL`` outranks the no-evidence states
#: because a proven violation is more actionable than an absent observation, and
#: both no-evidence states outrank ``SKIP`` because a check that could not run is
#: not a check that did not apply.
_PRECEDENCE: Final[tuple[EvidenceState, ...]] = (
    EvidenceState.FAIL,
    EvidenceState.UNKNOWN,
    EvidenceState.BLOCKED,
    EvidenceState.SKIP,
    EvidenceState.PASS,
)

#: Revision sentinel for a check whose subject is the working tree or the index
#: rather than a named ref. ``ci-scripts.md`` MUST 9 requires a claim about what
#: the repository *contains* to name a ref, and permits a working-tree read
#: where that state is itself the subject; this value says which one a ``PASS``
#: is claiming.
WORKING_TREE: Final = "WORKING_TREE"

# Machine-readable reason codes. Any string matching _REASON_PATTERN is legal;
# these are the ones this tree needs, named so a consumer greps a constant
# rather than a spelling.
REASON_BASE_REF_UNRESOLVED: Final = "base_ref.unresolved"
REASON_DIFF_FAILED: Final = "diff.failed"
REASON_SCRIPT_ABSENT: Final = "script.absent"
REASON_TOOL_ABSENT: Final = "tool.absent"
REASON_TREE_ABSENT: Final = "tree.absent"
REASON_TIMEOUT: Final = "timeout"
#: The runner could not prepare the child for execution, so the child produced
#: no exit status or verdict of its own.
REASON_PROCESS_SETUP_FAILED: Final = "process.setup_failed"
#: The child was killed by a signal rather than exiting on its own, so its
#: return code is a negated signal number and carries no verdict. Distinct
#: from :data:`REASON_TIMEOUT`, which is the wrapper killing a child it was
#: watching: this one is the OS or an outside process, and the remedy is to
#: find out what killed it rather than to raise a timeout (issue #5653).
REASON_PROCESS_SIGNALED: Final = "process.signaled"
REASON_MALFORMED_OUTPUT: Final = "output.malformed"
REASON_INCOMPLETE_EVIDENCE: Final = "evidence.incomplete"
REASON_AUTH_UNAVAILABLE: Final = "auth.unavailable"
REASON_QUICK_MODE: Final = "policy.quick_mode"
REASON_ALREADY_RUN: Final = "policy.already_run"
#: A heavy whole-tree gate skipped in the pre-push hook because a named CI job
#: owns it. Unlike ``REASON_ALREADY_RUN``, nothing proved the check locally, so
#: the skip stays visible (owner ruling 2026-11-27: CI is the test authority).
REASON_CI_OWNED: Final = "policy.ci_owned"
#: A ``--ci-owner`` run left this gate out because another job owns it. The gate
#: is not recorded at all, so this code never reaches a summary.
REASON_NOT_SELECTED: Final = "policy.not_selected"
REASON_VALIDATOR_RAISED: Final = "validator.raised"
REASON_LEGACY_BOOLEAN: Final = "legacy.boolean_contract"
REASON_NO_OUTCOMES: Final = "aggregate.no_outcomes"
#: An advisory gate ran and found something. The state is FAIL, and a named
#: :class:`PolicyException` in :func:`default_pre_pr_policy` is what keeps it
#: from blocking, so the finding is counted instead of printed and forgotten
#: (issue #5636).
REASON_ADVISORY_FINDINGS: Final = "advisory.findings"
#: ``git worktree list`` (or an equivalent enumeration) failed, so the set the
#: gate was meant to inspect is unknown.
REASON_LISTING_FAILED: Final = "listing.failed"
#: A local hook job did not run because an environment toggle such as
#: ``SKIP_YAMLLINT=1`` turned it off. The toggle is unauthenticated, so the
#: reason code is what makes the bypass countable.
REASON_ENV_BYPASS: Final = "policy.env_bypass"
#: The check does not apply here on purpose: a documented exemption, such as a
#: linked worktree or settled merged history, not a missing input.
REASON_POLICY_EXEMPT: Final = "policy.exempt"
#: A git merge is in progress, so the check's premise does not hold yet.
REASON_MERGE_IN_PROGRESS: Final = "git.merge_in_progress"
#: The current branch could not be determined.
REASON_BRANCH_UNDETERMINED: Final = "branch.undetermined"
#: No pull request resolves for the current branch, so a check that compares
#: against the PR had nothing to compare.
REASON_PR_UNRESOLVED: Final = "pr.unresolved"
#: Nothing in scope needed examining (for example no changed agent files), so a
#: comparison never started. Distinct from a clean comparison.
REASON_SCOPE_EMPTY: Final = "scope.empty"
#: A wrapped validator ran and reported a violation, in a mode that blocks.
REASON_VIOLATIONS_FOUND: Final = "violations.found"
#: A wrapped validator exited non-zero without reporting a finding: a
#: configuration or environment error in the script itself, not a verdict.
REASON_SCRIPT_FAILED: Final = "script.failed"
#: A scan could not read some of the entries it was meant to inspect, so a clean
#: verdict would claim more than was observed.
REASON_ENTRIES_UNREADABLE: Final = "entries.unreadable"
#: A per-item lookup (a ``gh issue view`` call) returned nothing usable, so the
#: gate could not prove the clean verdict it would otherwise report.
REASON_LOOKUP_FAILED: Final = "lookup.failed"

#: Dotted lowercase slug. Machine-readable means a consumer can branch on it,
#: which a free-text sentence does not support.
_REASON_PATTERN: Final = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)*$")


@dataclass(frozen=True, slots=True)
class CheckOutcome:
    """One validator's evidence about one scope.

    Construct through :meth:`passed`, :meth:`failed`, :meth:`skipped`,
    :meth:`blocked`, or :meth:`unknown`: each fills the fields its state
    requires, so a caller cannot reach a state it has no evidence for by
    forgetting an argument.

    ``examined`` is how many items the check looked at. ``ci-scripts.md``
    MUST 12 requires it, because "0 violations in 381 files" is verifiable and
    "OK" is not.
    """

    validator: str
    state: EvidenceState
    revision: str = ""
    scope: str = ""
    reason: str = ""
    detail: str = ""
    examined: int | None = None
    findings: int | None = None
    duration_seconds: float = 0.0

    def __post_init__(self) -> None:
        """Reject a result whose fields contradict its state."""
        self._check_field_shapes()
        if self.state is EvidenceState.PASS:
            self._check_pass_evidence()
        elif not self.reason:
            raise ValueError(
                f"{self.validator}: {self.state.value} requires a machine-readable reason code"
            )

    def _check_field_shapes(self) -> None:
        """Reject values no state could carry."""
        if not self.validator.strip():
            raise ValueError("CheckOutcome.validator must be a non-empty name")
        if not isinstance(self.state, EvidenceState):
            raise TypeError(
                f"CheckOutcome.state must be an EvidenceState, got {type(self.state).__name__}"
            )
        if self.reason and not _REASON_PATTERN.match(self.reason):
            raise ValueError(
                f"CheckOutcome.reason {self.reason!r} is not a machine-readable "
                "code; expected a dotted lowercase slug such as 'diff.failed'"
            )
        for name, value in (("examined", self.examined), ("findings", self.findings)):
            if value is not None and value < 0:
                raise ValueError(f"CheckOutcome.{name} must not be negative, got {value}")
        if self.duration_seconds < 0:
            raise ValueError(
                f"CheckOutcome.duration_seconds must not be negative, got {self.duration_seconds}"
            )

    def _check_pass_evidence(self) -> None:
        """Reject a PASS that cannot be falsified or that contradicts itself.

        Without a revision and a scope, a ``PASS`` states only that some code
        ran, which is the claim issue #5635 exists to stop accepting.
        """
        if not self.revision.strip():
            raise ValueError(
                f"{self.validator}: PASS requires a revision (a ref, a SHA, "
                f"or the {WORKING_TREE} sentinel)"
            )
        if not self.scope.strip():
            raise ValueError(f"{self.validator}: PASS requires a scope naming what was checked")
        if self.reason:
            raise ValueError(
                f"{self.validator}: PASS must not carry a reason code (got {self.reason!r}); "
                "a reason explains why a check did not prove its contract"
            )
        if self.findings:
            raise ValueError(f"{self.validator}: PASS must not report {self.findings} finding(s)")

    @classmethod
    def passed(
        cls,
        validator: str,
        *,
        revision: str,
        scope: str,
        examined: int | None = None,
        detail: str = "",
        duration_seconds: float = 0.0,
    ) -> CheckOutcome:
        """Record that the check ran against ``revision``/``scope`` and proved it."""
        return cls(
            validator=validator,
            state=EvidenceState.PASS,
            revision=revision,
            scope=scope,
            examined=examined,
            findings=0,
            detail=detail,
            duration_seconds=duration_seconds,
        )

    @classmethod
    def failed(
        cls,
        validator: str,
        *,
        reason: str,
        revision: str = "",
        scope: str = "",
        examined: int | None = None,
        findings: int | None = None,
        detail: str = "",
        duration_seconds: float = 0.0,
    ) -> CheckOutcome:
        """Record that the check ran and found a violation."""
        return cls(
            validator=validator,
            state=EvidenceState.FAIL,
            revision=revision,
            scope=scope,
            reason=reason,
            examined=examined,
            findings=findings,
            detail=detail,
            duration_seconds=duration_seconds,
        )

    @classmethod
    def unknown(
        cls,
        validator: str,
        *,
        reason: str,
        revision: str = "",
        scope: str = "",
        examined: int | None = None,
        detail: str = "",
        duration_seconds: float = 0.0,
    ) -> CheckOutcome:
        """Record that the evidence was incomplete, malformed, stale, or truncated."""
        return cls(
            validator=validator,
            state=EvidenceState.UNKNOWN,
            revision=revision,
            scope=scope,
            reason=reason,
            examined=examined,
            detail=detail,
            duration_seconds=duration_seconds,
        )

    @classmethod
    def skipped(
        cls,
        validator: str,
        *,
        reason: str,
        scope: str = "",
        detail: str = "",
        duration_seconds: float = 0.0,
    ) -> CheckOutcome:
        """Record that the check intentionally did not apply."""
        return cls._no_observation(
            validator, EvidenceState.SKIP, reason, scope, detail, duration_seconds
        )

    @classmethod
    def blocked(
        cls,
        validator: str,
        *,
        reason: str,
        scope: str = "",
        detail: str = "",
        duration_seconds: float = 0.0,
    ) -> CheckOutcome:
        """Record that a required dependency or service was unavailable."""
        return cls._no_observation(
            validator, EvidenceState.BLOCKED, reason, scope, detail, duration_seconds
        )

    @classmethod
    def _no_observation(
        cls,
        validator: str,
        state: EvidenceState,
        reason: str,
        scope: str,
        detail: str,
        duration_seconds: float,
    ) -> CheckOutcome:
        """Build the two states that observed nothing, so carry no counts."""
        return cls(
            validator=validator,
            state=state,
            scope=scope,
            reason=reason,
            detail=detail,
            duration_seconds=duration_seconds,
        )

    def __bool__(self) -> bool:
        """Refuse to answer, naming the state, so a stale call site fails loudly.

        A dataclass instance is truthy in every state, so ``if validator(...):``
        reads FAIL, BLOCKED, and UNKNOWN as success. That is the fail-open this
        contract exists to remove, and the migration path is where it would
        arrive: 60 of the 64 gates still return ``bool`` and are called from
        boolean-context code, so converting one to return a ``CheckOutcome``
        without also converting its call site would produce a gate that always
        passes. A type checker cannot object, because both types are legal in a
        boolean context.

        Raising is the only answer that cannot be silently wrong. Returning
        ``self.state is EvidenceState.PASS`` would keep the stale call site
        running and re-collapse five states to two; returning ``False`` would
        invert the same defect into a gate that always blocks. Ask the state
        instead::

            outcome.state is EvidenceState.PASS   # did it prove the contract
            policy.accepts(outcome)               # does it block this gate

        Related: issue #5646 item 1.
        """
        raise TypeError(
            f"{self.validator}: CheckOutcome({self.state.value}) has no truth value; "
            "a five-state result cannot answer a two-state question. Test "
            "'outcome.state is EvidenceState.PASS' for proof, or "
            "'policy.accepts(outcome)' for whether it blocks the gate."
        )

    def with_duration(self, duration_seconds: float) -> CheckOutcome:
        """Return a copy timed at ``duration_seconds``.

        The runner owns the clock, so a validator that does not time itself
        returns 0.0 and the runner stamps the measured value here.
        """
        return replace(self, duration_seconds=duration_seconds)

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON-serializable form consumers parse."""
        return {
            "validator": self.validator,
            "state": self.state.value,
            "revision": self.revision,
            "scope": self.scope,
            "reason": self.reason,
            "detail": self.detail,
            "examined": self.examined,
            "findings": self.findings,
            "duration_seconds": round(self.duration_seconds, 4),
        }

    def summary_line(self) -> str:
        """Return one human line naming the state, reason, scope, and counts.

        A reader who sees only ``[SKIP] Session End Validation`` cannot tell a
        gate that did not apply from one whose base ref would not resolve.
        """
        parts = [f"[{self.state.value}] {self.validator}"]
        if self.reason:
            parts.append(f"reason={self.reason}")
        if self.scope:
            parts.append(f"scope={self.scope}")
        if self.revision:
            parts.append(f"rev={self.revision}")
        if self.examined is not None:
            parts.append(f"examined={self.examined}")
        if self.findings:
            parts.append(f"findings={self.findings}")
        return " ".join(parts)

    def report_line(self) -> str:
        """Return :meth:`summary_line` plus the detail, as one greppable line.

        ``summary_line`` omits the detail. A non-pass path that prints only the
        summary names its state and reason but not its cause, so the reader
        cannot tell which file was unreadable or which lookup failed. The detail
        goes last as a JSON string: that keeps it on one line and keeps a quote
        inside it from splitting the field.
        """
        line = self.summary_line()
        if self.detail:
            line += f" detail={json.dumps(self.detail)}"
        return line


#: What a gate row may return. ``bool`` stays legal so the migration can move
#: one validator at a time; :func:`coerce_outcome` tags every bool it wraps so
#: the unmigrated rows stay countable rather than invisible.
GateResult = bool | CheckOutcome


def coerce_outcome(validator: str, result: object) -> CheckOutcome:
    """Adapt a validator's return value to a :class:`CheckOutcome`.

    A ``CheckOutcome`` passes through unchanged. A ``bool`` becomes ``PASS`` or
    ``FAIL``, tagged ``legacy.boolean_contract`` on the failing side. Anything
    else is ``UNKNOWN``: a validator that returned ``None`` or a string told the
    runner nothing, and guessing ``PASS`` for it is the defect this module
    exists to remove.
    """
    if isinstance(result, CheckOutcome):
        return result
    if isinstance(result, bool):
        if result:
            return CheckOutcome.passed(
                validator,
                revision=WORKING_TREE,
                scope="whole validator (unmigrated boolean contract)",
                detail="Validation passed",
            )
        return CheckOutcome.failed(
            validator, reason=REASON_LEGACY_BOOLEAN, detail="Validation failed"
        )
    return CheckOutcome.unknown(
        validator,
        reason=REASON_MALFORMED_OUTPUT,
        detail=(
            f"validator returned {type(result).__name__}, "
            "which is neither a bool nor a CheckOutcome"
        ),
    )


def worst_state(states: Iterable[EvidenceState]) -> EvidenceState:
    """Return the worst state in ``states`` by :data:`_PRECEDENCE`.

    An empty input is ``UNKNOWN``, never ``PASS``: nothing was observed, so
    there is no evidence to report. ``merge_verdicts`` and
    ``_worst_eligibility`` already default the same way in this tree.
    """
    seen = set(states)
    if not seen:
        return EvidenceState.UNKNOWN
    for candidate in _PRECEDENCE:
        if candidate in seen:
            return candidate
    raise ValueError(
        f"worst_state received unrecognized states: {sorted(str(state) for state in seen)}"
    )


@dataclass(frozen=True, slots=True)
class PolicyException:
    """A bounded, auditable licence for one non-``PASS`` state to not block.

    The justification is required, not optional: an exception nobody can review
    is not policy. ``validator`` accepts ``"*"`` to cover every row; ``reasons``
    empty means any reason code, and naming reasons narrows the licence to the
    ones a reviewer actually considered.
    """

    validator: str
    states: frozenset[EvidenceState]
    justification: str
    reasons: frozenset[str] = field(default_factory=frozenset)
    reference: str = ""

    def __post_init__(self) -> None:
        """Reject an exception that licenses nothing or explains nothing."""
        if not self.validator.strip():
            raise ValueError("PolicyException.validator must name a validator or '*'")
        if not self.states:
            raise ValueError(
                f"PolicyException for {self.validator!r} names no states, so it licenses nothing"
            )
        if EvidenceState.PASS in self.states:
            raise ValueError(
                f"PolicyException for {self.validator!r} names PASS, which every policy "
                "already accepts; an exception must license a state that blocks"
            )
        if not self.justification.strip():
            raise ValueError(
                f"PolicyException for {self.validator!r} requires a justification; "
                "an unexplained exception cannot be reviewed"
            )

    def covers(self, outcome: CheckOutcome) -> bool:
        """Return True when this exception licenses ``outcome``."""
        if self.validator not in ("*", outcome.validator):
            return False
        if outcome.state not in self.states:
            return False
        return not self.reasons or outcome.reason in self.reasons

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON-serializable form."""
        return {
            "validator": self.validator,
            "states": sorted(state.value for state in self.states),
            "reasons": sorted(self.reasons),
            "justification": self.justification,
            "reference": self.reference,
        }


@dataclass(frozen=True, slots=True)
class GatePolicy:
    """What a blocking gate accepts.

    The default accepts ``PASS`` and nothing else. ``SKIP``, ``BLOCKED``, and
    ``UNKNOWN`` block unless a :class:`PolicyException` names them.
    """

    exceptions: tuple[PolicyException, ...] = ()

    def accepts(self, outcome: CheckOutcome) -> bool:
        """Return True when ``outcome`` does not block the gate."""
        if outcome.state is EvidenceState.PASS:
            return True
        return any(exception.covers(outcome) for exception in self.exceptions)

    def rejected(self, outcomes: Iterable[CheckOutcome]) -> tuple[CheckOutcome, ...]:
        """Return the outcomes that block the gate, in input order."""
        return tuple(outcome for outcome in outcomes if not self.accepts(outcome))

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON-serializable form."""
        return {
            "accepted_without_exception": [EvidenceState.PASS.value],
            "exceptions": [exception.to_dict() for exception in self.exceptions],
        }


_ADVISORY_REFERENCE: Final = ".agents/governance/FAIL-OPEN-INVENTORY.md"

_HYGIENE_FINDINGS_WHY: Final = (
    "The subject is machine state, not this diff, and the pushing agent may not "
    "own it (issues #5061, #5111), so a finding must not refuse this push. The "
    "FAIL is still counted and printed."
)
_HYGIENE_LISTING_WHY: Final = (
    "With 'git worktree list' failed, the registered half of the scan is "
    "unavailable. The hygiene scan stays advisory, but it cannot report a clean run."
)
_HYGIENE_UNREADABLE_WHY: Final = (
    "An entry the scan could not read leaves the run partial. The hygiene scan "
    "stays advisory, but it cannot report a clean run."
)

#: One licence per (validator, state, reason): an advisory gate that keeps its
#: non-blocking verdict but reports it through the typed states instead of a
#: bare ``True`` (issue #5636). Each row is a decision the inventory already
#: recorded as ``B: keep advisory``; nothing here makes a gate stop blocking.
#: The reasons are pinned per row so a validator cannot widen its own licence
#: by inventing a new reason code. No row licenses ``UNKNOWN``: a missing
#: observation is ``BLOCKED`` here, because ``UNKNOWN`` stays unlicensed by
#: design (issue #5646).
_ADVISORY_LICENCES: Final[tuple[tuple[str, EvidenceState, str, str], ...]] = (
    *(
        row
        for validator in (
            "validate_serena_memory_worktree_scope",
            "validate_tmp_worktrees",
            "validate_in_root_worktrees",
        )
        for row in (
            (validator, EvidenceState.FAIL, REASON_ADVISORY_FINDINGS, _HYGIENE_FINDINGS_WHY),
            (validator, EvidenceState.BLOCKED, REASON_LISTING_FAILED, _HYGIENE_LISTING_WHY),
            (validator, EvidenceState.BLOCKED, REASON_ENTRIES_UNREADABLE, _HYGIENE_UNREADABLE_WHY),
        )
    ),
    (
        "validate_doc_date_drift",
        EvidenceState.FAIL,
        REASON_ADVISORY_FINDINGS,
        "Date and version drift is an author's reminder, not a defect proven in "
        "this diff. Promote to blocking only after the --tree backlog is zero.",
    ),
    (
        "validate_doc_date_drift",
        EvidenceState.BLOCKED,
        REASON_LISTING_FAILED,
        "A failed git read leaves the advisory scan unrun. It stays non-blocking "
        "and is counted as BLOCKED instead of PASS.",
    ),
    (
        "validate_canonical_citations",
        EvidenceState.FAIL,
        REASON_ADVISORY_FINDINGS,
        "Soft-warn by default: an uncited mirror-claim must not stop a push until "
        "the owner decides the row (inventory C). STRICT_CANONICAL_CHECK=1 blocks.",
    ),
    (
        "validate_canonical_citations",
        EvidenceState.BLOCKED,
        REASON_MALFORMED_OUTPUT,
        "The script exited 0 but printed no status token this wrapper recognizes. "
        "That was a pass before; it stays non-blocking and is now counted.",
    ),
    (
        "validate_spec_contradiction",
        EvidenceState.FAIL,
        REASON_ADVISORY_FINDINGS,
        "The contradiction heuristic runs under --advisory so a false positive "
        "never blocks the local pre-PR cycle (issue #1920).",
    ),
    (
        "validate_spec_contradiction",
        EvidenceState.BLOCKED,
        REASON_SCRIPT_FAILED,
        "Under --advisory a non-zero exit is a configuration error in a heuristic "
        "check. It was a pass before; it stays non-blocking and is now counted.",
    ),
    (
        "validate_spec_contradiction",
        EvidenceState.BLOCKED,
        REASON_MALFORMED_OUTPUT,
        "The script exited 0 but printed no status token this wrapper recognizes. "
        "That was a pass before; it stays non-blocking and is now counted.",
    ),
    (
        "validate_dash_prohibition",
        EvidenceState.BLOCKED,
        REASON_ENTRIES_UNREADABLE,
        "Decision D10 left the dash scan's narrowing past a blob git cannot read "
        "non-blocking, with each skipped file reported. The narrowing is now counted "
        "as BLOCKED instead of PASS. An unresolved base ref still blocks under CI.",
    ),
    (
        "validate_skill_page_freshness",
        EvidenceState.FAIL,
        REASON_ADVISORY_FINDINGS,
        "A changed skill fact with no page edit is a prompt to read the page, not "
        "proof it is wrong; a fact can change without changing what the page says. "
        "The blocking page check owns missing pages.",
    ),
    (
        "validate_skill_page_freshness",
        EvidenceState.BLOCKED,
        REASON_SCRIPT_FAILED,
        "git could not diff against the base ref, so nothing was compared. This "
        "advisory check reports the gap and does not block.",
    ),
    (
        "validate_yaml_style",
        EvidenceState.FAIL,
        REASON_ADVISORY_FINDINGS,
        "This gate reports style findings without failing (issue #2374). The FAIL "
        "is counted and printed, and the same validator's missing-yamllint BLOCKED "
        "is already licensed by name.",
    ),
    (
        "validate_yaml_style",
        EvidenceState.BLOCKED,
        REASON_SCRIPT_FAILED,
        "A yamllint configuration or usage error printed no finding, so nothing was "
        "examined. It was a PASS before; it stays non-blocking for this advisory "
        "gate and is now counted.",
    ),
    (
        "validate_review_marker",
        EvidenceState.FAIL,
        REASON_ADVISORY_FINDINGS,
        "Most pre-PR pushes are mid-development and have not run /review yet. "
        "REVIEW_MARKER_ENFORCED=1 blocks; /ship blocks regardless (issue #1938).",
    ),
    (
        "validate_active_plan_closeout",
        EvidenceState.FAIL,
        REASON_ADVISORY_FINDINGS,
        "A closeable plan is a housekeeping reminder, not a defect in this diff.",
    ),
    (
        "validate_active_plan_closeout",
        EvidenceState.BLOCKED,
        REASON_LOOKUP_FAILED,
        "The closeout check is a reminder. A failed 'gh issue view' must not "
        "refuse a push, but the run cannot claim it looked at every plan.",
    ),
)


def _advisory_exceptions() -> tuple[PolicyException, ...]:
    """Build one bounded :class:`PolicyException` per advisory licence row."""
    return tuple(
        PolicyException(
            validator=validator,
            states=frozenset({state}),
            reasons=frozenset({reason}),
            justification=justification,
            reference=_ADVISORY_REFERENCE,
        )
        for validator, state, reason, justification in _ADVISORY_LICENCES + _REFERENCE_REVIEW
    )


def default_pre_pr_policy() -> GatePolicy:
    """Return the policy the pre-PR gate runs under.

    Three exceptions, in the order they are constructed below.

    The first predates issue #5635: a gate that does not apply to this checkout
    has never blocked the push, so ``SKIP`` is licensed for every validator and
    ``.project-toolkit/devops/SHIFT-LEFT.md`` documents that.

    The other two are narrower and were added with the typed states. Each
    licenses ``BLOCKED`` for exactly one validator on exactly one reason code,
    ``tool.absent``: ``validate_workflow_yaml`` when actionlint is not on PATH,
    and ``validate_yaml_style`` when yamllint is not. Both tools are optional
    developer-machine installs rather than repository dependencies, and both
    gates were already non-blocking on their absence before the states existed;
    the licences make that prior behavior reviewable instead of implicit. The
    ``BLOCKED`` state is still recorded and still printed, so a degraded run and
    a clean one are distinguishable in the summary.

    ``UNKNOWN`` gets no exception at all, and ``BLOCKED`` gets none outside
    those two named pairs. An earlier version of this docstring said "one
    exception" and that ``BLOCKED`` got none, which the three
    :class:`PolicyException` constructions below contradicted on the same
    screen (issue #5646 item 4).
    """
    return GatePolicy(
        exceptions=(
            PolicyException(
                validator="*",
                states=frozenset({EvidenceState.SKIP}),
                justification=(
                    "A gate that does not apply to this checkout does not block the "
                    "push. ADR-042 expunged the PowerShell validators, so a downstream "
                    "install legitimately lacks scripts this repository ships, and "
                    "--quick plus the pre-push fast stage skip rows on purpose. Every "
                    "SKIP names a reason code, so a reader can tell which."
                ),
                reference=".project-toolkit/devops/SHIFT-LEFT.md",
            ),
            PolicyException(
                validator="validate_workflow_yaml",
                states=frozenset({EvidenceState.BLOCKED}),
                reasons=frozenset({REASON_TOOL_ABSENT}),
                justification=(
                    "actionlint is an optional developer-machine tool, not a "
                    "dependency this repository installs. lefthook already treats "
                    "its absence as DEGRADED rather than a failure, so blocking the "
                    "push here would stop every contributor who has not installed "
                    "it. The BLOCKED state is still recorded, so the summary "
                    "distinguishes a degraded run from a clean one instead of "
                    "reporting both as PASS."
                ),
                reference="lefthook.yml workflow-local-run",
            ),
            PolicyException(
                validator="validate_yaml_style",
                states=frozenset({EvidenceState.BLOCKED}),
                reasons=frozenset({REASON_TOOL_ABSENT}),
                justification=(
                    "yamllint is optional and this gate is advisory by design: it "
                    "reports style findings without failing (issue #2374). Its "
                    "absence therefore cannot be more blocking than its findings."
                ),
                reference="scripts/validation/checks_tooling.py validate_yaml_style",
            ),
        )
    )


def pre_pr_policy() -> GatePolicy:
    """Return the policy ``pre_pr.py`` runs under: the base policy plus advisory licences.

    :func:`default_pre_pr_policy` is unchanged and still carries exactly three
    exceptions, none of which licenses ``FAIL`` or ``UNKNOWN``. This adds one
    bounded :class:`PolicyException` per advisory licence so an
    advisory gate can report a finding or a missing observation through the
    typed states and still not block (issue #5636).

    Two invariants hold and are pinned by
    ``tests/validation/test_evidence_advisory_licences.py``: ``UNKNOWN`` is
    licensed by nothing, here or in the base policy, because that is the state
    that would put unreadable evidence back on the accept side (issue #5646);
    and every advisory licence names one validator, one state, and one reason,
    so a validator cannot widen its own licence by inventing a reason code.
    """
    return GatePolicy(exceptions=(*default_pre_pr_policy().exceptions, *_advisory_exceptions()))


_REFERENCE_REVIEW: Final = (
    (
        "validate_skill_reference_review",
        EvidenceState.FAIL,
        REASON_ADVISORY_FINDINGS,
        "An overdue date calls for a reference review (issue #7825).",
    ),
    (
        "validate_skill_reference_review",
        EvidenceState.BLOCKED,
        REASON_LISTING_FAILED,
        "Git could not list changes for the reference review advisory.",
    ),
    (
        "validate_skill_reference_review",
        EvidenceState.BLOCKED,
        REASON_ENTRIES_UNREADABLE,
        "An unreadable changed reference leaves this advisory scan incomplete.",
    ),
)


@dataclass(frozen=True, slots=True)
class AggregateOutcome:
    """A parent's state plus every child state that produced it.

    The children are kept rather than reduced to counters: a summary that
    reports only "3 skipped" cannot answer which three, and the reason codes
    are the actionable part.
    """

    name: str
    state: EvidenceState
    outcomes: tuple[CheckOutcome, ...]
    rejected: tuple[CheckOutcome, ...]
    policy: GatePolicy
    duration_seconds: float = 0.0

    @property
    def blocking(self) -> bool:
        """Return True when at least one child blocks under the policy."""
        return bool(self.rejected)

    def counts(self) -> dict[str, int]:
        """Return the per-state child counts, every state present at zero."""
        tally = {state.value: 0 for state in EvidenceState}
        for outcome in self.outcomes:
            tally[outcome.state.value] += 1
        return tally

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON-serializable summary a consumer parses."""
        return {
            "name": self.name,
            "state": self.state.value,
            "blocking": self.blocking,
            "exit_code": exit_code_for(self),
            "duration_seconds": round(self.duration_seconds, 4),
            "counts": self.counts(),
            "policy": self.policy.to_dict(),
            "results": [outcome.to_dict() for outcome in self.outcomes],
            "rejected": [outcome.to_dict() for outcome in self.rejected],
        }


def aggregate(
    name: str,
    outcomes: Iterable[CheckOutcome],
    policy: GatePolicy | None = None,
    duration_seconds: float = 0.0,
) -> AggregateOutcome:
    """Reduce child outcomes to one parent state without losing the children.

    The parent state is the worst child by :data:`_PRECEDENCE`. An empty child
    set aggregates to ``UNKNOWN``: a run that examined nothing proved nothing.
    """
    resolved_policy = GatePolicy() if policy is None else policy
    children = tuple(outcomes)
    if not children:
        # worst_state() already calls the empty set UNKNOWN, but an empty
        # ``rejected`` leaves ``blocking`` False and ``exit_code_for`` at 0, so
        # a runner that executed no gate at all would report success. That is
        # the exact fail-open this contract exists to remove, reached through
        # the aggregate rather than through a validator. Materialise the
        # finding as a child so the state, the counts, the serialized results,
        # the blocking guidance, and the exit code all agree (issue #5635).
        children = (
            CheckOutcome.unknown(
                name,
                reason=REASON_NO_OUTCOMES,
                scope="no validator produced an outcome",
                examined=0,
                detail=("the run produced no outcomes, so it examined nothing and proved nothing"),
            ),
        )
    return AggregateOutcome(
        name=name,
        state=worst_state(outcome.state for outcome in children),
        outcomes=children,
        rejected=resolved_policy.rejected(children),
        policy=resolved_policy,
        duration_seconds=duration_seconds,
    )


def exit_code_for(summary: AggregateOutcome) -> int:
    """Map a blocking aggregate to its ADR-035 exit code.

    ``0`` when nothing blocks. Otherwise the worst blocking state decides:
    ``FAIL`` and ``UNKNOWN`` are logic errors (``1``), ``BLOCKED`` is an
    external dependency (``3``), and a rejected ``SKIP`` is a configuration
    error (``2``) because the run was asked for a check this checkout cannot
    supply.

    ``BLOCKED`` splits once more. ADR-035 line 58 reserves ``4`` for
    authentication and authorization errors precisely so the reader is sent to
    re-authenticate rather than to install a missing dependency, and
    :data:`REASON_AUTH_UNAVAILABLE` is the reason code that says which one this
    is. Before issue #5646 item 5 that constant was defined and exported but
    mapped to nothing, so an expired token exited ``1`` and pointed the reader
    at a violation that does not exist.

    Auth is checked only inside ``BLOCKED`` and only among the outcomes at the
    worst blocking state. A proven ``FAIL`` elsewhere in the same run still
    outranks it, per :data:`_PRECEDENCE`: a violation is more actionable than a
    credential, and reporting ``4`` would send the reader to a login prompt
    while a real defect went unmentioned.
    """
    if not summary.rejected:
        return 0
    blocking = worst_state(outcome.state for outcome in summary.rejected)
    if blocking is EvidenceState.BLOCKED:
        if any(
            outcome.state is EvidenceState.BLOCKED and outcome.reason == REASON_AUTH_UNAVAILABLE
            for outcome in summary.rejected
        ):
            return 4
        return 3
    if blocking is EvidenceState.SKIP:
        return 2
    return 1
