# taste-lint: ignore file-size. Just over the 500-line ceiling, and fewer than half
# those lines are code: the rest are the per-negative-control rationale issue #5423
# requires every capability cell and classifier to carry. Splitting the parser away
# from the record it validates would route the fail-closed contract, every VERIFIED
# path through HarnessCapabilityError, across an import seam. That contract is the
# property this file exists to keep checkable in one place.
"""Per-harness capability matrix for the #5422 orchestration experiment.

This module is a *capability probe*, not a benchmark (issue #5423). It records,
per harness, whether a runtime control is `VERIFIED`, `UNSUPPORTED`, or
`UNVERIFIED`, and derives whether a Codex-vs-Copilot comparison for each #5422
arm is matched. It changes no defaults, adds no provider, and pins no model.

Authority boundary (do not fork): the transport registry
`scripts/eval/_providers.py::_REGISTRY` and the pricing registry
`scripts/eval/_eval_common.py::MODEL_PRICING_RATES_USD_PER_1K_TOKENS`
(as of `PRICING_RATE_AS_OF`) remain the single source of truth for providers,
models, and pricing. This module records *capability evidence* only and never
copies those tables. `supported_models` here is the set observed live during a
probe, not a model registry.

Fail-closed contract (the point of #5423): a status of `VERIFIED` is only ever
produced from backend runtime evidence. Configuration echo, a matching model
label, a missing runtime version, or malformed metadata can never yield
`VERIFIED`; they raise `HarnessCapabilityError` or resolve to `UNVERIFIED`.
"""

from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path

from _behavioral_effort import (
    BEHAVIORAL_HARNESS,
    BehavioralEffort,
    BehavioralEffortError,
    behavioral_effort_dict,
    models_verified,
    parse_behavioral_effort,
)
from _pending_live_probes import PendingLiveProbe, PendingProbeError, load_pending_probes

SCHEMA_VERSION = 1


class HarnessCapabilityError(ValueError):
    """The capability matrix document or a record is invalid.

    Raised instead of degrading to a permissive default. Negative control 7
    (malformed metadata fails closed) depends on every parse and validation
    path routing through this exception rather than returning a fallback.
    """


class CapabilityStatus(str, Enum):
    """Per-capability verification state (issue #5423 "Capability record")."""

    VERIFIED = "VERIFIED"
    UNSUPPORTED = "UNSUPPORTED"
    UNVERIFIED = "UNVERIFIED"


class EvidenceKind(str, Enum):
    """Where a capability claim comes from.

    Only `BACKEND` evidence (resolved model id, backend transcript, runtime
    event stream) can support `VERIFIED`. `CLIENT_ECHO` is the request or
    config reflected back; `CONFIG` is a static registry value; `NONE` is no
    evidence at all. Negative control 2 (client/schema echo is not backend
    evidence) is enforced by refusing `VERIFIED` for any non-`BACKEND` kind.
    """

    BACKEND = "backend"
    #: Thinking tokens rise with the requested effort (`_behavioral_effort`). Valid only for
    #: the Claude harness's `effort_override`: it shows the flag changes behavior, never
    #: which value the backend served. Weaker than `BACKEND`, and labeled so in every report.
    BEHAVIORAL = "behavioral"
    CLIENT_ECHO = "client_echo"
    CONFIG = "config"
    NONE = "none"


class ArmEligibility(str, Enum):
    """Matched-comparison eligibility for one harness against a peer (#5423)."""

    ELIGIBLE_MATCHED = "ELIGIBLE_MATCHED"
    ELIGIBLE_UNMATCHED = "ELIGIBLE_UNMATCHED"
    UNSUPPORTED = "UNSUPPORTED"
    UNVERIFIED = "UNVERIFIED"


CAPABILITY_KEYS: tuple[str, ...] = (
    "model_override",
    "effort_override",
    "subagent_support",
    "concurrency_limit",
    "parent_child_override",
    "reviewer_isolation",
    "single_agent",
    "fresh_session",
    "durable_artifact_handoff",
    "context_reset_observability",
    "sol_ultra",
)


