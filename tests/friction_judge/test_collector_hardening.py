"""Collector hardening: Windows cwd, fair sampling, no redirects, secrets before fingerprints."""

from __future__ import annotations

import io
import json
import urllib.request
import urllib.response
from email.message import Message
from typing import TYPE_CHECKING

import pytest

from scripts.failure_classifier import failure_fingerprint
from scripts.friction_judge import hub, scorers, transcripts
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.friction_judge.schema import JsonObject

TRIAL_PATTERNS = ["/trial-[0-9]+/"]
SESSION_COUNT = 8
SAMPLE_CAP = 3
FOUND = 302
SUBAGENT_TOKENS = 7


def _session(tmp_path: Path, record: JsonObject) -> Path:
    path = tmp_path / "s.jsonl"
    path.write_text(json.dumps(record) + "\n", encoding="utf-8")
    return path


@pytest.mark.parametrize(
    "cwd",
    [
        "C:\\w\\ai-agents\\trial-3\\case\\repo",
        "C:/w/ai-agents/trial-3/case/repo",
        "/w/ai-agents/trial-3/case/repo",
    ],
)
def test_trial_directory_is_an_eval_session_on_any_path_style(tmp_path: Path, cwd: str) -> None:
    session = _session(tmp_path, {"type": "user", "cwd": cwd, "gitBranch": "feat/other"})
    expect(
        transcripts.is_eval_session(session, ["feat/replay-"], TRIAL_PATTERNS),
        f"{cwd} was not an eval session",
    )


def test_windows_directory_without_a_trial_is_not_an_eval_session(tmp_path: Path) -> None:
    record: JsonObject = {"type": "user", "cwd": "C:\\w\\ai-agents\\t3-abc", "gitBranch": "main"}
    session = _session(tmp_path, record)
    expect(
        not transcripts.is_eval_session(session, ["feat/replay-"], TRIAL_PATTERNS),
        "a directory without a trial was an eval session",
    )


def test_binding_cap_keeps_the_lowest_draws_not_the_first_paths(tmp_path: Path) -> None:
    files = [tmp_path / f"s{n}.jsonl" for n in range(SESSION_COUNT)]
    picked = scorers.sample_sessions(files, set(), 1.0, SAMPLE_CAP, "seed")
    # Seed "seed" ranks the draws s2, s6, s0, s5, s7, s4, s3, s1. Path order would give s0, s1, s2.
    expect_equal([path.stem for path, _ in picked], ["s2", "s6", "s0"])
    expect_equal({reason for _, reason in picked}, {"random"})


def test_sampling_order_does_not_depend_on_the_order_of_the_files(tmp_path: Path) -> None:
    files = [tmp_path / f"s{n}.jsonl" for n in range(SESSION_COUNT)]
    forward = scorers.sample_sessions(files, set(), 1.0, SAMPLE_CAP, "seed")
    backward = scorers.sample_sessions(files[::-1], set(), 1.0, SAMPLE_CAP, "seed")
    expect_equal(forward, backward)


class _FoundResponse(urllib.response.addinfourl):
    msg = "Found"


class _Redirecting(urllib.request.BaseHandler):
    """An HTTPS handler that answers every request with a 302 and records the URLs."""

    def __init__(self, seen: list[str]) -> None:
        self.seen = seen

    def https_open(self, req: urllib.request.Request) -> _FoundResponse:
        self.seen.append(req.full_url)
        headers = Message()
        headers["Location"] = "https://elsewhere.example/"
        return _FoundResponse(io.BytesIO(b""), headers, req.full_url, FOUND)


