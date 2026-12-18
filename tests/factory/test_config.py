"""Blueprint validation and type matching."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_config
from scripts.factory.loop_core import DEFAULT_BLUEPRINT, EXIT_CONFIG, EXIT_LOGIC, EXIT_OK


def _load(directory: Path) -> dict[str, Any]:
    return yaml.safe_load((directory / "blueprint.yaml").read_text(encoding="utf-8"))


def _save(directory: Path, data: dict[str, Any]) -> None:
    (directory / "blueprint.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")


class TestValidate:
    def test_real_blueprint_is_valid(self) -> None:
        data, yaml_error = loop_config.read_yaml(DEFAULT_BLUEPRINT)
        assert yaml_error is None
        assert loop_config.validate_blueprint(data, DEFAULT_BLUEPRINT.parent) == []

    def test_real_blueprint_protects_the_loop_itself(self) -> None:
        paths = loop_config.load_blueprint(DEFAULT_BLUEPRINT)["config"]["protected_paths"]
        assert {"scripts/factory/**", "tests/factory/**", "scripts/ci/**"} <= set(paths)

    def test_copy_passes(self, blueprint_dir: Path) -> None:
        assert loop_config.validate_blueprint(_load(blueprint_dir), blueprint_dir) == []

    def test_missing_top_level_key(self, blueprint_dir: Path) -> None:
        data = _load(blueprint_dir)
        del data["types"]
        assert "types is missing" in loop_config.validate_blueprint(data, blueprint_dir)

    def test_duplicate_stage_id(self, blueprint_dir: Path) -> None:
        data = _load(blueprint_dir)
        data["stages"][1]["id"] = data["stages"][0]["id"]
        errors = loop_config.validate_blueprint(data, blueprint_dir)
        assert any("duplicated" in e for e in errors)

    def test_missing_prompt_file(self, blueprint_dir: Path) -> None:
        data = _load(blueprint_dir)
        data["stages"][0]["prompt"] = "prompts/nope.md"
        errors = loop_config.validate_blueprint(data, blueprint_dir)
        assert any("nope.md does not exist" in e for e in errors)

    def test_unknown_stage_type(self, blueprint_dir: Path) -> None:
        data = _load(blueprint_dir)
        data["stages"][1]["inputs"]["finding"] = "Nonsense"
        errors = loop_config.validate_blueprint(data, blueprint_dir)
        assert any("unknown type 'Nonsense'" in e for e in errors)

    def test_unknown_type_inside_list(self, blueprint_dir: Path) -> None:
        data = _load(blueprint_dir)
        data["stages"][0]["outputs"]["queue"] = "list[Nonsense]"
        assert loop_config.validate_blueprint(data, blueprint_dir)

    def test_next_must_be_string(self, blueprint_dir: Path) -> None:
        data = _load(blueprint_dir)
        data["stages"][0]["next"] = ["ledger"]
        errors = loop_config.validate_blueprint(data, blueprint_dir)
        assert any("next must be a string" in e for e in errors)

    def test_config_wrong_primitive_type(self, blueprint_dir: Path) -> None:
        data = _load(blueprint_dir)
        data["config"]["min_failed_runs"] = "ten"
        errors = loop_config.validate_blueprint(data, blueprint_dir)
        assert "config.min_failed_runs must be int" in errors

    def test_config_bool_is_not_int(self, blueprint_dir: Path) -> None:
        data = _load(blueprint_dir)
        data["config"]["min_failed_runs"] = True
        assert loop_config.validate_blueprint(data, blueprint_dir)

    def test_config_missing_key(self, blueprint_dir: Path) -> None:
        data = _load(blueprint_dir)
        del data["config"]["cycle_marker"]
        errors = loop_config.validate_blueprint(data, blueprint_dir)
        assert "config.cycle_marker is missing" in errors

    @pytest.mark.parametrize("bad", [0, -1, "x", True])
    def test_cost_ranking_must_be_positive_number(self, blueprint_dir: Path, bad: Any) -> None:
        data = _load(blueprint_dir)
        data["config"]["cost_ranking"]["tokens_per_agent_minute"] = bad
        errors = loop_config.validate_blueprint(data, blueprint_dir)
        assert any("tokens_per_agent_minute" in e for e in errors)

    def test_non_mapping_blueprint(self, tmp_path: Path) -> None:
        assert loop_config.validate_blueprint(["x"], tmp_path) == ["blueprint must be a mapping"]


class TestValidateCommand:
    def test_valid(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert cli.main(["validate"]) == EXIT_OK
        assert json.loads(capsys.readouterr().out) == {"valid": True}

    def test_invalid_exits_one(
        self, blueprint_dir: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        data = _load(blueprint_dir)
        del data["stages"]
        _save(blueprint_dir, data)
        code = cli.main(["validate", "--blueprint", str(blueprint_dir / "blueprint.yaml")])
        out = json.loads(capsys.readouterr().out)
        assert code == EXIT_LOGIC
        assert out["valid"] is False
        assert "stages is missing" in out["errors"]

    def test_invalid_yaml_exits_one(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        bad = tmp_path / "bad.yaml"
        bad.write_text("a: [unclosed\n", encoding="utf-8")
        assert cli.main(["validate", "--blueprint", str(bad)]) == EXIT_LOGIC
        assert json.loads(capsys.readouterr().out)["valid"] is False

    def test_missing_file_exits_two(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        code = cli.main(["validate", "--blueprint", str(tmp_path / "none.yaml")])
        assert code == EXIT_CONFIG
        assert "error" in json.loads(capsys.readouterr().out)

    def test_other_commands_exit_two_on_invalid_blueprint(
        self, blueprint_dir: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        data = _load(blueprint_dir)
        del data["config"]["issue_label"]
        _save(blueprint_dir, data)
        path = str(blueprint_dir / "blueprint.yaml")
        assert cli.main(["queue", "--blueprint", path]) == EXIT_CONFIG
        assert "config.issue_label is missing" in json.loads(capsys.readouterr().out)["errors"]


class TestValueMatching:
    @pytest.mark.parametrize(
        ("value", "expr", "expected"),
        [
            (1, "int", True),
            (True, "int", False),
            (1, "float", True),
            ("a", "float", False),
            (["a"], "list[str]", True),
            (["a", 1], "list[str]", False),
            ({"a": 1}, "dict", True),
            ({"a": 1}, "dict[str, int]", True),
            ({"a": "x"}, "dict[str, int]", False),
        ],
    )
    def test_primitives_and_generics(self, value: Any, expr: str, expected: bool) -> None:
        assert loop_config.value_matches(value, expr, {}) is expected

    def test_named_type_requires_exact_fields(self) -> None:
        types = {"M": {"a": "int"}}
        assert loop_config.value_matches({"a": 1}, "M", types)
        assert not loop_config.value_matches({"a": 1, "b": 2}, "M", types)
        assert not loop_config.value_matches({}, "M", types)
        assert not loop_config.value_matches({"a": 1}, "Unknown", types)
