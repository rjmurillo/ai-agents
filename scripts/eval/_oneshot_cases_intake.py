"""Turn a mined review dump into labeled findings for the one-shot cases (issue #8331).

The admission rule and the label brief belong to ``evals/review-feedback-90d``.
That corpus froze its window; these cases rotate, so the window here is open.
Admitted rows hold review text and stay outside the repository.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import _third_party_gap_build as gap
import build_review_feedback_corpus as feedback
from _code_review_catch_rate_score import DEFECT_CLASSES
from _control_ablation_claude import claude_argv
from _oneshot_cases_plan import is_source
from _runtime_output import RuntimeOutputError, parse_events

BRIEF = feedback.REPO_ROOT / "evals" / "review-feedback-90d" / "label-brief.md"
BATCH = 35
LABEL_TIMEOUT_SECONDS = 400
TEXT_KEYS = ("id", "opener", "pr", "title", "path", "line", "body")
FINDING_KEYS = (
    *("id", "opener", "pr", "path", "line", "commit", "merge_base", "fix"),
    *("merged", "split", "url", "defect_class"),
)

Rows = list[dict[str, Any]]
Launch = Callable[..., subprocess.CompletedProcess[str]]


def admit(
    dump: object, last_pr: int, git: gap.GitRun, workers: int = 16
) -> tuple[Rows, dict[str, int]]:
    """Admitted findings on Python source, with their review text, and the funnel."""
    prs, _ = feedback.validate_dump(dump)
    base_of = {pr["number"]: pr["baseRefOid"] for pr in prs}
    merged = {pr["number"] for pr in prs if pr.get("mergedAt")}
    threads = feedback.thread_rows(prs, last_pr)
    accepted = [row for row in threads if row["disposition"] == "accepted" and row["id"]]
    source = [row for row in accepted if is_source(row["path"] or "")]
    with ThreadPoolExecutor(workers) as pool:
        judged = list(pool.map(lambda row: gap.admit(row, base_of[row["pr"]], git), source))
    funnel = Counter(threads=len(threads), accepted=len(accepted), on_source=len(source))
    funnel.update(outcome for outcome, _ in judged)
    kept = [
        {**row, "split": feedback.split_of(row["pr"]), "merged": row["pr"] in merged}
        for _, row in judged
        if row is not None
    ]
    return kept, dict(funnel)


def parse_labels(stdout: str, batch: Sequence[Mapping[str, Any]]) -> tuple[Rows, float]:
    """The labels of one batch and its cost. A partial or invented answer raises ValueError."""
    try:
        results = [e for e in parse_events(stdout) if e.get("type") == "result"]
    except RuntimeOutputError as exc:
        raise ValueError(f"unreadable stream: {exc}") from exc
    text = str(results[-1].get("result") or "") if results else ""
    labels = json.loads(text[text.find("[") : text.rfind("]") + 1] or "null")
    if not isinstance(labels, list) or not all(isinstance(label, dict) for label in labels):
        raise ValueError("the answer is not a list of labels")
    by_id = {label.get("id"): label.get("defect_class") for label in labels}
    if set(by_id) != {row["id"] for row in batch}:
        raise ValueError("the answer does not label the ids it got")
    if not set(by_id.values()) <= set(DEFECT_CLASSES):
        raise ValueError("the answer has an unknown defect class")
    cost = float(results[-1].get("total_cost_usd") or 0)
    return [{"url": row["url"], "defect_class": by_id[row["id"]]} for row in batch], cost


def label_batch(
    batch: Sequence[Mapping[str, Any]], model: str, launch: Launch = subprocess.run
) -> tuple[Rows, float]:
    """Class one batch of findings against the frozen brief. The model gets no tools."""
    items = [{**{k: row[k] for k in TEXT_KEYS}, "reply": row["first_reply"]} for row in batch]
    prompt = f"{BRIEF.read_text(encoding='utf-8')}\n\nInput:\n{json.dumps(items)}"
    argv = claude_argv(
        model, "", tools="", allowed_tools=None, extra_args=("--setting-sources", "")
    )
    argv.remove("")  # the prompt is too long for one argument, so it goes through stdin
    with tempfile.TemporaryDirectory() as empty:
        done = launch(
            argv,
            input=prompt,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=LABEL_TIMEOUT_SECONDS,
            cwd=empty,
        )
    return parse_labels(done.stdout, batch)


def finding_rows(admitted: Rows, labels: Mapping[str, Mapping[str, Any]]) -> Rows:
    """Rows for ``build``: no review text, the class where a label exists."""
    rows = [
        {**row, "defect_class": labels.get(row["url"], {}).get("defect_class")} for row in admitted
    ]
    return [{key: row[key] for key in FINDING_KEYS} for row in rows]