def test_hub_redirect_is_an_error_and_is_not_followed(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    monkeypatch.setattr(urllib.request, "HTTPSHandler", lambda: _Redirecting(seen))
    client = hub.HubClient("https://hub.example", "pw")
    with pytest.raises(hub.HubUnavailableError, match=f"HTTP {FOUND}"):
        client.query("SELECT 1")
    expect_equal(len(seen), 1)
    expect("elsewhere.example" not in seen[0], f"the redirect was followed: {seen}")


AWS_KEY = "AKIA" + "ABCDEFGHIJKLMNOP"
# Joined at run time so the source holds no token-shaped literal for secret scanners.
JWT = ".".join(["eyJ" + "hbGciOiJIUzI1", "eyJ" + "zdWIiOiIxMjM0NTY3", "abcdefghijklmnop"])


@pytest.mark.parametrize("secret", [AWS_KEY, JWT])
def test_secret_in_the_first_error_line_never_reaches_the_fingerprint(secret: str) -> None:
    key = transcripts.failure_key("Bash", f"deploy failed with credential {secret}\ntrace", "x")
    if key is None:
        pytest.fail("a failure with a secret produced no fingerprint")
    expect(secret.lower() not in key, f"the fingerprint kept the secret: {key}")
    expect("[redacted]" in key, f"the fingerprint lost the redaction marker: {key}")


def test_cause_line_secret_is_redacted_too() -> None:
    error = f"Exit code 1\nSTOP: bad credential {AWS_KEY}"
    key = transcripts.failure_key("Bash", error, "x")
    expect(key is not None and AWS_KEY.lower() not in key, f"the fingerprint kept the key: {key}")


@pytest.mark.parametrize(
    "error",
    [
        "python3: can't open file '/repo/tools/run.py': [Errno 2] No such file or directory",
        "=== 1 failed, 52 passed in 5.37s ===",
    ],
)
def test_a_poor_workaround_lead_still_counts_as_a_recurring_failure(error: str) -> None:
    key = transcripts.failure_key("Bash", error, "python3 tools/run.py")
    expect_equal(key, failure_fingerprint("Bash", error))


def test_line_without_a_secret_keeps_its_fingerprint() -> None:
    error = "ENOENT: no such file /srv/app/config-42.json\nstack"
    expect_equal(transcripts.failure_key("Read", error, "x"), failure_fingerprint("Read", error))


def _usage_record(stamp: str, message_id: str, tokens: int) -> JsonObject:
    return {
        "type": "assistant",
        "timestamp": stamp,
        "message": {
            "id": message_id,
            "usage": {"input_tokens": tokens, "output_tokens": 0},
            "content": [],
        },
    }


def _lines(path: Path, records: list[JsonObject]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
    return path


def test_run_without_usage_rows_in_the_window_is_unmeasured(tmp_path: Path) -> None:
    session = _lines(tmp_path / "s.jsonl", [_usage_record("2026-12-01T00:00:00Z", "m1", 50)])
    expect_equal(transcripts.run_tokens(session, "2026-12-11T00:00:00Z"), None)


def test_transcript_without_any_usage_row_is_unmeasured(tmp_path: Path) -> None:
    session = _lines(tmp_path / "s.jsonl", [{"type": "user", "timestamp": "2026-12-12T00:00:00Z"}])
    expect_equal(transcripts.run_tokens(session), None)


def test_measured_zero_is_not_unmeasured(tmp_path: Path) -> None:
    session = _lines(tmp_path / "s.jsonl", [_usage_record("2026-12-12T00:00:00Z", "m1", 0)])
    expect_equal(transcripts.run_tokens(session, "2026-12-11T00:00:00Z"), 0)


def test_subagent_rows_alone_measure_the_run(tmp_path: Path) -> None:
    session = _lines(tmp_path / "s.jsonl", [_usage_record("2026-12-01T00:00:00Z", "m1", 50)])
    _lines(
        tmp_path / "s" / "subagents" / "agent-1.jsonl",
        [_usage_record("2026-12-12T00:00:00Z", "m2", 7)],
    )
    expect_equal(transcripts.run_tokens(session, "2026-12-11T00:00:00Z"), SUBAGENT_TOKENS)
