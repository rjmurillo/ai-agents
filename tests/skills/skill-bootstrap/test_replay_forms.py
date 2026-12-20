"""Past-bug replay decisions in an otherwise valid tool-form plan."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(
    0, str(Path(__file__).resolve().parents[3] / ".claude/skills/skill-bootstrap/scripts")
)
import bootstrap_forms

sys.path.pop(0)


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
    fields: dict[str, object],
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
    assert code == (1 if violation else 0)
    assert [v["rule"] for v in report["violations"]] == ([violation] if violation else [])
