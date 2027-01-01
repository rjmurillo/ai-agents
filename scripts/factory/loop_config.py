"""Blueprint loading and shape validation for the factory improvement loop."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, NotRequired, TypedDict, cast

import yaml

from scripts.factory.loop_core import (
    EXIT_CONFIG,
    EXIT_LOGIC,
    EXIT_OK,
    Json,
    JsonObject,
    LoopError,
    schema_errors,
    utc_today,
    window_fits,
)

if TYPE_CHECKING:
    import argparse
    from collections.abc import Mapping
    from pathlib import Path

OPTIONAL_SUFFIX = "?"
PRIMITIVES = ("str", "int", "float", "bool", "dict")
PRIMITIVE_SCHEMAS: dict[str, JsonObject] = {
    "str": {"type": "string"},
    "int": {"type": "integer"},
    "float": {"type": "number"},
    "bool": {"type": "boolean"},
    "dict": {"type": "object"},
}
COST_KEYS = ("tokens", "wall_minutes", "retries", "blocked_hours")
STAGE_SECTIONS = ("inputs", "outputs")

_LIST_RE = re.compile(r"list\[(.+)\]")
_DICT_RE = re.compile(r"dict\[\s*str\s*,\s*(.+)\]")

_TEXT: JsonObject = {"type": "string", "minLength": 1}
_POSITIVE_INT: JsonObject = {"type": "integer", "minimum": 1}
_POSITIVE_NUMBER: JsonObject = {"type": "number", "exclusiveMinimum": 0}
_TEXT_LIST: JsonObject = {"type": "array", "items": {"type": "string"}}
_TYPE_MAP: JsonObject = {"type": "object", "additionalProperties": {"type": "string"}}

_TEXT_MAP: JsonObject = {"type": "object", "additionalProperties": {"type": "string"}}

JUDGE_FORMAT_SCHEMA: JsonObject = {
    "type": "object",
    "required": [
        "failed_runs_keys",
        "total_runs_keys",
        "cost_units",
        "superseded_units",
        "metrics",
    ],
    "properties": {
        "failed_runs_keys": {"type": "array", "minItems": 1, "items": {"type": "string"}},
        "total_runs_keys": {"type": "array", "minItems": 1, "items": {"type": "string"}},
        "cost_units": {"type": "object", "additionalProperties": {"enum": list(COST_KEYS)}},
        "superseded_units": {
            "type": "object",
            "additionalProperties": {"type": "array", "items": {"type": "string"}},
        },
        "metrics": _TEXT_MAP,
    },
}

STATE_LABEL_KEYS = (
    "attempted",
    "unmeasured",
    "needs_format",
    "below_threshold",
    "outside_cause",
)
STATE_LABELS_SCHEMA: JsonObject = {
    "type": "object",
    "required": list(STATE_LABEL_KEYS),
    "additionalProperties": False,
    "properties": {
        "attempted": _TEXT,
        "unmeasured": _TEXT,
        "needs_format": _TEXT,
        "below_threshold": _TEXT,
        "outside_cause": _TEXT,
    },
}

# A key alone never matches: each entry names the error, and a hub entry also names the
# upstream status and whether the hub sent the requests to a provider.
OUTSIDE_CAUSE_SCHEMA: JsonObject = {
    "type": "object",
    "required": ["key", "error", "cause", "proof"],
    "additionalProperties": False,
    "properties": {
        "key": {
            "type": "string",
            "pattern": r"^(hub:error:\d{3}:[^:]+:[a-z#][^:]*|transcripts:tool-failure:[0-9a-f]+)$",
        },
        "upstream_status": _TEXT,
        "never_sent": {"enum": ["all", "none"]},
        "error": {"type": "string", "pattern": r"\S{4}"},
        "cause": _TEXT,
        "proof": {"type": "array", "minItems": 1, "items": _POSITIVE_INT},
    },
    "if": {"properties": {"key": {"pattern": "^hub:"}}},
    "then": {"required": ["upstream_status", "never_sent"]},
}

CONFIG_SCHEMA: JsonObject = {
    "type": "object",
    "required": [
        "cadence_minutes",
        "issue_label",
        "ledger_issue_title",
        "ledger_label",
        "cycle_marker",
        "state_labels",
        "min_failed_runs",
        "min_failure_rate",
        "min_rate_runs",
        "abort_after_cycles_without_pr",
        "cost_ranking",
        "judge_format",
        "protected_paths",
        "scoreboard_window_days",
        "scoreboard_metrics",
    ],
    "properties": {
        "cadence_minutes": _POSITIVE_INT,
        "issue_label": _TEXT,
        "ledger_issue_title": _TEXT,
        "ledger_label": _TEXT,
        "cycle_marker": _TEXT,
        "state_labels": STATE_LABELS_SCHEMA,
        "min_failed_runs": _POSITIVE_INT,
        "min_failure_rate": {"type": "number", "exclusiveMinimum": 0, "maximum": 1},
        "min_rate_runs": _POSITIVE_INT,
        "abort_after_cycles_without_pr": _POSITIVE_INT,
        "scoreboard_window_days": _POSITIVE_INT,
        "protected_paths": _TEXT_LIST,
        "scoreboard_metrics": _TEXT_LIST,
        "judge_format": JUDGE_FORMAT_SCHEMA,
        "outside_causes": {"type": "array", "items": OUTSIDE_CAUSE_SCHEMA},
        "cost_ranking": {
            "type": "object",
            "required": [
                "tokens_per_agent_minute",
                "minutes_per_retry",
                "minutes_per_blocked_hour",
            ],
            "properties": {
                "tokens_per_agent_minute": _POSITIVE_NUMBER,
                "minutes_per_retry": _POSITIVE_NUMBER,
                "minutes_per_blocked_hour": _POSITIVE_NUMBER,
            },
        },
    },
}

STAGE_SCHEMA: JsonObject = {
    "type": "object",
    "required": ["id", "prompt", "inputs", "outputs", "next"],
    "properties": {
        "id": _TEXT,
        "prompt": _TEXT,
        "inputs": _TYPE_MAP,
        "outputs": _TYPE_MAP,
        "next": {"type": "string"},
    },
}

BLUEPRINT_SCHEMA: JsonObject = {
    "type": "object",
    "required": ["name", "version", "config", "types", "stages"],
    "properties": {
        "name": {"type": "string"},
        "version": {"type": "integer"},
        "config": CONFIG_SCHEMA,
        "types": {"type": "object", "additionalProperties": _TYPE_MAP},
        "stages": {"type": "array", "minItems": 1, "items": STAGE_SCHEMA},
    },
}


class CostRanking(TypedDict):
    tokens_per_agent_minute: float
    minutes_per_retry: float
    minutes_per_blocked_hour: float


class JudgeFormat(TypedDict):
    failed_runs_keys: list[str]
    total_runs_keys: list[str]
    cost_units: dict[str, str]
    superseded_units: dict[str, list[str]]
    metrics: dict[str, str]


class StateLabels(TypedDict):
    attempted: str
    unmeasured: str
    needs_format: str
    below_threshold: str
    outside_cause: str


class OutsideCause(TypedDict):
    """A reviewed cause outside this repository, and the evidence a finding must show."""

    key: str
    upstream_status: NotRequired[str]
    never_sent: NotRequired[str]
    error: str
    cause: str
    proof: list[int]


class Config(TypedDict):
    cadence_minutes: int
    issue_label: str
    ledger_issue_title: str
    ledger_label: str
    cycle_marker: str
    state_labels: StateLabels
    min_failed_runs: int
    min_failure_rate: float
    min_rate_runs: int
    abort_after_cycles_without_pr: int
    cost_ranking: CostRanking
    judge_format: JudgeFormat
    outside_causes: NotRequired[list[OutsideCause]]
    protected_paths: list[str]
    scoreboard_window_days: int
    scoreboard_metrics: list[str]


class Stage(TypedDict):
    id: str
    prompt: str
    inputs: dict[str, str]
    outputs: dict[str, str]
    next: str


class Blueprint(TypedDict):
    name: str
    version: int
    config: Config
    types: dict[str, dict[str, str]]
    stages: list[Stage]


def type_expr_ok(expr: str, names: set[str]) -> bool:
    """Say whether ``expr`` is a primitive, a blueprint type name, or list/dict of those.

    Returns:
        True when the expression is well formed.
    """
    text = expr.strip().removesuffix(OPTIONAL_SUFFIX)
    inner = _LIST_RE.fullmatch(text) or _DICT_RE.fullmatch(text)
    return (
        text in PRIMITIVES or text in names or (inner is not None and type_expr_ok(inner[1], names))
    )


def schema_for(expr: str, types: Mapping[str, Mapping[str, str]]) -> JsonObject:
    """Build the JSON Schema for a blueprint type expression.

    Args:
        expr: A primitive, a name from ``types``, ``list[X]``, or ``dict[str, X]``.
        types: The blueprint ``types`` section.

    Returns:
        A JSON Schema. A named type is an object with exactly the declared fields. A field
        whose expression ends in ``?`` may be absent.
    """
    text = expr.strip().removesuffix(OPTIONAL_SUFFIX)
    list_match = _LIST_RE.fullmatch(text)
    dict_match = _DICT_RE.fullmatch(text)
    if text in PRIMITIVE_SCHEMAS:
        return dict(PRIMITIVE_SCHEMAS[text])
    if list_match:
        return {"type": "array", "items": schema_for(list_match[1], types)}
    if dict_match:
        return {"type": "object", "additionalProperties": schema_for(dict_match[1], types)}
    fields = types[text]
    return {
        "type": "object",
        "properties": {name: schema_for(sub, types) for name, sub in fields.items()},
        "required": [
            name for name, sub in fields.items() if not sub.strip().endswith(OPTIONAL_SUFFIX)
        ],
        "additionalProperties": False,
    }


def type_errors(value: Json, expr: str, types: Mapping[str, Mapping[str, str]]) -> list[str]:
    """Return the violations of ``value`` against a blueprint type expression.

    Returns:
        Sorted ``path: message`` lines, empty when the value conforms.
    """
    return schema_errors(schema_for(expr, types), value)


def _type_expression_errors(blueprint: Blueprint) -> list[str]:
    names = set(blueprint["types"])
    declared = [
        (f"types.{type_name}.{field_name}", expr)
        for type_name, fields in blueprint["types"].items()
        for field_name, expr in fields.items()
    ]
    staged = [
        (f"stage {stage['id']}: {section}.{name}", expr)
        for stage in blueprint["stages"]
        for section, fields in (("inputs", stage["inputs"]), ("outputs", stage["outputs"]))
        for name, expr in fields.items()
    ]
    return [
        f"{where} has unknown type {expr!r}"
        for where, expr in [*declared, *staged]
        if not type_expr_ok(expr, names)
    ]


def _references(expr: str, names: set[str]) -> list[str]:
    text = expr.strip().removesuffix(OPTIONAL_SUFFIX)
    inner = _LIST_RE.fullmatch(text) or _DICT_RE.fullmatch(text)
    if inner:
        return _references(inner[1], names)
    return [text] if text in names else []


def _reachable(start: str, graph: Mapping[str, list[str]]) -> set[str]:
    seen: set[str] = set()
    pending = list(graph[start])
    while pending:
        name = pending.pop()
        if name not in seen:
            seen.add(name)
            pending.extend(graph[name])
    return seen


def _cycle_errors(blueprint: Blueprint) -> list[str]:
    """Find the types that refer to themselves, directly or through ``list``, ``dict``, or ``?``.

    Returns:
        One error per type on a cycle. ``schema_for`` would recurse forever on it.
    """
    names = set(blueprint["types"])
    graph = {
        name: [ref for expr in fields.values() for ref in _references(expr, names)]
        for name, fields in blueprint["types"].items()
    }
    return [
        f"type {name!r} refers to itself through its fields"
        for name in sorted(graph)
        if name in _reachable(name, graph)
    ]


def _window_errors(blueprint: Blueprint) -> list[str]:
    days = blueprint["config"]["scoreboard_window_days"]
    if window_fits(days, utc_today()):
        return []
    return [f"config.scoreboard_window_days {days} reaches before the first calendar date"]


def _stage_errors(blueprint: Blueprint, base_dir: Path) -> list[str]:
    stages = blueprint["stages"]
    ids = [stage["id"] for stage in stages]
    duplicated = [
        f"stage id {name!r} is duplicated" for name in sorted(set(ids)) if ids.count(name) > 1
    ]
    missing = [
        f"stage {stage['id']}: prompt file {stage['prompt']} does not exist"
        for stage in stages
        if not (base_dir / stage["prompt"]).is_file()
    ]
    return [*duplicated, *missing]


def blueprint_errors(data: Json, base_dir: Path) -> list[str]:
    """Return every shape error in the blueprint.

    Args:
        data: The parsed blueprint.
        base_dir: The directory that stage prompt paths are relative to.

    Returns:
        The errors. Empty means valid.
    """
    errors = schema_errors(BLUEPRINT_SCHEMA, data)
    blueprint = cast("Blueprint", data)
    return errors or [
        *_type_expression_errors(blueprint),
        *_cycle_errors(blueprint),
        *_window_errors(blueprint),
        *_stage_errors(blueprint, base_dir),
    ]


def read_blueprint_text(path: Path) -> str:
    """Read the blueprint file.

    Args:
        path: The blueprint path.

    Returns:
        The file text.

    Raises:
        LoopError: Exit 2 when the file cannot be read or is not valid UTF-8.
    """
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise LoopError(EXIT_CONFIG, "cannot read the blueprint") from exc


def load_blueprint(path: Path) -> Blueprint:
    """Load a blueprint for a subcommand that reads config.

    Args:
        path: The blueprint path.

    Returns:
        The validated blueprint.

    Raises:
        LoopError: Exit 2 when the file is unreadable, not YAML, or invalid.
    """
    text = read_blueprint_text(path)
    try:
        data: Json = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise LoopError(EXIT_CONFIG, "the blueprint is not valid YAML") from exc
    errors = blueprint_errors(data, path.parent)
    if errors:
        raise LoopError(EXIT_CONFIG, "the blueprint is invalid", errors)
    return cast("Blueprint", data)


def cmd_validate(args: argparse.Namespace) -> tuple[int, JsonObject]:
    text = read_blueprint_text(args.blueprint)
    try:
        data: Json = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        return EXIT_LOGIC, {"valid": False, "errors": [f"blueprint is not valid YAML: {exc}"]}
    errors = blueprint_errors(data, args.blueprint.parent)
    if errors:
        return EXIT_LOGIC, {"valid": False, "errors": list(errors)}
    return EXIT_OK, {"valid": True}
