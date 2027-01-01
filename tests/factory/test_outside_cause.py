"""A finding with a reviewed outside cause is skipped. Each other finding stays ready."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, NamedTuple, cast

import pytest
import yaml

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_config, loop_queue
from scripts.factory import loop_github as github
from scripts.factory.loop_core import DEFAULT_BLUEPRINT, EXIT_OK, Issue, Json, JsonObject
from scripts.friction_judge import hub, transcripts
from scripts.friction_judge.findings import Cost, issue_body
from tests.factory.factory_helpers import (
    ATTEMPTED_LABEL,
    CONFIG,
    DEFAULT_CREATED,
    REAL_CONFIG,
    FakeGitHub,
    check_contains,
    check_equal,
    check_true,
    fenced,
    issue,
    ledger_comments,
    printed,
)

if TYPE_CHECKING:
    from scripts.factory.loop_config import Config
    from scripts.friction_judge.schema import HubRow

LABEL = REAL_CONFIG["state_labels"]["outside_cause"]
WINDOW = ("2026-12-22T00:00:00Z", "2026-12-23T00:00:00Z")
NETWORK = 8353
TOOL_KEY = "transcripts:tool-failure:9f757e0c5725"
TOOL_FAILURE = (
    "mcp__plugin_context-mode_context-mode__ctx_execute|internal error. fix: run ctx_doctor."
)


class Hub(NamedTuple):
    """One cluster of failed hub requests, as the hub log query returns it."""

    provider: str = "claude"
    client_status: int = 500
    statuses: tuple[int, ...] = (0,)
    never_sent: int = 0
    failed: int = 16
    sample: str = "Post \\"
    errors: int = 1

    def body(self, *others: Hub) -> str:
        """Write the issue body with the judge's own code.

        Args:
            others: More clusters with the same friction key.

        Returns:
            The body.
        """
        rows = [cluster.row() for cluster in (self, *others)]
        [finding] = hub.error_findings(rows, {self.provider: 1168})
        return issue_body(finding, WINDOW)

    def row(self) -> HubRow:
        """Write the cluster as the hub log query returns it.

        Returns:
            The row.
        """
        row = {
            "client_status": self.client_status,
            "statuses": list(self.statuses),
            "provider": self.provider,
            "msg_class": re.sub(r"[0-9]+", "#", self.sample.partition("(")[0].strip().lower()),
            "sample": self.sample,
            "errors": self.errors,
            "n": self.failed,
            "sessions": 10,
            "never_sent": self.never_sent,
            "first": "2026-12-22 23:44:56",
            "last": "2026-12-22 23:48:28",
            "ids": ["a"],
            "models": ["claude-opus-5-5", "gpt-6.2-sol"],
        }
        return cast("HubRow", row)


NETWORK_HUB = Hub()
OVERLOADED = "Our servers are currently overloaded. Please try again later."
OVERLOAD_HUB = Hub("codex", 502, (200,), 0, 27, OVERLOADED)
SLOW_DOWN_HUB = OVERLOAD_HUB._replace(sample=OVERLOADED.replace("try again later", "slow down"))
DEVIN_HUB = Hub(
    provider="",
    client_status=429,
    never_sent=13,
    failed=13,
    sample=(
        "All credentials for model devin/gemini-4-neon are cooling down (last error: devin "
        "upstream error (failed_precondition): Your weekly usage quota has been exhausted.)"
    ),
)
# This repository picks the model of its own workers, so this quota can have a cause here.
QUOTA_HUB = Hub(
    provider="",
    client_status=429,
    never_sent=27,
    failed=27,
    sample=(
        "All credentials for model gpt-6.2-sol are cooling down "
        "(last error: usage_limit_reached: The usage limit has been reached)"
    ),
)


def _tool_body(failure: str = TOOL_FAILURE) -> str:
    named = f"The normalized failure `{failure}` recurs in 11 sessions"
    finding = transcripts.quiet_finding(transcripts.finding_key(failure), named, 501, WINDOW)
    if finding is None:
        pytest.fail("the judge cannot read its own cause text")
    finding.counts["failed_runs"] = 11
    finding.cost = Cost(unit="failed_tool_calls", value=20)
    return issue_body(finding, WINDOW)


def _status(body: str, config: Config = REAL_CONFIG, **extra: Json) -> str:
    queue = loop_queue.build_queue([issue(1, body, DEFAULT_CREATED, **extra)], config)
    [found] = [status for status in loop_queue.STATUSES if queue[status]]
    return found


# Match: the proven cases.


@pytest.mark.parametrize(
    ("body", "proof"),
    [
        (NETWORK_HUB.body(), NETWORK),
        (NETWORK_HUB._replace(provider="antigravity").body(), 8389),
        (_tool_body(), 8401),
        (OVERLOAD_HUB.body(), 8697),
        (DEVIN_HUB.body(), 8698),
    ],
    ids=["network", "network-other-provider", "plugin", "overload", "devin-quota"],
)
def test_a_proven_cause_is_outside_and_names_its_proof(body: str, proof: int) -> None:
    queue = loop_queue.build_queue([issue(1, body)], REAL_CONFIG)
    check_equal(queue["ready"], [], "ready")
    [item] = cast("list[JsonObject]", queue["outside_cause"])
    entry = cast("JsonObject", item["outside_cause"])
    check_true("the proof", holds=proof in cast("list[Json]", entry["proof"]))


def test_the_plugin_fixture_has_the_key_of_the_real_issue() -> None:
    check_equal(transcripts.finding_key(TOOL_FAILURE), TOOL_KEY, "key")


# Near miss: the same key shape with other evidence, or the same class with another key.


@pytest.mark.parametrize(
    "body",
    [
        NETWORK_HUB._replace(statuses=(500,)).body(),
        NETWORK_HUB._replace(statuses=(0, 200)).body(),
        NETWORK_HUB._replace(never_sent=16).body(),
        NETWORK_HUB._replace(never_sent=3).body(),
        NETWORK_HUB._replace(client_status=502).body(),
        NETWORK_HUB._replace(sample="Post failed: bad request").body(),
        QUOTA_HUB.body(),
        OVERLOAD_HUB._replace(statuses=(503,)).body(),
        OVERLOAD_HUB._replace(never_sent=1).body(),
        SLOW_DOWN_HUB.body(),
        DEVIN_HUB._replace(never_sent=12).body(),
        DEVIN_HUB._replace(sample=DEVIN_HUB.sample.replace("gemini-4-neon", "claude-opus")).body(),
        DEVIN_HUB._replace(statuses=(429,)).body(),
        DEVIN_HUB._replace(sample=DEVIN_HUB.sample.replace("usage quota", "sign-in")).body(),
        Hub("", 400, never_sent=40, failed=40, sample="unknown provider for model x").body(),
        Hub(statuses=(400,), client_status=400, sample="Advisor tool result content").body(),
        _tool_body("Bash|internal error. fix: run ctx_doctor."),
    ],
    ids=[
        "upstream-answered",
        "mixed-upstream",
        "never-sent",
        "some-never-sent",
        "other-status",
        "other-post-error",
        "quota-of-a-model-this-repository-picks",
        "overload-upstream-answered",
        "overload-some-never-sent",
        "overload-same-key-other-text",
        "devin-some-sent",
        "devin-model-of-the-router",
        "devin-upstream-answered",
        "devin-same-key-other-error",
        "unknown-provider",
        "advisor-content",
        "other-tool",
    ],
)
def test_a_near_miss_stays_ready(body: str) -> None:
    check_equal(_status(body), "ready", "status")


def test_the_error_text_decides_between_two_findings_with_one_key() -> None:
    markers = {hub_row.body().partition("\n")[0] for hub_row in (OVERLOAD_HUB, SLOW_DOWN_HUB)}
    check_equal(len(markers), 1, "keys")
    check_contains(markers.pop(), "hub:error:502:codex:our-servers-are-currently-overloaded-")


@pytest.mark.parametrize(
    "body",
    [
        OVERLOAD_HUB.body(SLOW_DOWN_HUB._replace(failed=16)),
        OVERLOAD_HUB._replace(errors=2).body(),
        DEVIN_HUB._replace(errors=2).body(),
        NETWORK_HUB._replace(errors=0).body(),
    ],
    ids=["two-clusters", "overload", "devin-daily-and-weekly", "not-counted"],
)
def test_a_group_that_can_hold_another_error_stays_ready(body: str) -> None:
    check_contains(body, "Requests with this key can have other errors.")
    check_equal(_status(body), "ready", "status")


# Missing field: the safe side is ready.


@pytest.mark.parametrize(
    ("text", "replacement"),
    [
        (" (upstream status 0)", ""),
        (" 0 of 16 requests never reached a provider (attempts = 0).", ""),
        (" Representative error: `Post \\`", ""),
        ("Post \\", ""),
        ("<!-- friction-key: hub:error:500:claude:post -->", ""),
        ("## Suspected root cause", "## Notes"),
    ],
    ids=["upstream", "attempts", "error", "empty-error", "key", "section"],
)
def test_a_missing_field_stays_ready(text: str, replacement: str) -> None:
    body = NETWORK_HUB.body()
    check_contains(body, text)
    check_equal(_status(body.replace(text, replacement)), "ready", "status")


def test_zero_failed_requests_match_neither_all_nor_none() -> None:
    for text, share in ((NETWORK_HUB.body(), "0 of 16"), (DEVIN_HUB.body(), "13 of 13")):
        check_contains(text, share)
        check_equal(_status(text.replace(share, "0 of 0")), "ready", share)


def test_a_number_too_long_to_read_stays_ready() -> None:
    body = NETWORK_HUB.body().replace("0 of 16 requests", f"0 of {'9' * 5000} requests")
    check_equal(_status(body), "ready", "status")


def test_a_body_that_the_judge_did_not_write_stays_ready() -> None:
    cause = NETWORK_HUB.body().partition("## Suspected root cause\n\n")[2].partition("\n")[0]
    check_contains(cause, "The hub answered 500")
    marker = "<!-- friction-key: hub:error:500:claude:post -->\n"
    check_equal(_status(marker + fenced(suspected_root_cause=cause)), "ready", "status")


def test_a_blueprint_with_no_list_skips_nothing() -> None:
    check_equal(_status(NETWORK_HUB.body(), CONFIG), "ready", "status")


# Precedence: only a finding that would be ready changes.


def test_every_earlier_status_wins_over_the_list() -> None:
    body = NETWORK_HUB.body()
    check_equal(_status(body, labels=[{"name": ATTEMPTED_LABEL}]), "attempted", "attempted")
    blocked: Json = {"blocked_by": 1}
    check_equal(_status(body, issue_dependencies_summary=blocked), "blocked", "blocked")
    check_equal(_status(NETWORK_HUB._replace(failed=9).body()), "below_threshold", "below")


def test_an_untrusted_author_stays_untrusted() -> None:
    check_equal(_status(NETWORK_HUB.body(), author_association="NONE"), "untrusted", "status")


# The label and the whole cycle.


class World:
    """A repository with friction issues, a ledger, and a record of each label write."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.ledger = FakeGitHub(monkeypatch, ledger_comments("pr", "no-pr"))
        self.issues: list[Issue] = []
        self.log: list[tuple[str, int, str]] = []
        self.comments: list[tuple[int, str]] = []
        patches = {
            "fetch_issues": self._issues,
            "bot_set_labels": lambda _o, _r, _n: {LABEL},
            "add_labels": lambda _o, _r, n, labels: self.log.append(("add", n, labels[0])),
            "remove_label": lambda _o, _r, n, label: self.log.append(("remove", n, label)),
            "post_comment": lambda _o, _r, n, body: self.comments.append((n, body)),
        }
        for name, replacement in patches.items():
            monkeypatch.setattr(github, name, replacement)

    def _issues(self, _owner: str, _repo: str, label: str, _state: str) -> list[Issue]:
        return self.issues if label == REAL_CONFIG["issue_label"] else self.ledger.issues

    def add(self, number: int, body: str, *labels: str, association: str = "OWNER") -> None:
        names = cast("Json", [{"name": name} for name in labels])
        url = f"https://github.com/o/r/issues/{number}"
        extra: dict[str, Json] = {"author_association": association, "html_url": url}
        self.issues.append(issue(number, body, DEFAULT_CREATED, labels=names, **extra))


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> World:
    return World(monkeypatch)


