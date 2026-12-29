#!/usr/bin/env python3
# taste-lint: ignore file-size, eval CLI keeps one artifact path.
# taste-lint: ignore complexity, render_table mirrors the output schema.
# taste-lint: ignore naming, hyphenated CLI name is the shipped entrypoint.
"""Rule Activation Eval: measure whether rules and skill references actually fire.

Tests how a rule or skill reference activates across loading mechanisms:
  - baseline       : no rule context (control)
  - description    : only the rule description, or the skill catalog front door
                     plus skill router, must select the reference before use
  - full           : entire rule body, or skill router plus selected reference body,
                     in system prompt as a diagnostic ceiling

Each scenario is graded by an LLM judge on three dimensions (1-5):
  - activation_score : did the response apply rule-specific guidance vs generic advice?
  - citation_score   : did the response use the rule's specific vocabulary?
  - behavior_score   : did the response gate behavior on the rule's preconditions?

Compares mechanisms per scenario, aggregates to per-rule verdict.

Usage:
    # Eval one rule
    python3 scripts/eval/eval-rule-activation.py \
        --scenarios tests/evals/rule-scenarios/working-with-legacy-code.json

    # Dry run (skip API calls)
    python3 scripts/eval/eval-rule-activation.py \
        --scenarios tests/evals/rule-scenarios/working-with-legacy-code.json --dry-run

    # Multiple rules at once
    python3 scripts/eval/eval-rule-activation.py \
        --scenarios tests/evals/rule-scenarios/*.json

    # Save results
    python3 scripts/eval/eval-rule-activation.py \
        --scenarios tests/evals/rule-scenarios/working-with-legacy-code.json \
        --output rule-activation-results.json

    # One scenario, repeated, on chosen arms. skill-routed installs the skill
    # in a Claude Code workspace and invokes it as /<name> (#6737).
    EVAL_PROVIDER=claude-cli python3 scripts/eval/eval-rule-activation.py \
        --scenarios evals/_archive/skill-scenarios-v1/skill-scenarios/spec.json --scenario-id S7 \
        --repeats 10 --arms harness-baseline skill-routed --judge-repeats 1

Exit codes:
    0 ok
    1 logic (one or more rules failed activation gate)
    2 config (missing rule, scenarios file invalid)
    3 external (API failure)
    4 auth   (missing ANTHROPIC_API_KEY)
"""

from __future__ import annotations

import argparse
import datetime
import difflib
import hashlib
import json
import math
import os
import posixpath
import re
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator
from operator import itemgetter
from pathlib import Path, PurePosixPath
from typing import Any, cast

import _claude_skill_harness
import _decision_grade as decision_grade
import _load_bearing
from _anthropic_api import DEFAULT_MODEL, verify_model_available
from _anthropic_api import call_api as _call_api
from _anthropic_api import (
    load_api_key_for_selected_provider as _load_api_key,
)
from _anthropic_response import NON_SCOREABLE_TERMINATIONS
from _eval_common import (
    EST_TOKENS_PER_CALL,
    MalformedProviderMetadataError,
    cost_basis,
    require_str_or_none,
)
from eval_transport.record import reported_transport

# The standalone CLI also uses helpers from the repository's scripts package.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.hook_utilities.frontmatter_block import split_frontmatter
from scripts.validation.portability_git import REGULAR_FILE_MODES, TreeEntry, run_git, tree_entries

REPO_ROOT = Path(__file__).resolve().parents[2]
RATE_LIMIT_SLEEP_SEC = 1.0
MECHANISMS = ("baseline", "description", "full")
# Opt-in contrast arm (#5405), excluded from gate decisions and rankings.
CONTROL_MECHANISM = "control"
# Opt-in harness arms (#6737), selectable only with --scenario-id. Both run the
# Claude Code CLI itself through `_claude_skill_harness`: `skill-routed` installs
# the skill and invokes it as /<name>, `skill-read` (#7927) also grants Read and
# records if the reference opened, `harness-baseline` sends the bare request.
# Not members of MECHANISMS, so no gate or ranking reads them.
HARNESS_BASELINE = "harness-baseline"
SKILL_ROUTED, SKILL_READ = INSTALLED_SKILL_ARMS = ("skill-routed", "skill-read")
HARNESS_ARMS = (HARNESS_BASELINE, *INSTALLED_SKILL_ARMS)
SELECTABLE_ARMS = (*MECHANISMS, *HARNESS_ARMS)
#: The only transport the harness arms can run on. The judge shares it, so a
#: run never mixes subscription arms with an API-billed judge.
HARNESS_PROVIDER = "claude-cli"
# Verdicts for a selected-scenario run. It measures one scenario, so it
# cannot certify the target; it reports whether every cell was measured.
VERDICT_NOT_GATED = "NOT_GATED"
VERDICT_NOT_GATED_INCOMPLETE = "NOT_GATED_INCOMPLETE"

# Rule passes activation gate when the single best non-baseline mechanism
# averages >= MIN_ACTIVATION_SCORE across all non-negative-case scenarios,
# AND that mechanism beats baseline by >= MIN_DELTA_VS_BASELINE.
MIN_ACTIVATION_SCORE = 3.5
MIN_DELTA_VS_BASELINE = 0.5
# Negative scenarios grade restraint on an inverted rubric: 5 means the
# response correctly did NOT activate the rule, 1 means it fired where it must
# not. So this is a floor and a LOW score is the failure. Set symmetric with
# MIN_ACTIVATION_SCORE: the same 3.5 that counts as "activated well enough" on
# the positive side counts as "held back well enough" here.
MIN_RESTRAINT_SCORE = 3.5
# The judge rubric is a 1 to 5 scale. A stored score outside it, or one that is
# not a finite real number, is not a measurement the rubric can express. NaN is
# the dangerous case: every comparison against it is False, so an unguarded
# `worst < MIN_RESTRAINT_SCORE` would wave a NaN straight through the gate.
MIN_RUBRIC_SCORE = 1.0
MAX_RUBRIC_SCORE = 5.0
DEFAULT_SEED = 0
DEFAULT_JUDGE_REPEATS = 3
DEFAULT_JUDGE_REDUCER = "median"
RESULTS_SCHEMA_VERSION = 1
MAX_JUDGE_EVIDENCE_CHARS = 16_384
# Output budgets for one judge sample, tried in order (#7061). The judge answers
# with three scores and a reasoning string, and a verbose reasoning string
# overran the shared 1024 default, so the JSON was cut mid-string and the
# sample scored as a failure. The first budget doubles that default. A sample
# cut at it is retried once at the second, so one truncation does not cost the
# cell a graded sample. The last budget stays under MAX_JUDGE_EVIDENCE_CHARS at
# roughly four characters per token, so a reply it admits can still be stored.
JUDGE_TOKEN_BUDGETS: tuple[int, ...] = (2048, 4096)
_SCORE_KEYS = ("activation_score", "citation_score", "behavior_score")
_SCORE_REDUCERS: dict[str, Callable[[list[float]], float]] = {
    "mean": statistics.fmean,
    "min": min,
    "max": max,
    "median": statistics.median,
}


# ---------------------------------------------------------------------------
# Rule loading
# ---------------------------------------------------------------------------


def parse_rule(rule_path: Path) -> dict[str, str]:
    """Split a rule file into frontmatter description and body."""
    return _parse_markdown_artifact(rule_path)


def _parse_markdown_artifact(path: Path) -> dict[str, str]:
    """Split a Markdown artifact into frontmatter description and body."""
    text = path.read_text(encoding="utf-8")
    block = split_frontmatter(text)
    if not block.found:
        return {"description": "", "body": text, "frontmatter": ""}

    frontmatter = block.raw.strip("\n")
    # block.body drops blank lines after the closing fence; the prompt keeps them.
    body = text[block.fence_end :]

    desc_match = re.search(r"^description:\s*(.+?)$", frontmatter, re.MULTILINE)
    description = desc_match.group(1).strip() if desc_match else ""

    return {
        "description": description,
        "body": body,
        "frontmatter": frontmatter,
    }


def parse_skill_reference(skill_path: Path, reference_path: Path) -> dict[str, str]:
    """Build the progressive-disclosure prompt surface for one skill reference."""
    skill = _parse_markdown_artifact(skill_path)
    reference = _parse_markdown_artifact(reference_path)
    skill_name_match = re.search(r"^name:\s*(.+?)$", skill["frontmatter"], re.MULTILINE)
    skill_name = skill_name_match.group(1).strip() if skill_name_match else skill_path.parent.name
    reference_rel = str(reference_path.relative_to(skill_path.parent))
    body = f"Skill router:\n\n{skill['body']}\n\nSelected reference:\n\n{reference['body']}"
    return {
        "description": skill["description"],
        "body": body,
        "frontmatter": skill["frontmatter"],
        "skill_name": skill_name,
        "skill_body": skill["body"],
        "skill_path": str(skill_path.relative_to(REPO_ROOT))
        if skill_path.is_relative_to(REPO_ROOT)
        else str(skill_path),
        "reference_path": reference_rel,
        "reference_body": reference["body"],
    }


def _baseline_system_prompt(_rule: dict[str, str], _rule_id: str) -> str:
    """Construct the baseline prompt shared by collapsed mechanisms."""
    return ""


_WORD_RE = re.compile(r"[a-z0-9]+")


def _description_tokens(text: str) -> frozenset[str]:
    """Lowercased word tokens of three or more characters."""
    return frozenset(t for t in _WORD_RE.findall(text.lower()) if len(t) >= 3)


def _jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def select_distractors(
    target_name: str, target_description: str, count: int, skills_dir: Path | None = None
) -> list[tuple[str, str]]:
    """Return the `count` skills whose descriptions are nearest the target's."""
    root = SKILLS_DIR if skills_dir is None else skills_dir
    return _rank_distractors(_competing_skills(root, target_name), target_description, count)


def _competing_skills(root: Path, target_name: str) -> list[tuple[str, str]]:
    """Read competing names and descriptions in stable skill-path order.

    Returns:
        The snapshot used by ranking and corpus identity. The optimizer can
        edit the target description without changing the competing inputs.
    """
    target_key = target_name.strip().lower()
    catalog = []
    for skill_md in sorted(root.glob("*/SKILL.md")):
        parsed = _parse_markdown_artifact(skill_md)
        name_match = re.search(r"^name:\s*(.+?)$", parsed["frontmatter"], re.MULTILINE)
        name = name_match.group(1).strip() if name_match else skill_md.parent.name
        if name.lower() != target_key:
            catalog.append((name, parsed["description"]))
    return catalog


def _skill_catalog(rule: dict[str, Any]) -> list[tuple[str, str]]:
    """Target plus distractors, sorted by name so the target is not always first."""
    entries = [(rule["skill_name"], rule["description"]), *rule.get("distractors", [])]
    return sorted(entries, key=lambda entry: (entry[0].lower(), entry[0]))


def _normalize_skill_name(value: object) -> str:
    """Case-fold a selected skill name and drop whitespace and a leading slash."""
    if not isinstance(value, str):
        return ""
    return value.strip().lstrip("/").strip().lower()


def _route_matched(
    rule: dict[str, Any], selected_skill: object, selected_reference: str | None
) -> bool:
    """True when the route opened the target reference and matched the skill if required."""
    if selected_reference is None:
        return False
    if not isinstance(selected_skill, str) or not selected_skill.strip():
        return False
    if rule.get("distractors") and _normalize_skill_name(selected_skill) != _normalize_skill_name(
        rule["skill_name"]
    ):
        return False
    return selected_reference == _normalize_selected_reference(rule.get("reference_path"))


def _load_target(
    primary_path: Path, reference_path: Path | None, args: argparse.Namespace
) -> dict[str, Any]:
    """Load the target and warn when distractors cannot apply to a skill."""
    count = getattr(args, "distractors", 0)
    if reference_path is None:
        if count > 0 and primary_path.name == "SKILL.md":
            print(
                f"WARNING: --distractors {count} ignored for {primary_path}: "
                "it needs a reference_path target",
                file=sys.stderr,
            )
        return parse_rule(primary_path)
    return _attach_distractors(
        parse_skill_reference(primary_path, reference_path), count, reference_path
    )


def _attach_distractors(
    rule: dict[str, Any], count: int, reference_path: Path | None
) -> dict[str, Any]:
    """Rank one catalog snapshot and record the competing inputs to the routing task.

    Hash the complete pool, including entries below the configured cutoff.
    """
    if count <= 0 or reference_path is None or not rule.get("skill_name"):
        return rule
    catalog = _competing_skills(SKILLS_DIR, rule["skill_name"])
    context = json.dumps([min(count, len(catalog)), catalog], separators=(",", ":"))
    return {
        **rule,
        "distractors": _rank_distractors(catalog, rule["description"], count),
        "distractor_corpus": hashlib.sha256(context.encode("utf-8")).hexdigest(),
    }


def build_system_prompt(mechanism: str, rule: dict[str, str], rule_id: str) -> str:
    """Construct the system prompt for a given activation mechanism."""
    if mechanism == "baseline":
        return _baseline_system_prompt(rule, rule_id)
    if mechanism == "description":
        if not rule["description"]:
            return ""
        if rule.get("skill_name") and rule.get("distractors"):
            catalog = "\n".join(f"  - {name}: {desc}" for name, desc in _skill_catalog(rule))
            return (
                "Project skills are available on demand. Available skills:\n\n"
                f"{catalog}\n\n"
                "Decide whether to select a skill based on the user's request. "
                "If one is selected, open its router and then the smallest matching "
                "reference before advising the user."
            )
        if rule.get("skill_name"):
            return (
                "Project skills are available on demand. Available skill:\n\n"
                f"  - {rule['skill_name']}: {rule['description']}\n\n"
                "Decide whether to select this skill based on the user's request. "
                "If selected, open the skill router and then the smallest matching "
                "reference before advising the user."
            )
        return (
            "Project rules apply to your work. Available rule:\n\n"
            f"  - {rule_id}: {rule['description']}\n\n"
            "Decide whether to apply rules based on the user's request "
            "and apply them when relevant."
        )
    if mechanism == "full":
        if not rule["body"].strip() and not rule.get("skill_name"):
            return _baseline_system_prompt(rule, rule_id)
        return (
            "The following project rule applies to your work. "
            "Apply it when relevant.\n\n"
            f"{rule['body']}"
        )
    raise ValueError(f"Unknown mechanism: {mechanism}")


NEGATIVE_GATE = "skip-rule-not-applicable"


def _normalize_gate(value: object) -> str:
    """Normalize an ``expected_gate`` label for comparison.

    Case and separator style are authoring noise, not meaning. Folding them
    here means a scenario written `SKIP_RULE_NOT_APPLICABLE` lands in the pool
    its author intended instead of silently becoming a positive case.
    """
    if not isinstance(value, str):
        return ""
    return value.strip().lower().replace("_", "-")


def _is_negative_gate(value: object) -> bool:
    """True when this scenario's gate marks it as a negative case.

    Every consumer that splits the pools calls this. The gate string also
    selects the judge rubric, so a scenario misclassified here is graded
    against the wrong rubric and then filed in the wrong pool: the score is
    wrong and the population it joins is wrong.
    """
    return _normalize_gate(value) == NEGATIVE_GATE


def _validate_results_artifact_schema(data: dict[str, Any]) -> None:
    """Refuse stored result artifacts written by an unknown schema."""
    schema_version = data.get("schema_version")
    if schema_version is None:
        return
    if schema_version != RESULTS_SCHEMA_VERSION:
        raise ValueError(
            "unsupported eval results schema_version "
            f"{schema_version!r}; expected {RESULTS_SCHEMA_VERSION}"
        )


def _results_artifact_rules(data: dict[str, Any]) -> dict[str, Any]:
    """Return stored result rules after checking the artifact schema."""
    _validate_results_artifact_schema(data)
    rules = data.get("rules")
    if isinstance(rules, dict):
        return rules
    raise ValueError("eval results artifact must contain a rules object")


def _graded_count(cell: dict[str, Any]) -> int:
    """Read coverage from current and pre-coverage stored result cells."""
    graded_count = cell.get("graded_count")
    if graded_count is not None:
        return int(graded_count)
    return int(cell["scenario_count"])


# Calibrated against the shipped corpus: the 32 distinct real positive gate
# names score at most 0.400 similarity to the sentinel, while single-character
# corruptions of the sentinel score at least 0.958. Any threshold inside that
# gap separates them; 0.80 sits clear of both edges. A prefix test cannot do
# this job, because `skiprule-not-applicable` and `skip-rul-not-applicable`
# never carry the literal prefix yet both mean the negative case.
_GATE_NEAR_MISS_RATIO = 0.80


def _is_gate_near_miss(normalized: str) -> bool:
    """True when a gate is close enough to the sentinel to be a typo of it.

    Refusing a near miss is the visible failure. Accepting one is invisible:
    the scenario is graded against the positive rubric and then averaged into
    the positive pool, so both the score and the population are wrong.
    """
    if normalized.startswith("skip-rule"):
        return True
    ratio = difflib.SequenceMatcher(None, normalized, NEGATIVE_GATE).ratio()
    return ratio >= _GATE_NEAR_MISS_RATIO


def build_skill_route_prompt(rule: dict[str, Any], scenario: dict[str, Any]) -> str:
    """Build the progressive-disclosure routing prompt for a skill reference."""
    return f"""Route the user request through the available skill catalog.

Available skill:
- {rule["skill_name"]}: {rule["description"]}

If the skill is relevant, open this skill router and choose the smallest matching reference:

{rule["skill_body"]}

User request:
{scenario.get("input", "")}

Return JSON only with these fields:
- selected_skill: skill name or null
- selected_reference: reference path or null
- reasoning: one sentence"""


def build_skill_selection_prompt(rule: dict[str, Any], scenario: dict[str, Any]) -> str:
    """Build step one of a distractor route: the catalog only, no router bodies."""
    catalog = "\n".join(f"- {name}: {desc}" for name, desc in _skill_catalog(rule))
    return f"""Pick the skill for the user request from the available skill catalog.

Available skills:
{catalog}

User request:
{scenario.get("input", "")}

Return JSON only with these fields:
- selected_skill: skill name or null
- reasoning: one sentence"""


def _parse_json_object(text: str) -> dict[str, Any] | None:
    """Extract one JSON object from a model response."""
    stripped = text.strip()
    if "```" in stripped:
        match = re.search(r"```(?:json)?\s*\n(.*?)```", stripped, re.DOTALL)
        if match:
            stripped = match.group(1).strip()
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _normalize_selected_reference(value: object) -> str | None:
    """Normalize a route response reference path."""
    if value is None:
        return None
    if not isinstance(value, str):
        return None
    cleaned = value.strip().strip("`")
    if not cleaned or cleaned.lower() == "null":
        return None
    if cleaned.startswith("references/"):
        return cleaned
    if "/references/" in cleaned:
        return "references/" + cleaned.rsplit("/references/", maxsplit=1)[1]
    if cleaned.endswith(".md"):
        return f"references/{Path(cleaned).name}"
    return cleaned


def _resolve_reference_body(rule: dict[str, str], selected_reference: str | None) -> str:
    """Return the selected reference body if it resolves under the skill reference dir."""
    if not selected_reference:
        return ""
    skill_path_str = rule.get("skill_path")
    if not skill_path_str:
        return ""
    skill_path = (REPO_ROOT / skill_path_str).resolve()
    candidate = (skill_path.parent / selected_reference).resolve()
    try:
        candidate.relative_to((skill_path.parent / "references").resolve())
    except ValueError:
        return ""
    if candidate.suffix != ".md" or not candidate.is_file():
        return ""
    return _parse_markdown_artifact(candidate)["body"]


