"""First-PR ordering of the ship driver on all shipped harnesses (#4841, #6577)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

REPO_ROOT = Path(__file__).resolve().parents[2]
COMMAND_PATH = REPO_ROOT / ".claude" / "skills" / "ship" / "SKILL.md"
COMMAND_MIRROR_PATH = REPO_ROOT / "src" / "copilot-cli" / "skills" / "ship" / "SKILL.md"
VALIDATOR_SKILL_PATH = REPO_ROOT / ".claude" / "skills" / "pipeline-validator" / "SKILL.md"
VALIDATOR_TEMPLATE_PATH = REPO_ROOT / "templates" / "skills" / "pipeline-validator.SKILL.md.tmpl"
HARNESS_SKILLS = tuple(
    REPO_ROOT / "src" / host / "skills" / "ship" / "SKILL.md"
    for host in ("claude", "codex", "copilot-cli", "cursor", "muse")
)
_FRONTMATTER_RE = re.compile(r"^---\r?\n.*?\r?\n---\r?\n", re.DOTALL)
_HEADING_RE = re.compile(r"^## .+$", re.MULTILINE)
_NUMBERED_ITEM_RE = re.compile(r"^\d+\. ", re.MULTILINE)
_PHASE_RE = re.compile(r"^### \d+\. (.+)$", re.MULTILINE)
_DRIVER_CALL_RE = re.compile(r"skills/ship/scripts/(ship_\w+\.py) ([^;]+); fi; done")
_INVOKE_VALIDATOR_RE = re.compile(r'(?:Skill\(skill=|skill:\s*)"pipeline-validator"')


def body_of(text: str) -> str:
    """Return the markdown body with any YAML frontmatter removed."""
    return _FRONTMATTER_RE.sub("", text, count=1)


def section(text: str, heading: str) -> str:
    """Return the ``## heading`` section body, up to the next level-2 heading.

    Raises AssertionError when the heading is absent so a renamed section fails loudly
    instead of silently returning an empty string that passes every "not in" assertion.
    """
    marker = f"## {heading}"
    start = body_of(text).find(marker)
    verify(start != -1, f"section '{marker}' not found")
    rest = body_of(text)[start + len(marker) :]
    next_heading = _HEADING_RE.search(rest)
    return rest[: next_heading.start()] if next_heading else rest


def numbered_items(section_text: str) -> list[str]:
    """Return the top-level numbered list items of ``section_text``, in document order."""
    starts = [m.start() for m in _NUMBERED_ITEM_RE.finditer(section_text)]
    verify(starts, "section contains no numbered items")
    bounds = zip(starts, [*starts[1:], len(section_text)], strict=True)
    return [section_text[begin:end] for begin, end in bounds]


def numbered_item(section_text: str, opening: str) -> str:
    """Return one numbered list item of ``section_text``, selected by its opening text."""
    matches = [i for i in numbered_items(section_text) if opening in i.splitlines()[0]]
    assert len(matches) == 1, f"expected 1 item opening with {opening!r}, got {len(matches)}"
    return matches[0]


def phases(text: str) -> dict[str, str]:
    """Read each numbered phase, preserving its order and bounded body."""
    workflow = section(text, "Process")
    headings = list(_PHASE_RE.finditer(workflow))
    bounds = [match.start() for match in headings[1:]] + [len(workflow)]
    return {
        match.group(1): workflow[match.end() : end]
        for match, end in zip(headings, bounds, strict=True)
    }


def driver_calls(text: str) -> list[tuple[str, str]]:
    """Read executable driver invocations, excluding names in prose and grants."""
    return _DRIVER_CALL_RE.findall(text)


@pytest.fixture(params=HARNESS_SKILLS, ids=[path.parents[2].name for path in HARNESS_SKILLS])
def ship_text(request: pytest.FixtureRequest) -> str:
    return request.param.read_text(encoding="utf-8")


def test_phases_run_in_driver_order(ship_text: str) -> None:
    workflow = phases(ship_text)
    verify_equal(list(workflow), ["Detect", "Preflight", "Body", "Publish", "Discharge", "Report"])
    verify_equal(driver_calls(workflow["Detect"]), [("ship_detect.py", "--output-format human")])
    verify_equal(
        driver_calls(workflow["Preflight"]),
        [
            (
                "ship_preflight.py",
                "--output-format human --check tree --check reviewed --check pipeline",
            )
        ],
    )
    verify_equal(
        [script for script, _ in driver_calls(workflow["Body"])], ["ship_pr.py", "ship_pr.py"]
    )
    verify(" prepare" in driver_calls(workflow["Body"])[0][1])
    verify(" check " in driver_calls(workflow["Body"])[1][1])
    verify(" publish " in driver_calls(workflow["Publish"])[0][1])
    verify_equal(
        driver_calls(workflow["Discharge"]),
        [("ship_preflight.py", "--output-format human --check pipeline --pr <number>")],
    )
    verify_equal(driver_calls(workflow["Report"]), [])


def test_first_pr_deferral_is_discharged_before_report(ship_text: str) -> None:
    workflow = phases(ship_text)
    verify("NEXT: publish-then-discharge" in workflow["Preflight"])
    verify("NEXT: discharge" in workflow["Discharge"])
    verify("publish `PR:` line" in workflow["Discharge"])
    verify("DEFERRED->PASS" in workflow["Discharge"])
    verify("DEFERRED->FAIL" in workflow["Discharge"])
    verify("RESULT: BLOCKED" in workflow["Discharge"])
    verify("PR-AT-PREFLIGHT: none|#<number>" in workflow["Report"])


def test_pipeline_pending_reuses_deadline(ship_text: str) -> None:
    workflow = phases(ship_text)
    for name in ("Preflight", "Discharge"):
        verify("NEXT: rerun-pipeline" in workflow[name])
        verify("--deadline <PIPELINE_DEADLINE>" in workflow[name])


def test_contributor_does_not_publish(ship_text: str) -> None:
    workflow = phases(ship_text)
    verify("NEXT: validate-only" in workflow["Detect"])
    verify("never write a marker, push, or open a PR" in workflow["Detect"])
    verify("NEXT: report" in workflow["Preflight"])
    verify("RESULT: VALIDATED" in workflow["Preflight"])


def test_no_manual_pipeline_or_publish_route(ship_text: str) -> None:
    workflow = section(ship_text, "Process")
    verify(not _INVOKE_VALIDATOR_RE.search(workflow))
    verify("get_pr_checks.py" not in workflow)
    verify("az repos pr " not in workflow)
    verify("/push-pr" not in workflow)
    verify("never force-push" in phases(ship_text)["Publish"])


def test_old_inline_pipeline_is_not_a_driver_call() -> None:
    old_flow = (
        '### 1. Preflight\nInvoke Skill(skill="pipeline-validator")\n### 2. Publish\nRun /push-pr.'
    )
    verify_equal(driver_calls(old_flow), [])
    verify(_INVOKE_VALIDATOR_RE.search(old_flow))


class TestValidatorRouting:
    def test_validator_is_ado_only(self) -> None:
        """Premise check: the validator's first step queries Azure DevOps, not GitHub."""
        step1 = section(VALIDATOR_SKILL_PATH.read_text(encoding="utf-8"), "Process")
        assert "az repos pr list" in step1
        assert "get_pr_checks.py" not in step1

    def test_validator_routing_does_not_claim_ship_as_invoker(self) -> None:
        """The validator's routing metadata must not say `/ship` invokes it."""
        frontmatter = _FRONTMATTER_RE.match(VALIDATOR_TEMPLATE_PATH.read_text(encoding="utf-8"))
        assert frontmatter is not None
        routing = frontmatter.group(0)
        assert "invoker: ship" not in routing
        assert "ship invokes pipeline-validator" not in routing

    def test_validator_text_does_not_claim_automatic_invocation(self) -> None:
        """Explicit-only routing must not sit beside text that says it auto-runs.

        Agent runtimes read the frontmatter `description` to decide when to invoke a
        skill, so a stale "invoked automatically" there brings the #6577 misroute back.
        """
        text = VALIDATOR_TEMPLATE_PATH.read_text(encoding="utf-8").lower()
        for stale in ("invoked automatically", "automatically invoked", "called automatically"):
            assert stale not in text, f"pipeline-validator still says {stale!r}"

    def test_validator_description_scopes_to_azure_devops(self) -> None:
        frontmatter = _FRONTMATTER_RE.match(VALIDATOR_TEMPLATE_PATH.read_text(encoding="utf-8"))
        assert frontmatter is not None
        description = next(
            line for line in frontmatter.group(0).splitlines() if line.startswith("description:")
        )
        assert "Invoke explicitly" in description
        assert "not for GitHub PRs" in description

    def test_validator_integration_table_names_only_real_skills(self) -> None:
        """Every skill the validator lists as a caller must exist as a template."""
        table = section(
            VALIDATOR_TEMPLATE_PATH.read_text(encoding="utf-8"), "Integration with Other Skills"
        )
        callers = re.findall(r"^\| `(?P<name>[a-z0-9-]+)` \|", table, re.MULTILINE)
        assert callers, "integration table lists no callers"
        templates = REPO_ROOT / "templates" / "skills"
        missing = [c for c in callers if not (templates / f"{c}.SKILL.md.tmpl").exists()]
        assert missing == []


