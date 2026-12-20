"""Verify the replay runner's concurrent totals without a live provider."""

from __future__ import annotations

import hashlib
import json
from importlib import import_module
from operator import itemgetter
from typing import TYPE_CHECKING

import pytest

from scripts.eval import skill_bootstrap_replay as runner
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(("fail_count", "code"), [(0, 0), (1, 0), (8, 3)])
def test_parallel_totals(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fail_count: int,
    code: int,
) -> None:
    def fake_call(
        _key: str, _model: str, _system: str, user: str, _limit: int
    ) -> tuple[str, dict[str, int]]:
        if int(user) < fail_count:
            message = "offline"
            raise RuntimeError(message)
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
    verify_equal(runner.main(["run", "--prompts", str(prompts), "--out", str(out)]), code)
    stats = json.loads(capsys.readouterr().err.splitlines()[-1])
    verify_equal(stats, {"calls": 8, "errors": fail_count, "output_tokens": 11 * (8 - fail_count)})
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    verify_equal(len({row["case_id"] for row in rows}), len(rows))
    verify_equal(len(rows), 8)
    verify_equal(sum("error" in row for row in rows), fail_count)

    default_model = import_module("_anthropic_api").DEFAULT_MODEL
    for row in rows:
        user = row["case_id"][1:]
        messages = json.dumps(["review", user], separators=(",", ":")).encode("utf-8")
        verify_equal(row["prompt_sha256"], hashlib.sha256(messages).hexdigest())
        verify_equal(row["model"], default_model)

    # Resume an interrupted batch without silently resampling failed trials.
    retained = sorted(rows, key=itemgetter("case_id"))[:4]
    suffix = "" if fail_count == 1 else "\n"
    out.write_text("\n".join(map(json.dumps, retained)) + suffix, encoding="utf-8")
    verify_equal(runner.main(["run", "--prompts", str(prompts), "--out", str(out)]), code)
    stats = json.loads(capsys.readouterr().err.splitlines()[-1])
    verify_equal(stats["calls"], 4)
    resumed = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    verify_equal(resumed[:4], retained)
    verify_equal(sorted(row["case_id"] for row in resumed), [f"C{i}" for i in range(8)])
    verify_equal(runner.main(["run", "--prompts", str(prompts), "--out", str(out)]), 0)
    verify_equal(json.loads(capsys.readouterr().err.splitlines()[-1])["calls"], 0)