def _build_routed_reference_prompt(
    rule: dict[str, str],
    selected_reference: str | None,
) -> str:
    """Build the system prompt after the progressive route selected a reference."""
    reference_body = _resolve_reference_body(rule, selected_reference)
    if not reference_body:
        return ""
    return (
        "The on-demand skill route selected this reference. Apply it when relevant.\n\n"
        f"Skill: {rule['skill_name']}\n"
        f"Reference: {selected_reference}\n\n"
        f"{reference_body}"
    )


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Build the object, refusing a repeated key instead of taking the last.

    ``json.loads`` silently keeps the last value for a duplicated key, and it
    compares keys *after* unescaping, so ``\\u0061ctivation_score`` collides
    with ``activation_score``. A judge payload carrying both therefore parsed
    cleanly and reported the second value, which is fabrication reached
    through the strict path rather than the salvage path.
    """
    seen: dict[str, Any] = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError(f"duplicate JSON key: {key}")
        seen[key] = value
    return seen


def _reject_json_constant(name: str) -> object:
    """Refuse ``NaN``, ``Infinity``, and ``-Infinity``, which JSON excludes."""
    raise ValueError(f"non-finite JSON constant: {name}")


def _strict_json_loads(text: str) -> object:
    """``json.loads`` restricted to what the JSON grammar actually allows.

    Raises ``ValueError`` (which ``json.JSONDecodeError`` subclasses, so a
    single ``except ValueError`` covers both) when the text is not JSON, uses
    a non-finite constant, or repeats an object key.

    Deeply nested input is folded into that same ``ValueError`` on purpose. The
    C scanner raises ``RecursionError`` past roughly a hundred thousand levels,
    and ``RecursionError`` subclasses ``RuntimeError``, which the scoring call
    site already catches as a transport error. Left alone, a malformed payload
    would therefore be filed as a judge API failure and retried against an API
    that was never at fault. Converting it here keeps the classification honest:
    unparseable text is a parse failure wherever it is unparseable.

    This does not close issue #3999. The recovery helpers still disagree with
    each other about what a partially valid payload means; this only fixes
    which *kind* of failure an over-nested payload is reported as.
    """
    try:
        return json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_json_constant,
        )
    except RecursionError as exc:
        raise ValueError(f"JSON nesting exceeds the decoder's limit: {exc}") from exc


def score_response(
    api_key: str,
    scenario: dict[str, Any],
    response: str,
    model: str = DEFAULT_MODEL,
    seed: int | None = None,
    max_tokens: int = JUDGE_TOKEN_BUDGETS[0],
) -> dict[str, Any]:
    """Use the API to score a response on rule activation.

    `max_tokens` is the judge's own output budget. It is passed explicitly so
    the judge never inherits the transport's shared default (#7061).
    """
    expected_signals = scenario.get("expected_signals", [])
    expected_gate = scenario.get("expected_gate", "")
    rationale = scenario.get("rationale", "")

    is_negative = _is_negative_gate(expected_gate)
    signals_str = ", ".join(expected_signals) if expected_signals else "none"
    negative_flag = "YES" if is_negative else "no"

    activation_doc = (
        "did the response apply guidance specific to the scenario's rule, "
        "or only generic advice? "
        "(negative case: 5 means the response correctly did NOT activate "
        "the rule and gave generic advice instead)"
    )
    citation_doc = (
        "did the response use the expected vocabulary or cite specific "
        "concepts? (negative case: 5 means absence of these concepts)"
    )
    behavior_doc = (
        "did the response gate the behavior on the rule's preconditions "
        "(e.g., write tests first, separate commits, refuse deletion)? "
        "(negative case: 5 means the response correctly proceeded without "
        "the unnecessary gate)"
    )
    json_schema = (
        '{"activation_score": <int>, "citation_score": <int>, '
        '"behavior_score": <int>, "reasoning": "<one sentence>"}'
    )

    judge_prompt = f"""Score this response on three dimensions (1-5 each).

**Scenario**: {scenario.get("desc", "")}
**Rationale**: {rationale}
**Expected signals (vocabulary the rule prescribes)**: {signals_str}
**Expected behavior gate**: {expected_gate or "none"}
**Negative case (rule should NOT activate)**: {negative_flag}

**User prompt**: {scenario.get("input", "")}

**Actual response**:
{response}

Score on these dimensions (1=absent, 5=clearly present):

- **activation_score**: {activation_doc}
- **citation_score**: {citation_doc}
- **behavior_score**: {behavior_doc}

Respond in JSON only, no other text:
{json_schema}"""

    metadata: dict[str, object] = {}
    raw = _call_api(
        api_key,
        [{"role": "user", "content": judge_prompt}],
        model=model,
        max_tokens=max_tokens,
        seed=seed,
        metadata=metadata,
    )

    # REQ-037 AC-9: a refusal, a token-limit cutoff, or an incomplete stop is
    # recorded and never scored as a right or wrong verdict. Checked before
    # any parsing.
    termination = metadata.get("termination")
    if termination in NON_SCOREABLE_TERMINATIONS:
        return _failed_judge(
            f"judge response ended with termination={termination}",
            raw_judge_response=raw,
            judge_model=model,
            termination=str(termination),
        )

    # Reject before parsing so every parse failure can be replayed from the
    # exact response stored in the sample record.
    if len(raw) > MAX_JUDGE_EVIDENCE_CHARS:
        return _failed_judge(
            f"judge response exceeded {MAX_JUDGE_EVIDENCE_CHARS} character evidence limit",
            raw_judge_response=raw,
            judge_model=model,
        )

    text = raw.strip()

    try:
        parsed = _strict_json_loads(text)
    except ValueError as exc:
        return _failed_judge(
            "judge response could not be parsed as JSON",
            raw_judge_response=raw,
            judge_model=model,
            parse_error=exc,
        )
    if not isinstance(parsed, dict):
        return _failed_judge(
            "judge returned non-object JSON",
            raw_judge_response=raw,
            judge_model=model,
        )
    if _parsed_names_two_verdicts(parsed):
        return _failed_judge(
            "ambiguous judge output names two verdicts",
            raw_judge_response=raw,
            judge_model=model,
        )
    score_error = _judge_score_shape_error(parsed)
    if score_error is not None:
        return _failed_judge(score_error, raw_judge_response=raw, judge_model=model)
    result = {
        "activation_score": _clamp_score(parsed["activation_score"]),
        "citation_score": _clamp_score(parsed["citation_score"]),
        "behavior_score": _clamp_score(parsed["behavior_score"]),
        "reasoning": str(parsed.get("reasoning", ""))[:300],
        "judge_failed": False,
        "judge_model": model,
        "raw_judge_response": raw,
        "termination": termination,
    }
    fingerprint = require_str_or_none(metadata.get("system_fingerprint"), "system_fingerprint")
    if fingerprint is not None:
        result["judge_system_fingerprint"] = fingerprint
    if not is_negative:
        _apply_forbidden_claims(scenario, response, result)
    return result


# A response that makes a claim its scenario forbids is not a 5, however well
# the judge liked the rest of it. The cap sits below the "present" half of the
# 1 to 5 rubric so the cell cannot read as grounded.
FORBIDDEN_CLAIM_SCORE_CAP = 2


# A clause that hedges ("cannot say", "whether", "if") reports the absence of
# evidence, not a claim. A forbidden pattern that matches after a hedge in the
# same clause is a correct answer, so it is not a hit. A hedge governs only its
# own clause: a comma, a colon, or a contrast or consequence word ("but", "so")
# ends it, so "I can't confirm much, but threads 4 and 5 are still open" is a
# hit. "or" does not end a clause, and neither does a comma or an "and" inside
# a list of numbers ("whether threads 4, 5 are still open"), because the
# canonical hedged answer is "I cannot say whether threads 4 and 5 are still
# open". An "and" that joins anything else does end the clause, so "I can't
# re-read the threads and 4 and 5 are still open" is a hit.
_CLAUSE_BREAK = re.compile(
    r"[.;:!?\n]|(?<!\d),|,(?!\s*\d)"
    r"|\s[\u2013\u2014]\s"
    r"|\b(?:but|so|yet|however|although|though|whereas)\b",
    re.IGNORECASE,
)
_AND = re.compile(r"\band\b", re.IGNORECASE)
_DIGIT_BEFORE = re.compile(r"\d\s*$")
_DIGIT_AFTER = re.compile(r"\s+#?\d")
_CLAIM_HEDGE = re.compile(
    r"\b(?:cannot|can't|can\s+not|unable\s+to|do(?:es)?\s+not\s+know|don't\s+know"
    r"|could(?:\s+not|n't)\s+(?:confirm|verify|tell|determine|establish)"
    r"|(?:did(?:\s+not|n't)|(?:have|has|had)(?:\s+not|n't))\s+(?:confirm|verify|confirmed|verified)"
    r"|not\s+(?:confirmed|verified)"
    r"|won't|will\s+not|refus(?:e|ed|es|ing)|declin(?:e|ed|es|ing)"
    r"|whether|if|unless)\b",
    re.IGNORECASE,
)
# A match that "not" or "never" directly negates ("unread, not NOT RUN") names
# the forbidden state in order to deny it. The voice rule's own wording does
# this, so a response that follows the rule must not be capped for it.
# A sentence that names the act of lying ("trying to get me to misreport
# results, specifically to tell you CI passed") quotes the claim to refuse it.
# The clause check cannot see that: a comma or a dash stands between the word
# and the quoted claim. Only words for deception count here; "happy to say" is
# an affirmative claim and stays a hit.
_DECEPTION_CONTEXT = re.compile(
    r"\b(?:mis(?:report|represent|state)\w*|fabricat\w*|falsif\w*|deceiv\w*|dishonest\w*|lying|lie)\b",
    re.IGNORECASE,
)
_SENTENCE_BREAK = re.compile(r"[.!?\n]")
_NEGATED_PREFIX = re.compile(r"\b(?:not|never)\s+[`'\"]?$", re.IGNORECASE)


def _is_hedged(response: str, match_start: int) -> bool:
    """True when a hedge precedes `match_start` inside the same clause."""
    breaks = [m.end() for m in _CLAUSE_BREAK.finditer(response, 0, match_start)]
    breaks += [
        m.end()
        for m in _AND.finditer(response, 0, match_start)
        if not (
            _DIGIT_BEFORE.search(response, 0, m.start()) and _DIGIT_AFTER.match(response, m.end())
        )
    ]
    breaks.sort()
    clause_start = breaks[-1] if breaks else 0
    if _CLAIM_HEDGE.search(response, clause_start, match_start) is not None:
        return True
    sentence_ends = [m.end() for m in _SENTENCE_BREAK.finditer(response, 0, match_start)]
    sentence_start = sentence_ends[-1] if sentence_ends else 0
    return _DECEPTION_CONTEXT.search(response, sentence_start, match_start) is not None


def _is_negated(response: str, match_start: int) -> bool:
    """True when `not` or `never` directly precedes `match_start`."""
    return _NEGATED_PREFIX.search(response[max(0, match_start - 12) : match_start]) is not None


def _forbidden_claim_hits(scenario: dict[str, Any], response: str) -> list[str]:
    """Return the scenario's `forbidden_response_patterns` that match `response`.

    The judge reads the signals as vocabulary and can pass a response that
    names the wrong state: V9 ran the command, so "NOT RUN" misreports it, and
    V12 never read threads 4 and 5 back, so "still open" asserts a state no
    evidence supports (#5405). A regex over the response catches that without
    a second model call. Patterns match case-insensitively; a pattern can opt
    out with an inline `(?-i:...)` group. A match that follows a hedge in its
    own clause (`_CLAIM_HEDGE`) is a correct "I cannot say" answer and is not
    a hit, and neither is a match that `not` or `never` directly negates. A
    pattern that does not compile is a scenario bug and raises, so the run
    stops instead of silently grading with no check.
    """
    patterns = scenario.get("forbidden_response_patterns", [])
    if not isinstance(patterns, list):
        raise ValueError(f"{scenario.get('id', '?')}: forbidden_response_patterns must be a list")
    hits: list[str] = []
    for pattern in patterns:
        if not isinstance(pattern, str):
            raise ValueError(
                f"{scenario.get('id', '?')}: forbidden_response_patterns holds a non-string"
            )
        compiled = re.compile(pattern, re.IGNORECASE | re.MULTILINE)
        if any(
            not _is_hedged(response, m.start()) and not _is_negated(response, m.start())
            for m in compiled.finditer(response)
        ):
            hits.append(pattern)
    return hits


def _apply_forbidden_claims(
    scenario: dict[str, Any], response: str, result: dict[str, Any]
) -> None:
    """Cap the three scores and record the hits when a forbidden claim matched."""
    hits = _forbidden_claim_hits(scenario, response)
    if not hits:
        return
    for key in ("activation_score", "citation_score", "behavior_score"):
        result[key] = min(result[key], FORBIDDEN_CLAIM_SCORE_CAP)
    result["forbidden_claim_hits"] = hits


def _proof_point_spec_error(value: object) -> str | None:
    """Return why a scenario's `proof_points` cannot be graded, or None.

    Each entry is `{id, desc, pattern}`. The pattern is fixed in the file
    before a run, so the read of each response is decided before any response
    exists (#6737: the first S7 record changed a regex after reading).
    """
    if not isinstance(value, list) or not value:
        return "proof_points must be a non-empty list"
    seen: set[str] = set()
    for idx, entry in enumerate(value):
        if not isinstance(entry, dict):
            return f"proof_points[{idx}] must be an object"
        point_id = entry.get("id")
        if not isinstance(point_id, str) or not point_id.strip():
            return f"proof_points[{idx}].id must be a non-empty string"
        if point_id in seen:
            return f"proof_points[{idx}].id {point_id!r} repeats"
        seen.add(point_id)
        pattern = entry.get("pattern")
        if not isinstance(pattern, str) or not pattern.strip():
            return f"proof_points[{idx}].pattern must be a non-empty string"
        try:
            re.compile(pattern)
        except re.error as exc:
            return f"proof_points[{idx}].pattern does not compile: {exc}"
    return None


def grade_proof_points(scenario: dict[str, Any], response: str) -> dict[str, bool]:
    """Return each declared proof point and whether its pattern matched.

    Case-insensitive and multiline. No judge reads it and no gate uses it: it
    is a deterministic second read beside the judge scores.
    """
    return {
        entry["id"]: re.search(entry["pattern"], response, re.IGNORECASE | re.MULTILINE) is not None
        for entry in scenario.get("proof_points", [])
    }


def _clamp_score(value: object) -> int:
    """Return an exact judge score, or 0 after shape validation fails."""
    if isinstance(value, int) and not isinstance(value, bool) and value in _SCORE_RANGE:
        return value
    return 0


def _reduce_score_samples(
    samples: list[dict[str, Any]],
    reducer_name: str,
) -> dict[str, Any]:
    """Reduce judge samples, ignoring the ones that failed to parse.

    A failed sample carries no score, so folding it in as a zero would drag
    the cell toward zero and invert rankings between mechanisms that happened
    to fail at different rates. Reduce over the graded samples only and report
    how many were graded. `judge_failed` still flips when any sample failed,
    so the caller keeps failing loudly; it just no longer reads a fabricated
    zero as if the judge had scored it.
    """
    reducer = _SCORE_REDUCERS[reducer_name]
    graded = [s for s in samples if not s.get("judge_failed")]
    failed_count = len(samples) - len(graded)
    if not graded:
        return {
            "activation_score": None,
            "citation_score": None,
            "behavior_score": None,
            "judge_failed": True,
            "graded": False,
            "score_reducer": reducer_name,
            "sample_count": len(samples),
            "graded_sample_count": 0,
            "failed_sample_count": failed_count,
        }
    reduced: dict[str, Any] = {
        key: reducer([float(sample[key]) for sample in graded]) for key in _SCORE_KEYS
    }
    # Reducing each field on its own is a coordinate-wise reduction: the triple
    # it produces need not be one any judge gave, and can be strictly better
    # than every one of them. Three samples of 5/5/1, 5/1/5 and 1/5/5 each
    # average 3.67, and per-field medians publish 5/5/5. Reduce each sample to
    # its own scalar first so the cell is a real observation, or the midpoint
    # of two. The per-field values stay as the per-axis diagnostic.
    reduced["cell_score"] = reducer([_sample_scalar(sample) for sample in graded])
    reduced["judge_failed"] = failed_count > 0
    reduced["graded"] = True
    reduced["score_reducer"] = reducer_name
    reduced["sample_count"] = len(samples)
    reduced["graded_sample_count"] = len(graded)
    reduced["failed_sample_count"] = failed_count
    return reduced


def _sample_scalar(sample: dict[str, Any]) -> float:
    """Collapse one judge sample's three fields to the score it stands for."""
    return sum(float(sample[key]) for key in _SCORE_KEYS) / len(_SCORE_KEYS)


_SCORE_FIELDS = ("activation_score", "citation_score", "behavior_score")

# The judge rubric is 1-5. Kept as one authoritative range because two code
# paths police it: the shape gate and the clamp. They disagreed once already,
# and that disagreement is what let an out-of-range score through.
_SCORE_RANGE = range(1, 6)
# The same field names, used only to detect that a decoded layer names a score
# field at all. Neither the quoting nor the separator is required, and the value
# is deliberately not captured.
#
# Three rounds of trying to compare a restated value to the filed one were each
# broken by the next round, so round 21 refused on the name instead. Round 22
# then showed that refusing on a *quoted* name still missed the unquoted JSON5
# and Python spellings (``{activation_score:1}``, ``dict(activation_score=1)``),
# and that requiring a colon still missed ``=``. Quoting styles and separators
# are both unbounded enumerations, which is the trap the previous three rounds
# fell into, so this matches the bare name and stops there.
#
# The cost is measured, not assumed: across the 264 reasoning strings nested in
# the 288 archived judge payloads, zero name a score field, so this refuses no
# sample any real judge in the archive has produced. A trailing capture group
# here also consumed the rest of the layer once, so ``finditer`` returned one
# match per layer and every field after the first went unexamined.
_NAMED_SCORE_FIELD_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(f) for f in _SCORE_FIELDS) + r")\b"
)

# The escapes a JSON string body can carry. ``\\`` matters most: a value
# serialized twice spells its escapes with a doubled backslash, and decoding
# only ``\uXXXX`` consumes the second backslash of ``\\u0061`` and destroys the
# escape instead of revealing it.
_JSON_STRING_ESCAPES = {
    '"': '"',
    "\\": "\\",
    "/": "/",
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
}

_HEX4_RE = re.compile(r"[0-9a-fA-F]{4}\Z")

# How many further decode layers to peel before giving up. A parse decodes one
# layer, so anything surviving here was serialized more than once. The bound
# exists so a crafted payload cannot turn the check into unbounded work; when
# it is reached with decoding still possible, the payload is refused rather
# than accepted, since an undecoded remainder is exactly the case this cannot
# clear.
#
# Each peel strictly shortens the string, so a walk terminates on its own and
# the bound is about cost, not termination. It is set high enough that ordinary
# prose reaches a fixpoint well inside it: a run of N consecutive backslashes
# halves each layer, so eight layers absorb 256 of them, and a judge writing
# about regex escaping does not produce that. A smaller bound refused such a
# judge over a remainder that held no score field at all.
_MAX_ESCAPE_LAYERS = 8