@dataclass(frozen=True, slots=True)
class Capability:
    """One capability cell: status, where the evidence came from, and detail.

    `value` carries a scalar measurement where a capability has one (the
    verified maximum concurrency for `concurrency_limit`); it is `None`
    otherwise.
    """

    status: CapabilityStatus
    evidence: EvidenceKind
    detail: str = ""
    value: int | None = None
    probe_command: str = ""
    date: str = ""


@dataclass(frozen=True, slots=True)
class HarnessCapabilityRecord:
    """A machine-readable capability record for one harness (issue #5423)."""

    harness: str
    version: str
    version_evidence: EvidenceKind
    supported_models: tuple[str, ...]
    supported_efforts: tuple[str, ...]
    capabilities: Mapping[str, Capability]
    tool_sandbox_constraints: str
    telemetry_fields: tuple[str, ...]
    failure_retry_behavior: str
    probe_command: str
    date: str
    pending_live_probes: tuple[PendingLiveProbe, ...] = ()
    #: Owner direction (2026-10-03): the harness is out of eval support. Its
    #: cells stay as history, it is never a peer for a matched comparison, and
    #: every arm reads UNSUPPORTED for it.
    dropped: bool = False
    #: Owner decision (2026-10-23, Amendment 3): results per harness are never pooled, so a
    #: standalone harness is not a peer for a matched comparison and has no peer. It is
    #: still classified against itself, so an arm it cannot run is not eligible, and the
    #: best it reaches is `ELIGIBLE_UNMATCHED`.
    standalone: bool = False
    #: Per-model thinking-token counts behind a `behavioral` effort claim (Claude only).
    effort_behavioral: BehavioralEffort | None = None


@dataclass(frozen=True, slots=True)
class Arm:
    """A #5422 competing-hypothesis arm and the capabilities it requires.

    `required_models` is a tuple of any-of token groups: every group must be
    satisfied by both harnesses being compared, but any one token inside a
    group is enough. A record satisfies a group when some id in its
    `supported_models`, split on `-`, contains one of the group's tokens as
    a whole path segment (`_satisfies_model_groups`), not as a substring, so
    a model named `solar-1` does not satisfy a `"sol"` requirement.
    """

    arm_id: str
    summary: str
    required: tuple[str, ...]
    match_values: tuple[str, ...]
    required_models: tuple[tuple[str, ...], ...] = ()


# The six #5422 arms A-F, quoted from issue #5422 "Competing hypotheses" and
# read on 2026-08-31. `match_values` names capability cells whose scalar value
# must be equal across two harnesses for a matched comparison, because the
# #5422 "Fairness contract" holds maximum concurrency constant for the direct
# worker comparisons (arms A-D).
ARMS: tuple[Arm, ...] = (
    Arm(
        "A",
        "Sol fan-out: Sol medium parent, <=3 concurrent Sol low/medium "
        "children, parent integrates and verifies.",
        (
            "model_override",
            "effort_override",
            "subagent_support",
            "concurrency_limit",
            "parent_child_override",
        ),
        ("concurrency_limit",),
        (("sol",),),
    ),
    Arm(
        "B",
        "Heterogeneous routing: Sol orchestrator, <=3 Luna/Terra workers, "
        "Sol review and integration with an isolated reviewer.",
        (
            "model_override",
            "subagent_support",
            "concurrency_limit",
            "parent_child_override",
            "reviewer_isolation",
        ),
        ("concurrency_limit",),
        (("sol",), ("luna", "terra")),
    ),
    Arm(
        "C",
        "Luna high worker isolation: Arm A topology with Sol low replaced by "
        "Luna high for identical bounded work.",
        (
            "model_override",
            "effort_override",
            "subagent_support",
            "concurrency_limit",
            "parent_child_override",
        ),
        ("concurrency_limit",),
        (("sol",), ("luna",)),
    ),
    Arm(
        "D",
        "Terra high worker/fallback: hold parent and topology, test Terra "
        "high on bounded and pre-classified fallback work.",
        (
            "model_override",
            "effort_override",
            "subagent_support",
            "concurrency_limit",
            "parent_child_override",
        ),
        ("concurrency_limit",),
        (("sol",), ("terra",)),
    ),
    Arm(
        "E",
        "Single-agent deep-reasoning Sol: one Sol configuration, no implementation subagents.",
        (
            "model_override",
            "effort_override",
            "single_agent",
        ),
        (),
        (("sol",),),
    ),
    Arm(
        "F",
        "Durable plan then fresh single Sol: planning subagents finalize "
        "implementation-plan.md, a fresh single-agent context executes it.",
        (
            "subagent_support",
            "durable_artifact_handoff",
            "fresh_session",
            "single_agent",
        ),
        (),
        (("sol",),),
    ),
)


