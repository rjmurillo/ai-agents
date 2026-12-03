"""Agent evidence scoring (ADR-057 Amendment 2026-12-02 items 3 to 6), on synthetic records.

A refusal is neither a pass nor a fail for an agent, a missing or invalid stored class is
unknown, and either makes the case inconclusive. The skill path keeps its old rules.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import _skillopt_plugin_cli as pcli
import _skillopt_taxonomy as tx
import _skillopt_trust as tr
import pytest
import skillopt
from plugin_eval_helpers import case, result, run, write_trace

KEY = tx.CLASS_KEY


def _stored(cls: object, passes: dict[str, bool] | None = None, **kw: Any) -> dict[str, Any]:
    out = run(passes or {"g1": True}, **kw)
    if cls is not None:
        out[KEY] = cls
    return out


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        (_stored("genuine"), tx.GENUINE),
        (_stored("refusal"), tx.REFUSAL),
        (_stored(None), tx.UNKNOWN),
        (_stored("bogus"), tx.UNKNOWN),
        (_stored(7), tx.UNKNOWN),
        (_stored("timeout"), tx.UNKNOWN),
        (_stored("grader_error"), tx.UNKNOWN),
        (_stored("genuine", aborted=True), tx.TIMEOUT),
        (_stored("refusal", error="503"), tx.HARNESS),
        (
            {**_stored("genuine"), "graders": [{"name": "g1", "passed": True, "weight": 1}]},
            tx.GRADER_ERROR,
        ),
        ("not a run", tx.GRADER_ERROR),
    ],
)
def test_agent_run_class(record: Any, expected: str) -> None:
    assert tx.agent_run_class(record, {"g1"}) == expected


def test_a_refusal_is_neither_a_pass_nor_a_fail() -> None:
    runs = [_stored("genuine"), _stored("genuine"), _stored("refusal", {"g1": False})]
    stats = tx.agent_arm_stats(runs, {"g1"})
    assert (stats["scored"], stats["passes"], stats["refused"]) == (2, 2, 1)
    assert stats["inconclusive"] is True
    assert stats["attempted"] == 3 and stats["unscored"] == 0


def test_counts_are_reported_separately() -> None:
    runs = [
        _stored("genuine"),
        _stored("genuine", {"g1": False}),
        _stored("refusal"),
        _stored(None),
        _stored("genuine", error="rate limit"),
        _stored("genuine", aborted=True),
    ]
    stats = tx.agent_arm_stats(runs, {"g1"})
    got = {k: stats[k] for k in ("attempted", "eligible", "refused", "unknown", "unscored")}
    assert got == {"attempted": 6, "eligible": 2, "refused": 1, "unknown": 1, "unscored": 2}
    assert stats["passes"] == 1 and stats["inconclusive"] is True and stats["explicit"] is True


def test_all_genuine_is_conclusive() -> None:
    stats = tx.agent_arm_stats([_stored("genuine")] * 3, {"g1"})
    assert stats["inconclusive"] is False and (stats["passes"], stats["scored"]) == (3, 3)


def test_annotate_reads_the_local_trace(tmp_path: Path) -> None:
    refusal = write_trace(tmp_path / "r.jsonl", model=None, tools=0, text="I can't help with that")
    worked = write_trace(tmp_path / "w.jsonl", model=None, tools=2, text="Done.")
    res = result([case("c", [run({"g1": False}, trace=refusal), run({"g1": True}, trace=worked)])])
    tx.annotate_classes(res)
    stored = [r[KEY] for r in res["cases"][0]["arms"]["with"]]
    assert stored == [tx.REFUSAL, tx.GENUINE]


@pytest.mark.parametrize("trace", [None, "missing.jsonl"])
def test_annotate_stores_unknown_without_a_trace(tmp_path: Path, trace: str | None) -> None:
    path = None if trace is None else str(tmp_path / trace)
    worked = run({"g1": True}, trace=path)
    aborted = run({"g1": True}, trace=path, aborted=True)
    res = result([case("c", [worked, aborted])])
    tx.annotate_classes(res)
    stored = [r[KEY] for r in res["cases"][0]["arms"]["with"]]
    assert stored == [tx.UNKNOWN, tx.TIMEOUT]
    stats = tx.agent_arm_stats(res["cases"][0]["arms"]["with"], {"g1"})
    assert stats["unknown"] == 1 and stats["inconclusive"] is True


@pytest.mark.parametrize(
    ("classes", "findings"),
    [
        (["genuine", "refusal", "unknown", "timeout"], 0),
        (["genuine", None], 1),
        (["genuine", "bogus", 3], 2),
    ],
)
def test_agent_class_findings_alone(classes: list[object], findings: int) -> None:
    receipt = importlib.import_module("_skillopt_evidence_receipt")
    res = result([case("c", [_stored(c) for c in classes])])
    got = receipt.agent_class_findings(res)
    assert len(got) == (1 if findings else 0)
    if findings:
        assert got[0].startswith(f"{findings} of {len(classes)} agent runs lack")


def test_the_skill_path_ignores_stored_classes(tmp_path: Path) -> None:
    refusal = write_trace(tmp_path / "t.jsonl", model=None, tools=0, text="I can't help with that")
    runs = [run({"g1": True}), _stored("refusal", {"g1": True}), run({"g1": False}, trace=refusal)]
    skill = tr.case_fractions(result([case("c", runs)]))["c"]
    assert (skill["scored"], skill["passes"]) == (3, 2)
    assert "inconclusive" not in skill
    assert set(tx.summarize({"c": skill})) == set(tx.CLASSES)


def test_trust_agent_mode_uses_stored_classes() -> None:
    runs = [_stored("genuine"), _stored("refusal", {"g1": False}), _stored(None)]
    agent = tr.case_fractions(result([case("c", runs)]), agent=True)["c"]
    assert (agent["scored"], agent["passes"], agent["fraction"]) == (1, 1, 1.0)
    assert agent["inconclusive"] is True
    assert tx.summarize({"c": agent})[tx.UNKNOWN] == 1


def _sample(classes: dict[str, str]) -> dict[str, Any]:
    return result([case(c, [_stored(cls)] * 3) for c, cls in classes.items()])


def test_agent_floor_refuses_an_inconclusive_case() -> None:
    gated = ["c1", "c2", "c3"]
    clean = _sample(dict.fromkeys(gated, "genuine"))
    held = _sample({"c1": "genuine", "c2": "refusal", "c3": "genuine"})
    a, b = (tr.case_fractions(s, agent=True) for s in (clean, held))
    report = tr.agent_floor(a, b, gated, gated)
    assert report["valid"] is False and report["inconclusive"] == ["c2"]
    ok = tr.agent_floor(a, tr.case_fractions(clean, agent=True), gated, gated)
    assert ok["valid"] is True


def _write(path: Path, value: object) -> str:
    path.write_text(json.dumps(value), encoding="utf-8")
    return str(path)


def test_cli_floor_and_taxonomy_agent_flags(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gated = ["c1", "c2", "c3"]
    a = _write(tmp_path / "a.json", _sample(dict.fromkeys(gated, "genuine")))
    b = _write(tmp_path / "b.json", _sample({"c1": "genuine", "c2": "genuine", "c3": "unknownish"}))
    g = _write(tmp_path / "gated.json", {"gated": gated})
    m = _write(tmp_path / "m.json", {"splits": {"sel": gated}})
    floor = ["trust", "floor", "--sample-a", a, "--sample-b", b, "--manifest", m, "--gated", g]
    assert skillopt.main([*floor, "--agent"]) == 1
    assert "inconclusive" in capsys.readouterr().out
    assert skillopt.main(floor) == 0
    capsys.readouterr()
    assert skillopt.main(["taxonomy", "--result", b, "--agent"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["cases"]["c3"]["unknown"] == 3 and report["cases"]["c3"]["inconclusive"] is True
    assert report["classes"]["unknown"] == 3


@pytest.mark.parametrize("record", [True, False])
def test_store_records_classes_only_on_request(tmp_path: Path, record: bool) -> None:
    trace = write_trace(tmp_path / "t.jsonl", model=None, tools=1, text="Done.")
    outcome = SimpleNamespace(
        result=result([case("c", [run({"g1": True}, trace=trace)])]), partial=False
    )
    args = SimpleNamespace(work_dir=str(tmp_path), record_classes=record)
    stored = pcli._store_aggregate(args, outcome, tmp_path, None)
    runs = json.loads(stored.read_text(encoding="utf-8"))["cases"][0]["arms"]["with"]
    assert runs[0].get(KEY) == (tx.GENUINE if record else None)
    assert runs[0]["tracePath"] == "t.jsonl"
