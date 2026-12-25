"""Pin Richard's 2026-12-25 worker model routing on every factory surface that states it.

Workers start on Anthropic and OpenAI is the fallback (issue #8514).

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
HARDER_PICK = "claudeAgent / claude-opus-5-6 / effort high"
FALLBACK_PICK = "codex / gpt-6.2-sol / reasoningEffort high"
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
    ("row", "pick"),
    [
        ("worker", DEFAULT_PICK),
        ("worker_harder", HARDER_PICK),
        ("worker_fallback", FALLBACK_PICK),
    ],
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
    expect(f"| OpenAI fallback | `{FALLBACK_PICK}` |" in section, "the fallback pick changed")


@pytest.mark.parametrize(
    "phrase",
    [
        "The issue carries `priority:P0` or `priority:P1`.",
        "It is a repeat attempt after a stall or a failed run.",
        "It is a takeover or modernize pickup of an existing PR.",
        "names the `sol-loop` skill as the working loop",
        "configure the idle thread to its [saved route](#saved-routes)",
        "repeat steps 2 and 3 in the next cycle that permits a nudge",
        "workers start on Anthropic, and OpenAI is the fallback",
        "supersedes his ruling from earlier that day",
        "It is a worker run that failed to start, or that ended on a provider error",
        "The fallback pick is always on the other provider",
        "For a route on Anthropic, it is the OpenAI fallback row above.",
        "For a route on OpenAI, it is the worker's class pick.",
        "A provider failure is a route switch, never a park.",
        "[quota outage mode](../protocol.md#quota-outage-mode) keeps precedence",
        "It does not make the task harder",
        "does not spend the stall nudge",
        "Switch a worker at most once",
        "This nudge replaces the never-started retry, so send only one of them.",
        "The worker in the active train slot gets no switch nudge.",
        "Send no grant in a cycle where that call fails, and repeat step 2",
        "Alternate the canary by cycle, so that either provider can end the outage",
        "First, the saved route without `fallback_route`.",
        "Next, the fallback pick for the route of the first canary. If this canary starts, save",
        "recovery nudge to a worker with a pending switch is that switch nudge.",
    ],
)
def test_dispatcher_states_the_ruling(phrase: str) -> None:
    expect(phrase in _section(), f"the routing section lost: {phrase}")


def test_nudge_keeps_the_quota_route_saved_at_launch() -> None:
    section = _section()
    expect("Save it as `quota_route`" in section, "the launch does not save the route")
    runner = _read("dispatcher/README.md")
    expect(
        "with the returned thread ID and any `quota_route` in one state write" in runner,
        "the route is lost when the reservation clears",
    )


def test_fallback_survives_the_next_nudge() -> None:
    section = _section()
    expect("Save the switch as `fallback_route`" in section, "the switch is not saved")
    expect(
        "saved `fallback_route` first, then its `quota_route`, then its class pick" in section,
        "a nudge can undo the switch",
    )
    step = _read(DISPATCHER).split(HEADING)[0]
    expect(
        "or ended on a provider error, and no fallback run of that worker started" in step,
        "step 2 skips it",
    )
    expect("inactive at the cycle after a stall nudge" in step, "a switch counts as a stall")
    expect("idle thread to its [saved route](#saved-routes) before" in step, "step 2 undoes it")
    expect("Leave a `pending_launch` unchanged" in section, "a switch can rewrite a launch")
    runner = _read("dispatcher/README.md")
    expect(
        "Any worker that takes the [OpenAI fallback](dispatcher.md#openai-fallback)" in runner,
        "the worker entry has no field for the switch",
    )
    expect("`quota_route` and `fallback_route` when recorded" in runner, "cutover drops the switch")


def test_every_surface_names_the_fallback() -> None:
    director = _read("director.md")
    expect(
        "`worker_fallback` row after an Anthropic provider failure" in director,
        "the director does not read the fallback row",
    )
    expect("Except for a fallback switch, if the table" in director, "the director defers a switch")
    analysis = _read("router/ANALYSIS.md")
    expect("| worker | `claude-opus-5-6` at high effort" in analysis, "wrong analysis default")
    expect("| worker_harder | The same route with the `sol-loop`" in analysis, "wrong harder row")
    expect(
        "| worker_fallback | `gpt-6.2-sol` at high effort after an Anthropic" in analysis,
        "wrong analysis fallback",
    )


def test_standing_ruling_repeats_every_pick() -> None:
    ruling = _read("threads.md").split("### Worker model routing")[1].split("### ")[0]
    expect(f"The default worker pick is `{DEFAULT_PICK}`" in ruling, "wrong default pick")
    expect(f"Harder tasks take `{HARDER_PICK}`" in ruling, "wrong harder pick")
    expect("with the `sol-loop` skill as the working loop" in ruling, "the sol-loop is lost")
    expect("When the Anthropic route fails" in ruling, "wrong route triggers the fallback")
    expect(f"switches to `{FALLBACK_PICK}`" in ruling, "wrong fallback pick")


@pytest.mark.parametrize(
    "stale",
    [
        "workers start on OpenAI",
        "Claude fallback",
        "#claude-fallback",
        "OpenAI-first",
        "OpenAI first",
        "when the OpenAI route fails",
        "after an OpenAI provider failure",
        "whose OpenAI run still fails",
    ],
)
def test_no_surface_states_the_reversed_rule(stale: str) -> None:
    surfaces = [*FACTORY.rglob("*.md"), *FACTORY.rglob("*.yaml")]
    expect(bool(surfaces), "no factory definitions were read")
    hits = [
        path.relative_to(FACTORY).as_posix()
        for path in surfaces
        if stale.lower() in " ".join(path.read_text(encoding="utf-8").split()).lower()
    ]
    expect_equal(hits, [])


@pytest.mark.parametrize(
    "relative",
    [DISPATCHER, "dispatcher/README.md", "director.md", "threads.md", "router/ANALYSIS.md"],
)
def test_surface_links_the_routing_section(relative: str) -> None:
    expect(ANCHOR in _read(relative), f"{relative} does not link the routing section")
