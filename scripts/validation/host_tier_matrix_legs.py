"""Workflow leg checks for the host tier matrix gate.

Loads ``.github/workflows/plugin-cli-smoke.yml`` and the ``plugin-cli-smoke``
preset, and reports every leg that could let a skip or failure read as a pass,
that is not credential-free (an ``environment`` or ``secrets`` key, a ``secrets``
or ``github.token`` expression, or ``permissions`` other than ``contents: read``),
or that ``smoke-result`` does not gate on. The
doc-side checks and the CLI live in ``check_host_tier_matrix.py``, the entry
point that imports this module.
"""

from __future__ import annotations

import importlib
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING, TypeAlias

import yaml

if TYPE_CHECKING:
    from collections.abc import Iterator

# Untyped YAML data as ``yaml.safe_load`` returns it.
YamlValue: TypeAlias = "str | int | float | bool | list[YamlValue] | dict[str, YamlValue] | None"

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

WORKFLOW = ".github/workflows/plugin-cli-smoke.yml"
PRESET_NAME = "plugin-cli-smoke"
RESULT_JOB = "smoke-result"
# Every other job in the workflow is a smoke leg.
NON_LEG_JOBS: tuple[str, ...] = ("changes", "authorize", RESULT_JOB)
_ASSERT_SCRIPT = "assert_smoke_ran.py"
_ASSERT_IF = "always()"
_EXPECTED_RESULT = "success"

_CHECK_FLAGS = ("--skippable-check", "--check")

_EXPRESSION = re.compile(r"\$\{\{(.*?)\}\}", re.DOTALL)
_SECRETS_WORD = re.compile(r"\bsecrets\b")
_GITHUB_TOKEN_WORD = re.compile(r"\bgithub\.token\b")
# The only permissions a smoke leg may declare for itself.
LEG_PERMISSIONS: dict[str, YamlValue] = {"contents": "read"}
_PRESET_STEP = re.compile(
    r"(?<![\w.-])smoke_result\.py(?:[^\n]|\\\n)*?--preset[ =]+"
    + re.escape(PRESET_NAME)
    + r"(?![\w-])"
)


class TierMatrixConfigError(Exception):
    """An input is missing or not the expected shape, so the gate cannot run."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def read_text(repo_root: Path, rel: str) -> str:
    path = repo_root / rel
    if not path.is_file():
        msg = f"file not found: {rel}"
        raise TierMatrixConfigError(msg)
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        msg = f"cannot read {rel}: {exc}"
        raise TierMatrixConfigError(msg) from exc


def load_workflow(repo_root: Path) -> tuple[dict[str, YamlValue], dict[str, YamlValue]]:
    """Load the smoke workflow.

    Returns:
        The workflow mapping and its ``jobs`` mapping with string keys.

    Raises:
        TierMatrixConfigError: The file is missing, is not YAML, or has no ``jobs`` mapping.
    """
    text = read_text(repo_root, WORKFLOW)
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        msg = f"{WORKFLOW} is not valid YAML: {exc}"
        raise TierMatrixConfigError(msg) from exc
    match data:
        case {"jobs": dict() as jobs}:
            return data, {str(key): value for key, value in jobs.items()}
        case _:
            msg = f"{WORKFLOW} is not a YAML mapping with a 'jobs' mapping"
            raise TierMatrixConfigError(msg)


def preset_checks() -> dict[str, str]:
    """Map each check env name in the preset to its expected value.

    ``smoke_result`` loads here, not at module load, so a missing or broken file
    is a config error (exit 2) and not a traceback.

    Returns:
        Check env name to expected result for ``PRESETS[PRESET_NAME]``.

    Raises:
        TierMatrixConfigError: ``smoke_result`` cannot load or lacks the preset.
    """
    try:
        presets = importlib.import_module("smoke_result").PRESETS
    except Exception as exc:
        msg = f"cannot import PRESETS from scripts/validation/smoke_result.py: {exc!r}"
        raise TierMatrixConfigError(msg) from exc
    if PRESET_NAME not in presets:
        msg = f"preset {PRESET_NAME!r} not found in scripts/validation/smoke_result.py"
        raise TierMatrixConfigError(msg)
    preset = presets[PRESET_NAME]
    return {
        preset[index + 1]: preset[index + 2]
        for index, item in enumerate(preset[:-2])
        if item in _CHECK_FLAGS
    }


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


def _is_assert_step(step: dict[str, YamlValue]) -> bool:
    run = str(step.get("run", ""))
    return _ASSERT_SCRIPT in run and "--require-pass" in run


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


def _step_env(step: dict[str, YamlValue]) -> dict[str, YamlValue]:
    match step:
        case {"env": dict() as step_env}:
            return step_env
        case _:
            return {}


def _result_env(job: YamlValue) -> dict[str, str]:
    return {
        str(key): str(value).strip()
        for step in _steps(job)
        for key, value in _step_env(step).items()
    }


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
    runs = (str(step.get("run", "")) for step in _steps(result_job))
    if any(_PRESET_STEP.search(run) for run in runs):
        return []
    return [
        (
            f"{WORKFLOW}: {RESULT_JOB!r} has no step that runs smoke_result.py "
            f"with --preset {PRESET_NAME}"
        )
    ]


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
        violations += _leg_result_violations(leg, needs, env, checks)
    return violations
