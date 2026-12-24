"""Pin Richard's 2026-12-23 worker model routing on every factory surface that states it.

The dispatcher section owns the rule. The router rows and the standing ruling
repeat the picks, so these tests fail when one of them changes alone.
"""

from __future__ import annotations

from pathlib import Path
from typing import TypedDict, cast

import pytest
import yaml

from tests.lib.expectations import expect, expect_equal

FACTORY = Path(__file__).resolve().parents[2] / ".project-toolkit" / "factory"
DISPATCHER = "dispatcher/dispatcher.md"
HEADING = "## Worker model routing"
ANCHOR = "#worker-model-routing"
DEFAULT_PICK = "claudeAgent / claude-opus-5-6 / effort high"
HARDER_PICK = "codex / gpt-6.2-sol / reasoningEffort high"
EFFORT_OPTION = {"claudeAgent": "effort", "codex": "reasoningEffort"}


class _Route(TypedDict):
    provider_instance_id: str
    model: str
    harness_model_ids: dict[str, str]
    effort: str


def _read(relative: str) -> str:
    """Read a factory file with its whitespace collapsed, so a rewrap keeps a phrase.

    Returns:
        The file text with every run of whitespace replaced by one space.
    """
    return " ".join((FACTORY / relative).read_text(encoding="utf-8").split())


def _section() -> str:
    text = (FACTORY / DISPATCHER).read_text(encoding="utf-8")
    expect_equal(text.count(f"{HEADING}\n"), 1)
    return " ".join(text.split(f"{HEADING}\n")[1].split("\n## ")[0].split())


@pytest.mark.parametrize(
    ("row", "pick"), [("worker", DEFAULT_PICK), ("worker_harder", HARDER_PICK)]
)
def test_router_row_matches_the_ruling(row: str, pick: str) -> None:
    raw = (FACTORY / "router/router.yaml").read_text(encoding="utf-8")
    route = cast("dict[str, dict[str, _Route]]", yaml.safe_load(raw))["routes"][row]
    instance = route["provider_instance_id"]
    stated = f"{instance} / {route['model']} / {EFFORT_OPTION[instance]} {route['effort']}"
    expect_equal(stated, pick)
    expect_equal(route["harness_model_ids"]["t3"], route["model"])


def test_only_the_harder_row_names_the_sol_loop() -> None:
    raw = (FACTORY / "router/router.yaml").read_text(encoding="utf-8")
    routes = cast("dict[str, dict[str, dict[str, str]]]", yaml.safe_load(raw))["routes"]
    loops = {name: row["working_loop"] for name, row in routes.items() if "working_loop" in row}
    expect_equal(loops, {"worker_harder": "sol-loop"})


def test_dispatcher_maps_each_class_to_its_pick() -> None:
    section = _section()
    expect(f"| Default | `{DEFAULT_PICK}` |" in section, "the default pick changed")
    expect(f"| Harder | `{HARDER_PICK}` |" in section, "the harder pick changed")


@pytest.mark.parametrize(
    "phrase",
    [
        "The issue carries `priority:P0` or `priority:P1`.",
        "It is a repeat attempt after a stall or a failed run.",
        "It is a takeover or modernize pickup of an existing PR.",
        "names the `sol-loop` skill as the working loop",
        "configure the idle thread to its class pick",
        "supersedes his 2026-12-19 switch",
    ],
)
def test_dispatcher_states_the_ruling(phrase: str) -> None:
    expect(phrase in _section(), f"the routing section lost: {phrase}")


def test_nudge_keeps_the_quota_route_saved_at_launch() -> None:
    section = _section()
    expect("Save it as `quota_route`" in section, "the launch does not save the route")
    expect("configure the thread to its saved `quota_route`" in section, "a nudge drops the route")
    runner = _read("dispatcher/README.md")
    expect(
        "with the returned thread ID and any `quota_route` in one state write" in runner,
        "the route is lost when the reservation clears",
    )


def test_standing_ruling_repeats_both_picks() -> None:
    ruling = _read("threads.md").split("### Worker model routing")[1].split("### ")[0]
    expect(f"The default worker pick is `{DEFAULT_PICK}`" in ruling, "wrong default pick")
    expect(f"Harder tasks take `{HARDER_PICK}`" in ruling, "wrong harder pick")


@pytest.mark.parametrize(
    "relative",
    [DISPATCHER, "dispatcher/README.md", "director.md", "threads.md", "router/ANALYSIS.md"],
)
def test_surface_links_the_routing_section(relative: str) -> None:
    expect(ANCHOR in _read(relative), f"{relative} does not link the routing section")
