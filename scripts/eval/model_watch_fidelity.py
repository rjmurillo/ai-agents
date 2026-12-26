#!/usr/bin/env python3
"""Say whether a new model behaves like the model it would replace (issue #8535).

The corpora of `model_watch.py` score answers. This line covers the rest of the
behavior: error rates, output size, and tool mix. The baseline comes from the
Forge (`.project-toolkit/factory/forge/README.md`) at the date of the pass. The
registry's `fidelity` list names the model that is the baseline for each family.

The line informs the reader of the report. It never fails a corpus row.

Stdlib only: this runs under a bare `python3` in CI.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

from model_watch_registry import FidelityRule, Registry

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.forge.measure import grade  # noqa: E402
from scripts.forge.schema import ForgeError, Subject  # noqa: E402
from scripts.forge.store import DEFAULT_STORE, Forge  # noqa: E402

if TYPE_CHECKING:
    from scripts.forge.schema import Check


def _drift(check: Check) -> str:
    if check["left"] is None:
        return f"{check['name']} {check['right']} (limit: {check['limit']})"
    return f"{check['name']} {check['left']} -> {check['right']} (limit: {check['limit']})"


def _compare(rule: FidelityRule, model: str, at: str, store: Forge) -> str:
    baseline = store.baseline(Subject.parse("model", rule.model, rule.effort), at)
    subject = Subject.parse("model", model, rule.effort)
    name = f"{rule.model}@{rule.effort} ({baseline['version']})"
    versions = [v for v in store.versions(subject) if v.partition("_")[2] <= at]
    if not versions:
        return f"not graded against {name}: the Forge has no profile of {subject.slug} yet"
    same, checks = grade(baseline, store.load(subject, versions[-1]))
    if same:
        return f"{subject.slug} ({versions[-1]}) behaves like {name}"
    failed = "; ".join(_drift(check) for check in checks if check["status"] == "fail")
    return f"{subject.slug} ({versions[-1]}) differs from {name}: {failed or 'too few metrics'}"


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
    except ForgeError as exc:
        return f"unavailable: {exc}"