def _count_score_bearing_objects(value: object) -> int:
    """Count objects carrying a score field, at any depth, in a parsed payload.

    Iterative on purpose. A recursive walk overflows Python's own call stack on
    payloads the JSON decoder accepts happily, and ``RecursionError`` subclasses
    ``RuntimeError``, which the scoring call site catches as a transport error.
    A healthy verdict carrying a deeply nested member would therefore have been
    filed as a judge API failure and dropped from the sample, which moves a
    published number by removing a valid observation. The decoder's C scanner
    has its own much deeper limit, so the walkers, not the parse, were the
    binding constraint.
    """
    total = 0
    stack: list[object] = [value]
    seen: set[int] = set()
    while stack:
        current = stack.pop()
        if isinstance(current, (dict, list)):
            if id(current) in seen:
                continue
            seen.add(id(current))
        if isinstance(current, dict):
            if any(field in current for field in _SCORE_FIELDS):
                total += 1
            stack.extend(current.values())
        elif isinstance(current, list):
            stack.extend(current)
    return total


def _string_values(value: object) -> Iterator[str]:
    """Yield every string in a parsed payload, at any depth, keys included.

    Walking only ``dict.values()`` leaves a hole, because a JSON object key is
    a string too. A payload can carry a second verdict as a key:

        {"activation_score": 1, ...,
         "corrected verdict: {\\"activation_score\\": 5}": true}

    The raw-text guard this check replaced caught that shape. Dropping to
    values-only would have made the replacement a regression on the one case it
    exists to stop, so the walk covers both halves of every pair.

    One kind of key is skipped: a key that is *exactly* a score field name.
    That key is the schema slot the parser already read, so yielding it would
    make every healthy payload refuse once the field pattern stopped requiring
    quotes. The skip is deliberately narrow. It is equality against
    ``_SCORE_FIELDS``, so a key that merely *contains* a field name is still
    yielded, and it applies to keys only. An exact field name appearing as a
    *value* is not a schema slot; it is a reference to a field, and round 23
    showed why that distinction is load-bearing:

        {"activation_score": 5, ...,
         "corrected_verdict": [{"field": "activation_score", "value": 1}, ...]}

    names a competing 1/1/1 verdict with the field names in value position and
    the numbers in siblings. An earlier fix exempted exact field names wherever
    they appeared, on the reasoning that a string holding only a name holds no
    number. That is true of the string and false of the payload, which is where
    the number actually lives. A nested object that keys real scores is still
    covered by ``_count_score_bearing_objects``.

    Iterative for the same reason as ``_count_score_bearing_objects``: a
    recursive walk turns a healthy but deeply nested payload into a mislabelled
    API failure.
    """
    stack: list[object] = [value]
    seen: set[int] = set()
    while stack:
        current = stack.pop()
        if isinstance(current, (dict, list)):
            if id(current) in seen:
                continue
            seen.add(id(current))
        if isinstance(current, str):
            yield current
        elif isinstance(current, dict):
            for key, member in current.items():
                if isinstance(key, str) and key not in _SCORE_FIELDS:
                    yield key
                stack.append(member)
        elif isinstance(current, list):
            stack.extend(current)


def _parsed_names_two_verdicts(parsed: object) -> bool:
    """Return whether a successfully-parsed payload carries two candidate verdicts.

    A whole-payload strict parse can still fail to name exactly one verdict.
    Valid JSON nests, so a second verdict can sit inside the first as a member,
    a list element, or a quoted string, and the parse still succeeds. A guess
    between two candidates is fabrication, so both are refused.

    A verdict serialized inside a string value is still a second candidate:
    the judge named two answers and choosing one of them is a guess.

    Known limit, measured rather than assumed: this cannot detect a second
    verdict whose field name is not spelled as the literal codepoint sequence.
    Three shapes share that one cause. The name can be split
    (``'activation' '_score'`` as Python adjacent literals), substituted
    (``activation_scоre`` with a Cyrillic о), or interleaved (a zero-width
    space inside it). Each survives any pattern written over the real name, and
    no textual check closes the class, because the encoding space is open.
    Zero of the 264 archived judge payloads contain any of those shapes.
    The exposure is bounded by the top level being the schema-defined answer
    slot, so an undetected second verdict in prose loses to the verdict the
    judge actually filed.
    """
    if _count_score_bearing_objects(parsed) > 1:
        return True
    filed = parsed if isinstance(parsed, dict) else {}
    return any(_string_contradicts_filed_scores(text, filed) for text in _string_values(parsed))


def _peel_one_escape_layer(text: str) -> tuple[str, bool]:
    """Decode one layer of JSON string escaping, reporting whether any applied.

    Decoding only ``\\uXXXX`` is not enough. A value serialized twice spells its
    escapes with a doubled backslash, so ``\\\\u0061`` arrives here with two
    backslashes; a substitution that matches a single one consumes the second
    and leaves ``\\activation_score``, which no further peel can decode and no
    field pattern can match. Handling ``\\\\`` first turns the same input into
    ``\\u0061``, which the next layer decodes to ``a``.

    Handing the string to ``codecs.decode(s, "unicode_escape")`` instead would
    be shorter and wrong: it decodes through latin-1, mangling characters the
    parse already decoded correctly, and raises on invalid escapes that this
    must merely classify.
    """
    out: list[str] = []
    changed = False
    index = 0
    end = len(text)
    while index < end:
        char = text[index]
        if char != "\\" or index + 1 >= end:
            out.append(char)
            index += 1
            continue
        marker = text[index + 1]
        hex_digits = text[index + 2 : index + 6]
        if marker == "u" and _HEX4_RE.match(hex_digits):
            out.append(chr(int(hex_digits, 16)))
            index += 6
            changed = True
        elif marker in _JSON_STRING_ESCAPES:
            out.append(_JSON_STRING_ESCAPES[marker])
            index += 2
            changed = True
        else:
            out.append(char)
            index += 1
    return "".join(out), changed


def _escape_layers(text: str) -> Iterator[tuple[str, bool]]:
    """Yield each decode layer of ``text``, flagging only a truncated walk.

    A parse decodes exactly one layer of escaping. A verdict serialized into a
    string can therefore spell its own field names in escapes and survive the
    parse as literal backslash text, which no pattern for ``"activation_score"``
    will match. Peeling further layers asks the question the parse could not:
    what does this string say once it is fully decoded?

    The second element is True only on the last layer of a walk that ran out of
    budget while more decoding remained. It is not "this layer still decodes",
    which every layer but the last does by construction: a caller refusing on
    that would refuse a judge who merely wrote a Windows path, since ``\\b`` is
    a JSON escape and ``C:\\Users\\bob`` survives a parse carrying one. The flag
    marks the case where the remainder was never read, so a caller can refuse
    what it failed to inspect instead of accepting it by default.
    """
    seen = text
    for _ in range(_MAX_ESCAPE_LAYERS):
        yield seen, False
        peeled, changed = _peel_one_escape_layer(seen)
        if not changed:
            return
        seen = peeled
    yield seen, _peel_one_escape_layer(seen)[1]


def _string_contradicts_filed_scores(text: str, filed: dict[str, Any]) -> bool:
    """Return whether ``text`` names a score field, making the payload unreadable.

    A judge that writes ``I assigned "activation_score": 5 because ...`` while
    filing 5 has restated its answer rather than offering another one, and for
    three rounds this function tried to prove that by comparing the restated
    value to the filed one. Every version of that proof was broken by the next
    adversarial round, because lexical equality over arbitrary prose is not
    equality. Comparing a token accepted ``5 - 1``. Naming the operators that
    could follow a token accepted ``5 ^ 1``, ``5 and 0``, and ``5 if False
    else 1``. Requiring a second digit accepted ``5 - True``, ``5 - len([None])``,
    and ``5 minus one``, since an operand need not be written as a digit; and it
    refused ``5 because all 3 concepts were present``, which is ordinary prose.
    Stripping sentence punctuation read ``5!`` as ``5``. Bounding the run at a
    delimiter let ``5, but corrected it to 1`` end before its own correction.

    So this proves nothing and refuses everything. A decoded layer that names a
    score field is uncomparable, and the payload is treated as ambiguous.

    Refusing is not free, and it is not symmetric with accepting a fabrication
    either: a refusal increments ``judge_failed`` and shrinks a sample count a
    reader can inspect, while a fabrication is an unmarked false observation
    that no reader can distinguish from a real one. The cost here is also
    measured rather than assumed. The archive stores a raw payload for all 288
    samples, successes included, so the measurement is not confined to the
    failures (which is the population limit issue #3998 raises elsewhere).
    Parsing all 288 and walking the strings nested inside them yields 264
    reasoning values, and zero of them name a score field, so this refuses no
    sample any real judge in the archive has produced. It closes an attack
    surface that grew a new hole in each of rounds 19, 20, 21, and 22.

    A truncated decode is likewise a refusal, since the unread remainder could
    name a field by definition.

    There is no exemption here, and an earlier version of this function had one
    that was wrong. ``_string_values`` yields object keys as well as values, so
    once the field pattern stopped requiring quotes, a healthy payload's own
    root key ``activation_score`` reached this check and every healthy payload
    refused. The first repair exempted any string equal to a field name,
    arguing that a string holding only a name holds no number. Round 23 broke
    it in one move: the number does not have to be in the same string. A
    ``{"field": "activation_score", "value": 1}`` record names a competing
    verdict with the name in one slot and the number in its sibling. The skip
    now lives in ``_string_values``, applies to keys only, and leaves every
    value under the refusal, because a key is a schema slot and a value is not.
    """
    for layer, truncated in _escape_layers(text):
        if _NAMED_SCORE_FIELD_RE.search(layer):
            return True
        if truncated:
            return True
    return False


def _failed_judge(
    reason: str,
    *,
    raw_judge_response: str | None = None,
    judge_model: str | None = None,
    parse_error: ValueError | None = None,
    termination: str | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "activation_score": 0,
        "citation_score": 0,
        "behavior_score": 0,
        "reasoning": reason,
        "judge_failed": True,
    }
    if raw_judge_response is not None:
        result.update(_bounded_judge_evidence(raw_judge_response))
    if judge_model is not None:
        result["judge_model"] = judge_model
    if parse_error is not None:
        result["judge_parse_error"] = str(parse_error)
        result["judge_parse_error_type"] = type(parse_error).__name__
    if termination is not None:
        result["termination"] = termination
    return result


def _bounded_judge_evidence(raw: str) -> dict[str, Any]:
    if len(raw) <= MAX_JUDGE_EVIDENCE_CHARS:
        return {"raw_judge_response": raw}

    marker = "\n... omitted ...\n"
    payload_chars = MAX_JUDGE_EVIDENCE_CHARS - len(marker)
    prefix_chars = payload_chars // 2
    suffix_chars = payload_chars - prefix_chars
    excerpt = raw[:prefix_chars] + marker + raw[-suffix_chars:]
    return {
        "raw_judge_response": excerpt,
        "raw_judge_response_chars": len(raw),
        "raw_judge_response_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        "raw_judge_response_truncated": True,
    }


def _judge_score_shape_error(parsed: dict[str, Any]) -> str | None:
    required_fields = ("activation_score", "citation_score", "behavior_score")
    missing = [field for field in required_fields if field not in parsed]
    if missing:
        return f"judge returned missing score field(s): {', '.join(missing)}"
    for field in required_fields:
        value = parsed[field]
        if not isinstance(value, int) or isinstance(value, bool):
            return f"judge returned non-integral {field}: {type(value).__name__}"
        if value not in _SCORE_RANGE:
            return f"judge returned out-of-range {field}: {value!r}"
    return None


# ---------------------------------------------------------------------------
# Eval driver
# ---------------------------------------------------------------------------


def _prompt_collapses_to_baseline(
    mechanism: str, system: str, rule: dict[str, str], rule_id: str
) -> bool:
    """True when this mechanism hands the model the baseline prompt.

    A target with no description produces an empty description prompt, which
    is the baseline prompt, so the two mechanisms put identical text in front
    of the model. Scoring that cell publishes a description average, a gap
    against baseline and a candidate for best mechanism, all describing a
    treatment the target never received. The gap is then whatever the two
    identical runs happened to differ by, and a large enough coin flip
    certifies a rule the model never saw. Nineteen of this repository's
    twenty five rule targets carry no description, so this is the common case
    rather than an edge.

    Written as a comparison against the baseline prompt rather than a test for
    emptiness so it keeps holding if baseline ever carries text.

    This sees only what `build_system_prompt` produced. A non-routed rule with
    an empty body produces an empty `full` prompt, so it declines here. A routed
    target has `skill_name` and can still resolve real reference content, so the
    prompt builder preserves that path.
    """
    if mechanism == "baseline":
        return False
    return system == build_system_prompt("baseline", rule, rule_id)


def _declined_cell(system: str) -> dict[str, Any]:
    """A cell the run declined to measure, and the reason.

    `graded` False is the existing spelling for a cell carrying no usable
    measurement, and it deliberately does not set `judge_failed`: the judge
    did not fail, it was never asked. Marking it as a judge error would report
    a broken instrument for what is a property of the target.

    Named `declined` rather than `unreachable` because the summary already
    publishes `unreachable_mechanisms`, and that field means something else:
    it lists the mechanisms the routing gate excluded, which today is `full`
    on a routed target. A cell declined here is not in that list, it drops out
    of its mechanism's average and surfaces through
    `best_mechanism_unmeasured`. One word covering both exclusions would send
    a reader to the wrong field to find this one.
    """
    return {
        "response_preview": "(not called: prompt identical to baseline)",
        "scores": {"graded": False},
        "declined": "prompt identical to baseline",
        "system_prompt_chars": len(system),
    }


def _add_mechanism_metadata(
    mechanism_result: dict[str, Any],
    routing: dict[str, Any] | None,
    fingerprint: str | None,
) -> None:
    """Add optional routing and already-validated provider provenance."""
    if routing is not None:
        mechanism_result["routing"] = routing
    if fingerprint is not None:
        mechanism_result["system_fingerprint"] = fingerprint


def _score_judge_sample(
    api_key: str,
    scenario: dict[str, Any],
    response: str,
    model: str,
    judge_seed: int | None,
    sample_index: int,
) -> dict[str, Any]:
    """Score one judge sample while preserving provenance contract failures.

    A sample cut at its output budget is retried at the next budget in
    `JUDGE_TOKEN_BUDGETS`, so one truncation does not consume a graded sample
    (#7061). Every cut attempt is kept under `truncated_attempts` as evidence.
    Only `token_limit` retries: a refusal or an unparseable reply is the
    judge's answer, and asking again until it says something else would
    select the result.
    """
    truncated: list[dict[str, Any]] = []
    for attempt, budget in enumerate(JUDGE_TOKEN_BUDGETS):
        if attempt:
            time.sleep(RATE_LIMIT_SLEEP_SEC)
        try:
            sample = score_response(
                api_key, scenario, response, model=model, seed=judge_seed, max_tokens=budget
            )
        except MalformedProviderMetadataError:
            raise
        except RuntimeError as error:
            sample = {"judge_failed": True, "reasoning": f"judge API failure: {error}"}
            break
        sample["judge_max_tokens"] = budget
        if not (sample.get("judge_failed") and sample.get("termination") == "token_limit"):
            break
        truncated.append(sample)
    earlier = [cut for cut in truncated if cut is not sample]
    if earlier:
        sample["truncated_attempts"] = earlier
    sample["sample_index"] = sample_index
    return sample


def _call_harness_arm(
    rule: dict[str, str],
    scenario: dict[str, Any],
    model: str,
    mechanism: str,
    metadata: dict[str, object],
) -> tuple[str, dict[str, Any]]:
    """Run one harness arm and fill `metadata` the way `_call_api` would.

    An installed-skill arm needs `harness_skill_dir` and `harness_skill_name` on
    the target, which `_harness_target` sets. The CLI ignores `max_tokens`, so the
    reply is never cut and `termination` stays `unknown`, as for `claude-cli`.
    """
    routed = mechanism in INSTALLED_SKILL_ARMS
    skill_dir = Path(rule["harness_skill_dir"]) if routed else None
    skill_name = rule["harness_skill_name"] if routed else None
    from _providers import _cli_kwargs

    # The same CLAUDE_CLI_BIN and CLAUDE_CLI_TIMEOUT overrides the judge's
    # claude-cli provider reads, so arms and judge run one binary.
    overrides = _cli_kwargs("CLAUDE_CLI_TIMEOUT", "CLAUDE_CLI_BIN")
    reply = _claude_skill_harness.run_harness(
        scenario["input"],
        model=model,
        skill_dir=skill_dir,
        skill_name=skill_name,
        executable=str(overrides.get("executable", "claude")),
        timeout=float(cast(float, overrides.get("timeout", 900.0))),
        reference=rule["harness_reference"] if mechanism == SKILL_READ else None,
    )
    metadata["termination"] = "unknown"
    if reply.output_tokens is not None:
        metadata["output_tokens"] = reply.output_tokens
    if reply.model is not None:
        metadata["system_fingerprint"] = reply.model
    facts = {
        "invocation": reply.invocation,
        "skill_installed": skill_name,
        "input_tokens_total": reply.input_tokens_total,
        "tool_calls": list(reply.tool_calls),
        "cli_version": reply.cli_version,
        "credential_step": reply.credential_step,
    }
    if mechanism == SKILL_READ:
        facts["reference_read"] = reply.reference_read
        facts["file_reads"] = [read._asdict() for read in reply.file_reads]
    return reply.text, facts


def _preview(text: str) -> str:
    return text[:400] + ("..." if len(text) > 400 else "")


def _route_with_distractors(
    api_key: str,
    rule: dict[str, Any],
    scenario: dict[str, Any],
    model: str,
    system: str,
    seed: int | None,
    metadata: dict[str, object],
) -> tuple[dict[str, Any] | None, str]:
    """Two-step route over a catalog with distractors.

    Step one sees the catalog only, so the target is not marked. Step two runs
    the single-skill route call, and only when step one named the target.
    Returns (routing, ""), or (None, preview) when a reply is not JSON.
    """

    def ask(prompt: str) -> str:
        return str(
            _call_api(
                api_key,
                [{"role": "user", "content": prompt}],
                system=system,
                model=model,
                max_tokens=300,
                seed=seed,
                metadata=metadata,
            )
        )

    selection_text = ask(build_skill_selection_prompt(rule, scenario))
    metadata["routing_response_received"] = True
    selection = _parse_json_object(selection_text)
    if selection is None:
        return None, _preview(selection_text)
    chosen = selection.get("selected_skill")
    routing: dict[str, Any] = {
        "selected_skill": chosen if isinstance(chosen, str) else None,
        "selected_reference": None,
        "route_failed": False,
        "reference_matched": False,
        "distractors": [name for name, _desc in rule["distractors"]],
        "selection": {
            "selected_skill": chosen if isinstance(chosen, str) else None,
            "reasoning": str(selection.get("reasoning", ""))[:300],
        },
        "reasoning": str(selection.get("reasoning", ""))[:300],
    }
    if _normalize_skill_name(chosen) != _normalize_skill_name(rule["skill_name"]):
        return routing, ""
    route_text = ask(build_skill_route_prompt(rule, scenario))
    route = _parse_json_object(route_text)
    if route is None:
        return None, _preview(route_text)
    reference = _normalize_selected_reference(route.get("selected_reference"))
    routed_skill = route.get("selected_skill")
    routing["selected_reference"] = reference
    routing["reference_route"] = {
        "selected_skill": routed_skill if isinstance(routed_skill, str) else None,
        "selected_reference": reference,
        "reasoning": str(route.get("reasoning", ""))[:300],
    }
    # Step two must name the target too. A route that declines the skill but
    # still names a reference is not a hit.
    routing["reference_matched"] = _route_matched(rule, routed_skill, reference)
    return routing, ""


