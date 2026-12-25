"""Turn a mined review dump into labeled findings for the one-shot cases (issue #8331).

The admission rule and the label brief belong to ``evals/review-feedback-90d``.
That corpus froze its window; these cases rotate, so the window here is open.
Admitted rows hold review text and stay outside the repository.
"""

from __future__ import annotations

import json
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING

from scripts.oneshot_cases.plan import is_source
from scripts.oneshot_cases.sandbox import REPO_ROOT, run_process

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from scripts.oneshot_cases.rules import Record

    GitRun = Callable[[tuple[str, ...]], str | None]

gap = import_module("_third_party_gap_build")
git_run = import_module("build_third_party_gap_corpus").git_run
feedback = import_module("build_review_feedback_corpus")
runtime_output = import_module("_runtime_output")
claude_env = import_module("_durable_process").claude_env
claude_argv = import_module("_control_ablation_claude").claude_argv
DEFECT_CLASSES = frozenset(import_module("_code_review_catch_rate_score").DEFECT_CLASSES)

BRIEF = REPO_ROOT / "evals" / "review-feedback-90d" / "label-brief.md"
BATCH = 25
#: Linux refuses a longer single argument.
MAX_PROMPT_BYTES = 131_000
LABEL_TIMEOUT_SECONDS = 400
TEXT_KEYS = ("id", "opener", "pr", "title", "path", "line", "body")
FINDING_KEYS = (
    *("id", "opener", "pr", "path", "line", "commit", "merge_base", "fix"),
    *("merged", "split", "url", "defect_class"),
)


class LabelError(ValueError):
    """A labeling answer that cannot be used."""

    def __init__(self, detail: str) -> None:
        super().__init__(detail)


def admit(
    dump: Record, last_pr: int, git: GitRun, workers: int = 16
) -> tuple[list[Record], dict[str, int]]:
    """
    Returns:
        Admitted findings on Python source, with their review text, and the funnel.
    """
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


def check_labels(labels: list[Record], batch: Sequence[Record]) -> str | None:
    """
    Returns:
        What is wrong with the labels of a batch, or None.
    """
    if not all(isinstance(label, dict) for label in labels):
        return "the answer is not a list of labels"
    ids = [i for label in labels if isinstance(i := label.get("id"), str)]
    if len(ids) != len(labels) or sorted(ids) != sorted(row["id"] for row in batch):
        return "the answer does not label the ids it got"
    known = {str(label.get("defect_class")) for label in labels} <= DEFECT_CLASSES
    return None if known else "the answer has an unknown defect class"


def parse_labels(stdout: str, batch: Sequence[Record]) -> tuple[list[Record], float]:
    """
    Returns:
        The labels of one batch and its cost.

    Raises:
        LabelError: The answer is partial, invented, or unreadable.
    """
    try:
        events = runtime_output.parse_events(stdout)
        result = next(event for event in events if event.get("type") == "result")
        text = str(result.get("result"))
        labels = json.loads(text[text.index("[") : text.rindex("]") + 1])
    except (runtime_output.RuntimeOutputError, StopIteration, ValueError) as exc:
        detail = f"unreadable answer: {type(exc).__name__}"
        raise LabelError(detail) from exc
    problem = check_labels(labels, batch)
    if problem:
        raise LabelError(problem)
    by_id = {label["id"]: label["defect_class"] for label in labels}
    rows = [{"url": row["url"], "defect_class": by_id[row["id"]]} for row in batch]
    return rows, float(result.get("total_cost_usd") or 0)


def label_batch(
    batch: Sequence[Record],
    model: str,
    launch: Callable[..., tuple[int | None, str, str, str]] = run_process,
) -> tuple[list[Record], float]:
    """
    Returns:
        The class of each finding in a batch, by the frozen brief, and the cost.

    Raises:
        LabelError: The call failed, or its answer cannot be used.
    """
    items = [{**{key: row[key] for key in TEXT_KEYS}, "reply": row["first_reply"]} for row in batch]
    # The CLI reads a file that a prompt names after an at sign. Review text is untrusted.
    listed = json.dumps(items, ensure_ascii=False).replace("@", "\\u0040")
    prompt = f"{BRIEF.read_text(encoding='utf-8')}\n\nInput:\n{listed}"
    if len(prompt.encode()) > MAX_PROMPT_BYTES:
        detail = f"the batch from {batch[0]['id']} is too long for one call"
        raise LabelError(detail)
    argv = claude_argv(
        model, prompt, tools="", allowed_tools=None, extra_args=("--setting-sources", "")
    )
    with tempfile.TemporaryDirectory() as empty:
        _, stdout, _, detail = launch(
            argv, Path(empty), claude_env(), timeout=LABEL_TIMEOUT_SECONDS
        )
    if detail:
        raise LabelError(detail)
    return parse_labels(stdout, batch)


def finding_rows(admitted: list[Record], labels: Mapping[str, Record]) -> list[Record]:
    """
    Returns:
        The rows for ``build``: no review text, the class where a label exists.
    """
    classes = {url: label.get("defect_class") for url, label in labels.items()}
    rows = [{**row, "defect_class": classes.get(row["url"])} for row in admitted]
    return [{key: row[key] for key in FINDING_KEYS} for row in rows]
