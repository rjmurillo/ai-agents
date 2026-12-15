"""Result job checks for the host tier matrix gate.

The ``smoke-result`` job reports every leg. This module reports a result job that
does not run the reporter, that can hide a failure from it (``continue-on-error``
on the job or the step, an ``if:`` on the step, or a job ``if:`` that is not exactly
``always()`` or ``!cancelled()``), or whose env does not carry each leg's result. It
also holds the small step helpers that ``host_tier_matrix_legs.py`` shares.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from host_tier_matrix_expressions import unwrap_whole_value
from host_tier_matrix_inputs import PRESET_NAME, WORKFLOW, YamlValue

RESULT_JOB = "smoke-result"
_EXPECTED_RESULT = "success"
_PRESET_STEP = re.compile(
    r"(?<![\w.-])smoke_result\.py(?:[^\n]|\\\n)*?--preset[ =]+"
    + re.escape(PRESET_NAME)
    + r"(?![\w-])"
)
# A job with needs and no such if: is skipped when a need fails or is skipped. Any other
# expression can still skip the job, so the whole value must be one of these two.
_RUNS_AFTER_FAILURE = ("always()", "!cancelled()")


def unwrapped_condition(text: str) -> str | None:
    """Unwrap the whole-value ``${{ }}`` of ``text``, then collapse each whitespace run.

    The trust rule and ``bare_condition`` both read an ``if:`` value this way.

    Returns:
        The condition text with single spaces, or None when ``unwrap_whole_value`` is None.
    """
    match unwrap_whole_value(text):
        case None:
            return None
        case body:
            return " ".join(body.split())


def bare_condition(value: YamlValue) -> str:
    """Reduce an ``if:`` value to its expression text.

    Removes one whole-value ``${{ }}`` wrapper with ``unwrapped_condition``, so a value
    such as ``${{ a }} && ${{ b }}`` is not one wrapper. The value is not stripped before
    the wrapper test: the gate fails closed, so a value that mixes text or whitespace
    with an expression stays whole and never equals a plain condition.

    Returns:
        The expression text; empty when ``value`` is ``None``.
    """
    text = str(value or "")
    collapsed = unwrapped_condition(text)
    if collapsed is None:
        return " ".join(text.split())
    return collapsed


def steps(job: YamlValue) -> list[dict[str, YamlValue]]:
    match job:
        case {"steps": list() as found}:
            return [step for step in found if isinstance(step, dict)]
        case _:
            return []


def live_run(step: dict[str, YamlValue]) -> str:
    """Drop the full-line comments from a step's ``run`` text.

    Returns:
        The ``run`` text with each line that starts with ``#`` removed.
    """
    lines = str(step.get("run", "")).splitlines()
    return "\n".join(line for line in lines if not line.lstrip().startswith("#"))


def continues_on_error(node: YamlValue) -> bool:
    """Report a ``continue-on-error`` key set to anything but the literal false.

    Returns:
        True when the key is present and not the literal ``false``.
    """
    match node:
        case {"continue-on-error": False}:
            return False
        case {"continue-on-error": _}:
            return True
        case _:
            return False


def needs_list(job: YamlValue) -> list[str]:
    match job:
        case {"needs": str() as needs}:
            return [needs]
        case {"needs": list() as needs}:
            return [str(item) for item in needs]
        case _:
            return []


def _reporter_steps(job: YamlValue) -> list[dict[str, YamlValue]]:
    return [step for step in steps(job) if _PRESET_STEP.search(live_run(step))]


def _env_of(node: YamlValue) -> dict[str, YamlValue]:
    match node:
        case {"env": dict() as env}:
            return env
        case _:
            return {}


def _result_env(job: YamlValue) -> dict[str, str]:
    """Build the env the reporter step sees: job-level env overlaid with its own.

    A step never sees a sibling step's ``env``. With no reporter step, only the
    job-level env remains; ``result_job_violations`` reports the missing step.

    Returns:
        The env names mapped to their stripped string values.
    """
    reporter = next(iter(_reporter_steps(job)), {})
    merged = {**_env_of(job), **_env_of(reporter)}
    return {str(key): str(value).strip() for key, value in merged.items()}


def _env_entry_violations(
    leg: str, expected: str, env: dict[str, str], checks: dict[str, str]
) -> list[str]:
    names = [name for name, value in env.items() if value == expected]
    known = [name for name in names if name in checks]
    if not names:
        return [f"{WORKFLOW}: {RESULT_JOB!r} has no env entry set to {expected!r}"]
    if not known:
        return [
            (
                f"{WORKFLOW}: env entry {names[0]!r} for leg {leg!r} is not a check name "
                f"in PRESETS[{PRESET_NAME!r}]"
            )
        ]
    if any(checks[name] == _EXPECTED_RESULT for name in known):
        return []
    return [
        (
            f"{WORKFLOW}: check {known[0]!r} for leg {leg!r} in PRESETS[{PRESET_NAME!r}] "
            f"expects {checks[known[0]]!r}, not {_EXPECTED_RESULT!r}"
        )
    ]


def leg_result_violations(leg: str, result_job: YamlValue, checks: dict[str, str]) -> list[str]:
    """List why the result job does not gate on one leg.

    Returns:
        One message per violation; empty when the job needs the leg and checks its result.
    """
    in_needs = leg in needs_list(result_job)
    missing = (
        [] if in_needs else [f"{WORKFLOW}: leg {leg!r} is missing from needs of {RESULT_JOB!r}"]
    )
    expected = "${{ needs." + leg + ".result }}"
    return missing + _env_entry_violations(leg, expected, _result_env(result_job), checks)


def _reporter_step_violations(step: dict[str, YamlValue]) -> list[str]:
    where = f"{WORKFLOW}: {RESULT_JOB!r} reporter step"
    violations = [f"{where} has continue-on-error"] if continues_on_error(step) else []
    if "if" in step:
        violations.append(f"{where} must not have an if: key")
    return violations


def _job_hiding_violations(result_job: YamlValue) -> list[str]:
    where = f"{WORKFLOW}: {RESULT_JOB!r}"
    violations = (
        [f"{where} has job-level continue-on-error"] if continues_on_error(result_job) else []
    )
    condition = result_job.get("if") if isinstance(result_job, dict) else None
    if "".join(bare_condition(condition).split()) not in _RUNS_AFTER_FAILURE:
        violations.append(f"{where} if: must be exactly always() or !cancelled()")
    return violations


def result_job_violations(result_job: YamlValue) -> list[str]:
    """List why the result job could skip the reporter or hide its failure.

    Returns:
        One message per violation; empty when the job runs the reporter and reports its exit.
    """
    reporters = _reporter_steps(result_job)
    violations = _job_hiding_violations(result_job)
    if not reporters:
        violations.append(
            f"{WORKFLOW}: {RESULT_JOB!r} has no step that runs smoke_result.py "
            f"with --preset {PRESET_NAME}"
        )
    for step in reporters:
        violations += _reporter_step_violations(step)
    return violations