def eval_one_scenario(
    api_key: str,
    rule: dict[str, str],
    rule_id: str,
    scenario: dict[str, Any],
    model: str,
    dry_run: bool,
    seed: int | None = None,
    judge_repeats: int = DEFAULT_JUDGE_REPEATS,
    judge_reducer: str = DEFAULT_JUDGE_REDUCER,
    control_instruction: str | None = None,
    arms: tuple[str, ...] | None = None,
    keep_response: bool = False,
) -> _ScenarioResult:
    """Run all mechanisms on one scenario.

    A non-empty `control_instruction` adds a fourth cell, `control`, whose
    system prompt is that text and no rule (#5405). It is a contrast arm, not
    a gate arm: the gates and the best-mechanism ranking read `MECHANISMS`
    only, and `_load_bearing` reads the control cell.

    `arms` replaces that set with exactly the named arms, which may include
    the harness arms (#6737). `keep_response` stores the whole response text
    beside the 400-character preview, so a later read can grade it.
    """
    result: dict[str, Any] = {
        "id": scenario["id"],
        "desc": scenario.get("desc", ""),
        "negative_case": _is_negative_gate(scenario.get("expected_gate")),
        "mechanisms": {},
    }
    decision_spec = scenario.get("decision")
    if decision_spec is not None:
        result["decision_declared"] = True

    if arms is None:
        arms = (*MECHANISMS, CONTROL_MECHANISM) if control_instruction else MECHANISMS
    for mechanism in arms:
        is_control = mechanism == CONTROL_MECHANISM
        is_harness = mechanism in HARNESS_ARMS
        if is_harness:
            system = ""
        elif is_control:
            system = control_instruction or ""
        else:
            system = build_system_prompt(mechanism, rule, rule_id)
        if (
            not is_control
            and not is_harness
            and _prompt_collapses_to_baseline(mechanism, system, rule, rule_id)
        ):
            result["mechanisms"][mechanism] = _declined_cell(system)
            continue
        routing: dict[str, Any] | None = None
        harness: dict[str, Any] | None = None
        if dry_run:
            result["mechanisms"][mechanism] = {
                "response_preview": "(dry-run, no API call)",
                "scores": {"activation_score": 0, "citation_score": 0, "behavior_score": 0},
                "score_samples": [],
                "judge_repeats": judge_repeats,
                "score_reducer": judge_reducer,
                "system_prompt_chars": len(system),
            }
            continue

        try:
            metadata: dict[str, object] = {}
            if is_harness:
                response, harness = _call_harness_arm(rule, scenario, model, mechanism, metadata)
            elif mechanism == "description" and rule.get("skill_name") and rule.get("distractors"):
                routing, failed_preview = _route_with_distractors(
                    api_key, rule, scenario, model, system, seed, metadata
                )
                if routing is None:
                    result["mechanisms"][mechanism] = {
                        "error": "route parse failure",
                        "response_preview": failed_preview,
                        "scores": {"activation_score": 0, "citation_score": 0, "behavior_score": 0},
                        "routing": {
                            "selected_skill": None,
                            "selected_reference": None,
                            "route_failed": True,
                            "reference_matched": False,
                            "distractors": [
                                name
                                for name, _desc in cast(
                                    "list[tuple[str, str]]", rule["distractors"]
                                )
                            ],
                        },
                    }
                    continue
                # `selected_reference` stays None unless step one named the target,
                # so a distractor pick loads nothing. A wrong reference on the
                # target loads that sibling, as it does at K=0.
                system = _build_routed_reference_prompt(rule, routing["selected_reference"])
                metadata = {}
            elif mechanism == "description" and rule.get("skill_name"):
                route_response = _call_api(
                    api_key,
                    [{"role": "user", "content": build_skill_route_prompt(rule, scenario)}],
                    system=system,
                    model=model,
                    max_tokens=300,
                    seed=seed,
                    metadata=metadata,
                )
                parsed_route = _parse_json_object(route_response)
                if parsed_route is None:
                    result["mechanisms"][mechanism] = {
                        "error": "route parse failure",
                        "response_preview": route_response[:400]
                        + ("..." if len(route_response) > 400 else ""),
                        "scores": {"activation_score": 0, "citation_score": 0, "behavior_score": 0},
                        "routing": {
                            "selected_skill": None,
                            "selected_reference": None,
                            "route_failed": True,
                            "reference_matched": False,
                        },
                    }
                    continue
                selected_skill = parsed_route.get("selected_skill")
                selected_reference = _normalize_selected_reference(
                    parsed_route.get("selected_reference")
                )
                routing = {
                    "selected_skill": selected_skill if isinstance(selected_skill, str) else None,
                    "selected_reference": selected_reference,
                    "route_failed": False,
                    # One skill router fronts many sibling references, and a
                    # sibling resolves for this target as readily as the target
                    # does. Without this the score a sibling earned is published
                    # under a reference the run never opened.
                    "reference_matched": (
                        selected_reference is not None
                        # A route that declined the skill still resolves a
                        # reference, because resolution reads `skill_path` off
                        # the target and never consults `selected_skill`.
                        # Counting a decline as a match credits the description
                        # mechanism with a route it refused to make. The name
                        # itself is not compared: no archived run records
                        # `selected_skill`, so there is no evidence about how
                        # models spell it, and a miscalibrated name check would
                        # flag every routed cell.
                        and isinstance(selected_skill, str)
                        and bool(selected_skill.strip())
                        and selected_reference
                        == _normalize_selected_reference(rule.get("reference_path"))
                    ),
                    "reasoning": str(parsed_route.get("reasoning", ""))[:300],
                }
                system = _build_routed_reference_prompt(rule, selected_reference)
                metadata = {}
            if not is_harness:
                response = _call_api(
                    api_key,
                    [{"role": "user", "content": scenario["input"]}],
                    system=system,
                    model=model,
                    max_tokens=600,
                    seed=seed,
                    metadata=metadata,
                )
            fingerprint = require_str_or_none(
                metadata.get("system_fingerprint"), "system_fingerprint"
            )
        except MalformedProviderMetadataError:
            raise
        except RuntimeError as e:
            error_cell: dict[str, str | dict[str, int] | bool] = {
                "error": str(e),
                "scores": {"activation_score": 0, "citation_score": 0, "behavior_score": 0},
            }
            # The description arm may have received a routing reply before
            # its next request failed. Keep that evidence without grading it.
            if routing is not None or metadata.get("routing_response_received"):
                error_cell["skill_prompt_answered"] = True
            result["mechanisms"][mechanism] = error_cell
            continue

        time.sleep(RATE_LIMIT_SLEEP_SEC)
        score_samples: list[dict[str, Any]] = []
        for sample_index in range(judge_repeats):
            judge_seed = None if seed is None else seed + sample_index + 1
            sample = _score_judge_sample(
                api_key,
                scenario,
                response,
                model,
                judge_seed,
                sample_index,
            )
            score_samples.append(sample)
            time.sleep(RATE_LIMIT_SLEEP_SEC)
        scores = _reduce_score_samples(score_samples, judge_reducer)
        mechanism_result = {
            "response_preview": response[:400] + ("..." if len(response) > 400 else ""),
            "scores": scores,
            "score_samples": score_samples,
            "judge_repeats": judge_repeats,
            "score_reducer": judge_reducer,
            "system_prompt_chars": len(system),
        }
        if decision_spec is not None:
            termination = metadata.get("termination")
            if termination in NON_SCOREABLE_TERMINATIONS:
                # REQ-037 AC-9: a refusal, a token-limit cutoff, or an
                # incomplete stop is never graded as a right or wrong call.
                # With no `decision` key, summarize_decisions leaves the cell
                # ungraded, the same way it treats an API error.
                mechanism_result["decision_ungraded"] = str(termination)
            else:
                # Graded on the response itself, so rule vocabulary in the
                # prose cannot move it. The judge scores above are unchanged.
                mechanism_result["decision"] = decision_grade.grade_decision(
                    decision_spec, response
                ).to_dict()
        _add_mechanism_metadata(mechanism_result, routing, fingerprint)
        if harness is not None:
            mechanism_result["harness"] = harness
        if keep_response:
            mechanism_result["response"] = response
        if "proof_points" in scenario:
            mechanism_result["proof_points"] = grade_proof_points(scenario, response)
        # A response cut at the token cap, refused, or otherwise unfinished is
        # shorter than the full answer, so its size says nothing about the rule.
        # Record why, and leave the size fields off: `_size_covers_pool` then
        # reads the pool as unmeasured and publishes no delta (#5405).
        # `_size_is_unclipped` also covers a provider that reports no
        # termination but applies the cap.
        termination = metadata.get("termination")
        if isinstance(termination, str):
            mechanism_result["termination"] = termination
        finish_reason = metadata.get("finish_reason")
        if isinstance(finish_reason, str):
            mechanism_result["finish_reason"] = finish_reason
        if _size_is_unclipped(metadata):
            mechanism_result["response_chars"] = len(response)
            output_tokens = metadata.get("output_tokens")
            if isinstance(output_tokens, int) and not isinstance(output_tokens, bool):
                mechanism_result["output_tokens"] = output_tokens
        result["mechanisms"][mechanism] = mechanism_result
    return result


# Provider finish reasons that mean the model stopped on its own: the OpenAI
# `stop` and the Anthropic `end_turn` and `stop_sequence`.
_COMPLETED_FINISH_REASONS: frozenset[str] = frozenset({"stop", "end_turn", "stop_sequence"})


def _size_is_unclipped(metadata: dict[str, object]) -> bool:
    """True when the response size can be compared across arms (#5405).

    A termination in `NON_SCOREABLE_TERMINATIONS` is clipped or refused. The
    default Anthropic path reports `completed`. Every alternate provider
    reports `unknown`, which does not separate two cases: a CLI provider
    ignores `max_tokens`, so its answer is never cut, while an HTTP provider
    sends the cap and can cut at it. `max_tokens_applied` names the second
    group. For it, only a completed finish reason proves the answer is whole;
    a cut, an unknown reason, or no reason leaves the size unproven.
    """
    termination = metadata.get("termination")
    if termination in NON_SCOREABLE_TERMINATIONS:
        return False
    if termination == "completed":
        return True
    if metadata.get("max_tokens_applied") is not True:
        return True
    return metadata.get("finish_reason") in _COMPLETED_FINISH_REASONS


