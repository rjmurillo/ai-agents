"""Pure round-cap logic for pr-autofix's breaker (issues #5056, #5477).

Marker parsing and rendering, reset-signal detection, and the ACT/ESCALATE
decision. No I/O: `check_pr_round_cap.py` owns the `gh` calls and the CLI, and
re-exports these names so its tests and callers keep one import path.
See that script's docstring for the storage design.

Wall-clock reset (issue #5477). The budget measures time the loop has been
working, not calendar age, so it restarts on these signals (the round counter
keeps its semantics except under the explicit operator reset):

    1. Head SHA advance: the PR head differs from the SHA stored with the
       prior state, so the prior rounds' work landed. Clock restarts only.
    2. Reopen: a ``reopened`` timeline event newer than the latest state
       marker, by a non-bot actor with write access (a PR author can reopen
       a PR they closed themselves). Clock restarts only.
    3. Operator reset, either ``--reset`` or a ``/pr-autofix continue`` line in
       a comment from an OWNER or COLLABORATOR newer than the latest
       state marker. Clock and round counter both restart.

Plain comments do not reset: reviewers and bots comment constantly, so a
generic comment signal would keep a runaway loop alive. A forged reset needs
write access and at worst grants more rounds, never a silent bypass.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

#: Hidden marker prefix that makes every round-cap state comment findable in
#: one timeline scan, using the same marker-comment pattern.
STATE_MARKER = "<!-- pr-autofix-round-cap-state:"
#: Separate marker for the human-readable escalation notice, so a repeat
#: `record` call after ESCALATE does not repost the same notice (issue #5056
#: task item 4: leave a note, not spam one per re-invocation).
ESCALATION_MARKER = "<!-- pr-autofix-round-cap-escalated:"
MARKER_CLOSE = "-->"

#: Comment authors whose ``/pr-autofix continue`` line counts as an operator
#: reset. GitHub's ``author_association`` values that imply repo access. MEMBER is
#: excluded: it covers every org member, including read-only ones.
_RESET_ASSOCIATIONS = frozenset({"OWNER", "COLLABORATOR"})
_RESET_COMMAND = re.compile(r"(?mi)^[ \t]*/pr-autofix[ \t]+continue[ \t]*$")


@dataclass(frozen=True, slots=True)
class Reset:
    """A signal that restarts the wall-clock budget.

    ``restart_rounds`` is True only for an explicit operator reset. Automatic
    signals (head advance, reopen) leave the round counter alone.
    """

    reason: str
    restart_rounds: bool = False


def parse_marker(body: str, prefix: str) -> dict[str, Any] | None:
    """Extract the JSON payload from a hidden marker comment, or None.

    Tolerates a missing close token or malformed JSON by returning None
    rather than raising: a corrupted marker must never crash the gate, it
    must be treated as "no prior state" so the breaker still fails safe.
    """
    start = body.find(prefix)
    if start == -1:
        return None
    payload_start = start + len(prefix)
    end = body.find(MARKER_CLOSE, payload_start)
    if end == -1:
        return None
    raw = body[payload_start:end].strip()
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def select_latest_state(
    comments: list[dict[str, Any]],
    prefix: str,
) -> dict[str, Any] | None:
    """Return the most recent marker payload matching *prefix*, or None.

    GitHub's issue-comments endpoint returns comments in ascending
    chronological order, so the latest matching marker is the last one
    found scanning forward. Scans the whole list the caller fetched: a
    blocked PR stops refreshing its marker (issue #5477), so a newest-100
    cutoff would lose the marker after 100 unrelated comments and restart the
    counter at round one.
    """
    found = _latest_marker_comment(comments, prefix)
    return found[1] if found else None


def _latest_marker_comment(
    comments: list[dict[str, Any]],
    prefix: str,
) -> tuple[int, dict[str, Any]] | None:
    """Return (index into *comments*, payload) of the newest matching marker."""
    latest: tuple[int, dict[str, Any]] | None = None
    for index, comment in enumerate(comments):
        parsed = parse_marker(comment.get("body") or "", prefix)
        if parsed is not None:
            latest = (index, parsed)
    return latest


def escalation_already_posted(
    comments: list[dict[str, Any]],
    first_seen: str,
    allow_legacy: bool = True,
) -> bool:
    """True when an escalation notice already exists for this state.

    A notice is for the same state when its payload ``first_seen`` equals the
    current one, so a reset (new ``first_seen``) earns a fresh notice. A
    legacy notice without ``first_seen`` (posted before issue #5477) describes
    the state that existed before any reset, so it matches only when
    *allow_legacy* is True. Callers pass False once a reset produced a new
    state, so a legacy notice never silences a post-reset escalation.
    """
    for comment in comments:
        payload = parse_marker(comment.get("body") or "", ESCALATION_MARKER)
        if payload is None:
            continue
        recorded = payload.get("first_seen")
        if recorded == first_seen or (recorded is None and allow_legacy):
            return True
    return False


def detect_reset(
    comments: list[dict[str, Any]],
    events: list[dict[str, Any]],
    operator_flag: bool,
    can_reopen_reset: Callable[[str], bool] | None = None,
) -> Reset | None:
    """Return the strongest reset signal newer than the latest state marker.

    Order: operator reset (flag or ``/pr-autofix continue`` comment) beats a
    reopen because it also restarts the round counter. Only signals newer than
    the latest state marker count, so a consumed signal cannot fire twice.
    """
    if operator_flag:
        return Reset("operator flag --reset", restart_rounds=True)
    latest = _latest_marker_comment(comments, STATE_MARKER)
    if latest is None:
        return None
    index, _ = latest
    for comment in comments[index + 1 :]:
        if _is_operator_continue(comment):
            return Reset("operator comment /pr-autofix continue", restart_rounds=True)
    marker_time = comments[index].get("created_at")
    if isinstance(marker_time, str) and _reopened_after(
        events,
        marker_time,
        can_reopen_reset,
    ):
        return Reset("human reopen")
    return None


def _is_operator_continue(comment: dict[str, Any]) -> bool:
    user = comment.get("user") or {}
    if user.get("type") == "Bot":
        return False
    if comment.get("author_association") not in _RESET_ASSOCIATIONS:
        return False
    return bool(_RESET_COMMAND.search(comment.get("body") or ""))


def _reopened_after(
    events: list[dict[str, Any]],
    marker_time: str,
    can_reopen_reset: Callable[[str], bool] | None,
) -> bool:
    if can_reopen_reset is None:
        return False
    for event in events:
        if event.get("event") != "reopened":
            continue
        actor = event.get("actor") or {}
        created = event.get("created_at")
        login = actor.get("login")
        if actor.get("type") == "Bot" or not isinstance(created, str):
            continue
        if not isinstance(login, str) or created <= marker_time:
            continue  # same-format UTC ISO 8601 strings sort chronologically
        if can_reopen_reset(login):
            return True
    return False


def render_state_marker(state: dict[str, Any]) -> str:
    """Render round-cap state as a hidden marker comment body."""
    payload = json.dumps(state, separators=(",", ":"), sort_keys=True)
    return (
        f"{STATE_MARKER}{payload}{MARKER_CLOSE}\n"
        f"pr-autofix round-cap: round {state['round']} recorded "
        f"(first seen {state['first_seen']})."
    )


def render_escalation_comment(
    pr_number: int,
    round_count: int,
    max_rounds: int,
    elapsed_hours: float,
    max_hours: float,
    reason: str,
    first_seen: str | None = None,
) -> str:
    """Render the human-readable ESCALATE notice pr-autofix posts once per state."""
    fields: dict[str, Any] = {"round": round_count}
    if first_seen is not None:
        fields["first_seen"] = first_seen
    payload = json.dumps(fields, separators=(",", ":"), sort_keys=True)
    return (
        f"{ESCALATION_MARKER}{payload}{MARKER_CLOSE}\n"
        f"**pr-autofix round-cap breaker tripped for #{pr_number}.**\n\n"
        f"{reason}\n\n"
        f"- Rounds recorded: {round_count} (cap: {max_rounds})\n"
        f"- Wall clock since first round: {elapsed_hours:.1f}h (cap: {max_hours:.1f}h)\n\n"
        "pr-autofix is stopping automated work on this PR. A human needs to "
        "review the remaining thread(s)/CI failure(s) directly. To resume the "
        "loop, push a new commit, reopen the PR (restarts the wall-clock "
        "budget), or comment `/pr-autofix continue` as a maintainer (restarts "
        "the wall-clock budget and the round counter)."
    )


# Evaluation below: pure function, unit-tested directly.


def evaluate_round_cap(
    prior_state: dict[str, Any] | None,
    now: datetime,
    max_rounds: int,
    max_hours: float,
    head_sha: str | None = None,
    reset: Reset | None = None,
) -> dict[str, Any]:
    """Advance round-cap state by one round and classify ACT vs ESCALATE.

    Returns the new state dict (to persist) plus the verdict fields
    (action, reason, round, elapsed_hours, reset_reason). Exceeding either
    the round count or the wall-clock budget escalates; the checks are
    independent, matching task requirement 3 ("wall-clock budget exceeded
    independent of round count").

    The wall-clock anchor ``first_seen`` restarts when *reset* is given or when
    *head_sha* differs from the SHA stored with the prior state (issue #5477).
    A prior state without a stored SHA never counts as an advance.
    """
    first_seen_raw, first_seen, round_count = _carry_forward(prior_state, now)

    stored_sha = _stored_head_sha(prior_state)
    reset_reason: str | None = None
    if reset is not None:
        reset_reason = reset.reason
        if reset.restart_rounds:
            round_count = 1
    elif head_sha and stored_sha and head_sha != stored_sha:
        reset_reason = "head sha advanced"
    if reset_reason is not None:
        first_seen = now
        first_seen_raw = now.isoformat()

    elapsed_hours = max((now - first_seen).total_seconds() / 3600.0, 0.0)

    action, reason = _classify(round_count, elapsed_hours, max_rounds, max_hours)

    new_state: dict[str, Any] = {
        "round": round_count,
        "first_seen": first_seen_raw,
        "last_round_at": now.isoformat(),
    }
    recorded_sha = head_sha or stored_sha
    if recorded_sha:
        new_state["head_sha"] = recorded_sha
    if action == "ESCALATE":
        # Lets a later blocked call see the state is already recorded as
        # escalated, even when the human-readable notice failed to post.
        new_state["escalated"] = True
    return {
        "state": new_state,
        "action": action,
        "reason": reason,
        "round": round_count,
        "elapsed_hours": round(elapsed_hours, 2),
        "reset_reason": reset_reason,
    }


def _carry_forward(
    prior_state: dict[str, Any] | None,
    now: datetime,
) -> tuple[str, datetime, int]:
    """Return (first_seen ISO string, first_seen, round count) for this call."""
    if prior_state and isinstance(prior_state.get("first_seen"), str):
        first_seen_raw = prior_state["first_seen"]
        prior_round = prior_state.get("round", 0)
        round_count = (prior_round if isinstance(prior_round, int) else 0) + 1
    else:
        first_seen_raw = now.isoformat()
        round_count = 1
    try:
        return first_seen_raw, datetime.fromisoformat(first_seen_raw), round_count
    except ValueError:
        # A corrupted timestamp must not crash the gate; restart the clock
        # rather than fail open on an unparseable value.
        return now.isoformat(), now, round_count


def _classify(
    round_count: int,
    elapsed_hours: float,
    max_rounds: int,
    max_hours: float,
) -> tuple[str, str]:
    """Return (action, reason). Round cap and wall-clock arm are independent."""
    if round_count >= max_rounds:
        return "ESCALATE", f"round cap reached: {round_count} rounds recorded (cap: {max_rounds})"
    if elapsed_hours >= max_hours:
        return "ESCALATE", (
            f"wall-clock budget exceeded: {elapsed_hours:.1f}h since first round "
            f"(cap: {max_hours:.1f}h)"
        )
    return "ACT", (
        f"round {round_count}/{max_rounds} under cap ({elapsed_hours:.1f}h/{max_hours:.1f}h)"
    )


def _stored_head_sha(prior_state: dict[str, Any] | None) -> str | None:
    sha = (prior_state or {}).get("head_sha")
    return sha if isinstance(sha, str) and sha else None


# ---------------------------------------------------------------------------
# Rounds one bot spent on one diff hunk (issue #7858).
#
# The caps above count passes over the whole PR. A bot can also answer every fix
# push with a new CHANGES_REQUESTED review on the same paragraph: on PR #7695
# five of fourteen rounds hit one paragraph. This part counts rounds per hunk,
# so `detect_stale_bot_review.py` can end the edits there.
#
# A round is one CHANGES_REQUESTED review. Two findings share a hunk when they
# are on the same path and their base-side line ranges overlap. The PR's own fix
# pushes do not move the base side, while head-side line numbers drift with each
# push. A hunk with no base lines (a new file, or a pure insertion) has no such
# anchor, so there the head line decides, within NEW_LINE_WINDOW lines.
#
# Limit: a merge from the base branch can shift base-side lines and count low.
# The PR round cap still bounds that case.
# ---------------------------------------------------------------------------
MAX_HUNK_ROUNDS = 3
NEW_LINE_WINDOW = 10

_HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@")


@dataclass(frozen=True, slots=True)
class HunkSpan:
    """Line range one finding sits in. ``side`` is ``base`` or ``head``."""

    path: str
    side: str
    start: int
    end: int

    def overlaps(self, other: HunkSpan) -> bool:
        return (
            self.path == other.path
            and self.side == other.side
            and self.start <= other.end
            and other.start <= self.end
        )


def finding_span(comment: dict[str, Any]) -> HunkSpan | None:
    """Return the span of a REST review comment, or None when it has no usable hunk."""
    path = comment.get("path")
    match = _HUNK_HEADER.match(str(comment.get("diff_hunk") or ""))
    if not isinstance(path, str) or not path or match is None:
        return None
    start = int(match[1])
    length = 1 if match[2] is None else int(match[2])
    if length > 0:
        return HunkSpan(path, "base", start, start + length - 1)
    line = comment.get("original_line")
    if not isinstance(line, int):
        return None
    return HunkSpan(path, "head", line - NEW_LINE_WINDOW, line + NEW_LINE_WINDOW)


def _findings_by_review(comments: list[dict[str, Any]]) -> dict[object, list[dict[str, Any]]]:
    """Group top-level review comments by review id. Replies are not findings."""
    grouped: dict[object, list[dict[str, Any]]] = {}
    for comment in comments:
        if not comment.get("in_reply_to_id"):
            grouped.setdefault(comment.get("pull_request_review_id"), []).append(comment)
    return grouped


def finding_rounds(
    review_id: object,
    prior_review_ids: list[object],
    comments: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return each finding of *review_id* with its round count on that hunk.

    *prior_review_ids* are the same bot's earlier CHANGES_REQUESTED reviews. The
    count includes *review_id* itself. A finding whose hunk cannot be read counts
    as round 1, so it never reaches the cap on missing evidence.
    """
    grouped = _findings_by_review(comments)
    prior_spans = [
        [span for c in grouped.get(prior, []) if (span := finding_span(c)) is not None]
        for prior in prior_review_ids
    ]
    results: list[dict[str, Any]] = []
    for comment in grouped.get(review_id, []):
        span = finding_span(comment)
        earlier = 0
        if span is not None:
            earlier = sum(any(span.overlaps(p) for p in spans) for spans in prior_spans)
        results.append(
            {
                "comment_id": comment.get("id"),
                "path": comment.get("path"),
                "line": comment.get("original_line"),
                "url": comment.get("html_url"),
                "rounds": earlier + 1,
            }
        )
    return results
