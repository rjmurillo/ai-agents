"""Blueprint loading and shape validation for the factory improvement loop."""

from __future__ import annotations

import argparse
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from scripts.factory.loop_core import (
    EXIT_CONFIG,
    EXIT_LOGIC,
    EXIT_OK,
    JsonObject,
    LoopError,
    clean_number,
    is_int,
    is_number,
)

REQUIRED_TOP_LEVEL = ("name", "version", "config", "types", "stages")
PRIMITIVES = ("str", "int", "float", "bool", "dict")
COST_RANKING_KEYS = ("tokens_per_agent_minute", "minutes_per_retry", "minutes_per_blocked_hour")

# Config keys the subcommands read, with the type expression each must match.
CONFIG_SCHEMA: dict[str, str] = {
    "cadence_minutes": "int",
    "issue_label": "str",
    "ledger_issue_title": "str",
    "ledger_label": "str",
    "cycle_marker": "str",
    "attempt_marker": "str",
    "min_failed_runs": "int",
    "abort_after_cycles_without_pr": "int",
    "cost_ranking": "dict",
    "protected_paths": "list[str]",
    "scoreboard_window_days": "int",
    "scoreboard_metrics": "list[str]",
}
POSITIVE_INT_KEYS = (
    "cadence_minutes",
    "min_failed_runs",
    "abort_after_cycles_without_pr",
    "scoreboard_window_days",
)
NON_EMPTY_STR_KEYS = (
    "issue_label",
    "ledger_issue_title",
    "ledger_label",
    "cycle_marker",
    "attempt_marker",
)

_LIST_RE = re.compile(r"list\[(.+)\]")
_DICT_RE = re.compile(r"dict\[\s*str\s*,\s*(.+)\]")


def type_expr_ok(expr: object, names: Mapping[str, Any]) -> bool:
    """True when ``expr`` is a primitive, a blueprint type name, or list/dict of those."""
    if not isinstance(expr, str):
        return False
    expr = expr.strip()
    if expr in PRIMITIVES or expr in names:
        return True
    inner = _LIST_RE.fullmatch(expr) or _DICT_RE.fullmatch(expr)
    return inner is not None and type_expr_ok(inner.group(1), names)


def _primitive_matches(value: object, name: str) -> bool:
    if name == "str":
        return isinstance(value, str)
    if name == "int":
        return is_int(value)
    if name == "float":
        return is_number(value)
    if name == "bool":
        return isinstance(value, bool)
    return isinstance(value, dict)


def value_matches(value: object, expr: str, types: Mapping[str, Any]) -> bool:
    """True when ``value`` matches the type expression, resolving blueprint type names."""
    expr = expr.strip()
    if expr in PRIMITIVES:
        return _primitive_matches(value, expr)
    list_match = _LIST_RE.fullmatch(expr)
    if list_match:
        return isinstance(value, list) and all(
            value_matches(item, list_match.group(1), types) for item in value
        )
    dict_match = _DICT_RE.fullmatch(expr)
    if dict_match:
        return isinstance(value, dict) and all(
            value_matches(item, dict_match.group(1), types) for item in value.values()
        )
    spec = types.get(expr)
    if not isinstance(spec, dict):
        return False
    return (
        isinstance(value, dict)
        and set(value) == set(spec)
        and all(value_matches(value[key], str(sub), types) for key, sub in spec.items())
    )


def _check_config(config: object) -> list[str]:
    if not isinstance(config, dict):
        return ["config must be a mapping"]
    errors: list[str] = []
    for key, expr in CONFIG_SCHEMA.items():
        if key not in config:
            errors.append(f"config.{key} is missing")
        elif not value_matches(config[key], expr, {}):
            errors.append(f"config.{key} must be {expr}")
    errors.extend(_check_config_values(config))
    return errors