def _run(argv: list[str], capsys: pytest.CaptureFixture[str]) -> dict[str, Json]:
    check_equal(cli.main(argv), EXIT_OK, "exit code")
    return printed(capsys)


def test_a_cycle_with_only_outside_findings_has_no_work(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.add(1, NETWORK_HUB.body())
    world.add(2, _tool_body())
    before = _run(["ledger"], capsys)
    queue = _run(["queue"], capsys)
    _run(["intake-sync"], capsys)
    check_equal(queue["ready"], [], "ready")
    check_equal(cast("JsonObject", queue["counts"])["outside_cause"], 2, "outside")
    check_equal(world.log, [("add", 1, LABEL), ("add", 2, LABEL)], "labels")
    # No claim and no record: the ledger got no comment, so the streak is the same.
    check_equal(world.ledger.posted, [], "ledger writes")
    after = _run(["ledger"], capsys)
    check_equal((after["streak_without_pr"], after["abort"]), (1, False), "streak")
    check_equal(after, before, "ledger state")


def test_the_comment_gives_the_cause_the_proof_and_the_whole_list(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.add(1, NETWORK_HUB.body())
    _run(["intake-sync"], capsys)
    [(number, text)] = world.comments
    check_equal(number, 1, "issue")
    check_contains(
        text,
        "its cause is outside this repository",
        "The model hub got no HTTP response from the provider.",
        "#8353, #8389",
        "https://github.com/o/r/issues?q=is%3Aissue+is%3Aopen+"
        "label%3A%22friction%3Aoutside-cause%22",
    )


def test_a_label_that_matches_the_status_adds_no_second_comment(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.add(1, NETWORK_HUB.body(), LABEL)
    check_equal(_run(["intake-sync"], capsys)["actions"], [], "actions")


def test_the_label_alone_excuses_nothing_and_goes_when_the_match_ends(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    # A bot, a person, or the loop can set the label. Only the list decides the status.
    world.add(1, NETWORK_HUB._replace(statuses=(500,)).body(), LABEL)
    check_equal(cast("JsonObject", _run(["queue"], capsys)["counts"])["ready"], 1, "ready")
    _run(["intake-sync"], capsys)
    check_equal((world.log, world.comments), ([("remove", 1, LABEL)], []), "writes")


def test_an_untrusted_issue_gets_no_label_and_no_comment(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.add(1, NETWORK_HUB.body(), association="NONE")
    check_equal(_run(["intake-sync"], capsys)["actions"], [], "actions")


# The list itself.


@pytest.mark.parametrize(
    "change",
    [
        {"error": ""},
        {"error": " "},
        {"key": "hub:error:500:*:*"},
        {"key": "hub:error:500:*:?*"},
        {"key": "*"},
        {"key": "hub:error:*"},
        {"key": "hub:failover:codex"},
        {"key": "transcripts:tool-failure:*"},
        {"upstream_status": None},
        {"never_sent": None},
        {"never_sent": "some"},
        {"cause": None},
        {"proof": []},
        {"friction_class": "model-provider"},
    ],
    ids=lambda change: "-".join(f"{key}={value}" for key, value in change.items()),
)
def test_a_broad_or_unproved_entry_is_refused(change: JsonObject) -> None:
    data = yaml.safe_load(DEFAULT_BLUEPRINT.read_text(encoding="utf-8"))
    entry = data["config"]["outside_causes"][0] | change
    data["config"]["outside_causes"][0] = {k: v for k, v in entry.items() if v is not None}
    check_true("an error", holds=bool(loop_config.blueprint_errors(data, DEFAULT_BLUEPRINT.parent)))


def test_the_prompts_let_the_loop_propose_an_entry_and_never_add_one() -> None:
    prompts = DEFAULT_BLUEPRINT.parent / "prompts"
    intake, hypothesize = (
        " ".join((prompts / f"{name}.md").read_text(encoding="utf-8").split())
        for name in ("intake", "hypothesize")
    )
    check_contains(intake, "no ready finding, and no measurable entry, end the cycle: do not claim")
    check_contains(intake, "Only the list decides. Never skip a `ready` finding")
    check_contains(hypothesize, "may propose an entry for `outside_causes`. Never add one")
    check_contains(hypothesize, "The finding still counts as worked.")
