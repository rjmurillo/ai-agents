"""Credential-free leg checks of the host tier matrix gate."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
import yaml

from tests.validation.host_tier_matrix_helpers import (
    EXIT_OK,
    expect_equal,
    expect_exit,
    expect_in,
    failures,
    gate,
    job_of,
    leg,
    leg_credential_violations,
    make_repo,
    mutate,
    write_workflow,
)

if TYPE_CHECKING:
    from pathlib import Path

    from tests.validation.host_tier_matrix_helpers import YamlValue


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return make_repo(tmp_path, monkeypatch)


def test_class_9_leg_with_environment(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def change(jobs: dict[str, YamlValue]) -> None:
        job_of(jobs, "smoke-pi")["environment"] = "agent-claude"

    mutate(repo, change)
    expect_in("leg 'smoke-pi' has an 'environment' key", failures(repo, capsys))


def test_class_9_secret_in_job_level_env(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Negative: a secret in the job env, outside any step, is a violation."""

    def change(jobs: dict[str, YamlValue]) -> None:
        job_of(jobs, "smoke-pi")["env"] = {"TOKEN": "${{ secrets.TOKEN }}"}

    mutate(repo, change)
    expect_in("leg 'smoke-pi' uses secrets in an expression", failures(repo, capsys))


def test_class_9_word_secrets_outside_an_expression_is_allowed(repo: Path) -> None:
    """Edge: plain text that says secrets, outside ${{ }}, is not a credential read."""

    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["smoke-codex"] = leg({"run": "echo 'this leg reads no secrets'"})

    mutate(repo, change)
    expect_exit(repo, EXIT_OK)


def test_class_9_github_token_word_outside_an_expression_is_allowed(repo: Path) -> None:
    """Edge: plain text that says github.token, outside ${{ }}, is not a credential read."""

    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["smoke-codex"] = leg({"run": "echo 'this leg never reads github.token'"})

    mutate(repo, change)
    expect_exit(repo, EXIT_OK)


