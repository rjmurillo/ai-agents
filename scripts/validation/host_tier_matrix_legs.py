"""Workflow leg checks for the host tier matrix gate.

Reports every leg of the workflow that ``host_tier_matrix_inputs.py`` loads
that could let a skip or failure read as a pass, that is not credential-free (an
``environment`` or ``secrets`` key, a ``secrets`` or ``github.token``
expression, or ``permissions`` other than ``contents: read``), that skips
``authorize``, or that ``smoke-result`` does not gate on. The doc-side checks and the CLI live in
``check_host_tier_matrix.py``, the entry point that imports this module.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from host_tier_matrix_inputs import PRESET_NAME, WORKFLOW, YamlValue

if TYPE_CHECKING:
    from collections.abc import Iterator

RESULT_JOB = "smoke-result"
# Every other job in the workflow is a smoke leg.
NON_LEG_JOBS: tuple[str, ...] = ("changes", "authorize", RESULT_JOB)
_ASSERT_SCRIPT = "assert_smoke_ran.py"
# A command line that starts with a Python interpreter and runs the script, not text that names it.
_ASSERT_COMMAND = re.compile(
    r"(?m)^\s*(?:uv\s+run\s+(?:\S+\s+)*?)?python[0-9.]*\s+(?:-\S+\s+)*\S*assert_smoke_ran\.py(?=\s|$)"
)
_ASSERT_IF = "always()"
_EXPECTED_RESULT = "success"

_EXPRESSION = re.compile(r"\$\{\{(.*?)\}\}", re.DOTALL)
_SECRETS_WORD = re.compile(r"\bsecrets\b")
# Expression names are case-insensitive: github.token, github['token'], and toJSON(github).
_GITHUB_TOKEN_WORD = re.compile(
    r"(?i)\bgithub\s*(?:\.\s*token\b|\[\s*(['\"])token\1\s*\])|\btoJSON\s*\(\s*github\s*\)"
)
# The only permissions a smoke leg may declare for itself.
LEG_PERMISSIONS: dict[str, YamlValue] = {"contents": "read"}
_TRUSTED_IF = re.compile(r"needs\.authorize\.outputs\.trusted\s*==\s*'true'")
_PRESET_STEP = re.compile(
    r"(?<![\w.-])smoke_result\.py(?:[^\n]|\\\n)*?--preset[ =]+"
    + re.escape(PRESET_NAME)
    + r"(?![\w-])"
)


def leg_ids(jobs: dict[str, YamlValue]) -> list[str]:
    return [key for key in jobs if key not in NON_LEG_JOBS]


def _steps(job: YamlValue) -> list[dict[str, YamlValue]]:
    match job:
        case {"steps": list() as steps}:
            return [step for step in steps if isinstance(step, dict)]
        case _:
            return []


def _as_text(value: YamlValue) -> str:
    return str(yaml.safe_dump(value, default_flow_style=False, sort_keys=True))


def _live_run(step: dict[str, YamlValue]) -> str:
    """Drop the full-line comments from a step's ``run`` text.

    Returns:
        The ``run`` text with each line that starts with ``#`` removed.
    """
    lines = str(step.get("run", "")).splitlines()
    return "\n".join(line for line in lines if not line.lstrip().startswith("#"))


def _is_assert_step(step: dict[str, YamlValue]) -> bool:
    run = _live_run(step)
    return "--require-pass" in run and bool(_ASSERT_COMMAND.search(run))


def _continues_on_error(node: YamlValue) -> bool:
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


def _assert_step_violations(leg: str, step: dict[str, YamlValue]) -> list[str]:
    violations: list[str] = []
    if _continues_on_error(step):
        violations.append(f"{WORKFLOW}: leg {leg!r} {_ASSERT_SCRIPT} step has continue-on-error")
    if str(step.get("if", "")).strip() != _ASSERT_IF:
        violations.append(
            f"{WORKFLOW}: leg {leg!r} {_ASSERT_SCRIPT} step must have if: {_ASSERT_IF}"
        )
    return violations


def _leg_smoke_violations(leg: str, job: YamlValue) -> list[str]:
    violations: list[str] = []
    assert_steps = [step for step in _steps(job) if _is_assert_step(step)]
    if not assert_steps:
        violations.append(
            f"{WORKFLOW}: leg {leg!r} has no step that runs {_ASSERT_SCRIPT} with --require-pass"
        )
    for step in assert_steps:
        violations += _assert_step_violations(leg, step)
    if _continues_on_error(job):
        violations.append(f"{WORKFLOW}: leg {leg!r} has job-level continue-on-error")
    if any("--allow-skip-marker" in _as_text(step) for step in _steps(job)):
        violations.append(f"{WORKFLOW}: leg {leg!r} uses --allow-skip-marker")
    return violations


def _strings(value: YamlValue) -> Iterator[str]:
    match value:
        case str():
            yield value
        case dict():
            for key, item in value.items():
                yield from _strings(key)
                yield from _strings(item)
        case list():
            for item in value:
                yield from _strings(item)


def _expression_names(value: YamlValue, word: re.Pattern[str]) -> bool:
    """Scan every string under ``value`` for ``${{ }}`` expressions.

    Returns:
        True when any expression body matches ``word``.
    """
    return any(word.search(body) for text in _strings(value) for body in _EXPRESSION.findall(text))


def _uses_secrets(value: YamlValue) -> bool:
    return _expression_names(value, _SECRETS_WORD)


def _permissions_of(job: YamlValue) -> YamlValue:
    match job:
        case {"permissions": permissions}:
            return permissions
        case _:
            return None


def leg_credential_violations(leg: str, job: YamlValue) -> list[str]:
    """List why one smoke leg is not credential-free.

    A leg is credential-free when it has no ``environment`` key, no ``secrets``
    key (the reusable-workflow form), no ``${{ }}`` expression that names
    ``secrets`` or ``github.token``, and its own ``permissions`` value is exactly
    ``{"contents": "read"}``.

    Returns:
        One message per violation; empty when the leg is credential-free.
    """
    violations: list[str] = []
    match job:
        case {"environment": _}:
            violations.append(f"{WORKFLOW}: leg {leg!r} has an 'environment' key")
    match job:
        case {"secrets": _}:
            violations.append(f"{WORKFLOW}: leg {leg!r} has a 'secrets' key")
    if _uses_secrets(job):
        violations.append(f"{WORKFLOW}: leg {leg!r} uses secrets in an expression")
    if _expression_names(job, _GITHUB_TOKEN_WORD):
        violations.append(f"{WORKFLOW}: leg {leg!r} uses github.token in an expression")
    if _permissions_of(job) != LEG_PERMISSIONS:
        violations.append(
            f"{WORKFLOW}: leg {leg!r} permissions are not exactly {LEG_PERMISSIONS!r}"
        )
    return violations


def workflow_env_violations(workflow: dict[str, YamlValue]) -> list[str]:
    if _uses_secrets(workflow.get("env")):
        return [f"{WORKFLOW}: workflow-level env uses secrets in an expression"]
    return []


def _needs_list(job: YamlValue) -> list[str]:
    match job:
        case {"needs": str() as needs}:
            return [needs]
        case {"needs": list() as needs}:
            return [str(item) for item in needs]
        case _:
            return []


def _env_of(node: YamlValue) -> dict[str, YamlValue]:
    match node:
        case {"env": dict() as env}:
            return env
        case _:
            return {}


def _result_env(job: YamlValue) -> dict[str, str]:
    """Build the env the reporter step sees: job-level env overlaid with its own.

    A step never sees a sibling step's ``env``. With no reporter step, only the
    job-level env remains; ``_preset_step_violations`` reports the missing step.

    Returns:
        The env names mapped to their stripped string values.
    """
    reporter = next((s for s in _steps(job) if _PRESET_STEP.search(_live_run(s))), {})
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


def _leg_result_violations(
    leg: str, needs: list[str], env: dict[str, str], checks: dict[str, str]
) -> list[str]:
    missing = (
        [] if leg in needs else [f"{WORKFLOW}: leg {leg!r} is missing from needs of {RESULT_JOB!r}"]
    )
    expected = "${{ needs." + leg + ".result }}"
    return missing + _env_entry_violations(leg, expected, env, checks)


def _preset_step_violations(result_job: YamlValue) -> list[str]:
    if any(_PRESET_STEP.search(_live_run(step)) for step in _steps(result_job)):
        return []
    return [
        (
            f"{WORKFLOW}: {RESULT_JOB!r} has no step that runs smoke_result.py "
            f"with --preset {PRESET_NAME}"
        )
    ]


def _leg_trust_violations(leg: str, job: YamlValue) -> list[str]:
    """List why a leg can run without the ``authorize`` job's trusted output.

    Returns:
        One message per violation; empty when the leg needs ``authorize`` and tests its output.
    """
    violations: list[str] = []
    if "authorize" not in _needs_list(job):
        violations.append(f"{WORKFLOW}: leg {leg!r} does not list 'authorize' in needs")
    if not _TRUSTED_IF.search(str(job.get("if") if isinstance(job, dict) else "")):
        violations.append(f"{WORKFLOW}: leg {leg!r} if: lacks the authorize trusted check")
    return violations


def workflow_violations(jobs: dict[str, YamlValue], checks: dict[str, str]) -> list[str]:
    match jobs.get(RESULT_JOB):
        case None:
            return [f"{WORKFLOW}: job {RESULT_JOB!r} is missing"]
        case result_job:
            needs, env = _needs_list(result_job), _result_env(result_job)
            violations = _preset_step_violations(result_job)
    for leg in leg_ids(jobs):
        violations += _leg_smoke_violations(leg, jobs[leg])
        violations += leg_credential_violations(leg, jobs[leg])
        violations += _leg_trust_violations(leg, jobs[leg])
        violations += _leg_result_violations(leg, needs, env, checks)
    return violations
