#!/usr/bin/env python3
# taste-lint: ignore file-size (one verdict table; the pure hunk logic is in round_cap.py)
"""Detect a bot CHANGES_REQUESTED review that blocks merge (issues #5950, #7858).

A stale bot review can block a PR after required checks pass and threads close.
A later COMMENTED review leaves it active. Approval or human dismissal clears it.
This script reads context, checks, and reviews. It emits advice without writing.

Verdicts in ``Data.verdict``:

    NO_BOT_CHANGES_REQUESTED  No bot holds an active CHANGES_REQUESTED review.
    NOT_READY                 A bot holds one, but a thread is unresolved, a
                              required CI check is not passing (any check, when
                              the repo marks none required), the CI state is
                              unknown, the branch needs an update, or GitHub has
                              not computed the merge state yet (UNKNOWN or
                              missing). Finish that work, or wait and run this
                              again for an unknown merge state. This is not a
                              stale-review case.
    FRESH_CHANGES_REQUESTED   A bot review on the current head still requests
                              changes. Address its findings, except the ones in
                              ``capped_findings``: reply to those without an edit.
    HUNK_ROUND_CAP            A bot review has a finding on a hunk where that bot
                              has requested changes MAX_HUNK_ROUNDS times or more,
                              and each other finding is capped too, or every
                              thread is resolved, or head moved past the review.
                              Terminal for the capped findings: reply without an
                              edit. Finish the other open work in
                              ``Data.reasons``, an open thread on another hunk
                              included, then hand ``Data.handoff`` to a human.
    REQUEST_REREVIEW          Stale review, PR ready, no re-review at head yet.
                              Request one fresh bot review, then run this again.
    DISMISSAL_HANDOFF         Stale review, PR ready, and the bot already
                              re-reviewed head (or has no known trigger). Hand
                              ``Data.handoff`` to a human to dismiss.

A bot re-review that posts ``COMMENTED`` at head leaves the old review active,
so it moves the verdict to DISMISSAL_HANDOFF. An ``APPROVED`` review at head
supersedes the old one and the bot drops out of the active list.

Exit codes follow ADR-035:
    0 - Classified (read ``Data.verdict``)
    1 - Invalid parameters / logic error
    2 - Config or usage error
    3 - External error (API failure, PR not found, unreadable sibling output)
    4 - Auth error
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from skill_bootstrap import ensure_plugin_paths

ensure_plugin_paths(__file__)

from github_core.api import (
    assert_gh_authenticated,
    gh_api_get,
    resolve_repo_params,
)
from github_core.bot_config import get_bot_authors, is_bot
from github_core.output import (
    add_output_format_arg,
    get_output_format,
    write_skill_error,
    write_skill_output,
)
from github_core.round_cap import MAX_HUNK_ROUNDS, finding_rounds

_SCRIPT = "detect_stale_bot_review.py"
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# Review states that move GitHub's reviewDecision. COMMENTED and PENDING do not.
_VERDICT_STATES = frozenset({"APPROVED", "CHANGES_REQUESTED", "DISMISSED"})

# Merge states where the branch itself needs work before a review matters, plus
# UNKNOWN, which means GitHub has not computed the state yet. BLOCKED is not in
# the set: a stale CHANGES_REQUESTED review is what makes a PR BLOCKED, which is
# the case this script exists to classify.
_BRANCH_WORK_STATES = frozenset({"BEHIND", "DIRTY", "UNKNOWN"})

# get_pr_checks.py exits that still carry a verdict: pass, failing, incomplete.
_CHECKS_VERDICT_EXITS = frozenset({0, 1, 7})
_CI_GREEN = "green"
_CI_FAILING = "failing"
_CI_UNKNOWN = "unknown"

# Comment that makes a known bot re-review the current head. A bot absent from
# this map has no verified trigger, so the script never invents one.
_REREVIEW_TRIGGERS: dict[str, str] = {
    "coderabbitai[bot]": "@coderabbitai review",
}

_DISMISS_MESSAGE = (
    "Every review thread is resolved and required CI checks pass. "
    "This review is on an older commit than head."
)
_CAP_DISMISS_MESSAGE = (
    f"This bot requested changes in {MAX_HUNK_ROUNDS} or more rounds on the same hunk. "
    "A human read the open findings and accepts the change as it stands."
)
_COMMENTS_PAGE_SIZE = 100

# One JSON object from GitHub or a sibling script, or one entry of this script's Data.
_Json = dict[str, Any]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Detect a stale bot CHANGES_REQUESTED review that blocks merge.",
    )
    parser.add_argument("--owner", default="", help="Repository owner")
    parser.add_argument("--repo", default="", help="Repository name")
    parser.add_argument("--pull-request", type=int, required=True, help="Pull request number")
    add_output_format_arg(parser)
    return parser


def _author_key(review: dict[str, Any]) -> str:
    return str(review.get("author_canonical") or review.get("author") or "")


def _author_login(review: dict[str, Any]) -> str:
    return str(review.get("author_observed") or review.get("author") or "")


def _review_order(review: dict[str, Any]) -> tuple[str, int]:
    review_id = review.get("id")
    return str(review.get("submittedAt") or ""), review_id if isinstance(review_id, int) else 0


def _is_bot_review(review: dict[str, Any]) -> bool:
    """True when the review author is a bot.

    The API user type outranks the naming guess. A ``User`` account whose login
    ends in ``-bot`` is a person, so only an entry in ``bot-authors.yml`` makes
    it a bot (a machine account such as ``rjmurillo-bot`` is listed there).
    """
    login = _author_login(review)
    user_type = review.get("author_type")
    if user_type == "User":
        return login.lower() in {name.lower() for name in get_bot_authors()}
    return bool(is_bot(login, user_type if isinstance(user_type, str) else None))


def _latest_verdict_by_author(reviews: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Return each author's latest verdict-bearing review, keyed by canonical login."""
    latest: dict[str, dict[str, Any]] = {}
    for review in sorted(reviews, key=_review_order):
        if review.get("state") in _VERDICT_STATES and _author_key(review):
            latest[_author_key(review)] = review
    return latest


