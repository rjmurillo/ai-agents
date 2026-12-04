"""`--case-prefix`: plugin eval commands key cases by the manifest id, as the evidence gate does.

The host names each case `<name>.<id>` from its `prompt.md` frontmatter. The manifest and the
repository evidence gate use the case directory id. Without the flag no case pairs.
"""

from __future__ import annotations

import importlib
import json
from typing import TYPE_CHECKING, Any

import _skillopt_gates as g
import _skillopt_taxonomy as tx
import _skillopt_trust as tr
import pytest
import skillopt
from plugin_eval_helpers import case, mixed_runs, passing_runs, result, run

from tests.validation.skill_rewrite_helpers import cases_mod

if TYPE_CHECKING:
    from pathlib import Path

Json = Any
GATED = ["c1", "c2", "c3"]
# The module loader, read the way the removed in-function test read it.
load_aggregate = importlib.import_module("_skillopt_plugin_cli")._load_aggregate
HINT = "pass --case-prefix <name>"


def _same(got: Json, want: Json) -> None:
    """Fail unless `got` equals `want` and has the same type."""
    if got != want or got.__class__ is not want.__class__:
        pytest.fail(f"got {got!r}, want {want!r}")


def _write(path: Path, value: Json) -> str:
    path.write_text(json.dumps(value), encoding="utf-8")
    return str(path)


def _stored(cls: str) -> dict[str, Any]:
    out = run({"g1": True})
    out[tx.CLASS_KEY] = cls
    return out


def _host_named(classes: dict[str, str], agent: str = "qa") -> dict[str, Any]:
    """Build an aggregate whose case names carry the host `<agent>.` prefix, as a real run does.

    Returns:
        The aggregate, three stored runs per case.
    """
    return result(
        [case(f"{agent}.{c}", [_stored(cls)] * 3) for c, cls in classes.items()], partial=False
    )


def _clean() -> dict[str, Any]:
    return _host_named({"c1": "genuine", "c2": "genuine", "c3": "genuine"})


def test_trust_and_gate_key_agent_cases_by_the_same_tree_id(tmp_path: Path) -> None:
    """Conformance: the prefix rule gives trust the case ids and counts the evidence gate uses."""
    case_stats = importlib.import_module("skill_rewrite_case_stats")
    tree = cases_mod.CaseTree(
        files={c: {"prompt.md": "x"} for c in GATED},
        graders={c: [cases_mod.Grader("g1", "regex", None)] for c in GATED},
    )
    held = _host_named({"c1": "genuine", "c2": "refusal", "c3": "genuine"})
    gate, problems = case_stats.aggregate_stats(held, "qa", tree, agent=True)
    mine = tr.case_fractions(load_aggregate(_write(tmp_path / "h.json", held), "qa"), agent=True)
    _same(sorted(mine), sorted(gate))
    for c in GATED:
        _same((mine[c]["passes"], mine[c]["eligible"]), (gate[c].passes, gate[c].runs))
    _same(any("c2" in p for p in problems), want=True)
    _same([c for c in GATED if mine[c]["inconclusive"]], ["c2"])


def test_floor_pairs_only_with_the_prefix(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clean = _write(tmp_path / "clean.json", _clean())
    held = _write(
        tmp_path / "held.json", _host_named({"c1": "genuine", "c2": "refusal", "c3": "genuine"})
    )
    g_path = _write(tmp_path / "gated.json", {"gated": GATED})
    m = _write(tmp_path / "m.json", {"splits": {"sel": GATED}})
    floor = ["trust", "floor", "--sample-a", clean, "--manifest", m, "--gated", g_path, "--agent"]
    _same(skillopt.main([*floor, "--sample-b", clean, "--case-prefix", "qa"]), 0)
    out = capsys.readouterr()
    _same((json.loads(out.out)["pairs"], HINT in out.err), (3, False))
    _same(skillopt.main([*floor, "--sample-b", held, "--case-prefix", "qa"]), 1)
    _same(json.loads(capsys.readouterr().out)["inconclusive"], ["c2"])
    for extra in ([], ["--case-prefix", "security"]):
        _same(skillopt.main([*floor, "--sample-b", clean, *extra]), 1)
        out = capsys.readouterr()
        _same((json.loads(out.out)["pairs"], HINT in out.err), (0, True))


def test_plugin_gate_scores_host_named_cases_with_the_prefix(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    train, sel = ["t1"], ["s1", "s2", "s3"]
    ids = [*train, *sel]
    manifest = _write(
        tmp_path / "split.json",
        {
            "splits": {"train": train, "sel": sel},
            "seed": "1",
            "sel_ratio": 0.5,
            "split_fingerprint": g.split_fingerprint(ids, seed="1", sel_ratio=0.5),
            "corpus_sha256": "c" * 64,
            "tasks": {c: {"gated": True} for c in ids},
        },
    )

    def aggregate(flip: str | None) -> dict[str, Any]:
        cases = [case(f"qa.{c}", mixed_runs(0, 3) if c == flip else passing_runs(3)) for c in ids]
        return {**result(cases), g.CORPUS_KEY: "c" * 64}

    base = _write(tmp_path / "base.json", aggregate(None))
    flipped = _write(tmp_path / "flip.json", aggregate("s1"))
    common = ["plugin-gate", "--manifest", manifest, "--baseline", base, "--mode", "regress"]
    _same(skillopt.main([*common, "--candidate", base, "--case-prefix", "qa"]), 0)
    _same(json.loads(capsys.readouterr().out)["accepted"], want=True)
    _same(skillopt.main([*common, "--candidate", flipped, "--case-prefix", "qa"]), 1)
    capsys.readouterr()
    _same(skillopt.main([*common, "--candidate", base]), 1)
    out = capsys.readouterr()
    _same((json.loads(out.out)["accepted"], HINT in out.err), (False, True))


def test_traces_and_taxonomy_use_the_manifest_id(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    agg = _write(tmp_path / "a.json", _clean())
    m = _write(tmp_path / "m.json", {"splits": {"train": GATED, "sel": []}})
    traces = ["traces", "--result", agg, "--manifest", m, "--split", "train"]
    _same(skillopt.main(traces), 0)
    _same(json.loads(capsys.readouterr().out)["traces"], [])
    _same(skillopt.main([*traces, "--case-prefix", "qa"]), 0)
    rows = json.loads(capsys.readouterr().out)["traces"]
    _same(sorted({r["case"] for r in rows}), GATED)
    _same(skillopt.main(["taxonomy", "--result", agg, "--agent", "--case-prefix", "qa"]), 0)
    _same(sorted(json.loads(capsys.readouterr().out)["cases"]), GATED)


def test_prefix_strips_only_a_leading_name_and_dot(tmp_path: Path) -> None:
    agg = result(
        [case(n, passing_runs(1)) for n in ("qa.c1", "qa-c2", "c3", "xqa.c4")]
        + [{**case("c5", passing_runs(1)), "name": 5}]
    )
    names = [c["name"] for c in load_aggregate(_write(tmp_path / "a.json", agg), "qa")["cases"]]
    _same(names, ["c1", "qa-c2", "c3", "xqa.c4", 5])
    unprefixed = load_aggregate(_write(tmp_path / "b.json", agg))["cases"]
    _same(unprefixed[0]["name"], "qa.c1")