def _check_config_values(config: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    for key in POSITIVE_INT_KEYS:
        if is_int(config.get(key)) and config[key] < 1:
            errors.append(f"config.{key} must be at least 1")
    for key in NON_EMPTY_STR_KEYS:
        if isinstance(config.get(key), str) and not config[key].strip():
            errors.append(f"config.{key} must not be empty")
    ranking = config.get("cost_ranking")
    if isinstance(ranking, dict):
        for key in COST_RANKING_KEYS:
            number = clean_number(ranking.get(key))
            if number is None or number <= 0:
                errors.append(f"config.cost_ranking.{key} must be a positive number")
    return errors


def _check_types(types: object) -> list[str]:
    if not isinstance(types, dict):
        return ["types must be a mapping"]
    errors: list[str] = []
    for name, fields in types.items():
        if not isinstance(fields, dict):
            errors.append(f"types.{name} must map field names to types")
            continue
        for field_name, expr in fields.items():
            if not type_expr_ok(expr, types):
                errors.append(f"types.{name}.{field_name} has unknown type {expr!r}")
    return errors


def _check_stage_io(stage_id: str, stage: Mapping[str, Any], types: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    for section in ("inputs", "outputs"):
        block = stage.get(section)
        if not isinstance(block, dict):
            errors.append(f"stage {stage_id}: {section} must be a mapping")
            continue
        for name, expr in block.items():
            if not type_expr_ok(expr, types):
                errors.append(f"stage {stage_id}: {section}.{name} has unknown type {expr!r}")
    return errors


def _check_stage(
    stage: object, index: int, types: Mapping[str, Any], base_dir: Path, seen: set[str]
) -> list[str]:
    if not isinstance(stage, dict):
        return [f"stages[{index}] must be a mapping"]
    stage_id = stage.get("id")
    label = stage_id if isinstance(stage_id, str) and stage_id else f"stages[{index}]"
    errors: list[str] = []
    if not isinstance(stage_id, str) or not stage_id:
        errors.append(f"{label}: id must be a non-empty string")
    elif stage_id in seen:
        errors.append(f"stage id {stage_id!r} is duplicated")
    else:
        seen.add(stage_id)
    prompt = stage.get("prompt")
    if not isinstance(prompt, str) or not prompt:
        errors.append(f"stage {label}: prompt must be a file path string")
    elif not (base_dir / prompt).is_file():
        errors.append(f"stage {label}: prompt file {prompt} does not exist")
    if not isinstance(stage.get("next"), str):
        errors.append(f"stage {label}: next must be a string")
    return errors + _check_stage_io(label, stage, types)


def _check_stages(stages: object, types: object, base_dir: Path) -> list[str]:
    if not isinstance(stages, list) or not stages:
        return ["stages must be a non-empty list"]
    type_map: Mapping[str, Any] = types if isinstance(types, dict) else {}
    seen: set[str] = set()
    errors: list[str] = []
    for index, stage in enumerate(stages):
        errors.extend(_check_stage(stage, index, type_map, base_dir, seen))
    return errors


def validate_blueprint(blueprint: object, base_dir: Path) -> list[str]:
    """Return every shape error in the blueprint. An empty list means valid."""
    if not isinstance(blueprint, dict):
        return ["blueprint must be a mapping"]
    errors = [f"{key} is missing" for key in REQUIRED_TOP_LEVEL if key not in blueprint]
    if "config" in blueprint:
        errors.extend(_check_config(blueprint["config"]))
    if "types" in blueprint:
        errors.extend(_check_types(blueprint["types"]))
    if "stages" in blueprint:
        errors.extend(_check_stages(blueprint["stages"], blueprint.get("types"), base_dir))
    return errors


def read_yaml(path: Path) -> tuple[object, str | None]:
    """Read the blueprint. Returns (data, yaml_error). An unreadable file raises exit 2."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise LoopError(EXIT_CONFIG, f"cannot read blueprint {path}: {exc}") from exc
    try:
        data: object = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        return None, f"blueprint is not valid YAML: {exc}"
    return data, None


def load_blueprint(path: Path) -> JsonObject:
    """Load a blueprint for a subcommand that reads config. Any shape error is exit 2."""
    data, yaml_error = read_yaml(path)
    errors = [yaml_error] if yaml_error else validate_blueprint(data, path.parent)
    if errors or not isinstance(data, dict):
        raise LoopError(EXIT_CONFIG, f"blueprint {path} is invalid", errors)
    return data


def cmd_validate(args: argparse.Namespace) -> tuple[int, JsonObject]:
    data, yaml_error = read_yaml(args.blueprint)
    errors = [yaml_error] if yaml_error else validate_blueprint(data, args.blueprint.parent)
    if errors:
        return EXIT_LOGIC, {"valid": False, "errors": errors}
    return EXIT_OK, {"valid": True}
