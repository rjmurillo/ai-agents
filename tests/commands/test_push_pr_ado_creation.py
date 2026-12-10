"""Contract for the still-shipped push-only skill and the ship driver (#7586)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.commands.test_ship_first_pr_ordering import (
    COMMAND_MIRROR_PATH,
    COMMAND_PATH,
    REPO_ROOT,
    driver_calls,
    numbered_items,
    phases,
    section,
)
from tests.require_support import require as verify

PUSH_PR_PATH = REPO_ROOT / ".claude" / "skills" / "push-pr" / "SKILL.md"
PUSH_PR_MIRROR_PATH = REPO_ROOT / "src" / "copilot-cli" / "skills" / "push-pr" / "SKILL.md"
VALIDATOR_GRANT = "Bash(python3:-I */pr/validate_pr_description.py*)"
_ALLOWED_TOOLS_RE = re.compile(r"^allowed-tools: (?P<value>.*)$", re.MULTILINE)
_GRANT_RE = re.compile(r"Bash\((?:[^()]|\([^()]*\))*\)|[A-Za-z]+\([^)]*\)|[A-Za-z]+")


def grants_of(text: str) -> list[str]:
    """Return the entries of the `allowed-tools` frontmatter line."""
    match = _ALLOWED_TOOLS_RE.search(text)
    assert match, "no allowed-tools line in frontmatter"
    return _GRANT_RE.findall(match.group("value"))


@pytest.fixture(params=[COMMAND_PATH, COMMAND_MIRROR_PATH], ids=["claude", "copilot"])
def ship_text(request: pytest.FixtureRequest) -> str:
    return Path(request.param).read_text(encoding="utf-8")


@pytest.fixture(params=[PUSH_PR_PATH, PUSH_PR_MIRROR_PATH], ids=["claude", "copilot"])
def push_pr_text(request: pytest.FixtureRequest) -> str:
    return Path(request.param).read_text(encoding="utf-8")


class TestPushPrOwnsAdoCreation:
    def test_ado_branch_runs_az_repos_pr_create(self, push_pr_text: str) -> None:
        ado = section(push_pr_text, "Azure DevOps PR Creation")
        assert "`host=ado`" in ado
        assert "az repos pr create --output json" in ado
        assert "--description '@<body-file-path-from-step-3>'" in ado, (
            "quote it: PowerShell splats @name"
        )
        assert "--title" in ado

    def test_ado_branch_reports_pull_request_id(self, push_pr_text: str) -> None:
        ado = section(push_pr_text, "Azure DevOps PR Creation")
        output = section(push_pr_text, "Output")
        assert "pullRequestId" in ado
        assert "pullRequestId=<id>" in output
        assert "url=" in output

    def test_ado_failure_stops_with_az_stderr(self, push_pr_text: str) -> None:
        ado = section(push_pr_text, "Azure DevOps PR Creation")
        assert "no PR was created" in ado
        assert "`az` stderr" in ado

    def test_push_pr_keeps_its_host_detection(self, push_pr_text: str) -> None:
        detection = section(push_pr_text, "Host Detection")
        for fragment in (
            "*dev.azure.com*|*visualstudio.com*) host=ado ;;",
            "*) host=github ;;",
            "git remote get-url origin",
            "exit 2",
        ):
            verify(fragment in detection)

    def test_ado_steps_push_before_create(self, push_pr_text: str) -> None:
        items = numbered_items(section(push_pr_text, "Process"))
        pushes = [i for i, item in enumerate(items) if item.startswith("6. Push the branch")]
        creates = [i for i, item in enumerate(items) if "Azure DevOps PR Creation" in item]
        assert pushes
        assert creates
        assert min(pushes) < min(creates)

    def test_clean_tree_contract_is_stated_once(self, push_pr_text: str) -> None:
        contract = section(push_pr_text, "Commit Contract")
        assert "MUST NOT create a commit" in contract
        assert "Co-Authored-By" in contract
        assert push_pr_text.count("MUST NOT create a commit") == 1

    def test_ado_validates_description_before_create(self, push_pr_text: str) -> None:
        ado = section(push_pr_text, "Azure DevOps PR Creation")
        check = ado.find("validate_pr_description.py")
        create = ado.find("az repos pr create --output json")
        assert check != -1
        assert check < create
        command = next(
            ln
            for ln in ado.splitlines()
            if "exec python3" in ln and "validate_pr_description.py" in ln
        )
        assert "--fail-on-violation" not in command, "warnings must stay advisory, as on GitHub"
        assert VALIDATOR_GRANT in grants_of(push_pr_text)

    def test_ado_forbids_extra_az_flags(self, push_pr_text: str) -> None:
        ado = section(push_pr_text, "Azure DevOps PR Creation")
        assert "MUST NOT add any other flag" in ado
        for flag in ("--auto-complete", "--bypass-policy", "--org", "--project", "--source-branch"):
            assert f"`{flag}`" in ado

    def test_ado_binds_body_path_and_bans_other_at_arguments(self, push_pr_text: str) -> None:
        ado = section(push_pr_text, "Azure DevOps PR Creation")
        assert "No other argument may" in ado
        assert "passed steps 4 and 5" in " ".join(ado.split())

    def test_ado_detects_silent_at_fallback(self, push_pr_text: str) -> None:
        ado = section(push_pr_text, "Azure DevOps PR Creation")
        assert "`description` field" in ado
        assert "If it starts with `@`" in " ".join(ado.split())
        assert "Do not abandon or edit it without their answer" in ado

    def test_ado_warnings_are_advisory(self, push_pr_text: str) -> None:
        ado = " ".join(section(push_pr_text, "Azure DevOps PR Creation").split())
        assert "are advisory" in ado
        assert "`AB#`" in ado
        assert "a bad title still exits 0" in ado
        assert "prints an `Errors` section" in ado

    def test_ado_requires_manual_dash_check(self, push_pr_text: str) -> None:
        ado = " ".join(section(push_pr_text, "Azure DevOps PR Creation").split())
        assert "has no dash check" in ado
        assert "U+2014" in ado and "U+2013" in ado

    def test_ado_title_cannot_start_with_at(self, push_pr_text: str) -> None:
        ado = " ".join(section(push_pr_text, "Azure DevOps PR Creation").split())
        assert "NOT start with `@`" in ado

    def test_ado_target_branch_aligns_diff_base(self, push_pr_text: str) -> None:
        ado = " ".join(section(push_pr_text, "Azure DevOps PR Creation").split())
        assert "`--base origin/<branch>`" in ado

    def test_ado_windows_uses_fallback_body_file(self, push_pr_text: str) -> None:
        ado = " ".join(section(push_pr_text, "Azure DevOps PR Creation").split())
        assert "`pr-body-windows.md`, the scratch file" in ado
        assert "Skip its step 7 item" in ado

    def test_identity_hardened_forms_unchanged(self, push_pr_text: str) -> None:
        grants = grants_of(push_pr_text)
        assert "Bash(python3:-I */pr/new_pr.py*)" in grants
        assert "Bash(uv run --frozen python -I scripts/validation/pr_description.py*)" in grants


class TestPushPrGrantIsNotBroadened:
    def test_no_az_grant_at_all(self, push_pr_text: str) -> None:
        """A prefix grant would auto-approve `--bypass-policy` and `@<path>` uploads."""
        az = [g for g in grants_of(push_pr_text) if re.search(r"\baz\b", g)]
        assert az == []

    def test_no_remote_url_grant(self, push_pr_text: str) -> None:
        """Its stdout can print origin credentials, so each lookup must prompt."""
        assert not [g for g in grants_of(push_pr_text) if "remote get-url" in g]

    def test_az_detector_sees_a_scoped_az_grant(self) -> None:
        """Negative control: the `az` detector fires on the grant this file bans."""
        grants = grants_of("allowed-tools: Bash(git add:*), Bash(az repos pr create:*)\n")
        assert [g for g in grants if re.search(r"\baz\b", g)] == ["Bash(az repos pr create:*)"]

    def test_no_wildcard_bash_grant(self, push_pr_text: str) -> None:
        grants = grants_of(push_pr_text)
        assert "Bash(*)" not in grants
        assert "Bash" not in grants
        assert "Bash(az:*)" not in grants

    def test_grant_parser_detects_a_broadened_grant(self) -> None:
        """Negative control: the parser sees `Bash(*)` and `az:*` when they are present."""
        text = "allowed-tools: Bash(git add:*), Bash(*), Bash(az:*)\n"
        grants = grants_of(text)
        assert "Bash(*)" in grants
        assert "Bash(az:*)" in grants


class TestShipUsesItsOwnDriver:
    def test_ship_publish_uses_driver_for_both_hosts(self, ship_text: str) -> None:
        workflow = phases(ship_text)
        verify(" publish " in driver_calls(workflow["Publish"])[0][1])
        verify("/push-pr" not in workflow["Publish"])
        verify("az repos pr create" not in workflow["Publish"])

    def test_ship_discharge_uses_the_published_pr_number(self, ship_text: str) -> None:
        discharge = phases(ship_text)["Discharge"]
        verify("--check pipeline --pr <number>" in discharge)
        verify("publish `PR:` line" in discharge)
        verify("DEFERRED->FAIL" in discharge)
