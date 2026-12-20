"""Past-bug replay decisions in an otherwise valid tool-form plan."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import bootstrap_forms
import pytest

from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    ("lens", "fields", "violation"),
    [
        ("change-control", {}, None),
        ("change-control", {"replay_eval": "required"}, None),
        ("other:review", {"replay_eval": "optional", "replay_why": "Small sample"}, None),
        ("debugging-playbook", {"replay_eval": "not_applicable"}, None),
        (
            "architecture-contract",
            {"replay_eval": "not_applicable", "replay_why": "Lookup only"},
            None,
        ),
        ("other:review", {"replay_eval": "optional", "replay_why": []}, "replay-why-invalid"),
        *(
            ("change-control", {"replay_eval": v}, "replay-eval-invalid")
            for v in ("", "always", list[str](), None)
        ),
        *(
            (lens, {"replay_eval": "not_applicable", **why}, "replay-why-invalid")
            for lens in (
                "change-control",
                "failure-archaeology",
                "architecture-contract",
                "validation-and-qa",
            )
            for why in ({}, {"replay_why": " "}, {"replay_why": False})
        ),
    ],
)
def test_replay_decision(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    lens: str,
    fields: dict[str, str | list[str] | bool | None],
    violation: str | None,
) -> None:
    item = {
        "id": "I1",
        "skill": "acme-review",
        "lens": lens,
        "claim": "Gates depend on the touched path.",
        "evidence": ["commit abc123"],
        "computable": True,
        "form": "instrument",
        "script": "scripts/gates_for_path.py",
        **fields,
    }
    plan = tmp_path / "plan.json"
    plan.write_text(
        json.dumps({"project": "acme", "mode": "workflow", "items": [item]}), encoding="utf-8"
    )
    code = bootstrap_forms.main(["check", "--plan", str(plan)])
    report = json.loads(capsys.readouterr().out)
    verify_equal(code, 1 if violation else 0)
    verify_equal([v["rule"] for v in report["violations"]], [violation] if violation else [])


def test_replay_cli_reports_overdeep_json_as_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import bootstrap_replay

    deep = tmp_path / "deep.json"
    deep.write_text("[" * 200_000 + "]" * 200_000, encoding="utf-8")
    code = bootstrap_replay.main(["validate", "--frozen", str(deep), "--repo", str(tmp_path)])
    verify_equal(code, 2)
    verify_equal(json.loads(capsys.readouterr().out)["error"], "config")
