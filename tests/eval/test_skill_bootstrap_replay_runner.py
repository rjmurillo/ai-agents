"""Verify the replay runner's concurrent totals without a live provider."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

EVAL_DIR = Path(__file__).resolve().parents[2] / "scripts" / "eval"
if str(EVAL_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_DIR))

import skill_bootstrap_replay as runner  # noqa: E402


@pytest.mark.parametrize(("fail_count", "code"), [(0, 0), (1, 0), (8, 3)])
def test_parallel_totals(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fail_count: int,
    code: int,
) -> None:
    def fake_call(
        key: str, model: str, system: str, user: str, limit: int
    ) -> tuple[str, dict[str, object]]:
        if int(user) < fail_count:
            raise RuntimeError("offline")
        return "NO FINDINGS", {"output_tokens": 11}

    monkeypatch.setattr(runner, "_call", fake_call)
    monkeypatch.setattr(runner, "load_api_key_for_selected_provider", lambda: "")
    prompts = tmp_path / "prompts.jsonl"
    out = tmp_path / "rows.jsonl"
    with prompts.open("w", encoding="utf-8") as stream:
        for i in range(8):
            prompt = {
                "case_id": f"C{i}",
                "condition": "baseline",
                "split": "train",
                "system": "review",
                "user": str(i),
            }
            print(json.dumps(prompt), file=stream)
    assert runner.main(["run", "--prompts", str(prompts), "--out", str(out)]) == code
    stats = json.loads(capsys.readouterr().err.splitlines()[-1])
    assert stats == {"calls": 8, "errors": fail_count, "output_tokens": 11 * (8 - fail_count)}
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert len({row["case_id"] for row in rows}) == len(rows) == 8
    assert sum("error" in row for row in rows) == fail_count

    for row in rows:
        user = row["case_id"][1:]
        assert row["prompt_sha256"] == runner.replay_snapshot.prompt_digest(
            {"user": user, "system": "review"}
        )
        assert row["model"] == runner.DEFAULT_MODEL