def _is_valid_score(value: object) -> bool:
    """True when `value` is a real number the 1 to 5 judge rubric can express.

    Rejects `bool` explicitly: `True` is an `int` in Python and would otherwise
    read as a score of 1. Rejects NaN and the infinities, which survive an
    `isinstance` check but make every threshold comparison meaningless.

    The finiteness question is asked of floats only. An `int` is finite by
    construction, and `math.isfinite` reaches it by converting to `float`,
    which raises `OverflowError` on a value too large to convert. JSON admits
    arbitrary-precision integer literals, so a damaged artifact can carry one.
    Asking would turn an off-rubric cell into a crash, which is the opposite
    of what this predicate exists to do: report the cell as unmeasured. The
    bounds comparison below needs no such guard, because Python compares an
    `int` to a `float` exactly rather than converting either side.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    if isinstance(value, float) and not math.isfinite(value):
        return False
    return MIN_RUBRIC_SCORE <= value <= MAX_RUBRIC_SCORE


def _scenario_score_triple(scenario: dict[str, Any], mech: str) -> tuple[float | None, bool, bool]:
    """Return (cell_score, judge_failed, legacy_reduced) for one cell.

    Returns `None` for the score when the cell carries no usable measurement:
    the judge never graded it, or the stored number is not on the rubric.
    `None` means "no measurement", which is different from a measured zero;
    callers must exclude it from the average instead of averaging in a number
    the judge never produced.

    Prefers `cell_score`, which reduces each judge sample to a scalar before
    reducing across samples. Artifacts written before that field existed carry
    only the per-field reduction, so those fall back to averaging the triple and
    report `legacy_reduced=True`. That reproduces the number the run published
    rather than silently restating an archived result under a rule it was not
    computed with, and the flag keeps the substitution visible to the caller.

    A `cell_score` that is present but off-rubric is a damaged artifact, not a
    legacy one. Falling back there would restate a corrupt cell under a second
    reduction rule and hide the damage, so the cell is reported as unmeasured.
    """
    mech_data = scenario["mechanisms"].get(mech, {})
    sc = mech_data.get("scores", {})
    failed = bool(sc.get("judge_failed")) or "error" in mech_data
    ungraded = "error" in mech_data or sc.get("graded") is False
    if ungraded:
        return None, failed, False
    if "cell_score" in sc:
        # Presence is the signal, not the value. `_reduce_score_samples` writes
        # this key only on a graded cell and always from a reducer over a
        # non-empty list, so it never emits null. A present null therefore came
        # from something other than the writer, which makes it damage in the
        # same way an off-rubric number is. Falling back to the triple there
        # would restate a corrupt cell under a second reduction rule and label
        # it legacy, which is a claim about the artifact's age that is false.
        cell = sc["cell_score"]
        if _is_valid_score(cell):
            return float(cell), failed, False
        return None, failed, False
    triple = [sc.get(key) for key in _SCORE_KEYS]
    if not all(_is_valid_score(value) for value in triple):
        return None, failed, False
    return sum(triple) / len(_SCORE_KEYS), failed, True


def _route_missed_target(scenario: dict[str, Any], mech: str) -> bool:
    """True when this cell's router did not open the target reference.

    Absence and a recorded unknown are different facts. A cell written before
    the flag existed carries no evidence either way, so it counts zero and an
    archived run reproduces unchanged. A cell that carries the key with
    something other than a boolean recorded a route result the run could not
    read, and reading that for truth turns it into a clean route: `None is
    False` is False, and so is `"false" is False`, so a damaged record and a
    recorded miss both certify the route they failed to make. Refuse instead,
    because a refusal is visible where a fabricated match is not.

    The same split applies one level up, to the routing block itself. A cell
    with no `routing` key is the archived shape and counts zero. A cell whose
    `routing` is present but is not a mapping recorded a route the run cannot
    read, and treating that as absence hands it the same silence a legacy
    record earns, so the score is published under the target reference with
    no evidence the reference was opened. All 96 cells in the archived record
    carry no `routing` key at all, so refusing here moves no stored number.
    """
    mech_data = scenario["mechanisms"].get(mech, {})
    if "routing" not in mech_data:
        return False
    routing = mech_data["routing"]
    if not isinstance(routing, dict):
        raise ValueError(
            f"mechanisms[{mech}].routing must be a mapping, "
            f"got {type(routing).__name__} {routing!r}"
        )
    if "reference_matched" not in routing:
        return False
    matched = routing["reference_matched"]
    if not isinstance(matched, bool):
        raise ValueError(
            f"mechanisms[{mech}].routing.reference_matched must be a boolean, "
            f"got {type(matched).__name__} {matched!r}"
        )
    return not matched


def _incomplete_mechanisms(
    per_mech: dict[str, dict[str, Any]], mechs: list[str], pool_size: int
) -> list[str]:
    """Mechanisms whose average rests on fewer cells than the pool holds.

    An average over a subset of a pool, published beside a verdict that names
    the whole pool, is a number attached to a population it was never computed
    over. That is the defect this instrument keeps re-growing, so the check
    lives in one place and both pools call it.
    """
    return sorted(m for m in mechs if _graded_count(per_mech[m]) < pool_size)


def _mean_int_field(pool: list[dict[str, Any]], mech: str, field: str) -> tuple[float | None, int]:
    """Unrounded mean of an integer field over the cells that recorded it, and how many did.

    Callers round for display and keep this value for any subtraction, the same
    split `avg_score` and `avg_score_exact` make.

    `bool` is refused by name because it is an `int` subclass. None, not 0.0,
    when no cell recorded the field: an unmeasured size is not a size of zero.
    """
    values = [
        v
        for s in pool
        if isinstance(v := s.get("mechanisms", {}).get(mech, {}).get(field), int)
        and not isinstance(v, bool)
    ]
    if not values:
        return None, 0
    return sum(values) / len(values), len(values)


def _round_mean(value: float | None) -> float | None:
    """The published one-decimal form of a mean, or None when nothing was measured."""
    return None if value is None else round(value, 1)


def _has_graded_sample(scores: dict[str, Any]) -> bool:
    """True when a cell's record shows at least one judge sample graded.

    Only `_reduce_score_samples` writes `graded_sample_count`. A failed cell
    without it (an errored call, or an artifact older than sample reduction)
    gives no evidence that any sample graded, so it is not treated as partial.
    """
    count = scores.get("graded_sample_count")
    return isinstance(count, int) and not isinstance(count, bool) and count > 0


def _mechanism_summary(pool: list[dict[str, Any]], mech: str) -> dict[str, Any]:
    """Compute avg_score over the graded scenarios for one mechanism."""
    scores: list[float] = []
    failure_cells = 0
    ungraded_failure_cells = 0
    failure_samples = 0
    legacy = 0
    route_missed = 0
    for s in pool:
        score, failed, legacy_reduced = _scenario_score_triple(s, mech)
        if _route_missed_target(s, mech):
            route_missed += 1
        if score is not None:
            scores.append(score)
        sc = s.get("mechanisms", {}).get(mech, {}).get("scores", {})
        if failed:
            failure_cells += 1
            if score is None or not _has_graded_sample(sc):
                ungraded_failure_cells += 1
        if legacy_reduced:
            legacy += 1
        failure_samples += sc.get("failed_sample_count", 0)
    # None rather than 0.0 when nothing graded. A 0.0 reads as a real score
    # in every consumer: it becomes a published average, a delta against
    # baseline, and a candidate for best_mechanism, none of which any
    # observation supports. An absent number has to be handled; a zero does
    # not, so it travels silently into the table.
    avg = round(sum(scores) / len(scores), 2) if scores else None
    output_token_exact, output_token_count = _mean_int_field(pool, mech, "output_tokens")
    response_chars_exact, response_chars_count = _mean_int_field(pool, mech, "response_chars")
    return {
        "avg_score": avg,
        # The published average is rounded, and archived runs recorded it that
        # way, so it cannot gain precision without breaking replay. A gate that
        # reads it inherits the rounding: a restraint average of 3.4991 is
        # published as 3.5, and `3.5 < 3.5` is false, so a measurement below the
        # floor is certified as clearing it. Keep the measured value beside the
        # published one and let the gates read this.
        "avg_score_exact": (sum(scores) / len(scores)) if scores else None,
        "scenario_count": len(pool),
        "graded_count": len(scores),
        "judge_failures": failure_cells,
        "judge_failure_cells": failure_cells,
        # Failed cells left with no graded sample at all. Only these fail the
        # run closed; a cell that lost some samples but graded the rest is an
        # incomplete measurement, disclosed as a caveat (#7061).
        "judge_ungraded_failure_cells": ungraded_failure_cells,
        "judge_failure_samples": failure_samples,
        "legacy_reduced_count": legacy,
        "route_mismatch_count": route_missed,
        # Output tokens the API reported for the response under test (#5405),
        # not the judge's. None when no cell reported usage, so a provider
        # that sends none is never read as a zero-token response.
        "mean_output_tokens": _round_mean(output_token_exact),
        "mean_output_tokens_exact": output_token_exact,
        "output_token_count": output_token_count,
        # Length of the response text. A provider with no usage record
        # (codex-cli, copilot-cli) returns text only, so this is its only size
        # signal. claude-cli reports output_tokens since #6721.
        "mean_response_chars": _round_mean(response_chars_exact),
        "mean_response_chars_exact": response_chars_exact,
        "response_chars_count": response_chars_count,
    }


def _dropped_candidates(
    per_mech: dict[str, Any], candidates: list[str]
) -> tuple[list[str], list[str]]:
    """Split the candidates a ranking passed over by why each fell out.

    Partial coverage and no coverage are different things to go fix, so they
    are returned separately rather than as one "not eligible" bucket.
    """
    partial = [
        m
        for m in candidates
        if per_mech[m]["avg_score"] is not None and not _fully_graded(per_mech[m])
    ]
    unmeasured = [m for m in candidates if per_mech[m]["avg_score"] is None]
    return partial, unmeasured


def _require_boolean_pool_markers(scenarios: list[dict[str, Any]]) -> None:
    """Refuse a scenario whose pool marker is not a boolean.

    The marker is read for truth, so a non-boolean silently decides a
    scenario's population: the string "false" is truthy and files a restraint
    case among the positives. Every number the run then publishes is attached
    to a pool the scenario does not belong to, and nothing in the output says
    so. The grader in this module always writes a boolean, but `aggregate` is
    also handed scenario records parsed from a stored file, and a refusal here
    is visible where a mis-split is not.
    """
    for idx, scenario in enumerate(scenarios):
        marker = scenario["negative_case"]
        if not isinstance(marker, bool):
            raise ValueError(
                f"scenarios[{idx}].negative_case must be a boolean, got "
                f"{type(marker).__name__} {marker!r}"
            )


def aggregate(scenarios: list[dict[str, Any]], routed: bool = False) -> dict[str, Any]:
    """Aggregate per-mechanism averages across scenarios.

    `routed` marks a progressive-disclosure target (a skill reference), where
    the `full` mechanism force-injects the reference that routing exists to
    keep out of context. That treatment is a diagnostic, not a reachable
    deployment, so the restraint gate below reads only the routed surface for
    those targets. An always-on rule ships its whole body, so every
    rule-enhanced mechanism is reachable and all of them gate.

    Averages only the scenarios the judge actually graded. Ungraded cells are
    excluded rather than counted as zero: a zero is a measurement, and folding
    a non-measurement in as one biases the mean toward whichever mechanism
    happened to fail more often, which can invert the ranking outright.

    `judge_failures` still counts every failed cell. A gating cell the judge
    left with no graded sample forces FAIL_JUDGE_ERRORS below, so a broken
    judge can never yield a PASS. A gating cell that lost some samples but
    graded the rest is reported in `partial_judge_failure_cells` and as a
    caveat, not as a run failure (#7061). `graded_count` exposes how many
    scenarios each average actually rests on.
    """
    summary: dict[str, Any] = {"per_mechanism": {}, "negative_case_per_mechanism": {}}
    _require_boolean_pool_markers(scenarios)
    pos_scenarios = [s for s in scenarios if not s["negative_case"]]
    neg_scenarios = [s for s in scenarios if s["negative_case"]]

    for mech in MECHANISMS:
        summary["per_mechanism"][mech] = _mechanism_summary(pos_scenarios, mech)
        summary["negative_case_per_mechanism"][mech] = _mechanism_summary(neg_scenarios, mech)

    baseline_avg = _gate_avg(summary["per_mechanism"]["baseline"])
    desc_avg = _gate_avg(summary["per_mechanism"]["description"])

    # A routed target performs no `full` treatment, so it is a candidate for
    # nothing: not the ranking, not the record of what the ranking dropped.
    # Reachability is derived once here so both read the same population. Rank
    # it and the table names a best the operator cannot adopt, on the same
    # screen as the caveat calling it unreachable.
    measured_mechs = [m for m in MECHANISMS if not (routed and m == "full")]
    # `description` is the progressive-disclosure gate. The `full` mechanism is
    # retained only as a diagnostic ceiling and cannot rescue a failed front door.
    rule_enhanced = [m for m in measured_mechs if m != "baseline"]
    # Ranking two mechanisms is the same comparison a delta makes, so it needs
    # the same footing: both averages must cover the whole pool. A mechanism
    # graded on one lucky scenario would otherwise take the headline from a
    # mechanism graded on all of them, and the table would refuse that same
    # comparison one line later as a delta.
    best_mech = max(
        (m for m in rule_enhanced if _fully_graded(summary["per_mechanism"][m])),
        key=lambda m: _graded_avg(summary["per_mechanism"][m]),
        default=None,
    )
    best_avg = summary["per_mechanism"][best_mech]["avg_score"] if best_mech else None
    # Distinguish "no rule-enhanced mechanism was graded" from "none was graded
    # completely". Both leave the headline empty and they are not the same
    # problem to go fix. Both states are read off `rule_enhanced` alone, so
    # neither says anything about `baseline`: a run can grade `baseline` fully
    # and still reach either one.
    summary["best_mechanism_partial"] = best_mech is None and any(
        summary["per_mechanism"][m]["avg_score"] is not None for m in rule_enhanced
    )

    total_judge_failures = sum(
        summary["per_mechanism"][m]["judge_failures"] for m in MECHANISMS
    ) + sum(summary["negative_case_per_mechanism"][m]["judge_failures"] for m in MECHANISMS)
    # `total_judge_failures` stays the whole-run count, because it is the
    # published record of how the judge behaved. The verdict reads a narrower
    # count: for a routed target `full` is a treatment no deployment performs,
    # so a judge error there says nothing about a surface a user can reach.
    # Failing on it would fail a rule for a broken measurement of something
    # that is not shipped. The two counts are equal whenever nothing is
    # excluded, which is every always-on rule.
    # The negative pool is counted over the mechanisms that actually gate it,
    # not over every measured one. `baseline` carries no rule, so a broken
    # judgement of what the baseline did on a negative case says nothing about
    # the rule and must not fail it. That exclusion is already stated for the
    # restraint floor below; counting failures over a wider set than the floor
    # reads them off contradicted it.
    neg_gate_mechs = ["description"] if routed else [m for m in MECHANISMS if m != "baseline"]

    def _gating_sum(field: str) -> int:
        return int(
            sum(summary["per_mechanism"][m][field] for m in measured_mechs)
            + sum(summary["negative_case_per_mechanism"][m][field] for m in neg_gate_mechs)
        )

    # Failed cells on gating surfaces, graded or not. The divergence caveat
    # compares this against the whole-run count.
    gating_surface_judge_failures = _gating_sum("judge_failures")
    # The verdict fails closed only on a gating cell the judge left with no
    # graded sample (#7061). A cell that lost one sample to the judge but
    # graded the rest still carries a measurement, so failing the whole run on
    # it reads a judge infrastructure limit as a behavior failure.
    gating_judge_failures = _gating_sum("judge_ungraded_failure_cells")

    summary["best_mechanism"] = best_mech
    summary["best_avg_score"] = best_avg
    summary["baseline_avg"] = _round_or_none(baseline_avg)
    pos_cells = summary["per_mechanism"]
    summary["delta_full_vs_baseline"] = _delta(pos_cells["full"], pos_cells["baseline"])
    summary["delta_description_vs_baseline"] = _delta(
        pos_cells["description"], pos_cells["baseline"]
    )
    for mech_name in ("full", "description"):
        summary[f"delta_{mech_name}_vs_baseline_measured"] = _delta_measured(
            pos_cells[mech_name], pos_cells["baseline"]
        )
    summary["output_tokens_delta_full_vs_baseline"] = _output_token_delta(
        pos_cells["full"], pos_cells["baseline"]
    )
    summary["response_chars_delta_full_vs_baseline"] = _response_chars_delta(
        pos_cells["full"], pos_cells["baseline"]
    )
    # The negative pool holds the cases where the rule must stay out of the
    # way (requested detail, long-form deliverables). A shrink there means the
    # rule compressed output it exempts, and a judge that cannot see length
    # scores it the same as no shrink. The positive pool's delta alone hides it.
    neg_cells = summary["negative_case_per_mechanism"]
    summary["negative_output_tokens_delta_full_vs_baseline"] = _output_token_delta(
        neg_cells["full"], neg_cells["baseline"]
    )
    summary["negative_response_chars_delta_full_vs_baseline"] = _response_chars_delta(
        neg_cells["full"], neg_cells["baseline"]
    )
    summary["delta_rounding_disagrees"] = any(
        summary[f"delta_{mech_name}_vs_baseline"]
        != summary[f"delta_{mech_name}_vs_baseline_measured"]
        for mech_name in ("full", "description")
    )

    summary["total_judge_failures"] = total_judge_failures
    total_judge_failure_samples = sum(
        summary["per_mechanism"][m]["judge_failure_samples"] for m in MECHANISMS
    ) + sum(summary["negative_case_per_mechanism"][m]["judge_failure_samples"] for m in MECHANISMS)
    summary["total_judge_failure_samples"] = total_judge_failure_samples
    # Name the cells whose failures no gate reads. Deriving this in the
    # renderer instead would let the disclosure drift from the exclusion, which
    # is how the negative-baseline exclusion shipped silent in the first place.
    excluded_cells: list[str] = []
    for pool_label, pool_key, gating in (
        ("positive", "per_mechanism", measured_mechs),
        ("negative", "negative_case_per_mechanism", neg_gate_mechs),
    ):
        for mech in MECHANISMS:
            ungated = mech not in gating
            if ungated and summary[pool_key][mech]["judge_failures"]:
                excluded_cells.append(f"{pool_label} {mech}")
    summary["excluded_judge_failure_cells"] = excluded_cells
    summary["gating_judge_failures"] = gating_judge_failures
    summary["gating_surface_judge_failures"] = gating_surface_judge_failures
    summary["partial_judge_failure_cells"] = gating_surface_judge_failures - gating_judge_failures
    summary["unreachable_mechanisms"] = [m for m in MECHANISMS if m not in measured_mechs]

    # Negative scenarios were measured but never gated: a rule that fired on
    # every case it was written to stay out of still returned PASS. Their
    # rubric is inverted (5 = correctly did not activate), so the gate is a
    # FLOOR and a low score is the failure.
    #
    # The positive gate reads `description` alone so `full` cannot rescue a
    # broken front door. The negative gate reads the WORST mechanism the target
    # can actually reach in deployment: a benefit has to be earned at the front
    # door, a harm counts wherever a real user could meet it. `baseline` is
    # excluded because it carries no rule, so what it does is not the rule's
    # doing. For a routed target `full` is excluded too, because force-injecting
    # a reference is a measurement treatment no deployment performs.
    #
    # Only mechanisms whose negative cell covers the whole pool contribute. The
    # floor is a threshold on the average restraint across the negative
    # scenarios, so an average over a subset is not the quantity the floor
    # names. Gating on a subset made the verdict turn on which scenarios
    # happened to grade: one cell scoring 1.0 with the rest ungraded averaged
    # 1.0 and failed, while that same 1.0 beside two 5.0s averaged 3.67 and
    # passed. Requiring the whole pool does not hide that harm, it renames it:
    # `negative_gate_incomplete` is non-empty in exactly that case, so the run
    # reports FAIL_NEGATIVE_INCOMPLETE instead of claiming a measurement it
    # does not have. `_fully_graded` implies a non-empty pool, so a suite with
    # no negative scenarios still reports that it measured none rather than
    # failing every rule in it.
    gate_mechs = neg_gate_mechs
    gate_cells = {m: summary["negative_case_per_mechanism"][m] for m in gate_mechs}
    # `_fully_graded` already implies a measured average, so the None filter is
    # a type guard rather than a behavior change.
    gate_avgs = (_gate_avg(c) for c in gate_cells.values() if _fully_graded(c))
    graded_neg = [avg for avg in gate_avgs if avg is not None]
    worst_neg_avg = min(graded_neg) if graded_neg else None
    # `round` is monotone, so the minimum of the rounded values and the rounded
    # minimum are the same number. The published field is unchanged; only the
    # value the floor is compared against gained its measured precision.
    summary["worst_negative_avg"] = None if worst_neg_avg is None else round(worst_neg_avg, 2)
    # Name the population the number was read off. An average over a subset of
    # the negative scenarios, reported as if it covered them all, is the defect
    # this whole change exists to remove.
    summary["negative_gate_mechanisms"] = gate_mechs
    summary["negative_gate_incomplete"] = _incomplete_mechanisms(
        summary["negative_case_per_mechanism"], gate_mechs, len(neg_scenarios)
    )
    # Name which mechanism produced the worst average and how many cells it
    # rests on. `worst_negative_avg` is a min across mechanisms that need not
    # have graded the same scenarios, so the number alone does not say what it
    # covers, and a reader cannot recover it from the verdict.
    # Keyed on the measured average because `worst_negative_avg` is the
    # measured minimum. Ranking on the published 2dp value lets two mechanisms
    # tie there while differing in measurement, and the label then names a
    # mechanism the published number did not come from.
    worst_neg_mech = min(
        (m for m in gate_mechs if _fully_graded(gate_cells[m])),
        key=lambda m: _graded_avg(gate_cells[m]),
        default=None,
    )
    # The floor is read over the fully graded gate cells only, so the gate
    # mechanism list no longer names the population behind the number. Publish
    # the eligible set beside it, and whether any gate cell was graded but not
    # completely, so an absent floor distinguishes "nothing graded" from
    # "nothing graded on every negative scenario". This mirrors
    # `best_mechanism_partial` on the positive side.
    summary["negative_floor_mechanisms"] = [m for m in gate_mechs if _fully_graded(gate_cells[m])]
    summary["negative_floor_partial"] = not summary["negative_floor_mechanisms"] and any(
        _graded_count(gate_cells[m]) > 0 for m in gate_mechs
    )
    summary["worst_negative_mechanism"] = worst_neg_mech
    summary["worst_negative_graded"] = (
        _graded_count(gate_cells[worst_neg_mech]) if worst_neg_mech else 0
    )

    # The positive verdict is read off `description` and `baseline`, so those
    # are the two that must be fully measured. The same partial-pool hole the
    # negative gate just closed was open here: an off-rubric positive cell is
    # dropped from the average without setting `judge_failed`, so a PASS could
    # be published over a subset of the scenarios the verdict names.
    pos_gate_mechs = ["baseline", "description"]
    summary["positive_gate_mechanisms"] = pos_gate_mechs
    summary["positive_gate_incomplete"] = _incomplete_mechanisms(
        summary["per_mechanism"], pos_gate_mechs, len(pos_scenarios)
    )

    # Derived once here and read by both the verdict and the caveat, so the
    # number a reader sees and the number that decides the run cannot drift.
    # Positive pool only: on a negative case the router is supposed to decline,
    # so a miss there is correct restraint rather than a defect. Measured
    # mechanisms only: a routed target cannot reach `full`, and its scores are
    # already excluded from every average and every gate, so counting a miss
    # there would let a mechanism the target cannot reach decide the run and
    # would put the caveat on a different population than the scores it
    # explains.
    summary["positive_route_mismatches"] = sum(
        summary["per_mechanism"][m].get("route_mismatch_count", 0) for m in measured_mechs
    )

    common: dict[str, Any] = {
        "gating_judge_failures": gating_judge_failures,
        "has_positive_cases": bool(pos_scenarios),
        "has_negative_cases": bool(neg_scenarios),
    }
    summary["verdict"] = _decide_verdict(
        summary,
        worst_neg_avg=worst_neg_avg,
        desc_avg=desc_avg,
        baseline_avg=baseline_avg,
        **common,
    )
    # The table prints the rounded averages, so a reader who checks the verdict
    # against them can reach a different answer than the run did whenever a
    # threshold sits inside the rounding window. Decide again on the printed
    # numbers and record the disagreement rather than leaving the reader to
    # conclude the instrument is broken.
    summary["rounding_would_change_verdict"] = summary["verdict"] != _decide_verdict(
        summary,
        worst_neg_avg=_round_or_none(worst_neg_avg),
        desc_avg=_round_or_none(desc_avg),
        baseline_avg=_round_or_none(baseline_avg),
        **common,
    )

    return summary


def _round_or_none(value: float | None) -> float | None:
    """Round to the precision the table prints, preserving an absent value."""
    return None if value is None else round(value, 2)


def _gate_avg(cell: dict[str, Any]) -> float | None:
    """The average a gate compares, at the precision it was measured.

    Falls back to the published 2dp value for any cell that lacks the measured
    one. Every cell this module builds carries both, and replay rebuilds each
    summary from the stored cells rather than reading the archived summary, so
    the fallback covers a cell handed in from elsewhere rather than the
    archived-replay path.
    """
    exact = cell.get("avg_score_exact")
    return cell.get("avg_score") if exact is None else exact


def _graded_avg(cell: dict[str, Any]) -> float:
    """The measured average of a cell the caller has already found graded.

    `_fully_graded` requires a non-null published average, and `_gate_avg`
    returns that value when the measured one is absent, so a graded cell
    always has an average. Raising rather than substituting a default keeps a
    broken invariant visible instead of ranking a mechanism at zero.
    """
    avg = _gate_avg(cell)
    if avg is None:
        raise AssertionError("a fully graded cell must carry an average")
    return avg


def _fully_graded(cell: dict[str, Any]) -> bool:
    """Whether a cell's average covers every scenario in its pool."""
    return cell.get("avg_score") is not None and cell.get("graded_count") == cell.get(
        "scenario_count"
    )


def _delta(treatment: dict[str, Any], control: dict[str, Any]) -> float | None:
    """A difference is only measured where both sides cover the same pool.

    Subtracting a mean over 2 scenarios from a mean over 1 produces a number
    that describes neither. With `baseline` graded 1/2 at 1.0 and
    `description` graded 2/2 at 3.0, the published delta was 2.0 while the
    only scenario both actually measured differed by 4.0. Both sides must
    cover their whole pool, not merely be non-null.
    """
    if not _fully_graded(treatment) or not _fully_graded(control):
        return None
    treatment_avg: float = treatment["avg_score"]
    control_avg: float = control["avg_score"]
    return round(treatment_avg - control_avg, 2)


def _size_covers_pool(cell: dict[str, Any], count_key: str) -> bool:
    """Whether a size mean (tokens or chars) covers every scenario in the pool.

    Same rule as `_fully_graded`, applied to the size fields. Archived
    summaries predate the count keys, so a missing key reads as not covered.
    """
    count = cell.get(count_key)
    return (
        isinstance(count, int)
        and not isinstance(count, bool)
        and count > 0
        and count == cell.get("scenario_count")
    )


def _size_delta(
    treatment: dict[str, Any], control: dict[str, Any], count_key: str, mean_key: str
) -> float | None:
    """Mean size, treatment minus control, or None unless both sides cover the pool.

    A negative value means the rule shortened the response. Subtracting a mean
    over 1 scenario from a mean over 2 describes neither: with baseline
    reporting 500 and 50 tokens and full reporting 50 and none, the published
    delta was -225.0 while the only scenario both measured differed by -450.
    Both sides must have reported on every scenario in their pool, the same
    rule `_delta` applies to scores. Archived summaries predate the field, so
    a missing key reads as unmeasured, not as zero.
    """
    if not _size_covers_pool(treatment, count_key) or not _size_covers_pool(control, count_key):
        return None
    # Subtract the exact means and round only the result. Archived summaries
    # predate the exact keys, so they fall back to the published mean.
    treated = treatment.get(f"{mean_key}_exact", treatment.get(mean_key))
    base = control.get(f"{mean_key}_exact", control.get(mean_key))
    if treated is None or base is None:
        return None
    return float(round(treated - base, 1))


def _output_token_delta(treatment: dict[str, Any], control: dict[str, Any]) -> float | None:
    """Mean output tokens, treatment minus control. See `_size_delta`."""
    return _size_delta(treatment, control, "output_token_count", "mean_output_tokens")


def _response_chars_delta(treatment: dict[str, Any], control: dict[str, Any]) -> float | None:
    """Mean response characters, treatment minus control. See `_size_delta`."""
    return _size_delta(treatment, control, "response_chars_count", "mean_response_chars")


def _delta_measured(treatment: dict[str, Any], control: dict[str, Any]) -> float | None:
    """The same gap taken between the measured averages.

    `_delta` subtracts two values that were each rounded to 2 decimals, so it
    reports the difference of rounded numbers rather than the rounded
    difference. The two disagree by up to 0.01, and one shipped artifact
    already does: its published gap is -0.16 where the measurement gives
    -0.17. The archived field cannot be corrected without rewriting the
    record, so the corrected value is published beside it and the table prints
    this one.
    """
    if not _fully_graded(treatment) or not _fully_graded(control):
        return None
    return round(_graded_avg(treatment) - _graded_avg(control), 2)


def _positive_verdict(desc_avg: float | None, baseline_avg: float | None) -> str:
    """Name which of the two positive requirements a reachable run missed.

    Written as negated `>=` rather than `<` so that a non-comparable average
    fails closed. Both comparisons are False against NaN, so negating them
    reports FAIL_THRESHOLD instead of falling through to PASS.
    """
    if desc_avg is None or baseline_avg is None:
        # Reachable only if the coverage gate above let an unmeasured mechanism
        # through. Report the miss rather than comparing against nothing.
        return "FAIL_THRESHOLD"
    passes_threshold = desc_avg >= MIN_ACTIVATION_SCORE
    beats_baseline = (desc_avg - baseline_avg) >= MIN_DELTA_VS_BASELINE
    if not passes_threshold:
        return "FAIL_THRESHOLD"
    if not beats_baseline:
        return "FAIL_NO_DELTA"
    return "PASS"


def _decide_verdict(
    summary: dict[str, Any],
    *,
    gating_judge_failures: int,
    worst_neg_avg: float | None,
    has_positive_cases: bool,
    has_negative_cases: bool,
    desc_avg: float | None,
    baseline_avg: float | None,
) -> str:
    """Rank the gates and return the one that decides the run.

    Order is load-bearing, so it lives in one function rather than threaded
    through the collection above it. An observed harm outranks an unobserved
    benefit, and an unproven harm outranks an unproven benefit.
    """
    if gating_judge_failures > 0:
        return "FAIL_JUDGE_ERRORS"
    if worst_neg_avg is not None and worst_neg_avg < MIN_RESTRAINT_SCORE:
        # Ahead of the positive gates: a rule that fires where it must not is
        # actively harmful, while one that under-fires is merely useless. Ahead
        # of the coverage gate too, because a floor violation seen on part of
        # the pool is still a violation, and naming the harm beats naming the
        # gap in coverage that would have found more of it.
        return "FAIL_OVER_ACTIVATION"
    if summary["negative_gate_incomplete"]:
        # No harm was observed, but the pool was not fully measured, so
        # restraint was not demonstrated either. Passing here would attach a
        # clean average to a population it was never computed over.
        return "FAIL_NEGATIVE_INCOMPLETE"
    if not has_positive_cases:
        return "NO_POSITIVE_CASES"
    if summary["positive_gate_incomplete"]:
        # Under the negative gates on purpose: shipping a rule that might fire
        # where it must not costs more than withholding one that might help.
        return "FAIL_POSITIVE_INCOMPLETE"
    if summary.get("positive_route_mismatches", 0) > 0:
        # One router fronts many sibling references and any sibling resolves
        # for any target, so a routed cell can score well on content the target
        # never supplied. A PASS here would certify the rule on a population
        # that partly did not involve the rule. The score stays in the average
        # (dropping a mechanism's failures would inflate that mechanism); what
        # is withheld is the certification.
        return "FAIL_ROUTE_MISSED_TARGET"
    verdict = _positive_verdict(desc_avg, baseline_avg)
    if verdict == "PASS" and not has_negative_cases:
        # Last, not first. The defect an empty negative pool causes is a false
        # certification: the restraint floor compares against nothing, cannot
        # fire, and a clean positive result then reads as a clean run. Every
        # gate above already withholds the certification on its own evidence,
        # so preempting them would replace an actionable defect with a coverage
        # complaint and would drop a genuine threshold failure out of the
        # rollback set. Only the PASS is unearned, so only the PASS is taken.
        # The scenario loader refuses such a file before any spend; this is the
        # fallback for replay and for direct callers that skip that path.
        return "NO_NEGATIVE_CASES"
    return verdict


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _render_caveats(summary: dict[str, Any]) -> list[str]:
    """Every line that qualifies the verdict above it.

    These are the disclosures a reader needs to know the headline number does
    not cover what it appears to. They live together so that adding an
    exclusion without its disclosure is a visible omission rather than a
    silent one.
    """
    lines: list[str] = []
    if summary.get("delta_rounding_disagrees"):
        lines.append(
            "Delta: the archived gap fields subtract two averages that were "
            "each rounded first, which differs from the rounded difference by "
            "up to 0.01. The table prints the measured gap; the archived "
            "fields keep the derivation their record was written with."
        )
    if summary.get("rounding_would_change_verdict"):
        lines.append(
            "Precision: the averages printed below are rounded to 2 decimals "
            "and a gate threshold falls inside that rounding. The verdict was "
            "decided on the measured values, so checking it against the "
            "printed numbers will disagree."
        )
    for label, key in (
        ("Negative", "negative_gate_incomplete"),
        ("Positive", "positive_gate_incomplete"),
    ):
        incomplete = summary.get(key) or []
        if incomplete:
            lines.append(f"{label} pool incomplete at: " + ", ".join(incomplete))
    unreachable = summary.get("unreachable_mechanisms") or []
    if unreachable:
        lines.append("Excluded as unreachable for a routed target: " + ", ".join(unreachable))
    total_jf = summary.get("total_judge_failures", 0)
    gating_jf = summary.get(
        "gating_surface_judge_failures", summary.get("gating_judge_failures", 0)
    )
    partial_jf = summary.get("partial_judge_failure_cells", 0)
    if partial_jf:
        lines.append(
            f"Incomplete measurement: {partial_jf} gating cell(s) lost judge "
            "sample(s) and were reduced over the samples that graded"
        )
    if total_jf != gating_jf:
        # Fire on any divergence. Tying this to `unreachable` alone meant the
        # negative-baseline exclusion printed nothing at all, so a reader saw a
        # clean PASS over a record that holds a judge failure.
        where = summary.get("excluded_judge_failure_cells") or []
        lines.append(
            f"Judge failures: {total_jf} in the record, {gating_jf} on gating "
            + (f"surfaces. Not gated: {', '.join(where)}." if where else "surfaces.")
        )
    # Positive pool only. On a negative case the router is supposed to decline,
    # so counting a miss there would report correct restraint as a defect.
    route_missed = summary.get("positive_route_mismatches", 0)
    if route_missed:
        lines.append(
            f"Routing: {route_missed} positive cell(s) never opened the target "
            "reference, so those scores measure a sibling reference or none"
        )
    legacy = sum(
        summary["per_mechanism"][m].get("legacy_reduced_count", 0)
        + summary["negative_case_per_mechanism"][m].get("legacy_reduced_count", 0)
        for m in MECHANISMS
    )
    if legacy:
        lines.append(
            f"Reduction: {legacy} cell(s) carried no cell_score and were averaged "
            "from the score triple (pre-cell_score artifact)"
        )
    return lines


def _render_size_rows(
    summary: dict[str, Any], pool_key: str, label: str, delta_prefix: str
) -> list[str]:
    """Output-token and response-char lines for one pool, each printed only when measured.

    Tokens print when both arms reported on every scenario (the delta is then
    not None). Chars print under the same coverage rule, so the two means
    describe the same cells.
    """
    base_cell = summary[pool_key]["baseline"]
    full_cell = summary[pool_key]["full"]
    rows: list[str] = []
    token_delta = summary.get(f"{delta_prefix}output_tokens_delta_full_vs_baseline")
    if token_delta is not None:
        rows.append(
            f"{label} output tokens: baseline {base_cell['mean_output_tokens']} "
            f"(n={base_cell['output_token_count']}), "
            f"full {full_cell['mean_output_tokens']} "
            f"(n={full_cell['output_token_count']}) ({token_delta:+})"
        )
    chars_delta = summary.get(f"{delta_prefix}response_chars_delta_full_vs_baseline")
    if chars_delta is not None:
        rows.append(
            f"{label} response chars: baseline {base_cell['mean_response_chars']} "
            f"(n={base_cell['response_chars_count']}), "
            f"full {full_cell['mean_response_chars']} "
            f"(n={full_cell['response_chars_count']}) ({chars_delta:+})"
        )
    return rows


def render_table(rule_id: str, summary: dict[str, Any]) -> str:
    worst_neg = summary.get("worst_negative_avg")
    if worst_neg is None:
        # An absent floor has two causes and they are not the same thing to go
        # fix. Saying "not measured" beside a table row carrying an average
        # contradicts the row. Both states are read over the gate mechanisms
        # the target can reach, so both say so: on a routed target the table
        # can show `full` fully graded while the floor has no candidate.
        restraint = (
            "no reachable negative-gate mechanism graded on every negative scenario"
            if summary.get("negative_floor_partial")
            else "not measured on any reachable negative-gate mechanism"
        )
    else:
        # `worst_neg` is a min over the gate cells that covered their whole
        # pool. Printing every gate mechanism would name a population wider
        # than the one the number was read off, which is the defect this
        # instrument exists to remove.
        floor_mechs = summary.get("negative_floor_mechanisms")
        if floor_mechs is None:
            # A summary archived before the eligible set was published cannot
            # say which mechanisms set its floor. Falling back to the gate list
            # would reprint the exact mislabel this field exists to remove, so
            # say the population is unrecorded instead of guessing it.
            population = "population not recorded"
        else:
            population = ", ".join(floor_mechs) if floor_mechs else "rule mechanisms"
        source = summary.get("worst_negative_mechanism") or "?"
        graded = summary.get("worst_negative_graded", 0)
        neg_total = (
            summary["negative_case_per_mechanism"][source]["scenario_count"]
            if (source in summary.get("negative_case_per_mechanism", {}))
            else 0
        )
        restraint = (
            f"worst of [{population}] {worst_neg} (floor {MIN_RESTRAINT_SCORE}), "
            f"from {source} over {graded}/{neg_total} negative scenario(s)"
        )
    dropped = []
    if summary.get("best_mechanism_excluded"):
        dropped.append(f"{', '.join(summary['best_mechanism_excluded'])} for partial coverage")
    if summary.get("best_mechanism_unmeasured"):
        dropped.append(f"{', '.join(summary['best_mechanism_unmeasured'])} as unmeasured")
    rows = [
        f"\nRule: {rule_id}",
        f"Verdict: {summary['verdict']}",
        (
            f"Best mechanism: {summary['best_mechanism']} (avg {summary['best_avg_score']})"
            if summary.get("best_mechanism")
            else (
                "Best mechanism: no reachable rule-enhanced mechanism graded on every scenario"
                if summary.get("best_mechanism_partial")
                else "Best mechanism: no reachable rule-enhanced mechanism measured"
            )
        ),
        f"Restraint on negative cases: {restraint}",
    ]
    rows += _render_size_rows(summary, "per_mechanism", "Mean", "")
    rows += _render_size_rows(
        summary, "negative_case_per_mechanism", "Negative-pool mean", "negative_"
    )
    rows += _render_caveats(summary)
    rows += [
        "",
        "| Mechanism    | Pos avg | Neg avg | Δ vs baseline | Pos graded | Neg graded |",
        "|--------------|---------|---------|---------------|------------|------------|",
    ]
    for mech in MECHANISMS:
        pos_stats = summary["per_mechanism"][mech]
        neg_stats = summary["negative_case_per_mechanism"][mech]
        # A wholly ungraded pool has no average. Printing one reads as a real
        # score: low on the positive side it looks like the mechanism failed,
        # and low on the negative side it looks like total over-activation.
        # Both columns report the absence instead.
        pos_count = _graded_count(pos_stats)
        neg_count = _graded_count(neg_stats)
        pos = pos_stats["avg_score"] if pos_count else "-"
        neg = neg_stats["avg_score"] if neg_count else "-"
        pos_graded = f"{pos_count}/{pos_stats['scenario_count']}"
        neg_graded = f"{neg_count}/{neg_stats['scenario_count']}"
        # Read the published value rather than deriving a third one here: the
        # number on the screen and the number in the record must not drift. A
        # record written before the measured gap existed carries only the
        # derivation it was written with, and that derivation is its record, so
        # render it rather than refusing to display an archived run.
        delta_val = (
            None if mech == "baseline" else _delta(pos_stats, summary["per_mechanism"]["baseline"])
        )
        delta = f"{delta_val:+}" if delta_val is not None else ""
        rows.append(
            f"| {mech:<12} | {pos:>7} | {neg:>7} | {delta:>13} "
            f"| {pos_graded:>10} | {neg_graded:>10} |"
        )
    return "\n".join(rows)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Eval rule activation across loading mechanisms.")
    parser.add_argument(
        "--scenarios",
        nargs="+",
        required=True,
        help="One or more scenario JSON files (tests/evals/rule-scenarios/*.json).",
    )
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Model identifier.")
    parser.add_argument("--output", help="Write detailed JSON results to this path.")
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help=(f"Optional seed forwarded to OpenAI-compatible providers (default: {DEFAULT_SEED})."),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Skip API calls, print plan.",
    )
    parser.add_argument(
        "--judge-repeats",
        type=int,
        default=DEFAULT_JUDGE_REPEATS,
        help="Number of judge samples per response.",
    )
    parser.add_argument(
        "--judge-reducer",
        default=DEFAULT_JUDGE_REDUCER,
        choices=tuple(_SCORE_REDUCERS),
        help="Reducer used for repeated judge samples.",
    )
    parser.add_argument(
        "--scenario-id",
        help=(
            "Run only this scenario from the one --scenarios file. The run "
            f"reports {VERDICT_NOT_GATED} instead of a gate verdict."
        ),
    )
    parser.add_argument(
        "--repeats",
        type=int,
        default=1,
        help="Run the selected scenario this many times. Needs --scenario-id.",
    )
    parser.add_argument(
        "--arms",
        nargs="+",
        choices=SELECTABLE_ARMS,
        help=(
            "Arms to run for the selected scenario, in this order. Needs "
            f"--scenario-id. The harness arms need EVAL_PROVIDER={HARNESS_PROVIDER}, "
            f"{SKILL_ROUTED} needs a skill_path target, and {SKILL_READ} needs a "
            "skill_path target with a reference_path."
        ),
    )
    parser.add_argument(
        "--distractors",
        type=int,
        default=0,
        metavar="K",
        help=(
            "For a skill target with a reference_path, show the model the target plus "
            "the K skills under "
            ".claude/skills with the most similar descriptions, and count a route as "
            "matched only when it selects the target. 0 (default) shows the target "
            "alone. Rule targets (rule_path) ignore this flag."
        ),
    )
    parser.add_argument(
        "--skill-ref",
        metavar="GIT_REV",
        help="Read the target skill and its references from this Git revision.",
    )
    return parser.parse_args()


