"""Name the reviews that still request changes (issue #7856)."""

from __future__ import annotations

import pytest

from scripts.github_core.bot_config import get_bot_authors_config
from tests.lib.expectations import expect, expect_equal
from tests.skills.claude_skills_import import import_skill_script

_mod = import_skill_script(
    ".claude/skills/github/scripts/pr/why_pr_blocked.py", "why_pr_blocked_reviews"
)
change_request_reviews = _mod.change_request_reviews
describe_change_requests = _mod.describe_change_requests

HEAD = "e28f64baf5" + "0" * 30
OLD = "9def445636" + "1" * 30


def review_node(
    state: str = "CHANGES_REQUESTED",
    *,
    login: str = "coderabbitai",
    kind: str = "Bot",
    commit: str | None = OLD,
    review_id: str | None = "6094621176",
) -> dict:
    return {
        "fullDatabaseId": review_id,
        "state": state,
        "author": {"__typename": kind, "login": login},
        "commit": {"oid": commit} if commit is not None else None,
    }


def _pr(*nodes: dict | None, head: str | None = HEAD) -> dict:
    return {"headRefOid": head, "latestOpinionatedReviews": {"nodes": list(nodes)}}


def test_a_bot_review_on_an_old_commit_is_stale():
    reviews = change_request_reviews(_pr(review_node()))

    expect_equal(
        reviews,
        [
            {
                "Author": "coderabbitai[bot]",
                "IsBot": True,
                "ReviewId": 6094621176,
                "Commit": OLD,
                "IsStale": True,
            }
        ],
    )
    expect_equal(
        describe_change_requests(reviews),
        "coderabbitai[bot] review 6094621176 on 9def445636 (stale: head moved past it)",
    )


def test_a_human_review_on_the_head_is_fresh():
    reviews = change_request_reviews(_pr(review_node(login="octocat", kind="User", commit=HEAD)))

    expect_equal((reviews[0]["IsBot"], reviews[0]["IsStale"]), (False, False))
    expect_equal(
        describe_change_requests(reviews),
        "octocat review 6094621176 on e28f64baf5 (fresh: on the current head)",
    )


def test_a_listed_machine_account_is_a_bot_without_the_app_suffix(monkeypatch):
    monkeypatch.setattr(_mod, "get_bot_authors", lambda: ["Machine-Account"])

    reviews = change_request_reviews(
        _pr(
            review_node(login="machine-account", kind="User"),
            review_node(login="person-bot", kind="User"),
        )
    )

    expect_equal(
        [(review["Author"], review["IsBot"]) for review in reviews],
        [("machine-account", True), ("person-bot", False)],
    )


def test_a_bot_list_with_an_empty_category_still_loads(tmp_path, monkeypatch):
    config = tmp_path / "bot-authors.yml"
    config.write_text("reviewer:\n  - machine-account\nautomation:\n", encoding="utf-8")
    # Without a repository root the loader accepts a file under tmp_path.
    monkeypatch.setattr("scripts.github_core.bot_config._find_repo_root", lambda: None)

    bots = get_bot_authors_config(config_path=str(config), force=True)

    expect_equal(bots, {"reviewer": ["machine-account"], "automation": [], "repository": []})


def test_only_change_requests_are_kept_and_each_one_is_named():
    reviews = change_request_reviews(
        _pr(
            review_node("APPROVED"),
            None,
            review_node(login="one"),
            review_node("COMMENTED"),
            review_node(login="two"),
            review_node("DISMISSED"),
        )
    )

    expect_equal([r["Author"] for r in reviews], ["one[bot]", "two[bot]"])
    expect_equal(describe_change_requests(reviews).count("; "), 1)


@pytest.mark.parametrize(
    ("commit", "head", "named"), [(None, HEAD, "<no commit>"), (OLD, None, OLD[:10])]
)
def test_an_unknown_commit_or_head_leaves_staleness_unknown(commit, head, named):
    reviews = change_request_reviews(_pr(review_node(commit=commit), head=head))

    expect_equal(reviews[0]["IsStale"], None)
    text = describe_change_requests(reviews)
    expect(f"on {named} (stale or fresh unknown)" in text, text)


def test_a_deleted_author_and_a_missing_id_still_name_the_review():
    node = review_node(review_id=None)
    node["author"] = None

    reviews = change_request_reviews(_pr(node))

    expect_equal((reviews[0]["Author"], reviews[0]["ReviewId"]), ("ghost", None))
    text = describe_change_requests(reviews)
    expect(text.startswith("ghost review <no id> on"), text)


@pytest.mark.parametrize("pr", [{}, {"latestOpinionatedReviews": None}, _pr()])
def test_a_payload_without_reviews_names_nothing(pr):
    expect_equal(change_request_reviews(pr), [])
    expect_equal(describe_change_requests([]), "")