def classify_override(
    requested: str,
    observed: str | None,
    evidence: EvidenceKind,
    *,
    parent_value: str | None = None,
) -> CapabilityStatus:
    """Verify a requested model or effort was honored by the backend.

    Enforces four negative controls across three checks:
      * control 2: non-`BACKEND` evidence (an echo of the request or config)
        never verifies;
      * an equal-value request (`requested == parent_value`) never verifies,
        even when the backend reports that same value. This closes a gap
        identified after PR #5547 shipped (issue #5423, reopened comment
        2026-09-04): when a child asks for the value it would already have
        inherited, an observed match is indistinguishable from the override
        mechanism never running at all. Only a child request that *differs*
        from the parent can discriminate "honored" from "silently
        inherited", so callers driving a real probe must always vary the
        child request from the parent's value;
      * controls 3/5: a backend value that does not equal the request never
        verifies. This is the single check that enforces both "the observed
        value simply is not what was asked for" and "the child silently
        inherited `parent_value` while a different value was requested": an
        inherited value is by definition not the requested one, so it fails
        the same comparison. An earlier separate inherit branch here was
        removed as subsumed; it could not change any verdict, so it read as
        a guard while enforcing nothing.

    Returns `VERIFIED` only when the backend reported exactly the requested
    value, that value differed from the parent's (or there was no parent to
    compare against), and it did not fall back to the parent. Returns
    `UNVERIFIED` otherwise. Callers that know the harness rejects a control
    outright record `UNSUPPORTED` directly; this helper never invents
    `UNSUPPORTED`.
    """
    if evidence is not EvidenceKind.BACKEND:
        return CapabilityStatus.UNVERIFIED
    if parent_value is not None and requested == parent_value:
        return CapabilityStatus.UNVERIFIED
    if not observed:
        return CapabilityStatus.UNVERIFIED
    if observed != requested:
        return CapabilityStatus.UNVERIFIED
    return CapabilityStatus.VERIFIED


def classify_behavioral_effort(
    evidence: BehavioralEffort | None, pinned_version: str, models: Sequence[str]
) -> CapabilityStatus:
    """Claude effort control from thinking tokens (Amendment 4). Never invents `UNSUPPORTED`.

    `VERIFIED` only when every model in `models` has thinking tokens strictly increasing
    across low, medium, and high on `pinned_version`. A tie, an inversion, a missing level
    or model, or a version mismatch gives `UNVERIFIED`. It shows the flag changes behavior,
    not which value was served, so the evidence kind is `BEHAVIORAL`, never `BACKEND`.
    """
    verified = models_verified(evidence, pinned_version, models)
    return CapabilityStatus.VERIFIED if verified else CapabilityStatus.UNVERIFIED


def classify_reviewer_isolation(
    reviewer_context: str,
    producer_private: Sequence[str],
    evidence: EvidenceKind,
) -> CapabilityStatus:
    """Verify a reviewer did not receive producer-private context.

    Negative control 6: claimed reviewer isolation must fail if the reviewer
    receives producer-private context. Returns `VERIFIED` only when the
    evidence is backend and no private token appears in the reviewer context.
    """
    if evidence is not EvidenceKind.BACKEND:
        return CapabilityStatus.UNVERIFIED
    for token in producer_private:
        if token and token in reviewer_context:
            return CapabilityStatus.UNVERIFIED
    return CapabilityStatus.VERIFIED


#: Claude model segments and the Sol, Luna, or Terra role each one fills in the routing
#: benchmark (Amendment 3 of `evals/routing-benchmark/PREDICTIONS.md`, owner decision D10
#: on 2026-10-23). A mapping of roles, never of capability: it lets the arm definitions,
#: which name roles, apply to `claude-opus-5-5`, `claude-haiku-5-5`, and
#: `claude-sonnet-5-5`. It applies only to ids that start with `claude-`.
_CLAUDE_ROLE_FAMILY: Mapping[str, str] = {"opus": "sol", "haiku": "luna", "sonnet": "terra"}


