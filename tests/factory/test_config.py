"""Blueprint validation and type matching."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest
import yaml

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_config
from scripts.factory.loop_core import (
    DEFAULT_BLUEPRINT,
    EXIT_CONFIG,
    EXIT_LOGIC,
    EXIT_OK,
    Json,
    JsonObject,
)
from tests.factory.factory_helpers import (
    check_contains,
    check_equal,
    check_flag,
    check_true,
    printed,
)

if TYPE_CHECKING:
    from pathlib import Path


def _load(directory: Path) -> JsonObject:
    text = (directory / "blueprint.yaml").read_text(encoding="utf-8")
    return cast("JsonObject", yaml.safe_load(text))


def _save(directory: Path, data: JsonObject) -> None:
    (directory / "blueprint.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")


def _section(data: JsonObject, key: str) -> JsonObject:
    return cast("JsonObject", data[key])


def _stage(data: JsonObject, index: int) -> JsonObject:
    return cast("list[JsonObject]", data["stages"])[index]


def _errors(data: Json, directory: Path) -> str:
    return "\n".join(loop_config.blueprint_errors(data, directory))


def _without(data: JsonObject, key: str) -> JsonObject:
    return {name: value for name, value in data.items() if name != key}


def test_real_blueprint_is_valid() -> None:
    data = yaml.safe_load(DEFAULT_BLUEPRINT.read_text(encoding="utf-8"))
    check_equal(loop_config.blueprint_errors(data, DEFAULT_BLUEPRINT.parent), [], "errors")


def test_real_blueprint_protects_the_loop_itself() -> None:
    paths = loop_config.load_blueprint(DEFAULT_BLUEPRINT)["config"]["protected_paths"]
    wanted = {"scripts/factory/**", "tests/factory/**", "scripts/ci/**"}
    check_true("the loop paths are protected", holds=wanted <= set(paths))


def test_copy_passes(blueprint_dir: Path) -> None:
    check_equal(loop_config.blueprint_errors(_load(blueprint_dir), blueprint_dir), [], "errors")


def test_missing_top_level_key(blueprint_dir: Path) -> None:
    data = _without(_load(blueprint_dir), "types")
    check_contains(_errors(data, blueprint_dir), "'types' is a required property")


def test_duplicate_stage_id(blueprint_dir: Path) -> None:
    data = _load(blueprint_dir)
    _stage(data, 1)["id"] = _stage(data, 0)["id"]
    check_contains(_errors(data, blueprint_dir), "duplicated")


def test_missing_prompt_file(blueprint_dir: Path) -> None:
    data = _load(blueprint_dir)
    _stage(data, 0)["prompt"] = "prompts/nope.md"
    check_contains(_errors(data, blueprint_dir), "nope.md does not exist")


def test_unknown_stage_type(blueprint_dir: Path) -> None:
    data = _load(blueprint_dir)
    cast("JsonObject", _stage(data, 1)["inputs"])["finding"] = "Nonsense"
    check_contains(_errors(data, blueprint_dir), "unknown type 'Nonsense'")


def test_unknown_type_inside_list(blueprint_dir: Path) -> None:
    data = _load(blueprint_dir)
    cast("JsonObject", _stage(data, 0)["outputs"])["queue"] = "list[Nonsense]"
    check_contains(_errors(data, blueprint_dir), "unknown type 'list[Nonsense]'")


def test_next_must_be_string(blueprint_dir: Path) -> None:
    data = _load(blueprint_dir)
    _stage(data, 0)["next"] = ["ledger"]
    check_contains(_errors(data, blueprint_dir), "stages.0.next", "is not of type 'string'")


def test_config_wrong_primitive_type(blueprint_dir: Path) -> None:
    data = _load(blueprint_dir)
    _section(data, "config")["min_failed_runs"] = "ten"
    check_contains(_errors(data, blueprint_dir), "config.min_failed_runs", "'integer'")


def test_config_bool_is_not_int(blueprint_dir: Path) -> None:
    data = _load(blueprint_dir)
    _section(data, "config")["min_failed_runs"] = True
    check_contains(_errors(data, blueprint_dir), "config.min_failed_runs")


def test_config_missing_key(blueprint_dir: Path) -> None:
    data = _load(blueprint_dir)
    data["config"] = _without(_section(data, "config"), "cycle_marker")
    check_contains(_errors(data, blueprint_dir), "'cycle_marker' is a required property")


@pytest.mark.parametrize("bad", [0, -1, "x", True])
def test_cost_ranking_must_be_positive_number(blueprint_dir: Path, bad: Json) -> None:
    data = _load(blueprint_dir)
    _section(_section(data, "config"), "cost_ranking")["tokens_per_agent_minute"] = bad
    check_contains(_errors(data, blueprint_dir), "tokens_per_agent_minute")


def test_non_mapping_blueprint(tmp_path: Path) -> None:
    check_contains(_errors(["x"], tmp_path), "is not of type 'object'")


def test_valid_command(capsys: pytest.CaptureFixture[str]) -> None:
    check_equal(cli.main(["validate"]), EXIT_OK, "exit code")
    check_equal(printed(capsys), {"valid": True}, "output")


def test_invalid_exits_one(blueprint_dir: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _save(blueprint_dir, _without(_load(blueprint_dir), "stages"))
    code = cli.main(["validate", "--blueprint", str(blueprint_dir / "blueprint.yaml")])
    out = printed(capsys)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_flag(out["valid"], "valid", expected=False)
    check_contains("\n".join(cast("list[str]", out["errors"])), "'stages' is a required property")


def test_invalid_yaml_exits_one(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("a: [unclosed\n", encoding="utf-8")
    check_equal(cli.main(["validate", "--blueprint", str(bad)]), EXIT_LOGIC, "exit code")
    check_flag(printed(capsys)["valid"], "valid", expected=False)


def test_missing_file_exits_two(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = cli.main(["validate", "--blueprint", str(tmp_path / "none.yaml")])
    check_equal(code, EXIT_CONFIG, "exit code")
    check_contains(str(printed(capsys)), "error")


def test_other_commands_exit_two_on_invalid_blueprint(
    blueprint_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = _load(blueprint_dir)
    data["config"] = _without(_section(data, "config"), "issue_label")
    _save(blueprint_dir, data)
    path = str(blueprint_dir / "blueprint.yaml")
    check_equal(cli.main(["queue", "--blueprint", path]), EXIT_CONFIG, "exit code")
    errors = "\n".join(cast("list[str]", printed(capsys)["errors"]))
    check_contains(errors, "'issue_label' is a required property")


@pytest.mark.parametrize(
    ("value", "expr"),
    [
        (1, "int"),
        (1, "float"),
        (["a"], "list[str]"),
        ({"a": 1}, "dict"),
        ({"a": 1}, "dict[str, int]"),
    ],
)
def test_value_matches_expression(value: Json, expr: str) -> None:
    check_equal(loop_config.type_errors(value, expr, {}), [], "errors")


@pytest.mark.parametrize(
    ("value", "expr"),
    [
        (True, "int"),
        ("a", "float"),
        (["a", 1], "list[str]"),
        ({"a": "x"}, "dict[str, int]"),
    ],
)
def test_value_violates_expression(value: Json, expr: str) -> None:
    check_true("the value is rejected", holds=bool(loop_config.type_errors(value, expr, {})))


def test_named_type_requires_exact_fields() -> None:
    types = {"M": {"a": "int"}}
    check_equal(loop_config.type_errors({"a": 1}, "M", types), [], "exact fields")
    check_true(
        "extra field rejected", holds=bool(loop_config.type_errors({"a": 1, "b": 2}, "M", types))
    )
    check_true("missing field rejected", holds=bool(loop_config.type_errors({}, "M", types)))


def test_type_expr_ok_rejects_unknown_names() -> None:
    names = {"M"}
    check_true("a known name is ok", holds=loop_config.type_expr_ok("list[M]", names))
    check_true("an unknown name is not", holds=not loop_config.type_expr_ok("Unknown", names))


def test_judge_format_is_required(blueprint_dir: Path) -> None:
    data = _load(blueprint_dir)
    data["config"] = _without(_section(data, "config"), "judge_format")
    check_contains(_errors(data, blueprint_dir), "'judge_format' is a required property")


def test_judge_format_cost_unit_must_name_a_cost_part(blueprint_dir: Path) -> None:
    data = _load(blueprint_dir)
    units = _section(_section(_section(data, "config"), "judge_format"), "cost_units")
    units["failed_requests"] = "dollars"
    check_contains(_errors(data, blueprint_dir), "config.judge_format.cost_units.failed_requests")


def test_judge_format_needs_a_run_count_key(blueprint_dir: Path) -> None:
    data = _load(blueprint_dir)
    _section(_section(data, "config"), "judge_format")["failed_runs_keys"] = []
    check_contains(_errors(data, blueprint_dir), "config.judge_format.failed_runs_keys")


@pytest.mark.parametrize("value", [0, -0.1, 1.5, "half", True])
def test_the_rate_floor_must_be_a_share_above_zero(blueprint_dir: Path, value: Json) -> None:
    data = _load(blueprint_dir)
    _section(data, "config")["min_failure_rate"] = value
    check_contains(_errors(data, blueprint_dir), "config.min_failure_rate")


def test_the_rate_floor_of_one_is_valid(blueprint_dir: Path) -> None:
    data = _load(blueprint_dir)
    _section(data, "config")["min_failure_rate"] = 1
    check_equal(_errors(data, blueprint_dir), "", "errors")


@pytest.mark.parametrize("key", ["min_failure_rate", "min_rate_runs"])
def test_the_rate_gate_keys_are_required(blueprint_dir: Path, key: str) -> None:
    data = _load(blueprint_dir)
    del _section(data, "config")[key]
    check_contains(_errors(data, blueprint_dir), key)


def test_the_total_runs_keys_must_not_be_empty(blueprint_dir: Path) -> None:
    data = _load(blueprint_dir)
    _section(_section(data, "config"), "judge_format")["total_runs_keys"] = []
    check_contains(_errors(data, blueprint_dir), "config.judge_format.total_runs_keys")