def _reviewed_head_after(
    reviews: list[dict[str, Any]], blocking: dict[str, Any], head_sha: str
) -> bool:
    """True when the blocking review's author posted a later review at head."""
    key = _author_key(blocking)
    return any(
        _author_key(r) == key
        and r.get("commit_id") == head_sha
        and _review_order(r) > _review_order(blocking)
        for r in reviews
    )


def _active_bot_blockers(reviews: list[dict[str, Any]]) -> list[dict[str, Any]]:
    latest = _latest_verdict_by_author(reviews)
    return [
        r for r in latest.values() if r.get("state") == "CHANGES_REQUESTED" and _is_bot_review(r)
    ]


def _human_blockers(reviews: list[dict[str, Any]]) -> list[str]:
    latest = _latest_verdict_by_author(reviews)
    return sorted(
        _author_login(r)
        for r in latest.values()
        if r.get("state") == "CHANGES_REQUESTED" and not _is_bot_review(r)
    )


def _readiness_reasons(pr: dict[str, Any], ci_state: str) -> list[str]:
    """Reasons the PR is not yet in the all-threads-resolved, CI-green state."""
    reasons: list[str] = []
    unresolved = pr.get("review_thread_unresolved_count")
    if pr.get("review_thread_counts_complete") is not True or not isinstance(unresolved, int):
        reasons.append("review thread count is incomplete")
    elif unresolved > 0:
        reasons.append(f"{unresolved} review thread(s) unresolved")
    if ci_state == _CI_FAILING:
        reasons.append("CI is not passing")
    elif ci_state != _CI_GREEN:
        reasons.append("CI state is unknown")
    state = pr.get("merge_state_status")
    if not isinstance(state, str) or not state:
        reasons.append("merge state is unknown")
    elif state in _BRANCH_WORK_STATES:
        reasons.append(f"merge state is {state}")
    return reasons


def build_dismissal_command(
    pr: int,
    review_id: object,
    owner: str = "",
    repo: str = "",
    message: str = _DISMISS_MESSAGE,
) -> str:
    """Return the handoff command a human runs to dismiss one bot review.

    Points at dismiss_pr_review.py from this skill (scripts/pr/), which checks
    the review state and unresolved threads before it writes, where the raw
    ``gh api`` paste it replaces checked nothing. The plugin-root fallback
    chain resolves in this checkout (``.claude`` symlink) and in a vendored
    install with the harness variable set. owner/repo are always passed: the
    script otherwise infers the repository from whatever checkout the human
    happens to run it in.
    """
    parts = [
        'python3 "${COPILOT_PLUGIN_ROOT:-${CLAUDE_PLUGIN_ROOT:-.claude}}'
        '/skills/github/scripts/pr/dismiss_pr_review.py"',
    ]
    if owner and repo:
        parts.append(f"--owner {owner} --repo {repo}")
    parts.append(f"--pull-request {pr} --review-id {review_id}")
    parts.append(f'--message "{message}"')
    return " ".join(parts)


