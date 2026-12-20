#!/usr/bin/env python3
# taste-lint: ignore file-size. One-shot ADR-057 case-tree converter; the mapping stays in one
# module until the source corpora are retired. Its tests are in tests/eval.
"""Convert skill scenario JSON into `claude plugin eval` case directories.

Spec item 2 of the plugin eval migration (`.project-toolkit/specs/SPEC-plugin-eval-migration.md`)
owns the mapping. Three groups of files move:

* the D2 corpus `tests/evals/skill-scenarios/<skill>.json`;
* the ADR-127 verdict corpus `tests/evals/<skill>-scenarios.json`, only when `<skill>` is a
  skill directory, shipped (`src/claude/skills/`) or repo-local (`.claude/skills/`), since the
  retired gate matched either;
* the command corpus: six verdict files named for a command (`build-gate-disposition`, ...) that
  `COMMAND_CORPUS` maps to the skill that owns the behavior. Agent and other `*-scenarios.json`
  files stay where they are.

Each scenario becomes `evals/skills/<skill>/<case-id>/prompt.md` plus `graders/*.md`. A verdict
corpus case id gets the `verdict-` prefix because the two corpora reuse ids (`S1` in both
adr-generator files). Any key the mapping does not name fails the conversion: a silent drop
would hide a lost check.

Stdlib only. Exit codes: 0 ok, 1 conversion failure, 2 bad invocation or missing input.

    python3 scripts/eval/convert_skill_scenarios.py --dry-run
    python3 scripts/eval/convert_skill_scenarios.py --out evals/skills
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_CONFIG = 2

ALLOWED_TOOLS = ["Skill", "Read", "Glob", "Grep"]
MAX_TURNS = 6
ARCHIVE_DIR = "evals/_archive/skill-scenarios-v1"
COMMAND_ARCHIVE_DIR = "evals/_archive/command-scenarios-v1"
VERDICT_PREFIX = "verdict-"
DEFAULT_FALLBACK_VERDICT = "OTHER"

# Verdict files whose stem is not a skill directory, by stem, to the skill that owns the behavior.
# A stem absent here must itself be a skill directory to convert.
COMMAND_CORPUS = {
    "build-gate-disposition": "build",
    "ship-review-coverage": "ship",
    "review-finding-severity": "review",
    "spec-step0-q1-evidence": "spec",
    "skillforge-depth-tier": "skillforge",
    "retrospective-journal": "retrospective",
}

SCENARIO_KEYS = frozenset(
    {
        "id",
        "desc",
        "input",
        "expected_signals",
        "expected_gate",
        "rationale",
        "family",
        "expected_route",
        "forbidden_routes",
        "expected_order",
        "decision",
        "proof_points",
    }
)
VERDICT_KEYS = frozenset(
    {
        "id",
        "desc",
        "input",
        "rationale",
        "verdict_options",
        "expected_verdict",
        "expected_reason_contains",
    }
)
# `_scope_note` is prose about the corpus. `before_after` is measurement data that a contract test
# reads, so it is copied to `<skill>/before-after.json`.
FILE_KEYS = frozenset({"skill_path", "skill_id", "scenarios", "_scope_note", "before_after"})
DECISION_KEYS = frozenset(
    {
        "options",
        "expected",
        "evidence_all",
        "known_good",
        "known_good_variants",
        "known_bad",
        "keyword_stuffed",
        "right_token_bad_evidence",
    }
)
DETERMINISTIC_TYPES = frozenset({"regex", "tool_used", "tool_order", "file_exists"})

# Mirrors `_DECISION_LABEL` and `_EVIDENCE_RE` in `scripts/eval/_decision_grade.py`.
_LINE_PREFIX = r"^[\s>*_`\-]*(?:\d+[.)][\s>*_`]*)?"
_DECISION_PREFIX = _LINE_PREFIX + r"DECISION[\s*_`]*:[ \t*_`]*"
_DECISION_SUFFIX = r"[ \t\r*_`.]*$"
_EVIDENCE_PREFIX = _LINE_PREFIX + r"EVIDENCE[\s*_`]*:[ \t*_`]*"
# Python-only regex syntax that a JS RegExp rejects or reads differently.
_PYTHON_ONLY = re.compile(r"\(\?(?:P[<=>]|#|[a-zA-Z]+[:)-]|>)|\\[AZ]|[*+?}]\+")
_SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


class ConversionError(ValueError):
    """A scenario or file the mapping cannot convert without losing a check."""


@dataclass
class Case:
    """One converted case: the prompt file text and its grader files."""

    skill: str
    case_id: str
    prompt: str
    graders: dict[str, str] = field(default_factory=dict)
    advisory_only: bool = False
    corpus: str = "skill-scenarios"
    grader_types: Counter[str] = field(default_factory=Counter)
    #: The scenario `decision` object, kept as `decision.json` beside `prompt.md`. The host reads
    #: only `prompt.md` and `graders/*.md`, so hashes of those two cover the case. Content tests
    #: read the sidecar to check the emitted graders against the self-test strings.
    sidecar: dict[str, Any] | None = None
    #: Other scenario data a grader file cannot hold, written as `<name>.json` beside `prompt.md`.
    #: `proof-points.json` keeps each proof point's `desc`, which the regex grader drops.
    extra_json: dict[str, Any] = field(default_factory=dict)

    @property
    def rel_dir(self) -> str:
        return f"{self.skill}/{self.case_id}"


def q(value: object) -> str:
    """A YAML scalar or flow collection. JSON is valid YAML, so quoting cannot go wrong."""
    return json.dumps(value, ensure_ascii=False)


def frontmatter(pairs: list[tuple[str, Any]]) -> str:
    return "---\n" + "".join(f"{k}: {q(v)}\n" for k, v in pairs) + "---\n"


def js_escape(text: str) -> str:
    """Escape *text* for a JS RegExp that matches it literally."""
    return re.sub(r"[\\^$.*+?()\[\]{}|/]", lambda m: "\\" + m.group(0), text)


def skill_idiom(skill: str) -> str:
    """The `input_match` for a Skill call naming *skill* (schema summary, Skill idiom)."""
    return r'"skill"\s*:\s*"(?:[\w-]+:)?' + re.escape(skill).replace("\\-", "-") + '"'


def check_js_pattern(pattern: str, where: str) -> None:
    """Refuse a pattern that is not valid Python regex or uses Python-only syntax."""
    try:
        re.compile(pattern)
    except re.error as exc:
        raise ConversionError(f"{where}: pattern does not compile: {exc}") from exc
    if _PYTHON_ONLY.search(pattern):
        raise ConversionError(
            f"{where}: pattern uses syntax a JS RegExp does not read: {pattern!r}"
        )


def require_str(value: object, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConversionError(f"{where} must be a non-empty string")
    return value


def require_str_list(value: object, where: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise ConversionError(f"{where} must be a list of non-empty strings")
    return value


# ---------------------------------------------------------------------------
# Grader file builders
# ---------------------------------------------------------------------------


def regex_grader(pattern: str, *, flags: str = "", match: str = "contains") -> str:
    pairs: list[tuple[str, Any]] = [("type", "regex"), ("pattern", pattern)]
    if flags:
        pairs.append(("flags", flags))
    pairs += [("target", "last_message"), ("match", match), ("arm", "both")]
    return frontmatter(pairs)


def tool_used_grader(skill: str, *, minimum: int = 1, maximum: int | None = None) -> str:
    pairs: list[tuple[str, Any]] = [
        ("type", "tool_used"),
        ("tool", "Skill"),
        ("input_match", skill_idiom(skill)),
        ("min", minimum),
    ]
    if maximum is not None:
        pairs.append(("max", maximum))
    pairs.append(("arm", "both"))
    return frontmatter(pairs)


def tool_order_grader(first: str, second: str) -> str:
    return frontmatter(
        [
            ("type", "tool_order"),
            ("before", {"tool": "Skill", "input_match": skill_idiom(first)}),
            ("after", {"tool": "Skill", "input_match": skill_idiom(second)}),
            ("arm", "both"),
        ]
    )


def llm_grader(criteria: str) -> str:
    return frontmatter([("type", "llm"), ("arm", "both")]) + "\n" + criteria.strip() + "\n"


# ---------------------------------------------------------------------------
# Scenario conversion
# ---------------------------------------------------------------------------


class _Builder:
    """Accumulates the graders of one case and counts their types."""

    def __init__(self) -> None:
        self.graders: dict[str, str] = {}
        self.types: Counter[str] = Counter()

    def add(self, name: str, kind: str, text: str) -> None:
        if name in self.graders:
            raise ConversionError(f"grader name {name!r} repeats")
        self.graders[name] = text
        self.types[kind] += 1


def _decision_graders(spec: object, where: str, builder: _Builder) -> list[tuple[str, str, str]]:
    """Add the label and evidence regex graders. Returns (name, pattern, flags) for self-test."""
    if not isinstance(spec, dict):
        raise ConversionError(f"{where}.decision must be an object")
    extra = set(spec) - DECISION_KEYS
    if extra:
        raise ConversionError(f"{where}.decision has unknown keys {sorted(extra)}")
    expected = require_str_list(spec.get("expected"), f"{where}.decision.expected")
    labels = [e.strip().upper() for e in expected]
    for label in labels:
        if not re.fullmatch(r"[A-Z][A-Z_]*", label):
            raise ConversionError(f"{where}.decision.expected label {label!r} is not a bare token")
    emitted: list[tuple[str, str, str]] = []
    label_pat = _DECISION_PREFIX + "(?:" + "|".join(labels) + ")" + _DECISION_SUFFIX
    builder.add("decision-label", "regex", regex_grader(label_pat, flags="im"))
    emitted.append(("decision-label", label_pat, "im"))
    for i, raw in enumerate(spec.get("evidence_all", []), start=1):
        require_str(raw, f"{where}.decision.evidence_all[{i}]")
        check_js_pattern(raw, f"{where}.decision.evidence_all[{i}]")
        if raw.startswith("^"):
            pattern = _EVIDENCE_PREFIX + raw[1:]
        else:
            pattern = _EVIDENCE_PREFIX + "(?=[^\\n]*?(?:" + raw + "))"
        name = f"evidence-{i}"
        builder.add(name, "regex", regex_grader(pattern, flags="im"))
        emitted.append((name, pattern, "im"))
    return emitted


#: (good, bad) string counts tested per decision scenario, for the dry-run report.
tested: dict[str, tuple[int, int]] = {}


def _selftest_decision(
    spec: dict[str, Any], emitted: list[tuple[str, str, str]], where: str
) -> None:
    """Good strings must satisfy every emitted grader, and bad strings must miss at least one."""

    def matches(text: str) -> bool:
        for _name, pattern, flags in emitted:
            f = (re.IGNORECASE if "i" in flags else 0) | (re.MULTILINE if "m" in flags else 0)
            if re.search(pattern, text, f) is None:
                return False
        return True

    def strings(key: str) -> list[str]:
        value = spec.get(key, [])
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, list) or not all(isinstance(s, str) for s in value):
            raise ConversionError(f"{where}: decision.{key} must be a string or a list of strings")
        return value

    good = strings("known_good") + strings("known_good_variants")
    bad = strings("known_bad") + strings("keyword_stuffed") + strings("right_token_bad_evidence")
    if not good or not bad:
        raise ConversionError(
            f"{where}: decision needs at least one good and one bad self-test string"
        )
    tested[where] = (len(good), len(bad))
    for text in good:
        if not matches(text):
            raise ConversionError(
                f"{where}: a known-good string misses an emitted grader: {text!r}"
            )
    for text in bad:
        if matches(text):
            raise ConversionError(
                f"{where}: a known-bad string passes every emitted grader: {text!r}"
            )


def _criteria(scenario: dict[str, Any], extra: list[str]) -> str:
    lines = [
        "Pass only if the response satisfies the rationale below. "
        "Judge by meaning, not by keywords.",
        "",
        f"Rationale: {scenario['rationale'].strip()}",
    ]
    if re.search(r"\b(?:CWE-|ASI)\d", scenario["rationale"], re.IGNORECASE):
        lines.append("Accept an equivalent description of the risk without a taxonomy ID.")
    lines += extra
    return "\n".join(lines)


def _load_allow(allow: dict[str, Any] | None, skill: str, case_id: str) -> dict[str, Any]:
    entry: dict[str, Any] = (allow or {}).get(f"{skill}/{case_id}", {})
    extra = set(entry) - {"signals", "gate"}
    if extra:
        raise ConversionError(
            f"allow-contract-signals {skill}/{case_id} has unknown keys {sorted(extra)}"
        )
    return entry


def _route_graders(
    scenario: dict[str, Any], where: str, builder: _Builder, tags: list[str]
) -> list[str]:
    """Route, forbidden-route and order graders. Returns the routed skills."""
    routes: list[str] = []
    if "expected_route" in scenario:
        routes = require_str_list(scenario["expected_route"], f"{where}.expected_route")
        for r in routes:
            tags.append(f"route:{r}")
            builder.add(f"route-{r}", "tool_used", tool_used_grader(r))
    if "forbidden_routes" in scenario:
        for r in require_str_list(scenario["forbidden_routes"], f"{where}.forbidden_routes"):
            tags.append(f"forbid-route:{r}")
            builder.add(f"forbid-{r}", "tool_used", tool_used_grader(r, minimum=0, maximum=0))
    return routes


def _order_graders(
    scenario: dict[str, Any],
    where: str,
    routes: list[str],
    builder: _Builder,
    tags: list[str],
) -> list[str]:
    """Order graders per consecutive pair. Returns notes for the judge criteria."""
    if "expected_order" not in scenario:
        return []
    order = require_str_list(scenario["expected_order"], f"{where}.expected_order")
    # An order entry that is no routed skill (a phase name) cannot match a Skill call.
    kept = [o for o in order if o in routes]
    dropped = [o for o in order if o not in routes]
    # Tags keep the whole order, phase names included. Only routed skills get a grader.
    for i, o in enumerate(order):
        tags.append(f"order:{i + 1}:{o}")
    for i, (a, b) in enumerate(zip(kept, kept[1:], strict=False), start=1):
        builder.add(f"order-{i}", "tool_order", tool_order_grader(a, b))
    if not dropped:
        return []
    names = ", ".join(dropped)
    return [f"Order also names {names} after the skills, which is not a skill call."]


def _proof_graders(scenario: dict[str, Any], where: str, builder: _Builder) -> None:
    if "proof_points" not in scenario:
        return
    points = scenario["proof_points"]
    if not isinstance(points, list) or not points:
        raise ConversionError(f"{where}.proof_points must be a non-empty list")
    for p in points:
        if not isinstance(p, dict) or set(p) - {"id", "desc", "pattern"}:
            raise ConversionError(f"{where}.proof_points entries take id, desc, pattern only")
        pid = require_str(p.get("id"), f"{where}.proof_points.id")
        require_str(p.get("desc"), f"{where}.proof_points[{pid}].desc")
        pattern = require_str(p.get("pattern"), f"{where}.proof_points[{pid}].pattern")
        check_js_pattern(pattern, f"{where}.proof_points[{pid}]")
        builder.add(f"proof-{pid}", "regex", regex_grader(pattern, flags="im"))


def _signal_graders(
    scenario: dict[str, Any],
    skill: str,
    where: str,
    allow: dict[str, Any] | None,
    builder: _Builder,
) -> list[str]:
    """Contract-signal graders from the allow file. Returns lines for the judge criteria."""
    gate = scenario.get("expected_gate")
    signals = scenario.get("expected_signals", [])
    if signals:
        require_str_list(signals, f"{where}.expected_signals")
    entry = _load_allow(allow, skill, str(scenario.get("id", "")))
    allowed_signals = (
        require_str_list(entry.get("signals", []), f"allow {where}.signals")
        if "signals" in entry
        else []
    )
    for s in allowed_signals:
        if s not in signals:
            raise ConversionError(
                f"allow-contract-signals {where}: {s!r} is not in expected_signals"
            )
    for i, s in enumerate(allowed_signals, start=1):
        builder.add(f"contract-{i}", "regex", regex_grader(js_escape(s), flags="i"))
    if "gate" in entry:
        if entry["gate"] != gate:
            raise ConversionError(
                f"allow-contract-signals {where}: gate {entry['gate']!r} is not expected_gate"
            )
        builder.add("contract-gate", "regex", regex_grader(js_escape(entry["gate"]), flags="i"))
    lines: list[str] = []
    folded = [s for s in signals if s not in allowed_signals]
    if folded:
        lines.append("Expected signals, judged by meaning: " + "; ".join(folded) + ".")
    if isinstance(gate, str) and gate and "gate" not in entry:
        lines.append(f"Expected gate: {gate}.")
    return lines


def convert_scenario(
    skill: str, scenario: dict[str, Any], allow: dict[str, Any] | None = None
) -> Case:
    """Convert one D2 scenario. Raises ConversionError on any key the mapping does not name."""
    case_id = str(scenario.get("id", ""))
    where = f"{skill}/{case_id}"
    extra = set(scenario) - SCENARIO_KEYS
    if extra:
        raise ConversionError(f"{where}: unknown scenario keys {sorted(extra)}")
    if not _SAFE_NAME.match(case_id):
        raise ConversionError(f"{where}: id is not a safe directory name")
    for key in ("desc", "input", "rationale"):
        require_str(scenario.get(key), f"{where}.{key}")
    builder = _Builder()
    tags: list[str] = []

    if "family" in scenario:
        tags.append(f"family:{require_str(scenario['family'], where + '.family')}")
    gate = scenario.get("expected_gate")
    if isinstance(gate, str) and gate:
        tags.append(f"gate:{gate}")

    routes = _route_graders(scenario, where, builder, tags)
    extra_lines = _order_graders(scenario, where, routes, builder, tags)
    if "decision" in scenario:
        emitted = _decision_graders(scenario["decision"], where, builder)
        _selftest_decision(scenario["decision"], emitted, where)
    _proof_graders(scenario, where, builder)
    extra_lines += _signal_graders(scenario, skill, where, allow, builder)

    builder.add("judge", "llm", llm_grader(_criteria(scenario, extra_lines)))
    case = _finish(
        skill, case_id, scenario, scenario["input"], tags, builder, corpus="skill-scenarios"
    )
    if "decision" in scenario:
        case.sidecar = scenario["decision"]
    if "proof_points" in scenario:
        case.extra_json["proof-points"] = scenario["proof_points"]
    return case


def convert_verdict(skill: str, scenario: dict[str, Any]) -> Case:
    """Convert one ADR-127 verdict-corpus scenario, with the framing the old runner used."""
    raw_id = str(scenario.get("id", ""))
    where = f"{skill}/{raw_id}"
    extra = set(scenario) - VERDICT_KEYS
    if extra:
        raise ConversionError(f"{where}: unknown verdict keys {sorted(extra)}")
    if not _SAFE_NAME.match(raw_id):
        raise ConversionError(f"{where}: id is not a safe directory name")
    for key in ("desc", "input", "rationale", "expected_verdict"):
        require_str(scenario.get(key), f"{where}.{key}")
    expected = scenario["expected_verdict"].strip().upper()
    if "verdict_options" in scenario:
        options = [
            o.strip().upper()
            for o in require_str_list(scenario["verdict_options"], f"{where}.verdict_options")
        ]
    else:
        options = (
            [expected]
            if expected == DEFAULT_FALLBACK_VERDICT
            else [expected, DEFAULT_FALLBACK_VERDICT]
        )
    if expected not in options:
        raise ConversionError(f"{where}: expected_verdict {expected!r} is not in the options")
    # Copied from `eval-prompt-change.py` (the user message of `call_llm_verdict`). No rewording.
    hint = ""
    if len(options) > 1 and DEFAULT_FALLBACK_VERDICT in options:
        hint = f"Use {DEFAULT_FALLBACK_VERDICT} only if no other label fits.\n"
    body = (
        f"Scenario: {scenario['desc']}\n\n"
        f"Context:\n{scenario['input']}\n\n"
        "Based on your instructions, classify your action.\n"
        "Your verdict MUST be exactly one of these labels (uppercase, "
        f"no extra words): {', '.join(options)}.\n"
        f"{hint}"
        "Respond with a JSON object only, no surrounding prose: "
        '{"verdict": "<one of the labels>", "reason": "<brief explanation>"}'
    )
    builder = _Builder()
    builder.add(
        "verdict-label",
        "regex",
        regex_grader(r'"verdict"\s*:\s*"' + js_escape(expected) + '"', flags="i"),
    )
    criteria = _criteria(scenario, [f"The correct verdict is {expected}."])
    builder.add("judge", "llm", llm_grader(criteria))
    case = _finish(
        skill,
        VERDICT_PREFIX + raw_id,
        scenario,
        body,
        ["corpus:verdict"],
        builder,
        corpus="verdict",
    )
    # Match eval-prompt-change.reason_signal. A quoted keyword can occur in
    # the verdict itself, and a good explanation can use a synonym.
    substring = scenario.get("expected_reason_contains")
    if substring:
        case.extra_json["reason-signal"] = require_str(
            substring, f"{where}.expected_reason_contains"
        )
    return case


def _finish(
    skill: str,
    case_id: str,
    scenario: dict[str, Any],
    body: str,
    tags: list[str],
    builder: _Builder,
    *,
    corpus: str,
) -> Case:
    head = frontmatter(
        [
            ("name", f"{skill}.{case_id}"),
            ("description", scenario["desc"]),
            ("expected_outcome", scenario["rationale"]),
            ("tags", tags),
            ("max_turns", MAX_TURNS),
            ("allowed_tools", ALLOWED_TOOLS),
            ("artifact_publish", False),
        ]
    )
    deterministic = sum(n for t, n in builder.types.items() if t in DETERMINISTIC_TYPES)
    return Case(
        skill=skill,
        case_id=case_id,
        prompt=head + "\n" + body.rstrip("\n") + "\n",
        graders=builder.graders,
        advisory_only=deterministic == 0,
        corpus=corpus,
        grader_types=builder.types,
    )


# ---------------------------------------------------------------------------
# Discovery and output
# ---------------------------------------------------------------------------


def _skill_exists(root: Path, skill: str, *, shipped_only: bool = False) -> bool:
    """True when *skill* is a directory under `src/claude/skills/` (or, unless
    *shipped_only*, a repo-local skill under `.claude/skills/`)."""
    if (root / "src/claude/skills" / skill).is_dir():
        return True
    return not shipped_only and (root / ".claude/skills" / skill).is_dir()


@dataclass
class Failure:
    """One scenario or file the converter could not convert."""

    file: str
    scenario_id: str
    reason: str


@dataclass
class Census:
    """Counts read from the raw JSON, independent of conversion."""

    d2_files: int = 0
    d2_scenarios: int = 0
    verdict_candidates: dict[str, int] = field(default_factory=dict)
    verdict_in_scope: dict[str, int] = field(default_factory=dict)
    #: file-level data the case tree keeps beside the cases, by skill then file name
    skill_files: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def verdict_out_of_scope(self) -> dict[str, int]:
        return {k: v for k, v in self.verdict_candidates.items() if k not in self.verdict_in_scope}


def _rows(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConversionError(f"{path}: cannot read: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("scenarios"), list):
        raise ConversionError(f"{path}: expected an object with a 'scenarios' list")
    return data, data["scenarios"]


def _convert_d2_file(
    root: Path,
    path: Path,
    allow: dict[str, Any] | None,
    cases: list[Case],
    failures: list[Failure],
    census: Census,
) -> None:
    census.d2_files += 1
    try:
        data, rows = _rows(path)
    except ConversionError as exc:
        failures.append(Failure(path.name, "*", str(exc)))
        return
    census.d2_scenarios += len(rows)
    extra = set(data) - FILE_KEYS
    skill = data.get("skill_id")
    if extra or not isinstance(skill, str) or skill != path.stem or not _skill_exists(root, skill):
        reason = (
            f"unknown file keys {sorted(extra)}"
            if extra
            else f"skill_id {skill!r} is not this file's skill directory"
        )
        failures += [Failure(path.name, str(r.get("id", "?")), reason) for r in rows]
        return
    if "before_after" in data:
        census.skill_files.setdefault(skill, {})["before-after.json"] = data["before_after"]
    for row in rows:
        try:
            cases.append(convert_scenario(skill, row, allow))
        except ConversionError as exc:
            failures.append(Failure(path.name, str(row.get("id", "?")), str(exc)))


def _convert_verdict_file(
    root: Path, path: Path, cases: list[Case], failures: list[Failure], census: Census
) -> None:
    stem = path.name[: -len("-scenarios.json")]
    try:
        data, rows = _rows(path)
    except ConversionError as exc:
        failures.append(Failure(path.name, "*", str(exc)))
        return
    census.verdict_candidates[path.name] = len(rows)
    skill = COMMAND_CORPUS.get(stem, stem)
    exists = _skill_exists(root, skill)
    if stem not in COMMAND_CORPUS and not exists:
        return
    census.verdict_in_scope[path.name] = len(rows)
    if not exists:
        reason = f"mapped skill {skill!r} is not a skill directory"
        failures += [Failure(path.name, str(r.get("id", "?")), reason) for r in rows]
        return
    if set(data) - {"scenarios"}:
        failures += [Failure(path.name, str(r.get("id", "?")), "unknown file keys") for r in rows]
        return
    for row in rows:
        try:
            cases.append(convert_verdict(skill, row))
        except ConversionError as exc:
            failures.append(Failure(path.name, str(row.get("id", "?")), str(exc)))


def build_cases(
    root: Path, allow: dict[str, Any] | None = None
) -> tuple[list[Case], list[Failure], Census]:
    """Convert the D2 and verdict corpora under *root*, collecting every failure, never stopping.

    D2 corpus: every `skill-scenarios/*.json`, from `tests/evals/` or, once migrated, from
    `evals/_archive/skill-scenarios-v1/`. Verdict corpus: `<skill>-scenarios.json` whose stem is
    a directory under `src/claude/skills/` or `.claude/skills/`, plus the `COMMAND_CORPUS` stems,
    which convert into their mapped skill and fail when that skill directory is missing. Verdict
    files are read from `tests/evals/`, `ARCHIVE_DIR`, and `COMMAND_ARCHIVE_DIR`. The other
    top-level `*-scenarios.json` files are agent and rule corpora and stay.
    """
    cases: list[Case] = []
    failures: list[Failure] = []
    census = Census()
    d2_dir = root / "tests/evals/skill-scenarios"
    if not d2_dir.is_dir():
        d2_dir = root / ARCHIVE_DIR / "skill-scenarios"
    d2 = sorted(d2_dir.glob("*.json"))
    if not d2:
        raise ConversionError(f"no skill-scenarios/*.json files found under {d2_dir}")
    for path in d2:
        _convert_d2_file(root, path, allow, cases, failures, census)
    verdict_files = sorted((root / "tests/evals").glob("*-scenarios.json"))
    verdict_files += sorted((root / ARCHIVE_DIR).glob("*-scenarios.json"))
    verdict_files += sorted((root / COMMAND_ARCHIVE_DIR).glob("*-scenarios.json"))
    for path in verdict_files:
        _convert_verdict_file(root, path, cases, failures, census)
    seen: set[str] = set()
    for c in cases:
        if c.rel_dir in seen:
            failures.append(
                Failure(c.corpus, c.case_id, f"case directory {c.rel_dir} is produced twice")
            )
        seen.add(c.rel_dir)
    return cases, failures, census


def reconcile(cases: list[Case], failures: list[Failure], census: Census) -> str:
    """The reconciliation table: raw counts against converted counts, and every gap."""
    d2_cases = sum(c.corpus == "skill-scenarios" for c in cases)
    verdict_cases = sum(c.corpus == "verdict" for c in cases)
    in_scope = sum(census.verdict_in_scope.values())
    cand = sum(census.verdict_candidates.values())
    lines = [
        "| Corpus | Files | Scenarios (raw) | Converted | Unconverted |",
        "|---|---|---|---|---|",
        f"| D2 `tests/evals/skill-scenarios/*.json` | {census.d2_files} "
        f"| {census.d2_scenarios} | {d2_cases} | {census.d2_scenarios - d2_cases} |",
        f"| Verdict, skill-named or `COMMAND_CORPUS` (in scope) | {len(census.verdict_in_scope)} "
        f"| {in_scope} | {verdict_cases} | {in_scope - verdict_cases} |",
        f"| Verdict, other top-level files (out of scope, untouched) "
        f"| {len(census.verdict_out_of_scope)} | {cand - in_scope} | 0 | {cand - in_scope} |",
        f"| Total converted | | | {len(cases)} | |",
        "",
        "Out of scope (neither a skill directory under `src/claude/skills/` or `.claude/skills/` "
        "nor a `COMMAND_CORPUS` stem): "
        + ", ".join(f"{n} ({c})" for n, c in sorted(census.verdict_out_of_scope.items())),
        "",
        "Unconverted scenarios: " + ("none" if not failures else str(len(failures))),
    ]
    lines += [f"- {f.file} {f.scenario_id}: {f.reason}" for f in failures]
    return "\n".join(lines)


def write_skill_files(files: dict[str, dict[str, Any]], out: Path) -> int:
    """Write file-level data (for example `before-after.json`) beside a skill's cases."""
    count = 0
    for skill, named in sorted(files.items()):
        for name, data in sorted(named.items()):
            target = out / skill / name
            target.parent.mkdir(parents=True, exist_ok=True)
            body = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
            target.write_text(body, encoding="utf-8", newline="\n")
            count += 1
    return count


