#!/usr/bin/env python3
"""Build the 90-day review feedback findings from a mined pull request dump.

Reads the dump that ``mine_third_party_review_findings.py`` wrote. Admits a
review thread when the pull request author's first reply cites a fix commit
that resolves, touches the thread's path, and descends from the commit under
review. The opener is a third-party bot or the pull request author's own login
(``self``). Writes ``findings.jsonl``: one admitted thread per line, joined to
its model-drafted label when one exists.

Labels come from two files, matched by thread URL and merged per key: this
directory's ``labels.jsonl`` first, then
``evals/third-party-review-gap/labels.jsonl``.
``--label-input`` writes the admitted threads that have no label, with comment
text, for a labeling pass. That file holds third-party text: keep it out of
the repository.

Method: ``evals/review-feedback-90d/README.md``.

Exit codes:
    0  ok
    1  --check found findings.jsonl differs from a rebuild
    2  config error (unreadable dump or labels, bad arguments)
    3  git could not run
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import _third_party_gap_build as build  # noqa: E402
import _third_party_review_findings as findings  # noqa: E402
from build_third_party_gap_corpus import git_run, validate_dump  # noqa: E402

PRIOR_LABELS = REPO_ROOT / "evals" / "third-party-review-gap" / "labels.jsonl"
# Frozen in the README protocol on 2026-11-29.
WINDOW_FIRST_PR = 5433
HELDOUT_FIRST_PR = 7381
WINDOW_LAST_PR = 7913
SELF = "self"
LABEL_KEYS = (*build.LABEL_KEYS, "lesson", "pattern")
FINDING_KEYS = (
    "id", "opener", "pr", "path", "line", "commit", "merge_base", "fix", "split", "url",
    *LABEL_KEYS,
)  # fmt: skip
_DISCUSSION = re.compile(r"#discussion_r(\d+)$")
BODY_CHARS = 1500

EXIT_OK = 0
EXIT_DRIFT = 1
EXIT_CONFIG = 2
EXIT_GIT = 3


def thread_id(url: str | None) -> str | None:
    """A stable id from the review comment URL, or None when the URL has no comment id."""
    match = _DISCUSSION.search(url or "")
    return f"R{match.group(1)}" if match else None


def split_of(pr: int) -> str:
    return "heldout" if pr >= HELDOUT_FIRST_PR else "derive"


def opener_kind(thread: dict[str, Any], pr_author: str) -> str | None:
    """The bot name, ``self`` for the pull request author's login, else None."""
    comments = thread.get("comments") or []
    if not comments:
        return None
    login = findings.author_login(comments[0])
    bot = findings.bot_name(login)
    if isinstance(bot, str):
        return bot
    return SELF if login and login == pr_author else None


def thread_rows(
    pull_requests: list[dict[str, Any]], last_pr: int = WINDOW_LAST_PR
) -> list[dict[str, Any]]:
    """One row per in-window thread a bot or the author's login opened."""
    rows: list[dict[str, Any]] = []
    for pr in pull_requests:
        if not WINDOW_FIRST_PR <= pr["number"] <= last_pr:
            continue
        author = findings.author_login(pr)
        for thread in pr.get("reviewThreads", []):
            opener = opener_kind(thread, author)
            if opener is None:
                continue
            comments = thread["comments"]
            humans = findings.human_replies(comments)
            replies = [c.get("body") or "" for c in humans]
            by_author = [c.get("body") or "" for c in humans if findings.author_login(c) == author]
            body = comments[0].get("body") or ""
            commit = comments[0].get("originalCommit")
            url = comments[0].get("url")
            rows.append(
                {
                    "id": thread_id(url),
                    "opener": opener,
                    "pr": pr["number"],
                    "title": pr.get("title", ""),
                    "path": thread.get("path"),
                    "line": thread.get("originalLine") or thread.get("line"),
                    "commit": commit.get("oid") if isinstance(commit, dict) else None,
                    "disposition": build.disposition(
                        body, replies, bool(thread.get("isResolved")), accepting=by_author
                    ),
                    "first_reply": build.clean(by_author[0])[:600] if by_author else "",
                    "body": build.clean(body)[:BODY_CHARS],
                    "url": url,
                }
            )
    return rows