def _prior_round_ids(reviews: list[_Json], blocking: _Json) -> list[int]:
    """List the same author's earlier rounds.

    Returns:
        Review ids. A dismissed review keeps no trace of its old verdict, so it
        is not counted.
    """
    return [
        r["id"]
        for r in reviews
        if _author_key(r) == _author_key(blocking)
        and r.get("state") == "CHANGES_REQUESTED"
        and _review_order(r) < _review_order(blocking)
    ]


def _threads_resolved(pr: _Json) -> bool:
    return bool(pr.get("review_thread_counts_complete")) and (
        pr.get("review_thread_unresolved_count") == 0
    )


def _bot_entry(
    review: dict[str, Any],
    reviews: list[dict[str, Any]],
    head_sha: str,
    comments: list[_Json],
    pr: _Json,
) -> dict[str, Any]:
    login = _author_login(review)
    trigger = _REREVIEW_TRIGGERS.get(_author_key(review))
    findings = finding_rounds(review["id"], _prior_round_ids(reviews, review), comments)
    capped = [f for f in findings if f["rounds"] >= MAX_HUNK_ROUNDS]
    at_head = review.get("commit_id") == head_sha
    head_moved = bool(head_sha) and not at_head
    if capped and (head_moved or _threads_resolved(pr) or len(capped) == len(findings)):
        action = "HUNK_ROUND_CAP"
    elif at_head:
        action = "FRESH_CHANGES_REQUESTED"
    elif trigger and not _reviewed_head_after(reviews, review, head_sha):
        action = "REQUEST_REREVIEW"
    else:
        action = "DISMISSAL_HANDOFF"
    return {
        "login": login,
        "review_id": review.get("id"),
        "commit_id": review.get("commit_id"),
        "url": review.get("url"),
        "action": action,
        "rereview_trigger": trigger,
        "capped_findings": capped,
    }


def _aggregate(bots: list[dict[str, Any]]) -> str:
    actions = {b["action"] for b in bots}
    for verdict in ("FRESH_CHANGES_REQUESTED", "HUNK_ROUND_CAP", "REQUEST_REREVIEW"):
        if verdict in actions:
            return verdict
    return "DISMISSAL_HANDOFF"


def _finding_line(bot: _Json, finding: _Json) -> str:
    """Render one capped finding for the handoff.

    A PR author picks the file name, and a human reads this line next to a command
    to run. json.dumps escapes newlines, ESC, and bidi characters, so a file name
    cannot forge a line (CWE-150). It leaves DEL alone, so that one is escaped here.

    Returns:
        One line with no control characters.
    """
    path = json.dumps(finding["path"]).replace("\x7f", "\\u007f")
    place = f"{path} line {finding['line']} {finding['url']}"
    return f"- {bot['login']} round {finding['rounds']} on {place}"


def _human_blocker_lines(human_blockers: list[str]) -> list[str]:
    if not human_blockers:
        return []
    names = ", ".join(human_blockers)
    line = (
        f"A human CHANGES_REQUESTED review also stands ({names}). "
        "Dismissing the bot review alone will not unblock the merge."
    )
    return [line]


def build_handoff(
    pr: int,
    head_sha: str,
    bots: list[dict[str, Any]],
    human_blockers: list[str],
    owner: str = "",
    repo: str = "",
) -> str:
    """Return the ready-to-run text a human needs to dismiss the stale reviews."""
    lines = [
        f"PR #{pr} is blocked by stale bot CHANGES_REQUESTED review(s). Head is {head_sha}.",
        "Every review thread is resolved and required CI checks pass, and the review is on an "
        "older commit than head. This script does not check that the later commits "
        "fixed each finding. Confirm that before dismissing.",
        "The agent does not dismiss reviews. A human runs:",
    ]
    for bot in bots:
        lines.append(f"- {bot['login']} review {bot['review_id']} on commit {bot['commit_id']}:")
        lines.append(f"  {build_dismissal_command(pr, bot['review_id'], owner, repo)}")
    lines += _human_blocker_lines(human_blockers)
    return "\n".join(lines)