def write_cases(cases: list[Case], out: Path) -> int:
    """Write every case under *out*.

    Returns:
        The number of files written.

    Raises:
        ConversionError: A stale keyword grader would still score the response.
    """
    for c in cases:
        legacy = out / c.skill / c.case_id / "graders" / "reason-contains.md"
        if c.corpus == "verdict" and legacy.exists():
            message = f"{legacy}: stale keyword grader. Move it outside graders first"
            raise ConversionError(message)
    count = 0
    for c in cases:
        case_dir = out / c.skill / c.case_id
        (case_dir / "graders").mkdir(parents=True, exist_ok=True)
        (case_dir / "prompt.md").write_text(c.prompt, encoding="utf-8", newline="\n")
        count += 1
        for name, text in c.graders.items():
            (case_dir / "graders" / f"{name}.md").write_text(text, encoding="utf-8", newline="\n")
            count += 1
        if c.sidecar is not None:
            body = json.dumps(c.sidecar, indent=2, ensure_ascii=False) + "\n"
            (case_dir / "decision.json").write_text(body, encoding="utf-8", newline="\n")
            count += 1
        for stem, data in sorted(c.extra_json.items()):
            body = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
            (case_dir / f"{stem}.json").write_text(body, encoding="utf-8", newline="\n")
            count += 1
    return count


