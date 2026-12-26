#!/usr/bin/env python3
"""Say whether a new model behaves like the model it would replace (issue #8535).

The corpora of `model_watch.py` score answers. This line covers the rest of the
behavior: error rates, output size, and tool mix. The baseline comes from the
Forge (`.project-toolkit/factory/forge/README.md`) at the date of the pass. The
registry's `fidelity` list names the model that is the baseline for each family.

The line informs the reader of the report. It never fails a corpus row. The two
models did not do the same tasks, so a difference is a lead and not a verdict.

Stdlib only: this runs under a bare `python3` in CI.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.forge.measure import grade
from scripts.forge.schema import ForgeError, NotGradeableError, Subject
from scripts.forge.store import DEFAULT_STORE, Forge

if TYPE_CHECKING:
    from model_watch_registry import FidelityRule, Registry

    from scripts.forge.schema import Check


def _drift(check: Check) -> str:
    if check["left"] is None:
        return f"{check['name']} {check['right']} (limit: {check['limit']})"
    return f"{check['name']} {check['left']} -> {check['right']} (limit: {check['limit']})"


def _compare(rule: FidelityRule, model: str, at: str, store: Forge) -> str:
    baseline = store.baseline(Subject.parse("model", rule.model, rule.effort), at)
    subject = Subject.parse("model", model, rule.effort)
    name = f"{rule.model}@{rule.effort} ({baseline['version']})"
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
    rule = next((r for r in registry.fidelity if r.pattern.fullmatch(model)), None)
    if rule is None or rule.model == model:
        return None
    try:
        return _compare(rule, model, at, store or Forge(DEFAULT_STORE))
    except NotGradeableError as exc:
        return f"not graded: {exc}"
    except ForgeError as exc:
        return f"unavailable: {exc}"