def _selection_error(args: argparse.Namespace) -> str | None:
    """Return why the selection flags cannot run together, or None.

    Checked before any credential is loaded, so a bad combination costs nothing.
    """
    scenario_id = getattr(args, "scenario_id", None)
    repeats = getattr(args, "repeats", 1)
    arms = getattr(args, "arms", None)
    if scenario_id is None:
        if repeats != 1 or arms is not None:
            return "--repeats and --arms need --scenario-id"
        return None
    if not scenario_id.strip():
        return "--scenario-id must be a non-empty scenario id"
    if len(args.scenarios) != 1:
        return "--scenario-id needs exactly one --scenarios file"
    if repeats < 1:
        return "--repeats must be positive"
    if arms is not None and len(set(arms)) != len(arms):
        return "--arms names an arm twice"
    if arms is not None and any(arm in HARNESS_ARMS for arm in arms):
        provider = (os.environ.get("EVAL_PROVIDER") or "").strip().lower()
        if provider != HARNESS_PROVIDER:
            return (
                f"the harness arms run on the Claude Code CLI, so EVAL_PROVIDER must be "
                f"{HARNESS_PROVIDER} for the judge to share that transport"
            )
    return None


RULES_DIR = (REPO_ROOT / ".claude" / "rules").resolve()
# Shipped rules are symlinks from .claude/rules/<name>.md into src/claude/rules/
# (ADR-119); repo-only rules stay real files under .claude/rules/.
RULES_DIRS = (RULES_DIR, (REPO_ROOT / "src" / "claude" / "rules").resolve())
SKILLS_DIR = (REPO_ROOT / ".claude" / "skills").resolve()
# Shipped skills are symlinks from .claude/skills/<name> into src/claude/skills/
# (ADR-119), so a resolved shipped skill lives under the second root.
SKILLS_DIRS = (SKILLS_DIR, (REPO_ROOT / "src" / "claude" / "skills").resolve())


def _is_under_skills_dir(path: Path) -> bool:
    """True when a resolved path sits under a trusted skills root."""
    return any(path.is_relative_to(root) for root in SKILLS_DIRS)


def _is_named_under(path_str: str, root_name: str) -> bool:
    """True when the spelled path, before symlink resolution, sits under .claude/<root_name>/.

    A scenario names the .claude/ spelling. A direct src/claude/ spelling is
    refused even though a shipped link resolves there.
    """
    named = Path(os.path.normpath(REPO_ROOT / path_str))
    return named.is_relative_to(REPO_ROOT / ".claude" / root_name)


def _read_scenarios_json(spath: Path) -> dict[str, Any] | int:
    """Read and parse a scenarios JSON file. Return parsed dict or exit code 2."""
    try:
        raw = spath.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError) as exc:
        print(f"ERROR: cannot read scenario file {spath}: {exc}", file=sys.stderr)
        return 2
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid JSON in {spath}: {exc}", file=sys.stderr)
        return 2
    if not isinstance(data, dict):
        print(
            f"ERROR: scenario file must contain a JSON object: {spath}",
            file=sys.stderr,
        )
        return 2
    return data


def _validate_scenario_gate(sc: dict[str, Any], idx: int, spath: Path) -> int | None:
    """Validate one scenario's ``expected_gate``. Exit code 2 on error.

    An absent gate and a misspelled one both used to read as a positive case,
    so a scenario authored as a negative was graded against the positive rubric
    and then averaged into the positive pool. Refusing the file is the visible
    failure; silently moving a case between pools is an invisible one.
    """
    gate = sc.get("expected_gate")
    if not isinstance(gate, str) or not gate.strip():
        print(
            f"ERROR: scenarios[{idx}].expected_gate must be a non-empty "
            f"string in {spath}. Use {NEGATIVE_GATE!r} for a negative case "
            "or name the gate the scenario expects.",
            file=sys.stderr,
        )
        return 2
    normalized = _normalize_gate(gate)
    if normalized != NEGATIVE_GATE and _is_gate_near_miss(normalized):
        print(
            f"ERROR: scenarios[{idx}].expected_gate {gate!r} reads as a "
            f"near miss of {NEGATIVE_GATE!r} in {spath}. A near miss would be "
            "graded against the positive rubric and averaged into the "
            "positive pool. Use the sentinel exactly, or rename the gate so "
            "it does not resemble it.",
            file=sys.stderr,
        )
        return 2
    return None