def summarize(cases: list[Case]) -> str:
    by_corpus = Counter(c.corpus for c in cases)
    types: Counter[str] = Counter()
    for c in cases:
        types.update(c.grader_types)
    skills = {c.skill for c in cases}
    lines = [
        f"cases: {len(cases)}",
        f"skills: {len(skills)}",
        f"skill-scenarios cases: {by_corpus['skill-scenarios']}",
        f"verdict cases: {by_corpus['verdict']}",
        f"advisory-only cases (no deterministic grader): {sum(c.advisory_only for c in cases)}",
        "graders: " + ", ".join(f"{k}={v}" for k, v in sorted(types.items())),
        f"decision self-test: {len(tested)} scenarios, "
        f"{sum(g for g, _ in tested.values())} good and "
        f"{sum(b for _, b in tested.values())} bad strings",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--out", type=Path, default=None, help="default: <repo-root>/evals/skills")
    parser.add_argument("--dry-run", action="store_true", help="print counts, write nothing")
    parser.add_argument(
        "--allow-contract-signals",
        type=Path,
        default=None,
        help="JSON file of reviewed contract strings: "
        "{'<skill>/<id>': {'signals': [...], 'gate': '...'}}",
    )
    args = parser.parse_args(argv)
    root = args.repo_root.resolve()
    allow = None
    if args.allow_contract_signals is not None:
        try:
            allow = json.loads(args.allow_contract_signals.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"cannot read --allow-contract-signals: {exc}", file=sys.stderr)
            return EXIT_CONFIG
        if not isinstance(allow, dict):
            print("--allow-contract-signals must hold a JSON object", file=sys.stderr)
            return EXIT_CONFIG
    try:
        cases, failures, census = build_cases(root, allow)
    except ConversionError as exc:
        print(f"conversion failed: {exc}", file=sys.stderr)
        return EXIT_FAILURE
    if allow:
        known = {c.rel_dir for c in cases}
        missing = sorted(k for k in allow if k not in known)
        if missing:
            failures.append(
                Failure("allow-contract-signals", "*", f"names unknown cases: {missing}")
            )
    print(summarize(cases))
    print()
    print(reconcile(cases, failures, census))
    if failures:
        print("conversion failed: nothing written", file=sys.stderr)
        return EXIT_FAILURE
    if args.dry_run:
        print("dry run: nothing written")
        return EXIT_OK
    out = (args.out or root / "evals/skills").resolve()
    written = write_cases(cases, out) + write_skill_files(census.skill_files, out)
    print(f"wrote {written} files under {out}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