def build_cap_handoff(data: _Json) -> str:
    """Render the text a human needs to end a bot loop on one hunk.

    Args:
        data: The classified envelope Data, with ``bots`` and ``reasons`` filled.

    Returns:
        Each unfixed finding, what is still open, and one dismissal command per bot.
    """
    pr = data["pull_request"]
    capped = [b for b in data["bots"] if b["action"] == "HUNK_ROUND_CAP"]
    others = [
        f"{b['login']} review {b['review_id']}"
        for b in data["bots"]
        if b["action"] != "HUNK_ROUND_CAP"
    ]
    opening = (
        f"PR #{pr} is blocked by a bot that keeps requesting changes on the same hunk. "
        f"Head is {data['head_sha']}."
    )
    advice = (
        "The agent stopped editing that hunk. It did not judge these findings wrong. "
        "Read each one, and the review body, before dismissing:"
    )
    lines = [opening, advice]
    lines += [_finding_line(b, f) for b in capped for f in b["capped_findings"]]
    if others:
        lines.append(
            f"An older bot review also blocks the merge: {', '.join(others)}. "
            "Run detect_stale_bot_review.py again after the dismissal to clear it."
        )
    if data["reasons"]:
        lines.append(f"Still open before a merge: {'; '.join(data['reasons'])}.")
    lines.append(
        "The agent does not dismiss reviews. After every thread is resolved, a human runs:"
    )
    for bot in capped:
        command = build_dismissal_command(
            pr, bot["review_id"], data["owner"], data["repo"], _CAP_DISMISS_MESSAGE
        )
        lines += [
            f"- {bot['login']} review {bot['review_id']} on commit {bot['commit_id']}:",
            f"  {command}",
        ]
    lines += _human_blocker_lines(data["human_changes_requested"])
    return "\n".join(lines)


def classify(
    *,
    owner: str,
    repo: str,
    pr_number: int,
    pr: dict[str, Any],
    ci_state: str,
    reviews: list[dict[str, Any]],
    comments: list[_Json] | None = None,
) -> dict[str, Any]:
    """Classify the PR's bot CHANGES_REQUESTED state. Pure: no I/O.

    *comments* are the PR's REST review comments. Without them no hunk reaches
    the cap.
    """
    head_sha = str(pr.get("head_sha") or "")
    blockers = _active_bot_blockers(reviews)
    data: dict[str, Any] = {
        "pull_request": pr_number,
        "owner": owner,
        "repo": repo,
        "head_sha": head_sha,
        "verdict": "NO_BOT_CHANGES_REQUESTED",
        "bots": [],
        "reasons": [],
        "human_changes_requested": _human_blockers(reviews),
        "handoff": None,
    }
    if not blockers:
        return data
    data["bots"] = [_bot_entry(r, reviews, head_sha, comments or [], pr) for r in blockers]
    reasons = _readiness_reasons(pr, ci_state)
    if not head_sha:
        reasons.append("head SHA is unknown")
    if _aggregate(data["bots"]) == "HUNK_ROUND_CAP":
        # Ahead of the readiness check: the capped finding is itself an open
        # thread, so NOT_READY would send the agent back to edit the hunk.
        data["verdict"] = "HUNK_ROUND_CAP"
        data["reasons"] = reasons
        data["handoff"] = build_cap_handoff(data)
        return data
    if reasons:
        data["verdict"] = "NOT_READY"
        data["reasons"] = reasons
        return data
    data["verdict"] = _aggregate(data["bots"])
    if data["verdict"] == "DISMISSAL_HANDOFF":
        stale = [b for b in data["bots"] if b["action"] == "DISMISSAL_HANDOFF"]
        data["handoff"] = build_handoff(
            pr_number, head_sha, stale, data["human_changes_requested"], owner, repo
        )
    return data


class _PrNotFoundError(RuntimeError):
    """A sibling reported Error.Type NotFound: the PR does not exist."""


