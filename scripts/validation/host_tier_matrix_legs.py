"""Workflow leg checks for the host tier matrix gate.

Reports every leg of the workflow that ``host_tier_matrix_inputs.py`` loads
that could let a skip or failure read as a pass, that is not credential-free (an
``environment`` or ``secrets`` key, a ``${{ }}`` expression that names ``secrets`` in any
letter case, has no end, or reads ``github`` other than by a property name that is not
``token``, or ``permissions`` other than ``contents: read``), that can run without the
``authorize`` trusted output, or that ``smoke-result`` does not gate on. The workflow
top-level ``env`` reaches every leg, so its ``${{ }}`` expressions get the same three
expression rules. The CLI and doc checks live in ``check_host_tier_matrix.py``.
"""

from __future__ import annotations

import re
import sys
from itertools import accumulate
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

from host_tier_matrix_expressions import CLOSE, OPEN, scan_expressions, unwrap_whole_value
from host_tier_matrix_inputs import WORKFLOW, YamlValue
from host_tier_matrix_result import (
    RESULT_JOB,
    continues_on_error,
    leg_result_violations,
    live_run,
    needs_list,
    result_job_violations,
    steps,
)

if TYPE_CHECKING:
    from collections.abc import Iterator

# Every other job in the workflow is a smoke leg.
NON_LEG_JOBS: tuple[str, ...] = ("changes", "authorize", RESULT_JOB)
_ASSERT_SCRIPT = "assert_smoke_ran.py"
# A command line that starts with a Python interpreter and runs the script, not text that names it.
_ASSERT_COMMAND = re.compile(
    r"(?m)^\s*(?:uv\s+run\s+(?:\S+\s+)*?)?python[0-9.]*\s+(?:-\S+\s+)*\S*assert_smoke_ran\.py(?=\s|$)"
)
_ASSERT_IF = "always()"

# Names are case-insensitive in the GitHub Actions expressions reference, so SECRETS is the context.
_SECRETS_WORD = re.compile(r"\bsecrets\b", re.IGNORECASE)
# Single-quoted literals, where '' escapes a quote. Removed before the github context scan.
_STRING_LITERAL = re.compile(r"'(?:[^']|'')*'")
# A use of the github context that is not a property read by name, or that reads token.
# Names are case-insensitive. A name after a dot (needs.github.x) is not the context.
_GITHUB_MISUSE = re.compile(r"(?i)(?<![\w.-])github\b(?!\s*\.\s*(?!token\b)[a-z_])")
# The only permissions a smoke leg may declare for itself.
LEG_PERMISSIONS: dict[str, YamlValue] = {"contents": "read"}
_TRUSTED_TERM = "needs.authorize.outputs.trusted == 'true'"


def leg_ids(jobs: dict[str, YamlValue]) -> list[str]:
    return [key for key in jobs if key not in NON_LEG_JOBS]


def _as_text(value: YamlValue) -> str:
    return str(yaml.safe_dump(value, default_flow_style=False, sort_keys=True))


def _is_assert_step(step: dict[str, YamlValue]) -> bool:
    run = live_run(step)
    return "--require-pass" in run and bool(_ASSERT_COMMAND.search(run))


def _assert_step_violations(leg: str, step: dict[str, YamlValue]) -> list[str]:
    violations: list[str] = []
    if continues_on_error(step):
        violations.append(f"{WORKFLOW}: leg {leg!r} {_ASSERT_SCRIPT} step has continue-on-error")
    if str(step.get("if", "")).strip() != _ASSERT_IF:
        violations.append(
            f"{WORKFLOW}: leg {leg!r} {_ASSERT_SCRIPT} step must have if: {_ASSERT_IF}"
        )
    return violations


def _leg_smoke_violations(leg: str, job: YamlValue) -> list[str]:
    violations: list[str] = []
    assert_steps = [step for step in steps(job) if _is_assert_step(step)]
    if not assert_steps:
        violations.append(
            f"{WORKFLOW}: leg {leg!r} has no step that runs {_ASSERT_SCRIPT} with --require-pass"
        )
    for step in assert_steps:
        violations += _assert_step_violations(leg, step)
    if continues_on_error(job):
        violations.append(f"{WORKFLOW}: leg {leg!r} has job-level continue-on-error")
    if any("--allow-skip-marker" in _as_text(step) for step in steps(job)):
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


def _expression_bodies(value: YamlValue) -> list[str]:
    return [body for text in _strings(value) for body in scan_expressions(text)[0]]


def _has_open_expression(value: YamlValue) -> bool:
    return any(scan_expressions(text)[1] for text in _strings(value))


def _if_texts(job: YamlValue) -> list[str]:
    """Collect the ``if:`` values of a job and its steps, which GitHub reads as bare expressions.

    Returns:
        The ``if:`` values as text; empty when the job and its steps have none.
    """
    holders = [job, *steps(job)]
    return [str(h["if"]) for h in holders if isinstance(h, dict) and "if" in h]


def _misuses_github_context(job: YamlValue) -> bool:
    """Report any ``github`` context use that is not a property read by name, or reads token.

    Scans every ``${{ }}`` body and every ``if:`` value, after the string literals are removed.

    Returns:
        True when one use is ``github`` alone, ``github.*``, an index, or ``github.token``.
    """
    bodies = _expression_bodies(job) + _if_texts(job)
    return any(_GITHUB_MISUSE.search(_STRING_LITERAL.sub("", body)) for body in bodies)