def _model_family_tokens(model_id: str) -> frozenset[str]:
    """Split a model id into its `-`-separated path segments, plus a Claude role alias.

    Whole-segment membership, not substring search: `"solar-1".split("-")`
    is `{"solar", "1"}`, which does not contain `"sol"`, so a model named
    `solar-1` cannot satisfy a `"sol"` family requirement by aliasing.

    A `claude-` id also carries the role its model segment fills (`opus` is `sol`),
    so `claude-opus-5-5` satisfies a `"sol"` requirement. An id such as `opus-5-5`
    with no `claude-` prefix gets no alias.
    """
    tokens = frozenset(model_id.split("-"))
    if not model_id.startswith("claude-"):
        return tokens
    return tokens | {role for segment, role in _CLAUDE_ROLE_FAMILY.items() if segment in tokens}


def _satisfies_model_group(models: Sequence[str], tokens: Sequence[str]) -> bool:
    return any(_model_family_tokens(model) & frozenset(tokens) for model in models)


def _satisfies_model_groups(
    record: HarnessCapabilityRecord, groups: Sequence[Sequence[str]]
) -> bool:
    """Return whether `record.supported_models` covers every any-of group."""
    return all(_satisfies_model_group(record.supported_models, group) for group in groups)


def _arm_status(record: HarnessCapabilityRecord, key: str, arm: Arm) -> CapabilityStatus:
    """The cell status, except behavioral effort is judged per model the arm needs.

    A Claude effort cell stays `UNVERIFIED` when any model fails, yet an arm that needs only
    models that passed is still eligible. For each of the arm's model groups, some
    supported model in the group must be behaviorally verified. Never applies to Codex.
    """
    status = record.capabilities[key].status
    if key != "effort_override" or status is CapabilityStatus.VERIFIED:
        return status
    if record.harness != BEHAVIORAL_HARNESS or record.effort_behavioral is None:
        return status
    for group in arm.required_models:
        candidates = [m for m in record.supported_models if _model_family_tokens(m) & set(group)]
        if not any(
            models_verified(record.effort_behavioral, record.version, [m]) for m in candidates
        ):
            return status
    return CapabilityStatus.VERIFIED if arm.required_models else status


def derive_arm_eligibility(
    arm: Arm,
    harness: HarnessCapabilityRecord,
    peer: HarnessCapabilityRecord,
) -> ArmEligibility:
    """Classify one harness for one arm relative to a peer harness.

    Precedence (issue #5423 "Matched-comparison eligibility"):
      1. any required capability `UNSUPPORTED` in either harness -> UNSUPPORTED;
      2. any required capability `UNVERIFIED` in either harness -> UNVERIFIED;
      3. either harness misses one of `arm.required_models`'s token groups in
         its own `supported_models` -> UNVERIFIED, not UNSUPPORTED: a harness
         that never ran the arm's model family (for example Copilot routed
         through GitHub, which returned HTTP 402 before any Sol call) has not
         been shown unable to run it, only unobserved running it;
      4. all required capabilities `VERIFIED` in both, but a `match_values`
         scalar differs -> ELIGIBLE_UNMATCHED (a material harness difference
         blocks causal comparison);
      5. otherwise -> ELIGIBLE_MATCHED.

    A matched result is reachable only through step 5, which requires backend
    `VERIFIED` on both sides and both sides' `supported_models` covering the
    arm's model families. Negative control 8 (never infer parity from a
    matching model label) still holds: step 3 can only ever downgrade toward
    `UNVERIFIED`, never promote toward `ELIGIBLE_MATCHED`, so two harnesses
    reporting the same model but an `UNVERIFIED` required capability still
    resolve to `UNVERIFIED`, not matched.
    """
    statuses = [_arm_status(harness, key, arm) for key in arm.required]
    statuses += [_arm_status(peer, key, arm) for key in arm.required]
    if CapabilityStatus.UNSUPPORTED in statuses:
        return ArmEligibility.UNSUPPORTED
    if CapabilityStatus.UNVERIFIED in statuses:
        return ArmEligibility.UNVERIFIED
    if arm.required_models and (
        not _satisfies_model_groups(harness, arm.required_models)
        or not _satisfies_model_groups(peer, arm.required_models)
    ):
        return ArmEligibility.UNVERIFIED
    for key in arm.match_values:
        if harness.capabilities[key].value != peer.capabilities[key].value:
            return ArmEligibility.ELIGIBLE_UNMATCHED
    return ArmEligibility.ELIGIBLE_MATCHED


