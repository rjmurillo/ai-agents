"""Guards renovate.json: fresh lockfile pins (#6028) and automerge of every update.

pip-audit went red on main because uv.lock held stale transitive pins
(pyjwt, urllib3) with known CVEs. config:recommended leaves
lockFileMaintenance off, so Renovate only bumped direct dependencies.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

CONFIG_PATH = Path(__file__).resolve().parents[1] / "renovate.json"

# Every Renovate update automerges. Richard directed this on 2026-11-23 (PR #7521):
# CI is the gate, not a human approval on each bump. The devcontainer, workflow,
# and CLI smoke exemptions that used to turn automerge off are gone.

# Workflow files and the CLI smoke pins (#6506 review-gates-15, workflow-ci-01).
# Renovate now automerges them. The Dependabot guard still skips its own merge
# for these two directories, and its drift test reads the globs from here.
_WORKFLOW_FILE_GLOB = ".github/workflows/**"
_CLI_SMOKE_FILE_GLOB = ".github/cli-smoke/**"
_EXEMPT_FILE_GLOBS = [_WORKFLOW_FILE_GLOB, _CLI_SMOKE_FILE_GLOB]

RenovateConfig = dict[str, Any]


@pytest.fixture(scope="module")
def config() -> RenovateConfig:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def test_lock_file_maintenance_enabled(config: dict[str, Any]) -> None:
    lfm = config["lockFileMaintenance"]
    assert lfm["enabled"] is True


def test_lock_file_maintenance_has_schedule(config: dict[str, Any]) -> None:
    schedule = config["lockFileMaintenance"]["schedule"]
    assert isinstance(schedule, list)
    assert schedule == ["before 4am on monday"]


def test_lock_file_maintenance_automerges(config: dict[str, Any]) -> None:
    assert config["lockFileMaintenance"]["automerge"] is True


def test_vulnerability_alerts_enabled(config: dict[str, Any]) -> None:
    assert config["vulnerabilityAlerts"]["enabled"] is True


def test_vulnerability_alerts_bypass_minimum_release_age(config: dict[str, Any]) -> None:
    alerts = config["vulnerabilityAlerts"]
    assert "minimumReleaseAge" in alerts
    assert alerts["minimumReleaseAge"] is None


def test_vulnerability_alerts_label_security(config: dict[str, Any]) -> None:
    assert "security" in config["vulnerabilityAlerts"]["labels"]


def test_global_automerge_and_platform_automerge_enabled(config: dict[str, Any]) -> None:
    assert config["automerge"] is True
    assert config["platformAutomerge"] is True


def test_python_runtime_uses_renovate_to_gate_automerge(config: RenovateConfig) -> None:
    """The pyenv and Docker managers both look up Python through Docker (#7842)."""
    overrides = [
        {key: value for key, value in rule.items() if key != "description"}
        for rule in config["packageRules"]
        if "platformAutomerge" in rule
    ]
    if len(overrides) != 1:
        pytest.fail(f"Expected one platform automerge override, got {overrides}")
    (rule,) = overrides
    (matcher,) = rule.pop("matchDepNames")
    if rule != {"matchDatasources": ["docker"], "platformAutomerge": False}:
        pytest.fail(f"Unexpected Python runtime merge policy: {rule}")

    if not matcher.startswith("/") or not matcher.endswith("/i"):
        pytest.fail(f"Expected a case-insensitive Renovate pattern, got {matcher}")
    pattern = re.compile(matcher[1:-2], re.IGNORECASE)
    official = {
        "python",
        "library/python",
        "docker.io/python",
        "index.docker.io/library/python",
        "registry-1.docker.io:443/library/python",
        "registry.hub.docker.com:443/library/python",
        "REGISTRY-1.DOCKER.IO/library/python",
        "registry-1.docker.io./library/python",
        "registry-1.docker.io:0443/library/python",
    }
    other = {"python-tools", "acme/python", "ghcr.io/library/python", "docker.io/acme/python"}
    matched = {name for name in official | other if pattern.search(name)}
    if matched != official:
        pytest.fail(f"Expected to match {sorted(official)}, got {sorted(matched)}")


def test_the_testmon_hold_matches_the_project_bound(config: RenovateConfig) -> None:
    """Renovate and pyproject.toml hold pytest-testmon at one bound (#8537).

    With the rule alone, `uv lock --upgrade` still takes the release. With the
    bound alone, Renovate rewrites the bound and opens the same failing PR.
    """
    allowed = [
        rule["allowedVersions"]
        for rule in config["packageRules"]
        if rule.get("matchPackageNames") == ["pytest-testmon"]
    ]
    project = (CONFIG_PATH.parent / "pyproject.toml").read_text(encoding="utf-8")
    bounds = set(re.findall(r'"pytest-testmon[^"]*?(<[^",]+)"', project))
    if set(allowed) != bounds or len(allowed) != 1:
        pytest.fail(f"renovate.json allows {allowed}, pyproject.toml bounds {sorted(bounds)}")


def test_no_package_rule_disables_automerge(config: dict[str, Any]) -> None:
    """Automerge is on for every update, so no rule may turn it off (PR #7521).

    A rule with `automerge: false` would quietly pull every update it matches
    off the automerge path. Turning one back on takes a deliberate edit here.
    """
    disabled = [rule for rule in config["packageRules"] if rule.get("automerge") is False]
    assert not disabled, f"rules that disable automerge: {disabled}"


def test_devcontainer_updates_automerge(config: dict[str, Any]) -> None:
    """The devcontainer manager rule automerges and stays last (PR #7521).

    Renovate applies packageRules in order with later rules winning. The rule
    keeps the last slot so its description of lock refresh risk stays beside
    the setting that accepts it.
    """
    rules = config["packageRules"]
    matches = [i for i, rule in enumerate(rules) if "devcontainer" in rule.get("matchManagers", [])]
    assert matches, "no packageRules entry names the devcontainer manager"
    assert rules[matches[-1]]["automerge"] is True
    assert matches[-1] == len(rules) - 1


def test_scanner_lock_and_action_share_one_pull_request(config: RenovateConfig) -> None:
    """The lock and the action must name one scanner, so they move together (#7835)."""
    grouped = [
        (rule["matchPackageNames"], rule["groupName"], rule.get("minimumReleaseAge"))
        for rule in config["packageRules"]
        if "groupName" in rule
    ]
    scanner = ["plugin-scanner", "hashgraph-online/ai-plugin-scanner-action"]
    if grouped != [(scanner, "plugin scanner", "7 days")]:
        pytest.fail(f"Unexpected Renovate groups: {grouped}")


def test_no_package_rule_excludes_packages_from_automerge(config: dict[str, Any]) -> None:
    for rule in config["packageRules"]:
        names = rule.get("matchPackageNames", [])
        assert not any(name.startswith("!") for name in names)


def test_cli_packages_keep_release_age_and_automerge(config: dict[str, Any]) -> None:
    rule = next(
        r
        for r in config["packageRules"]
        if "@anthropic-ai/claude-code" in r.get("matchPackageNames", [])
    )
    assert rule["automerge"] is True
    assert rule["minimumReleaseAge"] == "7 days"
    assert set(rule["matchUpdateTypes"]) == {"major", "minor", "patch"}


def test_major_updates_stay_labelled(config: dict[str, Any]) -> None:
    rule = next(r for r in config["packageRules"] if r.get("matchUpdateTypes") == ["major"])
    assert "renovate-major" in rule["addLabels"]
    assert rule.get("automerge") is not False


def test_package_rules_keep_minimum_release_age(config: dict[str, Any]) -> None:
    ages = [r.get("minimumReleaseAge") for r in config["packageRules"]]
    assert "7 days" in ages


def test_still_extends_recommended_preset(config: dict[str, Any]) -> None:
    assert "config:recommended" in config["extends"]


def test_python_is_held_at_3_14(config: RenovateConfig) -> None:
    """Renovate must not propose Python 3.15 while the stack is 3.14 (PR #7796 failed CI)."""
    rule = next(r for r in config["packageRules"] if r.get("matchDepNames") == ["python"])
    pattern = re.compile(rule["allowedVersions"].strip("/"))
    allowed = {"3.14", "3.14.8", "3.14.11"}
    candidates = allowed | {"3.15", "3.15.2", "3.140.0", "4.0"}
    accepted = {version for version in candidates if pattern.search(version)}
    if accepted != allowed:
        pytest.fail(f"Expected Python versions {sorted(allowed)}, got {sorted(accepted)}")