def admit_all(
    rows: list[dict[str, Any]], base_of: dict[int, str], git: build.GitRun
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Admitted rows with their split, and the funnel keyed ``<split>.<step>``."""
    funnel: Counter[str] = Counter()
    admitted = []
    for row in rows:
        split = split_of(row["pr"])
        funnel[f"{split}.threads"] += 1
        if row["disposition"] != "accepted":
            continue
        funnel[f"{split}.accepted"] += 1
        if row["id"] is None:
            funnel[f"{split}.no_id"] += 1
            continue
        outcome, kept = build.admit(row, base_of[row["pr"]], git)
        funnel[f"{split}.{outcome}"] += 1
        if kept is not None:
            admitted.append({**kept, "split": split})
    return admitted, dict(sorted(funnel.items()))


def load_labels(paths: list[Path]) -> dict[str, dict[str, Any]]:
    """Labels keyed by thread URL, merged per key.

    For each key the first path with a non-null value wins. So a row here that
    holds only ``pattern`` keeps the theme and summary from the earlier corpus.
    """
    by_url: dict[str, dict[str, Any]] = {}
    for path in paths:
        if not path.exists():
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            row = json.loads(line)
            url = row.get("url") if isinstance(row, dict) else None
            if not isinstance(url, str):
                raise ValueError(f"{path.name} line {number} has no url")
            merged = by_url.setdefault(url, {})
            for key, value in row.items():
                if merged.get(key) is None:
                    merged[key] = value
    return by_url


def finding_rows(
    admitted: list[dict[str, Any]], labels: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    """``findings.jsonl`` rows in pull request then id order. A missing label reads as null."""
    rows = []
    for a in admitted:
        label = labels.get(a["url"], {})
        rows.append({**a, **{k: label.get(k) for k in LABEL_KEYS}})
    rows.sort(key=lambda r: (r["pr"], r["id"]))
    return [{k: r.get(k) for k in FINDING_KEYS} for r in rows]


def label_input(
    admitted: list[dict[str, Any]], labels: dict[str, dict[str, Any]], key: str
) -> list[dict[str, Any]]:
    """Admitted rows whose label lacks ``key``, with the text a labeler reads."""
    keep = ("id", "opener", "pr", "title", "path", "line", "split", "url", "body")
    out = []
    for a in sorted(admitted, key=lambda r: (r["pr"], r["id"])):
        if labels.get(a["url"], {}).get(key) is None:
            out.append({**{k: a[k] for k in keep}, "reply": a["first_reply"]})
    return out


def render(rows: list[dict[str, Any]]) -> str:
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def stats(admitted: list[dict[str, Any]], funnel: dict[str, int]) -> dict[str, Any]:
    by_opener: Counter[str] = Counter(f"{a['split']}.{a['opener']}" for a in admitted)
    prs = {
        split: len({a["pr"] for a in admitted if a["split"] == split})
        for split in ("derive", "heldout")
    }
    return {
        "funnel": funnel,
        "admitted_by_opener": dict(sorted(by_opener.items())),
        "pull_requests": prs,
    }


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--dump", type=Path, required=True, help="dump from the miner")
    parser.add_argument("--out-dir", type=Path, required=True, help="private corpus directory")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="compare, write nothing")
    mode.add_argument("--stats", action="store_true", help="print the funnel, write nothing")
    mode.add_argument("--label-input", type=Path, help="write unlabeled rows with text here")
    parser.add_argument(
        "--label-key", default="theme", help="a row needs labeling when this key is missing"
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        prs, _ = validate_dump(json.loads(args.dump.read_text(encoding="utf-8")))
        labels = load_labels([args.out_dir / "labels.jsonl", PRIOR_LABELS])
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    base_of = {p["number"]: p["baseRefOid"] for p in prs}
    try:
        admitted, funnel = admit_all(thread_rows(prs), base_of, git_run)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_GIT
    if args.label_input is not None:
        rows = label_input(admitted, labels, args.label_key)
        args.label_input.parent.mkdir(parents=True, exist_ok=True)
        args.label_input.write_text(render(rows), encoding="utf-8")
        print(json.dumps({"label_input": len(rows)}))
        return EXIT_OK
    if args.stats:
        print(json.dumps(stats(admitted, funnel), indent=1))
        return EXIT_OK
    text = render(finding_rows(admitted, labels))
    target = args.out_dir / "findings.jsonl"
    if args.check:
        same = target.exists() and target.read_text(encoding="utf-8") == text
        print(json.dumps({"findings": len(admitted), "matches": same}))
        return EXIT_OK if same else EXIT_DRIFT
    args.out_dir.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    print(json.dumps({"findings": len(admitted), "written": str(target)}))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