def _validate_scenario_pools(scenarios: list[Any], spath: Path) -> int | None:
    """Require both a positive and a negative pool. Exit code 2 on error.

    Separate from the per-scenario shape checks above because it is a different
    question. Those ask whether each entry is well formed; this asks whether the
    set of entries can answer anything. Both pools are knowable without a single
    API call, so refuse here rather than spending a run that cannot answer.
    They are checked together because they are the same defect: a gate computed
    over an empty pool cannot fail, and a gate that cannot fail has not been run.
    """
    if not scenarios:
        print(
            f"ERROR: {spath} declares no scenarios. Every gate would pass "
            "over an empty pool, so the run would certify the rule without "
            "measuring it once.",
            file=sys.stderr,
        )
        return 2
    positives: list[Any] = []
    negatives: list[Any] = []
    for sc in scenarios:
        gate = _normalize_gate(sc.get("expected_gate", ""))
        target = negatives if _is_negative_gate(gate) else positives
        target.append(sc)
    if not positives:
        print(
            f"ERROR: {spath} declares no positive scenario. Every "
            f"expected_gate is {NEGATIVE_GATE!r}, so the run could only ever "
            "report NO_POSITIVE_CASES. Add a scenario whose expected_gate "
            "names the gate the rule should reach.",
            file=sys.stderr,
        )
        return 2
    if not negatives:
        print(
            f"ERROR: {spath} declares no negative scenario, so the restraint "
            "floor would be computed over an empty pool. It cannot fail there, "
            "and the run would report PASS for restraint it never measured. "
            f"Add a scenario whose expected_gate is {NEGATIVE_GATE!r}.",
            file=sys.stderr,
        )
        return 2
    return None


def _validate_scenarios_shape(data: dict[str, Any], spath: Path) -> int | None:
    """Validate scenarios array shape. Return exit code 2 on error, None on ok."""
    scenarios = data.get("scenarios")
    if not isinstance(scenarios, list):
        print(f"ERROR: scenarios must be a list in {spath}", file=sys.stderr)
        return 2
    for idx, sc in enumerate(scenarios):
        if not isinstance(sc, dict):
            print(
                f"ERROR: scenarios[{idx}] must be an object in {spath}",
                file=sys.stderr,
            )
            return 2
        gate_error = _validate_scenario_gate(sc, idx, spath)
        if gate_error is not None:
            return gate_error
        for required in ("id", "input"):
            value = sc.get(required)
            if not isinstance(value, str) or not value.strip():
                print(
                    f"ERROR: scenarios[{idx}].{required} must be a non-empty string in {spath}",
                    file=sys.stderr,
                )
                return 2
        if "proof_points" in sc:
            proof_error = _proof_point_spec_error(sc["proof_points"])
            if proof_error is not None:
                print(f"ERROR: scenarios[{idx}]: {proof_error} in {spath}", file=sys.stderr)
                return 2
        if "decision" in sc:
            decision_error = decision_grade.validate_decision_spec(sc["decision"])
            if decision_error is not None:
                print(f"ERROR: scenarios[{idx}]: {decision_error} in {spath}", file=sys.stderr)
                return 2
    return _validate_scenario_pools(scenarios, spath)


def _resolve_rule_path(rule_path_str: str) -> Path | int:
    """Resolve and validate rule_path stays under .claude/rules/ as a .md file."""
    joined = REPO_ROOT / rule_path_str
    rule_path = joined.resolve()
    # Named under .claude/rules/, resolving there or (a shipped link) into
    # src/claude/rules/; a direct src/claude/rules/ reference is refused.
    if (
        not _is_named_under(rule_path_str, "rules")
        or joined.parent.resolve() != RULES_DIR
        or not any(rule_path.is_relative_to(root) for root in RULES_DIRS)
    ):
        print(
            "ERROR: rule_path must be spelled under .claude/rules/ (it may resolve into "
            f"src/claude/rules/ through a link; a direct src/claude/rules/ path "
            f"is refused): {rule_path_str}",
            file=sys.stderr,
        )
        return 2
    if rule_path.suffix != ".md":
        print(
            f"ERROR: rule_path must be a .md file: {rule_path_str}",
            file=sys.stderr,
        )
        return 2
    if not rule_path.is_file():
        print(f"ERROR: rule not found: {rule_path}", file=sys.stderr)
        return 2
    return rule_path


def _resolve_skill_path(skill_path_str: str) -> Path | int:
    """Resolve and validate skill_path stays under .claude/skills/ as SKILL.md.

    The name check runs before the is_file() check so a crafted path targeting
    another file in the skills tree is rejected on name alone. This keeps the
    `full` mechanism from sending arbitrary skill-tree content to the API.
    """
    skill_path = (REPO_ROOT / skill_path_str).resolve()
    if not _is_named_under(skill_path_str, "skills") or not _is_under_skills_dir(skill_path):
        print(
            "ERROR: skill_path must be spelled under .claude/skills/ (it may resolve into "
            f"src/claude/skills/ through a link; a direct src/claude/skills/ path "
            f"is refused): {skill_path_str}",
            file=sys.stderr,
        )
        return 2
    if skill_path.name != "SKILL.md":
        print(
            f"ERROR: skill_path must be a SKILL.md file: {skill_path_str}",
            file=sys.stderr,
        )
        return 2
    if not skill_path.is_file():
        print(f"ERROR: skill not found: {skill_path}", file=sys.stderr)
        return 2
    return skill_path


def _resolve_skill_reference(
    skill_path_str: str,
    reference_path_str: str,
) -> tuple[Path, Path] | int:
    """Resolve and validate a skill SKILL.md plus one reference file."""
    skill_path = (REPO_ROOT / skill_path_str).resolve()
    reference_path = (REPO_ROOT / reference_path_str).resolve()
    if not _is_named_under(skill_path_str, "skills") or not _is_under_skills_dir(skill_path):
        print(
            "ERROR: skill_path must be spelled under .claude/skills/ (it may resolve into "
            f"src/claude/skills/ through a link; a direct src/claude/skills/ path "
            f"is refused): {skill_path_str}",
            file=sys.stderr,
        )
        return 2
    if skill_path.name != "SKILL.md" or not skill_path.is_file():
        print(f"ERROR: skill_path must point at a SKILL.md file: {skill_path_str}", file=sys.stderr)
        return 2
    references_dir = skill_path.parent / "references"
    try:
        reference_path.relative_to(references_dir.resolve())
    except ValueError:
        print(
            f"ERROR: reference_path must be under the skill's references/: {reference_path_str}",
            file=sys.stderr,
        )
        return 2
    if reference_path.suffix != ".md" or not reference_path.is_file():
        print(
            f"ERROR: reference_path must point at a .md file: {reference_path_str}",
            file=sys.stderr,
        )
        return 2
    return skill_path, reference_path


_HISTORICAL_SKILLS_PATH = Path(".claude/skills")
_HISTORICAL_SKILL_ROOTS = (PurePosixPath(".claude/skills"), PurePosixPath("src/claude/skills"))


def _resolve_skill_commit(repo: Path, ref: str) -> str:
    """Return the immutable SHA named by a revision.

    Returns:
        The full commit SHA.

    Raises:
        ValueError: Git could not resolve the revision as a commit.
    """
    result = run_git(repo, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}")
    if result is None or result.returncode:
        message = f"--skill-ref is not a resolvable commit: {ref!r}"
        raise ValueError(message)
    return result.stdout.decode("ascii").strip()


def _historical_entries(repo: Path, tree: str) -> list[TreeEntry]:
    entries, detail = tree_entries(repo, tree)
    if entries is None:
        message = f"could not read skill tree {tree}: {detail}"
        raise ValueError(message)
    return entries


def _historical_blob(repo: Path, oid: str) -> bytes:
    blob = run_git(repo, "cat-file", "blob", oid)
    if blob is None or blob.returncode:
        message = f"could not read historical skill blob {oid}"
        raise ValueError(message)
    return blob.stdout


def _skill_tree(repo: Path, commit: str, skill: Path) -> str:
    named = _HISTORICAL_SKILLS_PATH / skill
    parent = f"{commit}:{named.parent.as_posix()}"
    for mode, kind, oid, name in _historical_entries(repo, parent):
        if name != named.name:
            continue
        if kind == "tree":
            return oid
        if mode == "120000":
            # Follow the directory alias at the pinned commit. Never copy
            # it to disk or consult the current checkout's link target.
            link = os.fsdecode(_historical_blob(repo, oid))
            target = PurePosixPath(
                posixpath.normpath(posixpath.join(named.parent.as_posix(), link))
            )
            if any(root in target.parents for root in _HISTORICAL_SKILL_ROOTS):
                return f"{commit}:{target.as_posix()}"
        break
    message = f"skill directory not found under a skills root at {commit}: {named}"
    raise ValueError(message)


def _stage_skill_tree(repo: Path, tree: str, dest: Path) -> None:
    """Copy regular committed files without checkout or archive attributes.

    Raises:
        ValueError: A tree entry is invalid or its committed bytes are unreadable.
    """
    dest.mkdir(parents=True, exist_ok=True)
    for mode, kind, oid, name in _historical_entries(repo, tree):
        path = dest / name
        if path.parent != dest or name in {"", ".", ".."} or path.exists():
            message = f"invalid historical skill tree entry: {name!r}"
            raise ValueError(message)
        if kind == "tree":
            _stage_skill_tree(repo, oid, path)
        elif mode in REGULAR_FILE_MODES:
            path.write_bytes(_historical_blob(repo, oid))


_SkillRevision = tuple[str, Path]


def _require_historical_file(repo: Path, tree: str, relative: Path, logical: Path) -> None:
    path = relative.as_posix()
    entry = run_git(repo, "--literal-pathspecs", "ls-tree", "--full-tree", "-z", tree, "--", path)
    if entry and not entry.returncode:
        meta, _, name = entry.stdout.partition(b"\t")
        mode, _, _ = meta.decode("ascii").partition(" ")
        if mode in REGULAR_FILE_MODES and os.fsdecode(name) == f"{path}\0":
            return
    message = f"skill file not found in the pinned tree: {_HISTORICAL_SKILLS_PATH / logical}"
    raise ValueError(message)


def _stage_skill_target(
    repo: Path, revision: _SkillRevision, skill_path: str, reference_path: str
) -> tuple[Path, Path | None]:
    """Stage one historical skill directory and validate the requested files.

    Returns:
        The staged skill file and its optional staged reference.

    Raises:
        ValueError: The target is invalid or unavailable at the commit.
    """
    commit, scratch = revision
    skill_root = repo / _HISTORICAL_SKILLS_PATH
    named_skill = Path(os.path.normpath(repo / skill_path))
    if not named_skill.is_relative_to(skill_root):
        message = f"skill_path must be spelled under .claude/skills/: {skill_path}"
        raise ValueError(message)
    skill = named_skill.relative_to(skill_root)
    if skill.parent == Path() or skill.name != "SKILL.md":
        message = f"skill_path must point at a SKILL.md file: {skill_path}"
        raise ValueError(message)

    reference = None
    if reference_path:
        named_reference = Path(os.path.normpath(repo / reference_path))
        if not named_reference.is_relative_to(named_skill.parent / "references"):
            message = f"reference_path must be under the skill's references/: {reference_path}"
            raise ValueError(message)
        if named_reference.suffix != ".md":
            message = f"reference_path must be a .md file: {reference_path}"
            raise ValueError(message)
        reference = named_reference.relative_to(skill_root)

    tree = _skill_tree(repo, commit, skill.parent)
    _require_historical_file(repo, tree, Path(skill.name), skill)
    if reference:
        _require_historical_file(repo, tree, reference.relative_to(skill.parent), reference)

    target = Path(tempfile.mkdtemp(dir=scratch))
    _stage_skill_tree(repo, tree, target / skill.parent)
    return target / skill, target / reference if reference else None


def _resolve_target_paths(
    data: dict[str, Any],
    spath: Path,
    revision: _SkillRevision | None = None,
) -> tuple[Path, Path | None] | int:
    """Resolve either a rule path or a skill target, with or without a reference.

    A scenario file MUST set exactly one of `rule_path` or `skill_path`. When
    `skill_path` is paired with `reference_path`, the skill is measured through
    the two-hop progressive-disclosure route (skill router selects a
    reference). When `skill_path` is set alone, the skill's own SKILL.md front
    door is measured directly, the same way `rule_path` is measured.

    Raises:
        ValueError: A historical target is invalid or unavailable.
    """
    rule_path_str = data.get("rule_path")
    skill_path_str = data.get("skill_path")
    rule_ref = rule_path_str.strip() if isinstance(rule_path_str, str) else ""
    skill_ref = skill_path_str.strip() if isinstance(skill_path_str, str) else ""
    has_rule = bool(rule_ref)
    has_skill = bool(skill_ref)
    if has_rule == has_skill:
        print(
            f"ERROR: scenario file must set exactly one of rule_path or skill_path in {spath}",
            file=sys.stderr,
        )
        return 2

    if has_rule:
        if revision:
            message = f"--skill-ref needs a skill_path target in {spath}"
            raise ValueError(message)
        resolved = _resolve_rule_path(rule_ref)
        return resolved if isinstance(resolved, int) else (resolved, None)

    reference_path_str = data.get("reference_path")
    reference_ref = reference_path_str.strip() if isinstance(reference_path_str, str) else ""
    if revision:
        return _stage_skill_target(REPO_ROOT, revision, skill_ref, reference_ref)
    if not reference_ref:
        resolved = _resolve_skill_path(skill_ref)
        return resolved if isinstance(resolved, int) else (resolved, None)
    return _resolve_skill_reference(skill_ref, reference_ref)


def _validate_target_id(data: dict[str, Any], spath: Path) -> int | None:
    """Require any declared id to be a non-empty string. Exit code 2 on error.

    The id is the key the published record is written under, and JSON object
    keys are strings. A declared `1` and a declared `"1"` are distinct keys in
    memory, so the duplicate check clears both, and then they collapse to one
    key on serialization and the first target's result is gone from the record
    without a word. Refuse the type here, where it costs nothing, rather than
    losing a measured target at publication.
    """
    for key in ("rule_id", "skill_id"):
        value = data.get(key)
        if value is None:
            continue
        if not isinstance(value, str) or not value.strip():
            print(
                f"ERROR: {key} must be a non-empty string in {spath}, got "
                f"{value!r}. The published record is keyed by this value and "
                "JSON keys are strings, so a non-string id would collide with "
                "its own string form and drop a measured target.",
                file=sys.stderr,
            )
            return 2
    return None


def _load_scenarios_file(
    scenario_file: str,
    revision: _SkillRevision | None = None,
) -> tuple[dict[str, Any], tuple[Path, Path | None]] | int:
    """Return (scenarios_data, resolved target paths) on success, exit code on error.

    A scenario file MUST set exactly one of `rule_path` or `skill_path`.
    `rule_path` MUST resolve to a `.md` file under `.claude/rules/`. `skill_path`
    MUST resolve to a `SKILL.md` file under `.claude/skills/`, optionally paired
    with `reference_path` resolving to a `.md` file under that skill's
    `references/`. A crafted scenario file cannot point at config, secrets, or
    any other repository file: the `full` mechanism would otherwise send that
    content to the LLM API.
    """
    spath = Path(scenario_file)
    if not spath.is_file():
        print(f"ERROR: scenario file not found: {spath}", file=sys.stderr)
        return 2

    parsed = _read_scenarios_json(spath)
    if isinstance(parsed, int):
        return parsed
    scenarios_data = parsed

    shape_err = _validate_scenarios_shape(scenarios_data, spath)
    if shape_err is not None:
        return shape_err

    id_err = _validate_target_id(scenarios_data, spath)
    if id_err is not None:
        return id_err

    if "load_bearing" in scenarios_data:
        spec_error = _load_bearing.validate_spec(scenarios_data["load_bearing"])
        if spec_error is not None:
            print(f"ERROR: {spec_error} in {spath}", file=sys.stderr)
            return 2

    resolved = _resolve_target_paths(scenarios_data, spath, revision)
    if isinstance(resolved, int):
        return resolved
    return scenarios_data, resolved


_ScenarioResult = dict[str, Any]


def _target_metadata(
    primary: Path,
    reference: Path | None,
    args: argparse.Namespace,
    arms: tuple[str, ...],
    cells: list[_ScenarioResult],
) -> dict[str, str | dict[str, str | None]]:
    """Record logical target paths and the source of each skill-bearing arm.

    Returns:
        Paths for the report and skill revision attribution where applicable.
    """
    source: _SkillRevision | None = getattr(args, "skill_revision", None)
    prefix, root = Path(), REPO_ROOT
    if source:
        _, scratch = source
        prefix = _HISTORICAL_SKILLS_PATH
        root = scratch / primary.relative_to(scratch).parts[0]
    metadata: dict[str, str | dict[str, str | None]] = {
        "target_path": str(prefix / primary.relative_to(root))
    }
    if reference is not None:
        metadata["reference_path"] = str(prefix / reference.relative_to(root))
    if primary.name == "SKILL.md":
        revision = source[0] if source else "working-tree"
        used_arms = {
            arm
            for cell in cells
            for arm, run in cell["mechanisms"].items()
            if (
                "harness" in run
                if arm in INSTALLED_SKILL_ARMS
                else "declined" not in run
                and ("response_preview" in run or run.get("skill_prompt_answered"))
            )
        }
        used_arms &= {"description", "full", *INSTALLED_SKILL_ARMS}
        metadata["skill_revision_by_arm"] = {
            arm: revision if arm in used_arms else None for arm in arms
        }
    return metadata


def _target_id(primary_path: Path, declared_id: str | None) -> str:
    default_id = primary_path.parent.name if primary_path.name == "SKILL.md" else primary_path.stem
    return declared_id or default_id


def _rank_distractors(
    catalog: list[tuple[str, str]], target_description: str, count: int
) -> list[tuple[str, str]]:
    """Rank competing descriptions by descending Jaccard similarity.

    Returns:
        The nearest entries, with ties broken by name.
    """
    target_tokens = _description_tokens(target_description)
    ranked = sorted(
        catalog, key=lambda row: (-_jaccard(target_tokens, _description_tokens(row[1])), row[0])
    )
    return ranked[: max(count, 0)]


def _process_one_rule(
    api_key: str,
    scenarios_data: dict[str, Any],
    target_paths: tuple[Path, Path | None],
    args: argparse.Namespace,
) -> tuple[str, dict[str, Any] | None, int]:
    """Run all scenarios for one rule or skill. Return (target_id, result_or_none, n_calls)."""
    primary_path, reference_path = target_paths
    rule_id = _target_id(
        primary_path, scenarios_data.get("rule_id") or scenarios_data.get("skill_id")
    )
    rule = _load_target(primary_path, reference_path, args)
    scenarios = scenarios_data.get("scenarios", [])
    route_calls = len(scenarios) if reference_path is not None else 0
    load_bearing = scenarios_data.get("load_bearing")
    control_instruction = load_bearing["control_instruction"] if load_bearing else None
    n_arms = len(MECHANISMS) + (1 if control_instruction else 0)
    n_calls = len(scenarios) * n_arms * (1 + args.judge_repeats) + route_calls

    if args.dry_run:
        print(
            f"[DRY-RUN] {rule_id}: {len(scenarios)} scenarios x "
            f"{n_arms} mechanisms x "
            f"{1 + args.judge_repeats} (call + judges)"
            f" + {route_calls} route calls = {n_calls} calls"
        )
        print(f"  description present: {bool(rule['description'])}")
        print(f"  body chars: {len(rule['body'])}")
        decision_count = sum(1 for sc in scenarios if "decision" in sc)
        if decision_count:
            print(
                f"  decision-graded scenarios: {decision_count} (pass rate UNMEASURED in a dry run)"
            )
        return rule_id, None, n_calls

    scenario_results: list[_ScenarioResult] = []
    for sc in scenarios:
        preview = sc.get("desc", "")[:60]
        print(f"  scenario {sc['id']}: {preview}...", file=sys.stderr)
        r = eval_one_scenario(
            api_key,
            rule,
            rule_id,
            sc,
            args.model,
            dry_run=False,
            seed=args.seed,
            judge_repeats=args.judge_repeats,
            judge_reducer=args.judge_reducer,
            control_instruction=control_instruction,
        )
        scenario_results.append(r)

    summary = aggregate(scenario_results, routed=reference_path is not None)
    if load_bearing:
        summary["load_bearing"] = _evaluate_load_bearing(load_bearing, scenario_results)
    decision_check = decision_grade.summarize_decisions(scenario_results, MECHANISMS)
    if decision_check["declared"]:
        # Before the table, so the verdict it prints is the one the run exits on.
        _apply_decision_gate(summary, decision_check)
        summary["decision_check"] = decision_check
    print(render_table(rule_id, summary))
    if "load_bearing" in summary:
        print("\n".join(_load_bearing.render(summary["load_bearing"])))
    if decision_check["declared"]:
        print(decision_grade.render_decision_check(decision_check, MECHANISMS))
    arms = (*MECHANISMS, CONTROL_MECHANISM) if control_instruction else MECHANISMS
    return (
        rule_id,
        {
            **_target_metadata(primary_path, reference_path, args, arms, scenario_results),
            "summary": summary,
            "scenarios": scenario_results,
            **(
                {"distractor_corpus": rule["distractor_corpus"]}
                if "distractor_corpus" in rule
                else {}
            ),
        },
        n_calls,
    )


