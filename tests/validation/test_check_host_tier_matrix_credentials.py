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


def test_class_9_leg_reading_a_secret(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["smoke-codex"] = leg({"env": {"TOKEN": "${{ secrets.TOKEN }}"}})

    mutate(repo, change)
    expect_in("leg 'smoke-codex' uses secrets in an expression", failures(repo, capsys))


@pytest.mark.parametrize(
    "expression",
    [
        "${{ secrets.TOKEN }}",
        "${{ secrets['TOKEN'] }}",
        "${{ toJSON(secrets) }}",
        "${{ format('{0}', secrets.TOKEN) }}",
    ],
)
def test_class_9_secret_expression_forms(
    repo: Path, capsys: pytest.CaptureFixture[str], expression: str
) -> None:
    """Negative: every ${{ }} form that names secrets is a violation."""

    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["smoke-codex"] = leg({"env": {"TOKEN": expression}})

    mutate(repo, change)
    expect_in("leg 'smoke-codex' uses secrets in an expression", failures(repo, capsys))


def test_class_9_secret_in_job_level_env(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Negative: a secret in the job env, outside any step, is a violation."""

    def change(jobs: dict[str, YamlValue]) -> None:
        job_of(jobs, "smoke-pi")["env"] = {"TOKEN": "${{ secrets.TOKEN }}"}

    mutate(repo, change)
    expect_in("leg 'smoke-pi' uses secrets in an expression", failures(repo, capsys))


def test_class_9_secret_in_workflow_top_level_env(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: a secret in the workflow top-level env reaches every leg."""
    data = yaml.safe_load((repo / gate.WORKFLOW).read_text(encoding="utf-8"))
    data["env"] = {"TOKEN": "${{ secrets.TOKEN }}"}
    write_workflow(repo, data)
    expect_in("workflow-level env uses secrets in an expression", failures(repo, capsys))


def test_class_9_word_secrets_outside_an_expression_is_allowed(repo: Path) -> None:
    """Edge: plain text that says secrets, outside ${{ }}, is not a credential read."""

    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["smoke-codex"] = leg({"run": "echo 'this leg reads no secrets'"})

    mutate(repo, change)
    expect_exit(repo, EXIT_OK)


def test_class_9_github_token_expression_is_a_violation(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: a ${{ github.token }} expression anywhere in a leg is a violation."""

    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["smoke-codex"] = leg({"env": {"TOKEN": "${{ github.token }}"}})

    mutate(repo, change)
    expect_in(
        "leg 'smoke-codex' uses the github context in an expression other than a property",
        failures(repo, capsys),
    )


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
    ],
)
def test_class_9_github_token_expression_forms(
    repo: Path, capsys: pytest.CaptureFixture[str], expression: str
) -> None:
    """Negative: every ${{ }} form that reads the github token is a violation."""

    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["smoke-codex"] = leg({"env": {"TOKEN": expression}})

    mutate(repo, change)
    expect_in(
        "leg 'smoke-codex' uses the github context in an expression other than a property",
        failures(repo, capsys),
    )


@pytest.mark.parametrize(
    "expression",
    [
        "${{ github.sha }}",
        "${{ toJSON(matrix) }}",
        "${{ github.event_name }}",
    ],
)
def test_class_9_other_github_context_reads_are_allowed(repo: Path, expression: str) -> None:
    """Edge: a github context read that is not the token is not a credential read."""

    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["smoke-codex"] = leg({"env": {"VALUE": expression}})

    mutate(repo, change)
    expect_exit(repo, EXIT_OK)


@pytest.mark.parametrize(
    "expression",
    [
        "${{ toJSON(github.*) }}",
        "${{ github.* }}",
        "${{ github['sha'] }}",
        "${{ github[format('{0}', 'token')] }}",
        "${{ toJSON(GitHub) }}",
        "${{ github . Token }}",
        "${{ github.token }}",
        "${{ format('{0}', github) }}",
    ],
)
def test_class_9_github_context_must_be_a_named_property_read(
    repo: Path, capsys: pytest.CaptureFixture[str], expression: str
) -> None:
    """Negative: any use of github that is not a property read by name, or reads token."""

    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["smoke-codex"] = leg({"env": {"VALUE": expression}})

    mutate(repo, change)
    expect_in(
        "leg 'smoke-codex' uses the github context in an expression other than a property",
        failures(repo, capsys),
    )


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
    expect_in(
        "leg 'smoke-codex' uses the github context in an expression other than a property",
        failures(repo, capsys),
    )


@pytest.mark.parametrize(
    "expression",
    [
        "${{ github.sha }}",
        "${{ github.event.pull_request.base.sha }}",
        "${{ github.event.pull_request.head.repo.full_name }}",
        "${{ github.actor == 'github-actions[bot]' }}",
        "${{ contains(github.ref, 'token') }}",
        "${{ github.actor == 'it''s github.token' }}",
        "${{ needs.github.outputs.value }}",
        "${{ github.tokens }}",
    ],
)
def test_class_9_named_github_property_reads_are_allowed(repo: Path, expression: str) -> None:
    """Positive: a named property read, and the word github inside a literal, is allowed."""

    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["smoke-codex"] = leg({"env": {"VALUE": expression}})

    mutate(repo, change)
    expect_exit(repo, EXIT_OK)


def test_class_9_github_property_read_in_a_bare_if_is_allowed(repo: Path) -> None:
    """Positive: a bare if: that reads a named github property passes."""

    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["smoke-codex"] = leg({"if": "github.event_name == 'pull_request'", "run": "echo hi"})

    mutate(repo, change)
    expect_exit(repo, EXIT_OK)


_MIXED_CASE_SECRETS = [
    "${{ SECRETS.API_KEY }}",
    "${{ Secrets['API_KEY'] }}",
    "${{ toJSON(SECRETS) }}",
    "${{ format('{0}', sEcReTs.API_KEY) }}",
    "${{ format('Secrets: {0}', Secrets.API_KEY) }}",
]


def _set_workflow_env(repo: Path, env: dict[str, YamlValue]) -> None:
    data = yaml.safe_load((repo / gate.WORKFLOW).read_text(encoding="utf-8"))
    data["env"] = env
    write_workflow(repo, data)


@pytest.mark.parametrize("expression", _MIXED_CASE_SECRETS)
def test_class_9_secret_names_are_case_insensitive_in_a_leg(
    repo: Path, capsys: pytest.CaptureFixture[str], expression: str
) -> None:
    """Negative: GitHub expression names ignore case, so SECRETS reads a secret too."""

    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["smoke-codex"] = leg({"env": {"TOKEN": expression}})

    mutate(repo, change)
    expect_in("leg 'smoke-codex' uses secrets in an expression", failures(repo, capsys))


@pytest.mark.parametrize("expression", _MIXED_CASE_SECRETS)
def test_class_9_secret_names_are_case_insensitive_in_workflow_env(
    repo: Path, capsys: pytest.CaptureFixture[str], expression: str
) -> None:
    """Negative: a mixed-case secrets read in the workflow top-level env is a violation."""
    _set_workflow_env(repo, {"TOKEN": expression})
    expect_in("workflow-level env uses secrets in an expression", failures(repo, capsys))


@pytest.mark.parametrize(
    "expression",
    ["${{ 'Secrets' }}", "${{ format('It''s no Secrets: {0}', github.sha) }}"],
)
def test_class_9_secrets_in_a_string_literal_are_text(repo: Path, expression: str) -> None:
    """A quoted label reads no secret in a leg or in the workflow environment."""

    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["smoke-codex"] = leg({"env": {"LABEL": expression}})

    mutate(repo, change)
    _set_workflow_env(repo, {"LABEL": expression})
    expect_exit(repo, EXIT_OK)


@pytest.mark.parametrize("expression", ["${{ matrix.Secretary }}", "${{ SECRETS_NOTE }}"])
def test_class_9_names_that_only_contain_secrets_are_allowed(repo: Path, expression: str) -> None:
    """Positive: a longer name is not the secrets context, in a leg or the workflow env."""

    def change(jobs: dict[str, YamlValue]) -> None:
        jobs["smoke-codex"] = leg({"env": {"VALUE": expression}})

    mutate(repo, change)
    _set_workflow_env(repo, {"VALUE": expression})
    expect_exit(repo, EXIT_OK)


@pytest.mark.parametrize(
    "expression",
    [
        "${{ github.token }}",
        "${{ GitHub.Token }}",
        "${{ toJSON(github) }}",
        "${{ github['token'] }}",
        "${{ github }}",
    ],
)
def test_class_9_github_token_in_workflow_top_level_env(
    repo: Path, capsys: pytest.CaptureFixture[str], expression: str
) -> None:
    """Negative: GitHub copies the top-level env into every job, so the token reaches each leg."""
    _set_workflow_env(repo, {"TOKEN": expression})
    expect_in(
        "workflow-level env uses the github context in an expression other than a property",
        failures(repo, capsys),
    )


@pytest.mark.parametrize("expression", ["${{ github.sha }}", "${{ github.event_name }}"])
def test_class_9_named_github_property_in_workflow_top_level_env_is_allowed(
    repo: Path, expression: str
) -> None:
    """Positive: a github property read by name, other than token, is not a credential read."""
    _set_workflow_env(repo, {"VALUE": expression})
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
