"""Bind the SKILL.md contract for the capability scripts (mine, forms, drift, eval).

Companion to test_skill_md_contract.py, which owns the boundary-script contract.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

from tests.require_support import require as verify

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_skill_md_contract import SHIPPED_ROOTS, _skill_dir, _skill_md, locator_calls

BUNDLED_SCRIPTS = (
    "scripts/bootstrap_boundary.py",
    "scripts/bootstrap_mine.py",
    "scripts/bootstrap_forms.py",
    "scripts/bootstrap_drift.py",
    "scripts/bootstrap_eval.py",
    "scripts/bootstrap_replay.py",
)


def test_capability_eval_runs_between_context_optimizer_and_skillopt() -> None:
    text = _skill_md()
    heading = re.search(r"^### Phase 5: .*$", text, re.MULTILINE)
    assert heading is not None
    title = heading.group(0)
    assert title.index("context-optimizer") < title.index("capability eval")
    assert title.index("capability eval") < title.index("skillopt")


@pytest.mark.parametrize("script", tuple(Path(script).name for script in BUNDLED_SCRIPTS))
def test_every_bundled_script_is_documented_with_the_portable_root(script: str) -> None:
    assert script in {name for name, _ in locator_calls(_skill_md())}


def test_every_script_on_disk_is_bundled_and_documented() -> None:
    on_disk = {f"scripts/{p.name}" for p in (_skill_dir(".claude") / "scripts").glob("*.py")}
    text = _skill_md()

    helpers = {
        "scripts/__init__.py",
        "scripts/adr_commits.py",
        "scripts/adr_docs.py",
        # Listed as a helper until the skill step documents its locator (issue #7499).
        "scripts/bootstrap_adr.py",
        "scripts/adr_scan.py",
        "scripts/adr_locate.py",
        "scripts/adr_log.py",
        "scripts/adr_reason.py",
        "scripts/adr_shape.py",
        "scripts/adr_write.py",
        "scripts/bootstrap_friction.py",
        "scripts/bootstrap_sweep.py",
        "scripts/bootstrap_sweep_import.py",
        # The reply-friction audit is documented in references/reply-friction.md.
        "scripts/replies_audit.py",
        "scripts/replies_corpus.py",
        "scripts/replies_flags.py",
        "scripts/replies_prepare.py",
        "scripts/replies_sample.py",
        "scripts/replies_tally.py",
        "scripts/boundary_grants.py",
        "scripts/bootstrap_review.py",
        "scripts/review_clusters.py",
        "scripts/replay_aggregate.py",
        "scripts/replay_snapshot.py",
        "scripts/replay_mine.py",
        "scripts/replay_score.py",
        "scripts/replay_split.py",
    }
    assert on_disk == set(BUNDLED_SCRIPTS) | helpers
    assert "`bootstrap_friction.py`" in text
    assert "`bootstrap_sweep.py`" in text
    assert "`review_clusters.py`" in text
    assert "`bootstrap_review.py`" in text
    documented = {name for name, _ in locator_calls(text)}
    for rel in BUNDLED_SCRIPTS:
        assert rel.removeprefix("scripts/") in documented, rel


def test_replay_is_frozen_before_authoring_and_scored_before_optimization() -> None:
    text = _skill_md()
    discovery = text.split("### Phase 2:", 1)[1].split("### Phase 3:", 1)[0]
    verify(("bootstrap_replay.py", "mine") in locator_calls(discovery))
    verify("freeze" in discovery)
    verify("references/replay-eval.md" in discovery)
    verify("replay_eval" in text.split("### Phase 3:", 1)[1].split("### Phase 4:", 1)[0])
    verify("train_view.json" in text.split("### Phase 4:", 1)[1].split("### Phase 5:", 1)[0])
    evaluation = text.split("### Phase 5:", 1)[1].split("### Phase 6:", 1)[0]
    verify(evaluation.index("bootstrap_eval.py score") < evaluation.index("score --aggregate"))
    verify(evaluation.index("score --aggregate") < evaluation.index("3. Run `skillopt`"))
    scripts = text.split("## Scripts", 1)[1].split("## Limits", 1)[0]
    for helper in ("mine", "split", "snapshot", "score", "aggregate"):
        verify(f"`replay_{helper}.py`" in scripts)


def test_skill_md_defines_both_tool_forms_and_both_modes() -> None:
    text = _skill_md()

    for term in ("**scaffold**", "**instrument**", "`workflow` (default)", "`knowledge`"):
        assert term in text, term


REPORT_REFERENCE = "references/review-and-report.md"
CHECKLIST_ITEMS = 11
SECTION_ANCHORS = (
    ("## Process", "process-flow"),
    ("### Phase 2:", "anti-patterns"),
    ("### Phase 6:", "verification-checklist"),
    ("### Phase 6:", "bootstrap-report"),
    ("## Limits", "skill-limits"),
    ("## Anti-Patterns", "anti-patterns"),
    ("## Extension Points", "extension-points"),
    ("## Verification", "verification-checklist"),
)
DELIVERY_RULES = (
    "Route each failed item as that section says",
    "Never deliver a run with a failed item as accepted",
    "`NOT RUN` and `not accepted` in the Limits row",
)
CHECKLIST_ROUTES = (
    "fix the draft",
    "Rerun nothing",
    "never takes this route",
    "rerun every later phase through Phase 6",
    "Keep the Phase 1 boundary snapshot",
    "deliver the run as not accepted",
    "unless the user set a budget and the run reached it",
    "Quote that budget and say where the run reached it",
    "report's Limits row",
)


def _section(text: str, heading: str) -> str:
    # The text under heading, up to the next heading of the same or a higher level.
    depth = len(heading.split(" ", 1)[0])
    body = text.split(f"\n{heading}", 1)[1]
    return re.split(rf"\n#{{1,{depth}}} ", body, maxsplit=1)[0]


@pytest.mark.parametrize("root", SHIPPED_ROOTS)
def test_skill_md_points_at_each_report_reference_section(root: str) -> None:
    text = _skill_md(root)
    for heading, anchor in SECTION_ANCHORS:
        verify(f"({REPORT_REFERENCE}#{anchor})" in _section(text, heading), f"{root}: {heading}")
    verify("Limits row" in _section(text, "### Phase 2:"), f"{root}: Phase 2 fallback")


@pytest.mark.parametrize("root", SHIPPED_ROOTS)
def test_delivery_requires_the_verification_checklist(root: str) -> None:
    delivery = _section(_skill_md(root), "### Phase 6:")
    link = f"({REPORT_REFERENCE}#verification-checklist)"
    verify(delivery.index(link) < delivery.index("Deliver the report"), f"{root}: order")
    for rule in DELIVERY_RULES:
        verify(rule in delivery, f"{root}: {rule}")
    reference = (_skill_dir(root) / REPORT_REFERENCE).read_text(encoding="utf-8")
    checklist = _section(reference, "## Verification checklist")
    verify(checklist.count("- [ ]") >= CHECKLIST_ITEMS, f"{root}: checklist items")
    for route in CHECKLIST_ROUTES:
        verify(route in checklist, f"{root}: {route}")


REFERENCE_ROOTS = (*SHIPPED_ROOTS, "src/cursor", "src/muse", "src/hermes/project-toolkit-authoring")


@pytest.mark.parametrize("root", REFERENCE_ROOTS)
def test_capability_eval_reference_points_at_the_optimization_order(root: str) -> None:
    gates = (_skill_dir(root) / "references/authoring-and-gates.md").read_text(encoding="utf-8")
    link = "(review-and-report.md#context-optimizer-then-skillopt)"
    capability = _section(gates, "## Capability eval")
    verify(link in capability, f"{root}: Phase 5 order link")
    verify("ran before this eval (Phase 5 step 1)" in capability, f"{root}: optimizer ran first")
    verify("[past-bug replay](#past-bug-replay)" in capability, f"{root}: replay before skillopt")
    report = (_skill_dir(root) / REPORT_REFERENCE).read_text(encoding="utf-8")
    verify("\n## context-optimizer then skillopt\n" in report, f"{root}: order section")