def commands_waiting_on_all_checks(text: str) -> list[str]:
    """Return each `get_pr_checks.py --wait` command that lacks `--required-only`.

    Without `--required-only`, `--wait` polls every check, and an optional job
    waiting on an environment approval never settles, so ship stalls. Reads
    inline code spans (odd segments between backticks) and fenced-code lines.
    """
    spans = text.split("`")[1::2]
    candidates = spans + text.splitlines()
    return [
        c
        for c in candidates
        if "get_pr_checks.py" in c and "--wait" in c and "--required-only" not in c
    ]


class TestGithubExamples:
    def test_detector_flags_a_wait_on_every_check(self) -> None:
        """Negative control: the plain --wait form that stalled must be caught."""
        stalled = '`python3 "$S/pr/get_pr_checks.py" --pull-request 1 --wait --timeout-seconds 300`'
        assert commands_waiting_on_all_checks(stalled) != []

    def test_detector_ignores_a_read_without_wait(self) -> None:
        assert commands_waiting_on_all_checks("`get_pr_checks.py --pull-request 1`") == []

    def test_detector_reads_a_span_after_unquoted_prose(self) -> None:
        """A bare mention before the span must not hide the real command."""
        text = "Run get_pr_checks.py first. Then `get_pr_checks.py --pull-request 1 --wait`."
        assert commands_waiting_on_all_checks(text) != []

    @pytest.mark.parametrize(
        "relative",
        [
            "src/claude/skills/github/references/patterns.md",
            "src/claude/skills/github/references/examples.md",
            "src/claude/skills/github/fix-ci.md",
            "src/claude/skills/github/references/gate-script-usage.md",
        ],
    )
    def test_github_examples_wait_on_required_only(self, relative: str) -> None:
        text = (REPO_ROOT / relative).read_text(encoding="utf-8")
        assert "get_pr_checks.py" in text
        assert commands_waiting_on_all_checks(text) == []