def _uses_secrets(value: YamlValue) -> bool:
    return any(_SECRETS_WORD.search(body) for body in _expression_bodies(value))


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
    ``secrets`` in any letter case or has no end, no use of the ``github`` context
    other than a property read by name that is not ``token``, and its own
    ``permissions`` value is exactly ``{"contents": "read"}``.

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
    if _has_open_expression(job):
        violations.append(f"{WORKFLOW}: leg {leg!r} has a {OPEN} expression with no end")
    if _misuses_github_context(job):
        violations.append(
            f"{WORKFLOW}: leg {leg!r} uses github.token in an expression "
            "(only a property read by name, such as github.sha, is allowed; never github.token)"
        )
    if _permissions_of(job) != LEG_PERMISSIONS:
        violations.append(
            f"{WORKFLOW}: leg {leg!r} permissions are not exactly {LEG_PERMISSIONS!r}"
        )
    return violations


def workflow_env_violations(workflow: dict[str, YamlValue]) -> list[str]:
    env = workflow.get("env")
    violations: list[str] = []
    if _uses_secrets(env):
        violations.append(f"{WORKFLOW}: workflow-level env uses secrets in an expression")
    if _has_open_expression(env):
        violations.append(f"{WORKFLOW}: workflow-level env has a {OPEN} expression with no end")
    if _misuses_github_context(env):
        violations.append(
            f"{WORKFLOW}: workflow-level env uses github.token in an expression "
            "(only a property read by name, such as github.sha, is allowed; never github.token)"
        )
    return violations


def _balanced(term: str) -> bool:
    """Report whether the parentheses of ``term`` never close more than they open.

    Returns:
        True when the count never goes negative and ends at zero.
    """
    depths = list(accumulate((char == "(") - (char == ")") for char in term))
    return min(depths, default=0) >= 0 and depths[-1:] in ([], [0])


def _mask_literals(text: str) -> str:
    """Overwrite each single-quoted string literal with ``_``, keeping every index in place.

    Returns:
        ``text`` with the same length, so an index found in it is valid in ``text``.
    """
    return _STRING_LITERAL.sub(lambda match: "_" * len(match.group()), text)


def _top_level_terms(condition: str) -> list[str]:
    """Split ``condition`` on each ``&&`` that is outside a string literal.

    Returns:
        The stripped terms, in order; a literal that holds ``&&`` stays inside its term.
    """
    masked = _mask_literals(condition)
    terms: list[str] = []
    start = 0
    while (index := masked.find("&&", start)) != -1:
        terms.append(condition[start:index].strip())
        start = index + len("&&")
    return [*terms, condition[start:].strip()]


def _trust_condition_violations(leg: str, value: YamlValue) -> list[str]:
    """Check that the ``if:`` ``value`` is a top-level AND chain with the trusted term in it.

    The runner reads the raw value for ``${{ }}`` before it knows about expression
    quotes, so the value is judged unmasked: text plus an expression, two expressions,
    or an open expression is a format string. The GitHub Actions expressions reference
    says a condition that is not one expression is read as a string, and a string that
    is not empty is true, so the leg would always run. Only a value with no expression
    or with one whole-value expression goes on. With no ``||`` and balanced terms, the
    leg then runs only when the term is true. The ``&&`` and ``||`` operators and the
    parentheses count only outside a string literal, and so does a stray ``}}``.

    Returns:
        One message when the chain can be bypassed or lacks the term; empty otherwise.
    """
    unwrapped = unwrap_whole_value(str(value or ""))
    condition = " ".join((unwrapped or "").split())
    masked = _mask_literals(condition)
    if unwrapped is None or OPEN in masked or CLOSE in masked:
        mixed = (
            f"{WORKFLOW}: leg {leg!r} if: has a {OPEN} {CLOSE} that is not the whole value, "
            "so GitHub reads it as a string that is always true"
        )
        return [mixed]
    terms = _top_level_terms(condition)
    if "||" in masked or not all(_balanced(_mask_literals(term)) for term in terms):
        return [
            (
                f"{WORKFLOW}: leg {leg!r} if: must be an && chain with no ||, "
                "so the authorize trusted check cannot be bypassed"
            )
        ]
    if _TRUSTED_TERM not in terms:
        return [f"{WORKFLOW}: leg {leg!r} if: lacks the authorize trusted check"]
    return []


def _leg_trust_violations(leg: str, job: YamlValue) -> list[str]:
    """List why a leg can run without the ``authorize`` job's trusted output.

    Returns:
        One message per violation; empty when the leg needs ``authorize`` and tests its output.
    """
    violations: list[str] = []
    if "authorize" not in needs_list(job):
        violations.append(f"{WORKFLOW}: leg {leg!r} does not list 'authorize' in needs")
    value = job.get("if") if isinstance(job, dict) else None
    return violations + _trust_condition_violations(leg, value)


def workflow_violations(jobs: dict[str, YamlValue], checks: dict[str, str]) -> list[str]:
    match jobs.get(RESULT_JOB):
        case None:
            return [f"{WORKFLOW}: job {RESULT_JOB!r} is missing"]
        case result_job:
            violations = result_job_violations(result_job)
    for leg in leg_ids(jobs):
        violations += _leg_smoke_violations(leg, jobs[leg])
        violations += leg_credential_violations(leg, jobs[leg])
        violations += _leg_trust_violations(leg, jobs[leg])
        violations += leg_result_violations(leg, result_job, checks)
    return violations