def _run_sibling(script: str, args: list[str]) -> tuple[int, dict[str, Any] | None]:
    """Run a sibling skill script with JSON output. Return (exit code, Data or None).

    Raises _PrNotFoundError when the sibling's envelope has Error.Type NotFound,
    so main() can report a missing PR apart from an outage (both exit 3).
    """
    result = subprocess.run(
        [sys.executable, os.path.join(_SCRIPT_DIR, script), *args, "--output-format", "json"],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        check=False,
    )
    try:
        envelope = json.loads(result.stdout)
    except json.JSONDecodeError:
        return result.returncode, None
    if not isinstance(envelope, dict):
        return result.returncode, None
    error = envelope.get("Error")
    if isinstance(error, dict) and error.get("Type") == "NotFound":
        raise _PrNotFoundError(f"{script}: {error.get('Message') or 'PR not found'}")
    data = envelope.get("Data")
    return result.returncode, data if isinstance(data, dict) else None


def _common_args(owner: str, repo: str, pr: int) -> list[str]:
    return ["--owner", owner, "--repo", repo, "--pull-request", str(pr)]


def _merge_state_unproven(checks: dict[str, Any]) -> bool:
    """Return True when GitHub is still computing mergeability and reports no conflict.

    get_pr_checks.build_output sets MergeRefUsable False for MergeState or
    MergeStateStatus UNKNOWN, which GitHub reports for a moment after a push.
    CONFLICTING and DIRTY are proven, so they win over an UNKNOWN in the other field.
    """
    state = checks.get("MergeState")
    status = checks.get("MergeStateStatus")
    if state == "CONFLICTING" or status == "DIRTY":
        return False
    return state == "UNKNOWN" or status == "UNKNOWN"


def _ci_state(checks: dict[str, Any]) -> str:
    """Classify CI for merge purposes as _CI_GREEN, _CI_FAILING, or _CI_UNKNOWN.

    A missing or malformed key is unknown, never green: build_output always
    emits MergeRefUsable, RequiredState, and AllPassing.

    RequiredState FAILURE or PENDING is failing whether or not a row is marked
    required. build_output derives both only from required checks that failed,
    are running, or never reported against the branch ruleset, so each is
    proven required. A stranded required check needs a fix or a re-trigger, not
    a detector re-run.

    MergeRefUsable False is failing (no usable merge ref), except while GitHub
    is still computing mergeability (MergeState or MergeStateStatus UNKNOWN with
    no CONFLICTING or DIRTY). That is unknown: there is nothing to fix yet. A
    proven required failure or pending check still outranks it.

    Otherwise, when at least one check row is marked required, RequiredState
    decides. SUCCESS is green. UNKNOWN, which also covers an incomplete check
    set, is unknown. Optional checks never move it. get_pr_checks.py downgrades
    RequiredState to UNKNOWN when REST cannot prove which checks are required.

    When no row is marked required, RequiredState SUCCESS means the repo
    requires no status checks (vacuous), so AllPassing decides. UNKNOWN there is
    unproven: the required set may come from classic branch protection that REST
    cannot see. That is unknown, so the handoff never claims required checks are
    green on an unproven set.
    """
    merge_ref_usable = checks.get("MergeRefUsable")
    required_state = checks.get("RequiredState")
    proven_required_open = required_state in ("FAILURE", "PENDING")
    if merge_ref_usable is False:
        if _merge_state_unproven(checks) and not proven_required_open:
            return _CI_UNKNOWN
        return _CI_FAILING
    if merge_ref_usable is not True:
        return _CI_UNKNOWN
    if proven_required_open:
        return _CI_FAILING
    rows = checks.get("Checks")
    has_required = isinstance(rows, list) and any(
        isinstance(row, dict) and row.get("IsRequired") is True for row in rows
    )
    if has_required:
        return _CI_GREEN if required_state == "SUCCESS" else _CI_UNKNOWN
    if required_state != "SUCCESS":
        return _CI_UNKNOWN
    return _CI_GREEN if checks.get("AllPassing") is True else _CI_FAILING


def fetch_review_comments(owner: str, repo: str, pr: int) -> list[_Json]:
    """Read every inline review comment on the PR.

    A partial list would count rounds low and hide the cap, so no page is skipped.

    Returns:
        The REST review comments, replies included.

    Raises:
        RuntimeError: When any page fails or is not a list.
    """
    comments: list[_Json] = []
    page = 1
    while True:
        items, error = gh_api_get(
            f"repos/{owner}/{repo}/pulls/{pr}/comments?per_page={_COMMENTS_PAGE_SIZE}&page={page}"
        )
        if error or not isinstance(items, list):
            detail = error or "response is not a list"
            message = f"review comments failed for PR #{pr} (page {page}): {detail}"
            raise RuntimeError(message)
        comments.extend(items)
        if len(items) < _COMMENTS_PAGE_SIZE:
            return comments
        page += 1


