"""Build profile versions from tallies and hub answers."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import yaml

from scripts.forge.hub import POPULATION as HUB_POPULATION
from scripts.forge.labels import session_ref
from scripts.forge.measure import compare, halves, holds, measure
from scripts.forge.schema import (
    SCHEMA_VERSION,
    Check,
    ForgeError,
    Metrics,
    Profile,
    Source,
    Subject,
    Window,
)
from scripts.forge.store import digest_of
from scripts.forge.transcripts import observed_models, top_subjects

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from scripts.forge.hub import HubAnswers
    from scripts.forge.measure import SessionTally
    from scripts.forge.transcripts import Tallies

TRANSCRIPT_POPULATION = "Claude Code sessions of this repository on the build host"
HINDSIGHT: Source = {
    "status": "not_used",
    "reason": (
        "Its session documents are uploads of these same transcripts, under the same session "
        "ids. Counting them would count each session twice."
    ),
}
# Why a field has no number, in every profile.
NO_USD = "no store records a dollar charge (router/GAPS.md, dollar cost row)"
NO_MERGE = "no store binds a session to a merged head (router/GAPS.md, PR outcome row)"
NOT_IN_HUB = "the hub request view records no tool call and no pull request"
NOT_IN_TRANSCRIPTS = "transcripts do not record failed upstream requests as a rate"
ONE_MODEL = "every hub request of a pick has the model of the pick"
NOT_SEEN = "no record of the window holds one"
WHY_MISSING = {
    "hub": {
        "models": ONE_MODEL,
        "tool_calls": NOT_IN_HUB,
        "tool_error_rate": NOT_IN_HUB,
        "tool_share": NOT_IN_HUB,
        "failure_modes": NOT_IN_HUB,
        "pr_session_rate": NOT_IN_HUB,
    },
    "transcripts": {"request_error_rate": NOT_IN_TRANSCRIPTS},
}


def current_picks(router: Path) -> list[Subject]:
    """The distinct model picks of the factory router.

    Returns:
        One subject per provider model and effort, in route order.

    Raises:
        ForgeError: The router file has no usable routes.
    """
    try:
        data = yaml.safe_load(router.read_text(encoding="utf-8"))
        routes = cast("dict[str, dict[str, str]]", data["routes"])
        picks = [Subject.parse("model", r["model"], r["effort"]) for r in routes.values()]
    except (OSError, yaml.YAMLError, KeyError, TypeError, AttributeError) as exc:
        message = f"router picks unreadable: {exc}"
        raise ForgeError(message) from exc
    return list(dict.fromkeys(picks))


def _unavailable(metrics: Metrics, source: str) -> dict[str, str]:
    known = WHY_MISSING[source]
    missing = {name: known.get(name, NOT_SEEN) for name, value in metrics.items() if value is None}
    return missing | {"usd": NO_USD, "verified_merge_rate": NO_MERGE}


def _profile(
    subject: Subject,
    window: Window,
    metrics: Metrics,
    stability: list[Check],
    sources: dict[str, Source],
) -> Profile:
    source = graded_source(subject)
    profile = Profile(
        schema_version=SCHEMA_VERSION,
        kind=subject.kind,
        name=subject.name,
        effort=subject.effort,
        version=window.version,
        window={"start": window.start, "end": window.end},
        graded_source=source,
        metrics=metrics,
        unavailable=_unavailable(metrics, source),
        stability=stability,
        gradeable=holds(stability),
        sources=sources,
        digest="",
    )
    profile["digest"] = digest_of(profile)
    return profile


def _hub_source(subject: Subject, window: Window, hub: HubAnswers) -> Source:
    if subject.kind != "model":
        return {"status": "not_used", "reason": "a hub request names no skill or agent"}
    if subject.slug not in hub:
        return {"status": "not_queried", "reason": "the hub query covers router picks only"}
    answer = hub[subject.slug]
    if answer is None:
        return {"status": "empty", "reason": "no request in the window"}
    # These three values select the raw rows, so they are the link back to them.
    query = {"view": "hub.requests_meta", "pick": subject.slug, "window": window.version}
    return {
        "status": "present",
        "population": HUB_POPULATION,
        "query": query,
        "metrics": answer["whole"],
    }


def graded_source(subject: Subject) -> str:
    """The one store a subject is graded from, in every version.

    Two versions compare only when they come from the same store, so the choice
    follows from the subject and never from what a window happens to hold. The
    transcripts are Claude Code's own, so a model of another provider has its
    full record in the hub alone.

    Returns:
        ``transcripts`` or ``hub``.
    """
    other_provider = subject.kind == "model" and not subject.name.startswith("claude-")
    return "hub" if other_provider else "transcripts"


def build_profile(
    subject: Subject,
    window: Window,
    tallies: Sequence[SessionTally],
    hub: HubAnswers,
) -> Profile | None:
    """Build one version from the graded store of the subject.

    Returns:
        The profile, or None when that store did not see the subject.
    """
    sources: dict[str, Source] = {"hub": _hub_source(subject, window, hub), "hindsight": HINDSIGHT}
    if graded_source(subject) == "hub":
        answer = hub.get(subject.slug)
        if not answer:
            return None
        reason = "they hold only the runs of this model inside Claude Code"
        sources["transcripts"] = {"status": "not_used", "reason": reason}
        stability = compare(answer["first"], answer["second"])
        return _profile(subject, window, answer["whole"], stability, sources)
    if not tallies:
        return None
    first, second = halves(tallies)
    sources["transcripts"] = {
        "status": "present",
        "population": TRANSCRIPT_POPULATION,
        "session_refs": sorted(session_ref(t["session"]) for t in tallies),
    }
    stability = compare(measure(first), measure(second))
    return _profile(subject, window, measure(tallies), stability, sources)


def catalog(plugin: Path) -> dict[str, set[str]]:
    """The skill and agent names this repository ships.

    Returns:
        Kind to names.
    """
    return {
        "skill": {path.parent.name for path in (plugin / "skills").glob("*/SKILL.md")},
        "agent": {path.stem for path in (plugin / "agents").glob("*.md")},
    }


def select_subjects(
    picks: Sequence[Subject], tallies: Tallies, names: Mapping[str, set[str]], limit: int
) -> list[Subject]:
    """The router picks, the other models in use, and the busiest skills and agents.

    Returns:
        Each subject once.
    """
    subjects = [
        *picks,
        *observed_models(tallies),
        *top_subjects(tallies, "skill", names["skill"], limit),
        *top_subjects(tallies, "agent", names["agent"], limit),
    ]
    return list(dict.fromkeys(subjects))


def build_all(
    window: Window, subjects: Sequence[Subject], tallies: Tallies, hub: HubAnswers
) -> list[Profile]:
    """Build one version of each subject.

    Returns:
        One profile per subject that its graded store saw in the window.
    """
    built = []
    for subject in subjects:
        sessions = list(tallies[subject].values()) if subject in tallies else []
        built.append(build_profile(subject, window, sessions, hub))
    return [profile for profile in built if profile is not None]