def test_class_9_secrets_key_is_a_violation(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Negative: the reusable-workflow form `secrets: inherit` is a violation."""

    def change(jobs: dict[str, YamlValue]) -> None:
        job_of(jobs, "smoke-pi")["secrets"] = "inherit"

    mutate(repo, change)
    expect_in("leg 'smoke-pi' has a 'secrets' key", failures(repo, capsys))


def test_class_9_missing_permissions_is_a_violation(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: a leg with no permissions key inherits the workflow default."""

    def change(jobs: dict[str, YamlValue]) -> None:
        del job_of(jobs, "smoke-pi")["permissions"]

    mutate(repo, change)
    expect_in("leg 'smoke-pi' permissions are not exactly", failures(repo, capsys))


@pytest.mark.parametrize(
    "permissions",
    [{"contents": "write"}, {"contents": "read", "id-token": "write"}, {}, "write-all"],
)
def test_class_9_permissions_other_than_contents_read(
    repo: Path, capsys: pytest.CaptureFixture[str], permissions: YamlValue
) -> None:
    """Negative: any value but exactly {contents: read} is a violation."""

    def change(jobs: dict[str, YamlValue]) -> None:
        job_of(jobs, "smoke-codex")["permissions"] = permissions

    mutate(repo, change)
    expect_in("leg 'smoke-codex' permissions are not exactly", failures(repo, capsys))


def test_class_9_leg_with_contents_read_permissions_has_no_credential_violation() -> None:
    """Positive: the fixture leg is credential-free."""
    expect_equal(leg_credential_violations("smoke-codex", leg()), [])


_LEG = "leg 'smoke-codex'"
_WORKFLOW_ENV = "workflow-level env"
_GITHUB_ERROR = "uses the github context in an expression other than a property"


def _set_workflow_env(repo: Path, env: dict[str, YamlValue]) -> None:
    data = yaml.safe_load((repo / gate.WORKFLOW).read_text(encoding="utf-8"))
    data["env"] = env
    write_workflow(repo, data)


def _set_expression(repo: Path, location: str, expression: str) -> None:
    """Put the same input in either the step or the inherited workflow environment."""
    env: dict[str, YamlValue] = {"TOKEN": expression}
    if location == _WORKFLOW_ENV:
        _set_workflow_env(repo, env)
        return

    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["smoke-codex"] = leg({"env": env})

    mutate(repo, change)


@pytest.mark.parametrize("location", [_LEG, _WORKFLOW_ENV])
@pytest.mark.parametrize(
    "expression",
    [
        "${{ secrets.TOKEN }}",
        "${{ secrets['TOKEN'] }}",
        "${{ toJSON(secrets) }}",
        "${{ format('{0}', secrets.TOKEN) }}",
        "${{ SECRETS.API_KEY }}",
        "${{ Secrets['API_KEY'] }}",
        "${{ toJSON(SECRETS) }}",
        "${{ format('{0}', sEcReTs.API_KEY) }}",
        "${{ format('Secrets: {0}', Secrets.API_KEY) }}",
    ],
)
def test_class_9_secret_expression_forms(
    repo: Path, capsys: pytest.CaptureFixture[str], location: str, expression: str
) -> None:
    """Secret reads are case insensitive, including when a label precedes the read."""
    _set_expression(repo, location, expression)
    expect_in(f"{location} uses secrets in an expression", failures(repo, capsys))


@pytest.mark.parametrize("location", [_LEG, _WORKFLOW_ENV])
@pytest.mark.parametrize(
    "expression",
    [
        "${{ github['token'] }}",
        '${{ github["token"] }}',
        "${{ github[ 'token' ] }}",
        '${{ github ["token"] }}',
        "${{ toJSON(github) }}",
        "${{ tojson( github ) }}",
        "${{ TOJSON(GITHUB) }}",
        "${{ toJSON(github.*) }}",
        "${{ github.* }}",
        "${{ github['sha'] }}",
        "${{ github[format('{0}', 'token')] }}",
        "${{ toJSON(GitHub) }}",
        "${{ github . Token }}",
        "${{ github.token }}",
        "${{ format('{0}', github) }}",
        "${{ GitHub.Token }}",
        "${{ github }}",
    ],
)
def test_class_9_github_context_must_be_a_named_property_read(
    repo: Path, capsys: pytest.CaptureFixture[str], location: str, expression: str
) -> None:
    """Reject the token, the full context, wildcards and indexed reads."""
    _set_expression(repo, location, expression)
    expect_in(f"{location} {_GITHUB_ERROR}", failures(repo, capsys))


@pytest.mark.parametrize("location", [_LEG, _WORKFLOW_ENV])
@pytest.mark.parametrize(
    "expression",
    [
        "${{ github.sha }}",
        "${{ toJSON(matrix) }}",
        "${{ github.event_name }}",
        "${{ github.event.pull_request.base.sha }}",
        "${{ github.event.pull_request.head.repo.full_name }}",
        "${{ github.actor == 'github-actions[bot]' }}",
        "${{ contains(github.ref, 'token') }}",
        "${{ github.actor == 'it''s github.token' }}",
        "${{ needs.github.outputs.value }}",
        "${{ github.tokens }}",
        "${{ 'secrets' }}",
        "${{ 'Secrets' }}",
        "${{ format('It''s no Secrets: {0}', github.sha) }}",
        "${{ matrix.Secretary }}",
        "${{ SECRETS_NOTE }}",
    ],
)
def test_class_9_credential_free_expressions(repo: Path, location: str, expression: str) -> None:
    """Allow named properties, quoted labels and unrelated identifiers in both scopes."""
    _set_expression(repo, location, expression)
    expect_exit(repo, EXIT_OK)


@pytest.mark.parametrize("target", ["step", "job"])
def test_class_9_github_token_in_a_bare_if_is_a_violation(
    repo: Path, capsys: pytest.CaptureFixture[str], target: str
) -> None:
    """Negative: GitHub reads an if: without the ${{ }} wrapper, so the gate does too."""

    def change(jobs: dict[str, YamlValue]) -> None:
        if target == "job":
            job_of(jobs, "smoke-codex")["if"] = "github.token != ''"
        else:
            jobs["smoke-codex"] = leg({"if": "github.token != ''", "run": "echo hi"})

    mutate(repo, change)
    expect_in(f"{_LEG} {_GITHUB_ERROR}", failures(repo, capsys))


def test_class_9_github_property_read_in_a_bare_if_is_allowed(repo: Path) -> None:
    """Positive: a bare if: that reads a named github property passes."""

    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["smoke-codex"] = leg({"if": "github.event_name == 'pull_request'", "run": "echo hi"})

    mutate(repo, change)
    expect_exit(repo, EXIT_OK)


def test_class_9_github_token_word_in_workflow_env_text_is_allowed(repo: Path) -> None:
    """Edge: plain text that says github.token, outside ${{ }}, is not a credential read."""
    _set_workflow_env(repo, {"NOTE": "this env never reads github.token"})
    expect_exit(repo, EXIT_OK)


def test_class_9_workflow_env_variable_named_if_is_not_a_condition(repo: Path) -> None:
    """Edge: an env variable named if holds plain text, so its value is not an if: condition."""
    _set_workflow_env(repo, {"if": "github"})
    expect_exit(repo, EXIT_OK)


def test_class_9_workflow_env_variable_named_if_still_reads_expressions(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: a ${{ }} body in an env variable named if is scanned like any other."""
    _set_workflow_env(repo, {"if": "${{ github.token }}"})
    expect_in("workflow-level env uses the github context in an expression", failures(repo, capsys))
