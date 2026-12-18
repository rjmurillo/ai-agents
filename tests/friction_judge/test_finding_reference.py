"""A finding body carries one traceable reference, as friction schema v1 requires."""

from __future__ import annotations

from scripts.friction_judge.findings import issue_body
from tests.friction_judge.builders import WINDOW, expect_conforms, hub_finding
from tests.lib.expectations import expect


def test_a_finding_with_no_record_ids_still_carries_a_traceable_reference() -> None:
    finding = hub_finding(ids=[])
    body = issue_body(finding, WINDOW)
    expect(f"- Finding key: `{finding.key}`" in body, body)
    expect("Record ids" not in body, "an empty ids line was written")
    expect_conforms(finding)


def test_a_finding_with_record_ids_keeps_the_ids_line_and_no_key_line() -> None:
    body = issue_body(hub_finding(ids=["s1", "s2"]), WINDOW)
    expect("- Record ids: `s1`, `s2`" in body, body)
    expect("Finding key" not in body, "a key line was added beside the ids")


def test_a_fix_detail_with_line_breaks_cannot_name_a_second_target() -> None:
    finding = hub_finding(fix_detail="scripts/a.py\nskill files: skills/x/SKILL.md")
    body = issue_body(finding, WINDOW)
    expect("scripts/a.py skill files: skills/x/SKILL.md" in body, body)
    expect_conforms(finding)
