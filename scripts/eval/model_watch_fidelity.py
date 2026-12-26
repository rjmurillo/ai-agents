#!/usr/bin/env python3
"""Say whether a new model behaves like the model it would replace (issue #8535).

The corpora of `model_watch.py` score answers. This line covers the rest of the
behavior: error rates, output size, and tool mix. The baseline comes from the
Forge (`.project-toolkit/factory/forge/README.md`). The registry's `fidelity`
list names the model that is the baseline for each family, and the date `at` of
that baseline. The date of the pass applies when it is earlier or `at` is absent.

The line informs the reader of the report. It never fails a corpus row. The two
models did not do the same tasks, so a difference is a lead and not a verdict.

Stdlib only: this runs under a bare `python3` in CI.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.forge.measure import grade
from scripts.forge.schema import ForgeError, NotGradeableError, Subject, check_date
from scripts.forge.store import DEFAULT_STORE, Forge

if TYPE_CHECKING:
    from model_watch_registry import Registry

    from scripts.forge.schema import Check, Profile


def _drift(check: Check) -> str:
    if check["left"] is None:
        return f"{check['name']} {check['right']} (limit: {check['limit']})"
    return f"{check['name']} {check['left']} -> {check['right']} (limit: {check['limit']})"


def _baseline_of(registry: Registry, model: str, at: str) -> tuple[Subject, str] | None:
    rules = cast("list[dict[str, str]]", registry.raw.get("fidelity") or [])
    try:
        rule = next((r for r in rules if re.fullmatch(r["model_pattern"], model, re.ASCII)), None)
        if rule is None:
            return None
        # A fixed date keeps the baseline when the use of its model falls after a switch.
        until = min(at, check_date(rule["at"])) if "at" in rule else at
        return Subject.parse("model", rule["model"], rule["effort"]), until
    except (KeyError, TypeError, re.error) as exc:
        message = f"the registry's fidelity list is unreadable: {exc!r}"
        raise ForgeError(message) from exc


def _compare(baseline: Profile, model: str, at: str, store: Forge) -> str:
    reference = Subject(baseline["kind"], baseline["name"], baseline["effort"])
    subject = Subject.parse("model", model, reference.effort)
    name = f"{reference.slug} ({baseline['version']})"
    version = store.latest(subject, at)
    if version is None:
        return (
            f"not graded against {name}: the Forge has no profile of {subject.slug} yet. "
            f"After the next Forge build, run model_watch.py check --model {model}"
        )
    same, checks = grade(baseline, store.load(subject, version))
    if same:
        return f"{subject.slug} ({version}) stays inside the limits of {name}"
    failed = "; ".join(_drift(check) for check in checks if check["status"] == "fail")
    return f"{subject.slug} ({version}) differs from {name}: {failed or 'too few metrics'}"


def fidelity_line(
    registry: Registry, model: str, at: str, store: Forge | None = None
) -> str | None:
    """Grade the recorded behavior of `model` against its family's baseline.

    Returns:
        One line for the report, or None when no rule covers the model or the
        model is the baseline itself.
    """
    try:
        rule = _baseline_of(registry, model, at)
        if rule is None or rule[0].name == model:
            return None
        store = store or Forge(DEFAULT_STORE)
        return _compare(store.baseline(*rule), model, at, store)
    except NotGradeableError as exc:
        return f"not graded: {exc}"
    except ForgeError as exc:
        return f"unavailable: {exc}"