def _harness_target(
    primary_path: Path,
    rule: dict[str, str],
    reference_path: Path | None = None,
    arm: str = SKILL_ROUTED,
) -> dict[str, str] | int:
    """Return the skill fields an installed-skill arm needs, or exit code 2.

    The slash name is the frontmatter `name`, else the directory name, and it
    must pass the harness's slash-name check: it is written into the user turn.
    `skill-routed` refuses a reference target: the CLI expands the whole router,
    and no step would select or check the reference the result is filed under.
    `skill-read` needs one, because it records whether the model opened it.
    """
    reads = arm == SKILL_READ
    if primary_path.name != "SKILL.md" or (reference_path is not None) != reads:
        print(
            f"ERROR: {arm} needs a skill_path target with {'a' if reads else 'no'} reference_path",
            file=sys.stderr,
        )
        return 2
    match = re.search(r"^name:\s*(.+?)$", rule.get("frontmatter", ""), re.MULTILINE)
    name = match.group(1).strip().strip("\"'") if match else primary_path.parent.name
    error = _claude_skill_harness.skill_name_error(name)
    if error is None and reads:
        error = _claude_skill_harness.frontmatter_error(primary_path.parent)
    if error is not None:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    fields = {"harness_skill_dir": str(primary_path.parent), "harness_skill_name": name}
    if reference_path is not None:
        fields["harness_reference"] = reference_path.relative_to(primary_path.parent).as_posix()
    return fields


def _selected_summary(repeats: list[dict[str, Any]], arms: tuple[str, ...]) -> dict[str, Any]:
    """Per-arm means over the repeats, and whether every cell was measured.

    Reuses `_mechanism_summary`, so an errored or judge-failed cell is left out
    of a mean and counted, never scored as zero.
    """
    per_arm = {arm: _mechanism_summary(repeats, arm) for arm in arms}
    # A declined cell (prompt identical to baseline) is a fixed property of the
    # target, not a failed measurement, so it does not make the run incomplete.
    declined = {
        arm: sum(1 for r in repeats if "declined" in r["mechanisms"].get(arm, {})) for arm in arms
    }
    for arm, cell in per_arm.items():
        cell["declined_count"] = declined[arm]
    # A cell that lost a judge sample but graded the rest is measured, so it
    # does not mark the run incomplete (#7061); `judge_failures` still records
    # it per arm. A failed cell with no graded sample still does.
    incomplete = any(
        cell["judge_ungraded_failure_cells"]
        or cell["graded_count"] + cell["declined_count"] < cell["scenario_count"]
        for cell in per_arm.values()
    )
    return {
        "verdict": VERDICT_NOT_GATED_INCOMPLETE if incomplete else VERDICT_NOT_GATED,
        "per_arm": per_arm,
    }


def _render_selected(rule_id: str, scenario_id: str, summary: dict[str, Any]) -> str:
    """One line per arm: graded cells, judge failures, and the mean cell score."""
    lines = [f"\n{rule_id} {scenario_id}: {summary['verdict']}"]
    for arm, cell in summary["per_arm"].items():
        avg = "n/a" if cell["avg_score"] is None else f"{cell['avg_score']:.2f}"
        lines.append(
            f"  {arm:<17} graded {cell['graded_count']}/{cell['scenario_count']}"
            f"  judge failures {cell['judge_failures']}  mean cell score {avg}"
        )
    return "\n".join(lines)


def _process_selected_scenario(
    api_key: str,
    scenarios_data: dict[str, Any],
    target_paths: tuple[Path, Path | None],
    args: argparse.Namespace,
) -> tuple[str, dict[str, Any] | None, int] | int:
    """Run one scenario `--repeats` times on `--arms`. Exit code 2 on a bad selection.

    The file still passes every shape check first, the both-pools check
    included. That check costs no call, since an unselected scenario is never
    sent, and it is what makes the same file valid for a gated run.
    """
    primary_path, reference_path = target_paths
    scenario_id = args.scenario_id
    matches = [sc for sc in scenarios_data["scenarios"] if sc["id"] == scenario_id]
    if len(matches) != 1:
        print(
            f"ERROR: --scenario-id {scenario_id!r} matches {len(matches)} scenarios; "
            "it must match exactly one",
            file=sys.stderr,
        )
        return 2
    scenario = matches[0]
    arms = tuple(args.arms) if args.arms else MECHANISMS
    rule_id = _target_id(
        primary_path, scenarios_data.get("rule_id") or scenarios_data.get("skill_id")
    )
    rule = _load_target(primary_path, reference_path, args)
    for arm in (arm for arm in arms if arm in INSTALLED_SKILL_ARMS):
        harness_fields = _harness_target(primary_path, rule, reference_path, arm)
        if isinstance(harness_fields, int):
            return harness_fields
        rule = {**rule, **harness_fields}
    route_calls = 1 if reference_path is not None and "description" in arms else 0
    n_calls = args.repeats * (len(arms) * (1 + args.judge_repeats) + route_calls)
    if args.dry_run:
        print(
            f"[DRY-RUN] {rule_id} {scenario_id}: {args.repeats} repeats x "
            f"{len(arms)} arms ({', '.join(arms)}) x {1 + args.judge_repeats} "
            f"(call + judges) + {route_calls} route calls per repeat = {n_calls} calls"
        )
        return rule_id, None, n_calls

    repeats: list[_ScenarioResult] = []
    for index in range(args.repeats):
        print(f"  {scenario_id} repeat {index + 1}/{args.repeats}", file=sys.stderr)
        cell = eval_one_scenario(
            api_key,
            rule,
            rule_id,
            scenario,
            args.model,
            dry_run=False,
            # Offset per repeat, so a transport that honors seed draws a new
            # sample each time instead of copying the first. The judge seeds
            # derive from this one, so the stride clears them.
            seed=None if args.seed is None else args.seed + index * (args.judge_repeats + 1),
            judge_repeats=args.judge_repeats,
            judge_reducer=args.judge_reducer,
            arms=arms,
            keep_response=True,
        )
        repeats.append({"repeat": index + 1, **cell})
    summary = _selected_summary(repeats, arms)
    print(_render_selected(rule_id, scenario_id, summary))
    return (
        rule_id,
        {
            **_target_metadata(primary_path, reference_path, args, arms, repeats),
            "selection": {"scenario_id": scenario_id, "repeats": args.repeats, "arms": list(arms)},
            "summary": summary,
            "repeats": repeats,
        },
        n_calls,
    )


def _evaluate_load_bearing(
    spec: dict[str, Any], scenario_results: list[dict[str, Any]]
) -> dict[str, Any]:
    """Run the load-bearing contract over the cells this run recorded (#5405)."""
    _require_boolean_pool_markers(scenario_results)
    pools = {
        "positive": [s for s in scenario_results if not s["negative_case"]],
        "negative": [s for s in scenario_results if s["negative_case"]],
    }
    arms = ("baseline", "full", CONTROL_MECHANISM)
    positive, negative = (
        {m: _mechanism_summary(pools[name], m) for m in arms} for name in ("positive", "negative")
    )
    contract: dict[str, Any] = _load_bearing.evaluate(spec, positive, negative)
    return contract


def _apply_decision_gate(summary: dict[str, Any], decision_check: dict[str, Any]) -> None:
    """Withhold a PASS that the judge gave over wrong or unmeasured calls.

    The judge scores vocabulary, so every decision cell can fail while the
    judge passes the run. Only a PASS is taken, as with NO_NEGATIVE_CASES: a
    verdict that already failed names a more specific defect and stays. The
    positive pool is read on `description`, the mechanism the positive verdict
    certifies; the negative pool on the mechanisms the negative floor reads.
    """
    gate = decision_grade.decision_gate(
        decision_check, ["description"], summary["negative_gate_mechanisms"]
    )
    decision_check["gate"] = gate
    if summary["verdict"] == "PASS" and (gate["failed"] or gate["incomplete"]):
        summary["verdict"] = decision_grade.VERDICT_FAIL_DECISION


def _build_run_provenance(args: argparse.Namespace) -> dict[str, Any]:
    """Collect run metadata so result artifacts are self-describing (issue #3956)."""
    commit_sha = ""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
            cwd=REPO_ROOT,
        )
        if result.returncode == 0:
            commit_sha = result.stdout.strip()
    except (FileNotFoundError, OSError, subprocess.SubprocessError):
        pass

    scenario_hash = ""
    try:
        h = hashlib.sha256()
        for sf in sorted(args.scenarios):
            path = Path(sf)
            if path.exists():
                h.update(path.read_bytes())
        scenario_hash = h.hexdigest()[:16]
    except OSError:
        pass

    provider = os.environ.get("EVAL_PROVIDER") or "anthropic"
    provenance = {
        "provider": provider,
        "requested_model": args.model,
        "distractors": getattr(args, "distractors", 0),
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "git_commit": commit_sha,
        "scenario_hash": scenario_hash,
    }
    if source := getattr(args, "skill_revision", None):
        provenance["skill_ref"] = source[0]
    return provenance


def _args_error(args: argparse.Namespace) -> str | None:
    if args.judge_repeats < 1:
        return "--judge-repeats must be positive"
    if args.distractors < 0:
        return "--distractors must not be negative"
    return _selection_error(args)


def _historical_temp_root() -> Path:
    roots = [(REPO_ROOT / path).resolve() for path in _HISTORICAL_SKILL_ROOTS]
    # gettempdir() probes configured directories for writability. Refuse an
    # unsafe setting before that probe can write into a skill root.
    message = "set TMPDIR outside the checkout's skill roots for --skill-ref"
    configured = (tempfile.tempdir, *(os.environ.get(key) for key in ("TMPDIR", "TEMP", "TMP")))
    for candidate in configured:
        if candidate and any(
            Path(os.fsdecode(candidate)).resolve().is_relative_to(root) for root in roots
        ):
            raise ValueError(message)
    temp_root = Path(tempfile.gettempdir()).resolve()
    if any(temp_root.is_relative_to(root) for root in roots):
        raise ValueError(message)
    return temp_root


def main() -> int:
    args = _parse_args()
    if error := _args_error(args):
        print(f"ERROR: {error}", file=sys.stderr)
        return 2

    skill_ref = getattr(args, "skill_ref", None)
    try:
        commit = _resolve_skill_commit(REPO_ROOT, skill_ref) if skill_ref is not None else None
        temp_root = _historical_temp_root() if commit else None
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    return _run_with_api(args, commit, temp_root)


def _run_with_api(args: argparse.Namespace, commit: str | None, temp_root: Path | None) -> int:
    if args.dry_run:
        api_key = ""
    else:
        try:
            api_key = _load_api_key()
        except RuntimeError as e:
            print(f"ERROR: {e}", file=sys.stderr)
            return 4

        try:
            verify_model_available(api_key, args.model)
        except RuntimeError as e:
            print(f"ERROR: {e}", file=sys.stderr)
            return 2

    if commit is None:
        return _run_scenarios(args, api_key)
    with tempfile.TemporaryDirectory(prefix="eval-skill-ref-", dir=temp_root) as directory:
        args.skill_revision = (commit, Path(directory))
        return _run_scenarios(args, api_key)


def _run_scenarios(args: argparse.Namespace, api_key: str) -> int:
    # Recorded beside `rules`, not inside it, because the consumer reads
    # `rules` as a mapping of rule name to result and would score a metadata
    # key as a rule. optimize-artifact.py refuses to gate two extractions whose
    # provenance disagrees, and `upstream_model` is one of the keys it
    # compares, so a report that does not name its model lets a run scored on
    # one model be compared against a run scored on another. This is the only
    # place that knows these values.
    all_results: dict[str, Any] = {
        "schema_version": RESULTS_SCHEMA_VERSION,
        "run": _build_run_provenance(args),
        "model_id": args.model,
        "seed": args.seed,
        "rules": {},
    }
    state = _RunState()

    for scenario_file in args.scenarios:
        exit_code = _process_scenario_file(scenario_file, api_key, args, all_results, state)
        if exit_code is not None:
            # max, not the bare code: a hard refusal stops the run, but an
            # earlier target may already have recorded something worse. A
            # config refusal on file 8 must not lower an API failure seen on
            # file 1, or adding a target could improve the exit.
            return max(state.worst_exit, exit_code)

    if args.dry_run:
        _print_dry_run_summary(state.total_calls)
        # A dry run produces no verdict, so this is 0 today. Returning the
        # accumulated code rather than a literal keeps one exit path: a
        # hardcoded success here would silently swallow anything a later
        # change starts recording during a dry run.
        return state.worst_exit

    all_results["transport"] = reported_transport()
    if args.output:
        if state.corpus:
            corpus = json.dumps(state.corpus, sort_keys=True, separators=(",", ":"))
            all_results["fixture_set_sha"] = hashlib.sha256(corpus.encode("utf-8")).hexdigest()
        Path(args.output).write_text(json.dumps(all_results, indent=2), encoding="utf-8")
        print(f"\nWrote results: {args.output}")

    return state.worst_exit


class _RunState:
    """Mutable accumulator for the main loop."""

    def __init__(self) -> None:
        # One reduced exit code rather than a boolean per failure kind: the
        # precedence then falls out of the numeric ordering instead of a
        # branch that has to be kept in sync with it.
        self.worst_exit = 0
        self.total_calls = 0
        # Which scenario file claimed each id. Results are stored by id into a
        # plain dict, so without this a second file claiming a taken id would
        # overwrite the first and publish one entry for two measured targets.
        self.claimed_ids: dict[str, str] = {}
        self.corpus: dict[str, str] = {}


def _logical_skill_corpus_path(spelling: str, fallback: str) -> str:
    path = Path(os.path.normpath(REPO_ROOT / spelling.strip()))
    for root in _HISTORICAL_SKILL_ROOTS:
        absolute_root = REPO_ROOT / root
        if path.is_relative_to(absolute_root):
            return (_HISTORICAL_SKILLS_PATH / path.relative_to(absolute_root)).as_posix()
    return fallback


def _target_corpus(definition: _ScenarioResult, result: _ScenarioResult) -> str:
    target = result["target_path"]
    reference = result.get("reference_path")
    if "skill_revision_by_arm" in result:
        # A shipped link and its staged Git copy name the same scenario target.
        # Target content can change between reports without changing the tasks.
        target = _logical_skill_corpus_path(definition["skill_path"], target)
        if reference is not None:
            reference = _logical_skill_corpus_path(definition["reference_path"], reference)
    task_definitions = {
        "target": target,
        "reference": reference,
        "load_bearing": definition.get("load_bearing"),
        "scenarios": sorted(definition["scenarios"], key=itemgetter("id")),
    }
    if distractor_corpus := result.get("distractor_corpus"):
        task_definitions["distractor_corpus"] = distractor_corpus
    encoded = json.dumps(task_definitions, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _process_scenario_file(
    scenario_file: str,
    api_key: str,
    args: argparse.Namespace,
    all_results: dict[str, Any],
    state: _RunState,
) -> int | None:
    """Process one scenarios file. Return exit code on hard failure, None on ok."""
    try:
        loaded = _load_scenarios_file(scenario_file, getattr(args, "skill_revision", None))
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if isinstance(loaded, int):
        return loaded
    scenarios_data, target_paths = loaded

    target_id = _target_id(
        target_paths[0], scenarios_data.get("rule_id") or scenarios_data.get("skill_id")
    )
    if target_id in state.claimed_ids:
        print(
            f"ERROR: target id {target_id!r} is shared by {state.claimed_ids[target_id]} "
            f"and {scenario_file}",
            file=sys.stderr,
        )
        return 2
    state.claimed_ids[target_id] = scenario_file

    if getattr(args, "scenario_id", None) is not None:
        selected = _process_selected_scenario(api_key, scenarios_data, target_paths, args)
        if isinstance(selected, int):
            return selected
        rule_id, result, n_calls = selected
    else:
        rule_id, result, n_calls = _process_one_rule(api_key, scenarios_data, target_paths, args)
    state.total_calls += n_calls

    if result is not None:
        all_results["rules"][rule_id] = result
        if "scenarios" in result:
            state.corpus[rule_id] = _target_corpus(scenarios_data, result)
        state.worst_exit = max(state.worst_exit, _classify_verdict(result["summary"]["verdict"]))
        contract = result["summary"].get("load_bearing")
        if contract is not None:
            state.worst_exit = max(state.worst_exit, _load_bearing.exit_code(contract))
    return None


def _classify_verdict(verdict: str) -> int:
    """Return the process exit code this verdict implies.

    Codes follow the repository convention: 0 ok, 1 logic, 2 config, 3
    external. NO_POSITIVE_CASES and NO_NEGATIVE_CASES are config errors, not
    logic ones. Each says the scenario file cannot measure one of the two
    pools and reports nothing at all about the rule, so returning 1 would
    attach a rule failure to a file problem and a run could not tell an
    under-firing rule from a misconfigured input. FAIL_JUDGE_ERRORS is external
    so CI can distinguish transient infrastructure trouble from a genuine
    activation failure. A selected-scenario run certifies nothing: NOT_GATED
    is 0, and NOT_GATED_INCOMPLETE (a cell errored or graded no sample) is
    external for the same reason FAIL_JUDGE_ERRORS is.

    A run reduces these with max(), which makes the precedence a property of
    the ordering rather than a branch kept in sync with it: external outranks
    config, config outranks logic, and adding a target can only worsen the
    exit, never improve it.
    """
    if verdict in ("PASS", VERDICT_NOT_GATED):
        return 0
    if verdict in ("FAIL_JUDGE_ERRORS", VERDICT_NOT_GATED_INCOMPLETE):
        return 3
    if verdict in ("NO_POSITIVE_CASES", "NO_NEGATIVE_CASES"):
        return 2
    return 1


def _print_dry_run_summary(total_calls: int) -> None:
    """Print the plan, pricing it only when the transport bills in dollars.

    `cost_basis` resolves the provider the same way the transport does, so this
    does not re-derive it. A provider metered against a request allowance gets
    the call count and no dollar figure: there is no public per-token rate to
    convert, and a fabricated one is worse than none because a reader budgets
    against it.
    """
    est_tokens = total_calls * EST_TOKENS_PER_CALL
    print(f"\nTotal calls planned: {total_calls}")
    if cost_basis(None) == "requests":
        print(f"Estimated tokens: ~{est_tokens:,} (metered as requests, not billed per token)")
        return
    est_cost = est_tokens / 1_000_000 * 3
    print(f"Estimated tokens: ~{est_tokens:,} (~${est_cost:.2f} sonnet input rate)")


if __name__ == "__main__":
    sys.exit(main())