def _fetch_inputs(
    owner: str, repo: str, pr: int
) -> tuple[dict[str, Any], str, list[dict[str, Any]], list[_Json]]:
    """Fetch PR context, CI state, and reviews. Raises RuntimeError on failure."""
    args = _common_args(owner, repo, pr)
    code, context = _run_sibling("get_pr_context.py", args)
    if code != 0 or context is None:
        raise RuntimeError(f"get_pr_context.py failed for PR #{pr} (exit {code})")
    # get_pr_checks.py exits 0 (all pass), 1 (failing), or 7 (incomplete) with a
    # verdict. Any other exit (2 config, 3 API or ruleset error, 4 auth) carries an
    # error envelope with no RequiredState, which is an unknown, never failing CI.
    # CI is green when the required checks pass. AllPassing also counts optional
    # checks, and one that waits on an environment approval stays pending forever
    # (issue #6632). With no required check it is the only signal left, so
    # _ci_state falls back to it. The call omits --required-only: with no
    # ruleset contexts on the REST fallback that flag exits 3, which is outside
    # _CHECKS_VERDICT_EXITS.
    checks_code, checks = _run_sibling("get_pr_checks.py", args)
    if checks is None or checks_code not in _CHECKS_VERDICT_EXITS:
        raise RuntimeError(
            f"get_pr_checks.py returned no verdict for PR #{pr} (exit {checks_code})"
        )
    code, review_data = _run_sibling("get_pr_reviews.py", args)
    reviews = review_data.get("reviews") if review_data else None
    if code != 0 or not isinstance(reviews, list):
        raise RuntimeError(f"get_pr_reviews.py failed for PR #{pr} (exit {code})")
    comments = fetch_review_comments(owner, repo, pr) if _active_bot_blockers(reviews) else []
    # The head SHA read above is the premise of every verdict. Read it again now
    # that the slower calls are done: a push in between makes the checks and
    # reviews describe a different head than the one classified.
    code, latest = _run_sibling("get_pr_context.py", args)
    if code != 0 or latest is None:
        raise RuntimeError(f"get_pr_context.py recheck failed for PR #{pr} (exit {code})")
    if latest.get("head_sha") != context.get("head_sha"):
        raise RuntimeError(
            f"PR #{pr} head moved from {context.get('head_sha')} to {latest.get('head_sha')} "
            "while the inputs were fetched; run again"
        )
    # Return the recheck, not the first read: threads and merge state can change
    # without a push, and the recheck is the freshest view of them. The head is
    # identical in both reads, so the checks and reviews still describe it.
    return latest, _ci_state(checks), reviews, comments


def _print_next_steps(data: dict[str, Any]) -> None:
    """Print what the verdict line leaves out: each reason, bot action and handoff."""
    for reason in data["reasons"]:
        print(f"Reason: {reason}")
    for bot in data["bots"]:
        line = f"{bot['login']}: {bot['action']} (review {bot['review_id']})"
        if bot["rereview_trigger"]:
            line = f"{line}, re-review trigger: {bot['rereview_trigger']}"
        print(line)
    if data["handoff"]:
        print(data["handoff"])


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    fmt = get_output_format(args.output_format)
    assert_gh_authenticated()
    resolved = resolve_repo_params(args.owner, args.repo)
    owner, repo, pr = resolved.owner, resolved.repo, args.pull_request

    try:
        context, ci_state, reviews, comments = _fetch_inputs(owner, repo, pr)
    except (RuntimeError, subprocess.TimeoutExpired) as exc:
        write_skill_error(
            str(exc) or "sibling script timed out",
            3,
            error_type="NotFound" if isinstance(exc, _PrNotFoundError) else "ApiError",
            output_format=fmt,
            script_name=_SCRIPT,
            extra={"pull_request": pr},
        )
        return 3

    data = classify(
        owner=owner,
        repo=repo,
        pr_number=pr,
        pr=context,
        ci_state=ci_state,
        reviews=reviews,
        comments=comments,
    )
    write_skill_output(
        data,
        output_format=fmt,
        human_summary=f"PR #{pr}: {data['verdict']}",
        status="WARNING" if data["bots"] else "PASS",
        script_name=_SCRIPT,
    )
    if fmt == "human":
        _print_next_steps(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