def _mapping(value: object, field: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise HarnessCapabilityError(f"{field} must be an object")
    return value


def _string(value: object, field: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str) or (not value and not allow_empty):
        raise HarnessCapabilityError(f"{field} must be a non-empty string")
    return value


def _string_tuple(value: object, field: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        raise HarnessCapabilityError(f"{field} must be an array of strings")
    return tuple(value)


def _enum(enum: type[Enum], value: object, field: str) -> Enum:
    try:
        return enum(value)
    except ValueError as exc:
        raise HarnessCapabilityError(f"{field} is not a valid {enum.__name__}") from exc


def _load_capability(value: object, field: str) -> Capability:
    raw = _mapping(value, field)
    status = _enum(CapabilityStatus, raw.get("status"), f"{field}.status")
    evidence = _enum(EvidenceKind, raw.get("evidence"), f"{field}.evidence")
    detail = _string(raw.get("detail", ""), f"{field}.detail", allow_empty=True)
    scalar = raw.get("value")
    if scalar is not None and (isinstance(scalar, bool) or not isinstance(scalar, int)):
        raise HarnessCapabilityError(f"{field}.value must be an integer or null")
    probe_command = _string(
        raw.get("probe_command", ""),
        f"{field}.probe_command",
        allow_empty=True,
    )
    date = _string(raw.get("date", ""), f"{field}.date", allow_empty=True)
    return Capability(
        status=CapabilityStatus(status),
        evidence=EvidenceKind(evidence),
        detail=detail,
        value=scalar,
        probe_command=probe_command,
        date=date,
    )


def _pending_probes(raw: Mapping[str, object], field: str) -> tuple[PendingLiveProbe, ...]:
    try:
        loaded: tuple[PendingLiveProbe, ...] = load_pending_probes(raw.get("pending_live_probes"))
    except PendingProbeError as exc:
        raise HarnessCapabilityError(f"{field}: {exc}") from exc
    return loaded


def _load_record(value: object, index: int) -> HarnessCapabilityRecord:
    field = f"harnesses[{index}]"
    raw = _mapping(value, field)
    capabilities_raw = _mapping(raw.get("capabilities"), f"{field}.capabilities")
    missing = [key for key in CAPABILITY_KEYS if key not in capabilities_raw]
    if missing:
        raise HarnessCapabilityError(f"{field}.capabilities is missing keys: {missing}")
    unknown = [key for key in capabilities_raw if key not in CAPABILITY_KEYS]
    if unknown:
        raise HarnessCapabilityError(f"{field}.capabilities has unknown keys: {unknown}")
    capabilities = {
        key: _load_capability(capabilities_raw[key], f"{field}.capabilities.{key}")
        for key in CAPABILITY_KEYS
    }
    record = HarnessCapabilityRecord(
        harness=_string(raw.get("harness"), f"{field}.harness"),
        version=_string(raw.get("version", ""), f"{field}.version", allow_empty=True),
        version_evidence=EvidenceKind(
            _enum(EvidenceKind, raw.get("version_evidence"), f"{field}.version_evidence")
        ),
        supported_models=_string_tuple(
            raw.get("supported_models", []), f"{field}.supported_models"
        ),
        supported_efforts=_string_tuple(
            raw.get("supported_efforts", []), f"{field}.supported_efforts"
        ),
        capabilities=capabilities,
        tool_sandbox_constraints=_string(
            raw.get("tool_sandbox_constraints", ""),
            f"{field}.tool_sandbox_constraints",
            allow_empty=True,
        ),
        telemetry_fields=_string_tuple(
            raw.get("telemetry_fields", []), f"{field}.telemetry_fields"
        ),
        failure_retry_behavior=_string(
            raw.get("failure_retry_behavior", ""),
            f"{field}.failure_retry_behavior",
            allow_empty=True,
        ),
        probe_command=_string(
            raw.get("probe_command", ""), f"{field}.probe_command", allow_empty=True
        ),
        date=_string(raw.get("date"), f"{field}.date"),
        pending_live_probes=_pending_probes(raw, field),
        dropped=_bool_field(raw, "dropped", field),
        standalone=_bool_field(raw, "standalone", field),
        effort_behavioral=_behavioral(raw, field),
    )
    validate_record(record)
    return record


def _validate_behavioral(record: HarnessCapabilityRecord) -> None:
    """Behavioral evidence is valid only for the Claude harness's effort_override (D12)."""
    for key, capability in record.capabilities.items():
        if capability.evidence is not EvidenceKind.BEHAVIORAL:
            continue
        if record.harness != BEHAVIORAL_HARNESS or key != "effort_override":
            raise HarnessCapabilityError(
                f"{record.harness}.{key} uses behavioral evidence, which only the "
                f"{BEHAVIORAL_HARNESS} effort_override may use"
            )
        if capability.status is CapabilityStatus.VERIFIED and not models_verified(
            record.effort_behavioral, record.version, record.supported_models
        ):
            raise HarnessCapabilityError(
                f"{record.harness}.{key} is VERIFIED(behavioral) but not every supported model "
                "has strictly increasing thinking tokens on the pinned version"
            )
    if record.effort_behavioral is not None and record.harness != BEHAVIORAL_HARNESS:
        raise HarnessCapabilityError(
            f"{record.harness} carries behavioral effort data, which only {BEHAVIORAL_HARNESS} may"
        )


def validate_record(record: HarnessCapabilityRecord) -> None:
    """Fail closed on any record that would let a label masquerade as evidence.

    Raises `HarnessCapabilityError` when:
      * control 1: the runtime version is empty but a capability is `VERIFIED`
        (missing runtime identity cannot become verified);
      * control 2: a `VERIFIED` capability is not backed by `BACKEND` evidence;
      * `concurrency_limit` is `VERIFIED` without a positive integer value;
      * control 4: `sol_ultra` is `VERIFIED` without a detail naming the exact
        selectable control (an alias with no direct evidence is refused).
    """
    if not record.harness:
        raise HarnessCapabilityError("record harness must be non-empty")
    has_identity = bool(record.version) and record.version_evidence is EvidenceKind.BACKEND
    _validate_behavioral(record)
    for key, capability in record.capabilities.items():
        verified = capability.status is CapabilityStatus.VERIFIED
        behavioral = capability.evidence is EvidenceKind.BEHAVIORAL
        if verified and capability.evidence is not EvidenceKind.BACKEND and not behavioral:
            raise HarnessCapabilityError(
                f"{record.harness}.{key} is VERIFIED without backend evidence"
            )
        if verified and not has_identity:
            raise HarnessCapabilityError(
                f"{record.harness}.{key} is VERIFIED without a backend runtime version"
            )
    concurrency = record.capabilities["concurrency_limit"]
    if concurrency.status is CapabilityStatus.VERIFIED and (
        concurrency.value is None or concurrency.value < 1
    ):
        raise HarnessCapabilityError(
            f"{record.harness}.concurrency_limit is VERIFIED without a positive value"
        )
    sol_ultra = record.capabilities["sol_ultra"]
    if sol_ultra.status is CapabilityStatus.VERIFIED and not sol_ultra.detail.strip():
        raise HarnessCapabilityError(
            f"{record.harness}.sol_ultra is VERIFIED without naming its exact control"
        )


def load_matrix(path: Path) -> list[HarnessCapabilityRecord]:
    """Load and validate a capability matrix document, failing closed."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HarnessCapabilityError(f"could not read matrix: {exc}") from exc
    root = _mapping(payload, "matrix document")
    if root.get("schema_version") != SCHEMA_VERSION:
        raise HarnessCapabilityError(f"schema_version must be {SCHEMA_VERSION}")
    raw_records = root.get("harnesses")
    if not isinstance(raw_records, list) or not raw_records:
        raise HarnessCapabilityError("harnesses must be a non-empty array")
    records: list[HarnessCapabilityRecord] = []
    seen: set[str] = set()
    for index, value in enumerate(raw_records):
        record = _load_record(value, index)
        if record.harness in seen:
            raise HarnessCapabilityError(f"duplicate harness: {record.harness}")
        seen.add(record.harness)
        records.append(record)
    return records


def apply_version_probe(record: HarnessCapabilityRecord, version: str) -> HarnessCapabilityRecord:
    """Return a record whose runtime version came from a live backend probe.

    The probe reads `<cli> --version`, so the version alone is `BACKEND`
    evidence of runtime identity. It does not flip any behavioral capability to
    `VERIFIED`; those require live behavioral probes this module does not run.
    """
    return replace(record, version=version, version_evidence=EvidenceKind.BACKEND)


def apply_behavioral_probe(
    record: HarnessCapabilityRecord,
    capability_key: str,
    result: Capability,
    *,
    reported_value: str | None = None,
    probe_command: str | None = None,
    date: str | None = None,
) -> HarnessCapabilityRecord:
    """Apply live evidence and provenance to a complete capability record."""
    if capability_key not in CAPABILITY_KEYS:
        raise HarnessCapabilityError(f"unknown capability: {capability_key}")
    if probe_command is not None or date is not None:
        result = replace(
            result,
            probe_command=result.probe_command if probe_command is None else probe_command,
            date=result.date if date is None else date,
        )
    capabilities = dict(record.capabilities)
    capabilities[capability_key] = result
    models = record.supported_models
    efforts = record.supported_efforts
    if result.status is CapabilityStatus.VERIFIED and reported_value:
        if capability_key == "model_override" and reported_value not in models:
            models = (*models, reported_value)
        if capability_key == "effort_override" and reported_value not in efforts:
            efforts = (*efforts, reported_value)
    updated = replace(
        record,
        supported_models=models,
        supported_efforts=efforts,
        capabilities=capabilities,
        probe_command=record.probe_command if probe_command is None else probe_command,
        date=record.date if date is None else date,
    )
    validate_record(updated)
    return updated


def _capability_dict(capability: Capability) -> dict[str, object]:
    result: dict[str, object] = {
        "status": capability.status.value,
        "evidence": capability.evidence.value,
        "detail": capability.detail,
        "value": capability.value,
    }
    if capability.probe_command:
        result["probe_command"] = capability.probe_command
    if capability.date:
        result["date"] = capability.date
    return result


def _behavioral(raw: Mapping[str, object], field: str) -> BehavioralEffort | None:
    try:
        return parse_behavioral_effort(raw.get("effort_behavioral"), f"{field}.effort_behavioral")
    except BehavioralEffortError as exc:
        raise HarnessCapabilityError(str(exc)) from exc


def _bool_field(raw: Mapping[str, object], key: str, field: str) -> bool:
    value = raw.get(key, False)
    if not isinstance(value, bool):
        raise HarnessCapabilityError(f"{field}.{key} must be a boolean")
    return value


def _record_dict(record: HarnessCapabilityRecord) -> dict[str, object]:
    result: dict[str, object] = {
        "harness": record.harness,
        "version": record.version,
        "version_evidence": record.version_evidence.value,
        "supported_models": list(record.supported_models),
        "supported_efforts": list(record.supported_efforts),
        "capabilities": {
            key: _capability_dict(record.capabilities[key]) for key in CAPABILITY_KEYS
        },
        "tool_sandbox_constraints": record.tool_sandbox_constraints,
        "telemetry_fields": list(record.telemetry_fields),
        "failure_retry_behavior": record.failure_retry_behavior,
        "probe_command": record.probe_command,
        "date": record.date,
    }
    if record.pending_live_probes:
        result["pending_live_probes"] = [p.as_dict() for p in record.pending_live_probes]
    if record.dropped:
        result["dropped"] = True
    if record.standalone:
        result["standalone"] = True
    if record.effort_behavioral is not None:
        result["effort_behavioral"] = behavioral_effort_dict(record.effort_behavioral)
    return result


# Most restrictive first. `_worst_eligibility` walks this order, so a harness
# reaches `ELIGIBLE_MATCHED` only when every peer agrees.
_ELIGIBILITY_PRECEDENCE: tuple[ArmEligibility, ...] = (
    ArmEligibility.UNSUPPORTED,
    ArmEligibility.UNVERIFIED,
    ArmEligibility.ELIGIBLE_UNMATCHED,
    ArmEligibility.ELIGIBLE_MATCHED,
)


def _worst_eligibility(verdicts: Sequence[ArmEligibility]) -> ArmEligibility:
    """Return the most restrictive verdict in `verdicts`.

    A harness is only matched for an arm when it is matched against *every*
    peer in the matrix. Reducing over the first peer alone reports a matched
    comparison while an incompatible third harness sits unexamined in the same
    document, which is the misleading A/B evidence #5422 forbids.
    """
    for candidate in _ELIGIBILITY_PRECEDENCE:
        if candidate in verdicts:
            return candidate
    return ArmEligibility.UNVERIFIED


def _record_eligibility(
    arm: Arm, harness: HarnessCapabilityRecord, records: Sequence[HarnessCapabilityRecord]
) -> ArmEligibility:
    """Eligibility of one harness for one arm against the active peers.

    A dropped harness is UNSUPPORTED and is nobody's peer. A standalone harness
    has no peer and is nobody's peer. An active harness with no active peer is
    checked against itself: capabilities and models must still be VERIFIED, but a
    comparison across harnesses is impossible, so the best it reaches is
    `ELIGIBLE_UNMATCHED` (a within-harness comparison only).
    """
    if harness.dropped:
        return ArmEligibility.UNSUPPORTED
    peers = [
        r
        for r in records
        if r.harness != harness.harness
        and not r.dropped
        and not r.standalone
        and not harness.standalone
    ]
    if not peers:
        alone = derive_arm_eligibility(arm, harness, harness)
        matched = alone is ArmEligibility.ELIGIBLE_MATCHED
        return ArmEligibility.ELIGIBLE_UNMATCHED if matched else alone
    return _worst_eligibility([derive_arm_eligibility(arm, harness, peer) for peer in peers])


def _arm_eligibility_dict(
    records: Sequence[HarnessCapabilityRecord],
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for arm in ARMS:
        eligibility = {
            harness.harness: _record_eligibility(arm, harness, records).value for harness in records
        }
        rows.append({"arm": arm.arm_id, "summary": arm.summary, "eligibility": eligibility})
    return rows


def _carry_existing_mode(destination: Path, temporary: str) -> None:
    """Give the replacement the permissions the destination already had.

    `mkstemp` creates its file 0600 and `os.replace` publishes the temporary
    file's mode along with its content, so re-running the evaluator would
    silently narrow an existing report and cut off a reader that could open it
    before. A destination that does not exist yet keeps mkstemp's restrictive
    default rather than inheriting the process umask.
    """
    try:
        existing = destination.stat().st_mode
    except FileNotFoundError:
        return
    os.chmod(temporary, stat.S_IMODE(existing))


def write_report(path: Path, report: Mapping[str, object]) -> None:
    """Persist a report through write-temp-then-rename.

    `Path.write_text` truncates the destination before the document is
    serialized, so a failure mid-write leaves an empty or partial report where
    #5424 expects a valid one. Mirrors `actionability_io.atomic_write_text`.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(report, indent=2) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        _carry_existing_mode(path, temporary)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        except OSError as cleanup_error:
            # Never let cleanup mask the write failure that triggered it. The
            # caller needs the original cause to diagnose anything; a leftover
            # temporary file is the lesser problem, so it is reported and the
            # original exception is re-raised.
            print(
                f"warning: could not remove {temporary}: {cleanup_error}",
                file=sys.stderr,
            )
        raise


def build_report(records: Sequence[HarnessCapabilityRecord]) -> dict[str, object]:
    """Assemble the machine-readable report consumed by #5424 and #5426."""
    return {
        "schema_version": SCHEMA_VERSION,
        "harnesses": [_record_dict(record) for record in records],
        "arm_eligibility": _arm_eligibility_dict(records),
    }
