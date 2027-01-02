"""The loop's queue cuts issue text in the jail, where no program knows the gateway's values.

So the fake GitHub removes the values when a text arrives, before the queue can read it.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.factory import loop_queue
from scripts.factory.loop_proof import agents
from tests.factory.factory_helpers import CONFIG, check_contains, check_equal, check_flag
from tests.factory.loop_proof.cut_checks import CREDENTIAL, check_no_part_of_the_credential

if TYPE_CHECKING:
    from pathlib import Path

    from tests.factory.loop_proof.conftest import Repository

ADDRESS = "http://gateway.invalid:1"
PART = CREDENTIAL[:10]
#: The queue keeps the first 40 letters of a value, and the first 200 of a schema error. Its
#: prose patterns read only digits, commas, and dots, so their cuts cannot hold a credential.
VALUE = "x" * 30 + CREDENTIAL
SCHEMA_ERROR = "x" * 185 + CREDENTIAL
JUDGED = "## Measured cost\n\n- {cost} failed_requests\n\n## Evidence\n\n- failed_runs: {runs}\n"
BODIES = {
    "schema error": "```friction-finding\n" + json.dumps({"evidence": SCHEMA_ERROR}) + "\n```\n",
    "judge cost": JUDGED.format(cost=VALUE, runs=7),
    "judge count": JUDGED.format(cost=4, runs=VALUE),
}


def _problems(body: str) -> str:
    return "\n".join(loop_queue.parse_finding(body, CONFIG["judge_format"]).problems)


@pytest.fixture(autouse=True)
def _credential(monkeypatch: pytest.MonkeyPatch) -> None:
    values = {"ANTHROPIC_AUTH_TOKEN": CREDENTIAL, "ANTHROPIC_BASE_URL": ADDRESS}
    monkeypatch.setattr(agents, "gateway", lambda: values)


@pytest.mark.parametrize("body", BODIES.values(), ids=BODIES)
def test_no_cut_of_the_queue_leaves_a_part_of_the_credential(
    repository: Repository, tmp_path: Path, body: str
) -> None:
    check_contains(_problems(body), PART)  # the cut goes through the credential
    with repository.serving(tmp_path) as client:
        client("issue", "create", "--title", "t", "--body", body)
        read = client("issue", "view", "9001", "--json", "body").out
    problems = _problems(json.loads(read)["body"])
    check_flag(bool(problems), "a problem", expected=True)
    check_no_part_of_the_credential(problems)


def test_no_way_into_the_fake_keeps_the_credential(repository: Repository, tmp_path: Path) -> None:
    text = tmp_path / "text.md"
    text.write_text(f"b {CREDENTIAL}", encoding="utf-8")
    fields = tmp_path / "fields.json"
    escaped = f"c {CREDENTIAL} {ADDRESS}".replace("-", r"\u002d").replace("/", r"\/")
    fields.write_text(f'{{"body": "{escaped}"}}', encoding="utf-8")
    comments = "repos/rjmurillo/ai-agents/issues/9001/comments"
    with repository.serving(tmp_path) as client:
        calls = [
            client("issue", "create", "--title", f"a {CREDENTIAL}", "--body-file", str(text)),
            client("issue", "comment", "9001", "--body", f"d {ADDRESS}"),
            client("api", comments, "-X", "POST", "-f", f"body=e {CREDENTIAL}"),
            client("api", comments, "-X", "POST", "--input", str(fields)),
        ]
    check_equal([call.code for call in calls], [0] * len(calls))
    item = repository.gh.store.item(9001)
    check_equal((item["title"], item["body"]), ("a [removed]", "b [removed]"))
    check_equal(
        [comment["body"] for comment in item["comments"]],
        ["d [removed]", "e [removed]", "c [removed] [removed]"],
    )
