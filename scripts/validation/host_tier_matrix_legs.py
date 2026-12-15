"""Workflow leg checks for the host tier matrix gate.

Loads ``.github/workflows/plugin-cli-smoke.yml`` and the ``plugin-cli-smoke``
preset, and reports every leg that could let a skip or failure read as a pass,
that is not credential-free, or that ``smoke-result`` does not gate on. The
doc-side checks and the CLI live in ``check_host_tier_matrix.py``, the entry
point that imports this module.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterator
from pathlib import Path

import yaml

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
_PRESET_STEP = re.compile(
    r"(?<![\w.-])smoke_result\.py(?:[^\n]|\\\n)*?--preset[ =]+"
    + re.escape(PRESET_NAME)
    + r"(?![\w-])"
)


class TierMatrixConfigError(Exception):
    """An input is missing or not the expected shape, so the gate cannot run."""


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


def load_workflow(repo_root: Path) -> tuple[dict[str, object], dict[str, object]]:
    """Return the workflow mapping and its ``jobs`` mapping with string keys."""
    text = read_text(repo_root, WORKFLOW)
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        msg = f"{WORKFLOW} is not valid YAML: {exc}"
        raise TierMatrixConfigError(msg) from exc
    jobs = data.get("jobs") if isinstance(data, dict) else None
    if not isinstance(data, dict) or not isinstance(jobs, dict):
        msg = f"{WORKFLOW} is not a YAML mapping with a 'jobs' mapping"
        raise TierMatrixConfigError(msg)
    return data, {str(key): value for key, value in jobs.items()}


def preset_checks() -> dict[str, str]:
    """Map each check env name in the preset to its expected value.

    ``smoke_result`` loads here, not at module load, so a missing or broken file
    is a config error (exit 2) and not a traceback.
    """
    try:
        from smoke_result import PRESETS
    except Exception as exc:
        msg = f"cannot import PRESETS from scripts/validation/smoke_result.py: {exc!r}"
        raise TierMatrixConfigError(msg) from exc
    preset = PRESETS.get(PRESET_NAME)
    if preset is None:
        msg = f"preset {PRESET_NAME!r} not found in scripts/validation/smoke_result.py"
        raise TierMatrixConfigError(msg)
    checks: dict[str, str] = {}
    for index, item in enumerate(preset[:-2]):
        if item in _CHECK_FLAGS:
            checks[preset[index + 1]] = preset[index + 2]
    return checks


def leg_ids(jobs: dict[str, object]) -> list[str]:
    return [key for key in jobs if key not in NON_LEG_JOBS]


def _steps(job: object) -> list[dict[str, object]]:
    steps = job.get("steps") if isinstance(job, dict) else None
    if not isinstance(steps, list):
        return []
    return [step for step in steps if isinstance(step, dict)]


def _as_text(value: object) -> str:
    return str(yaml.safe_dump(value, default_flow_style=False, sort_keys=True))


def _is_assert_step(step: dict[str, object]) -> bool:
    run = str(step.get("run", ""))
    return _ASSERT_SCRIPT in run and "--require-pass" in run


def _assert_step_violations(leg: str, step: dict[str, object]) -> list[str]:
    violations: list[str] = []
    if "continue-on-error" in step and step["continue-on-error"] is not False:
        violations.append(f"{WORKFLOW}: leg {leg!r} {_ASSERT_SCRIPT} step has continue-on-error")
    if str(step.get("if", "")).strip() != _ASSERT_IF:
        violations.append(
            f"{WORKFLOW}: leg {leg!r} {_ASSERT_SCRIPT} step must have if: {_ASSERT_IF}"
        )
    return violations


def _leg_smoke_violations(leg: str, job: object) -> list[str]:
    violations: list[str] = []
    assert_steps = [step for step in _steps(job) if _is_assert_step(step)]
    if not assert_steps:
        violations.append(
            f"{WORKFLOW}: leg {leg!r} has no step that runs {_ASSERT_SCRIPT} with --require-pass"
        )
    for step in assert_steps:
        violations += _assert_step_violations(leg, step)
    if (
        isinstance(job, dict)
        and "continue-on-error" in job
        and job["continue-on-error"] is not False
    ):
        violations.append(f"{WORKFLOW}: leg {leg!r} has job-level continue-on-error")
    if any("--allow-skip-marker" in _as_text(step) for step in _steps(job)):
        violations.append(f"{WORKFLOW}: leg {leg!r} uses --allow-skip-marker")
    return violations


def _strings(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from _strings(key)
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _uses_secrets(value: object) -> bool:
    """Return True when any ``${{ }}`` expression in ``value`` names ``secrets``."""
    return any(
        _SECRETS_WORD.search(body) for text in _strings(value) for body in _EXPRESSION.findall(text)
    )


def _leg_credential_violations(leg: str, job: object) -> list[str]:
    violations: list[str] = []
    if isinstance(job, dict) and "environment" in job:
        violations.append(f"{WORKFLOW}: leg {leg!r} has an 'environment' key")
    if _uses_secrets(job):
        violations.append(f"{WORKFLOW}: leg {leg!r} uses secrets in an expression")
    return violations


def workflow_env_violations(workflow: dict[str, object]) -> list[str]:
    if _uses_secrets(workflow.get("env")):
        return [f"{WORKFLOW}: workflow-level env uses secrets in an expression"]
    return []


def _needs_list(job: object) -> list[str]:
    needs = job.get("needs") if isinstance(job, dict) else None
    if isinstance(needs, str):
        return [needs]
    if isinstance(needs, list):
        return [str(item) for item in needs]
    return []


def _result_env(job: object) -> dict[str, str]:
    env: dict[str, str] = {}
    for step in _steps(job):
        step_env = step.get("env")
        if isinstance(step_env, dict):
            env.update({str(key): str(value).strip() for key, value in step_env.items()})
    return env


def _leg_result_violations(
    leg: str, needs: list[str], env: dict[str, str], checks: dict[str, str]
) -> list[str]:
    violations: list[str] = []
    if leg not in needs:
        violations.append(f"{WORKFLOW}: leg {leg!r} is missing from needs of {RESULT_JOB!r}")
    expected = "${{ needs." + leg + ".result }}"
    names = [name for name, value in env.items() if value == expected]
    known = [name for name in names if name in checks]
    if not names:
        violations.append(f"{WORKFLOW}: {RESULT_JOB!r} has no env entry set to {expected!r}")
    elif not known:
        violations.append(
            f"{WORKFLOW}: env entry {names[0]!r} for leg {leg!r} is not a check name "
            f"in PRESETS[{PRESET_NAME!r}]"
        )
    elif not any(checks[name] == _EXPECTED_RESULT for name in known):
        violations.append(
            f"{WORKFLOW}: check {known[0]!r} for leg {leg!r} in PRESETS[{PRESET_NAME!r}] "
            f"expects {checks[known[0]]!r}, not {_EXPECTED_RESULT!r}"
        )
    return violations


def _preset_step_violations(result_job: object) -> list[str]:
    runs = (str(step.get("run", "")) for step in _steps(result_job))
    if any(_PRESET_STEP.search(run) for run in runs):
        return []
    return [
        f"{WORKFLOW}: {RESULT_JOB!r} has no step that runs smoke_result.py "
        f"with --preset {PRESET_NAME}"
    ]


def workflow_violations(jobs: dict[str, object], checks: dict[str, str]) -> list[str]:
    legs = leg_ids(jobs)
    result_job = jobs.get(RESULT_JOB)
    if result_job is None:
        return [f"{WORKFLOW}: job {RESULT_JOB!r} is missing"]
    needs, env = _needs_list(result_job), _result_env(result_job)
    violations = _preset_step_violations(result_job)
    for leg in legs:
        violations += _leg_smoke_violations(leg, jobs[leg])
        violations += _leg_credential_violations(leg, jobs[leg])
        violations += _leg_result_violations(leg, needs, env, checks)
    return violations
