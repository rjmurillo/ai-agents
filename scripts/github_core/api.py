# taste-lint: ignore file-size, facade keeps the legacy import surface stable.
"""GitHub API helpers: auth, pagination, GraphQL, issue comments, rate limits.

Cohesive sub-concerns live in sibling modules and are re-exported here so the
public import surface ``from scripts.github_core.api import ...`` stays stable
(Issue #1910):

- ``log_safety``: ``safe_log_str`` (CWE-117 log-forging defense).
- ``review_threads``: review-thread shape, predicates, paginated fetch,
  ``FetchStatus``, ``get_unresolved_review_threads``.
- ``rate_limit``: ``RateLimitResult``, ``RateLimitStatus``,
  ``DEFAULT_RATE_THRESHOLDS``,
  ``check_workflow_rate_limit``.

Defined here: ``wait_for_pr_event`` waits on ``gh event listen``, or sleeps without
event streams. ``parse_target`` reads an issue reference; ``resolve_target`` looks it up.
"""

from __future__ import annotations

import json
import logging
import os
import random
import re
import subprocess
import sys
import time
import warnings
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import TYPE_CHECKING, Any, Literal, NamedTuple, NoReturn

if TYPE_CHECKING:
    from scripts.github_core.protocol import GitHubClient

from scripts.github_core.log_safety import safe_log_str
from scripts.github_core.rate_limit import (  # noqa: F401
    DEFAULT_RATE_THRESHOLDS,
    RateLimitResult,
    RateLimitStatus,
    check_workflow_rate_limit,
)
from scripts.github_core.review_threads import (  # noqa: F401
    _REVIEW_THREADS_MAX_PAGES,
    _REVIEW_THREADS_QUERY,
    FetchStatus,
    _fetch_review_threads_page,
    _log_review_threads_page,
    _warn_review_threads_capped,
    count_unresolved_threads,
    filter_unresolved_threads,
    get_unresolved_review_threads,
    transform_review_thread,
)
from scripts.github_core.validation import is_github_name_valid

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RepoInfo:
    """Repository owner and name.

    Replaces raw ``dict[str, str]`` returns that had inconsistent key
    casing across modules.  Attribute access (``info.owner``) is enforced
    by the type checker, eliminating ``KeyError`` risks.
    """

    owner: str
    repo: str


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------


def error_and_exit(message: str, exit_code: int) -> NoReturn:
    """Write an error to stderr and exit with the given code.

    Exit codes follow ADR-035:
        0 - Success
        1 - Invalid parameters / logic error
        2 - Config error
        3 - External error (API failure)
        4 - Auth error (not authenticated, permission denied)
    """
    print(message, file=sys.stderr)
    raise SystemExit(exit_code)


# ---------------------------------------------------------------------------
# Repository
# ---------------------------------------------------------------------------

_DEFAULT_GITHUB_HOST = "github.com"
# URL form: ``https://host[:port]/owner/repo``, ``ssh://git@host[:port]/owner/repo``.
_URL_REMOTE_PATTERN = re.compile(
    r"^[A-Za-z][A-Za-z0-9+.-]*://(?:[^/@]+@)?(?P<host>[^/:@]+)(?::\d+)?"
    r"/(?P<owner>[^/]+)/(?P<repo>[^/]+?)/*$"
)
# scp-like form: ``git@host:owner/repo`` and the bare ``host/owner/repo``.
_SCP_REMOTE_PATTERN = re.compile(
    r"^(?:[^/@]+@)?(?P<host>[^/:@]+)[:/](?P<owner>[^/]+)/(?P<repo>[^/]+?)/*$"
)


def _accepted_github_hosts() -> frozenset[str]:
    """Return the hosts a remote URL may name: github.com plus ``GH_HOST``.

    ``GH_HOST`` is the host ``gh`` itself targets, so matching it keeps
    repository inference and ``gh api`` on the same host. No other host is
    guessed.
    """
    hosts = {_DEFAULT_GITHUB_HOST}
    gh_host = os.environ.get("GH_HOST", "").strip().lower()
    if gh_host:
        hosts.add(gh_host.split(":", 1)[0])
    return frozenset(hosts)


def _parse_remote_url(url: str) -> RepoInfo | None:
    """Parse a git remote URL into owner and repo, or None when it does not match.

    Accepts https, ssh with an optional port, scp-like, and bare forms, with or
    without a trailing slash or ``.git``. Preserves dots in repository names and
    removes only a trailing ``.git``.
    """
    url = url.strip()
    match = _URL_REMOTE_PATTERN.match(url) or _SCP_REMOTE_PATTERN.match(url)
    if not match:
        return None
    if match.group("host").lower() not in _accepted_github_hosts():
        return None
    return RepoInfo(
        owner=match.group("owner"),
        repo=re.sub(r"\.git$", "", match.group("repo")),
    )


def get_repo_info() -> RepoInfo | None:
    """Infer repository owner and name from git remote origin URL.

    Reads ``origin`` only. Hosts accepted: ``github.com`` and the ``GH_HOST``
    environment value when set.

    Returns:
        RepoInfo with owner and repo, or None if not in a git repo or the
        remote does not name an accepted host.
    """
    try:
        result = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        if result.returncode != 0:
            return None
        return _parse_remote_url(result.stdout)
    except subprocess.TimeoutExpired:
        logger.debug("git remote get-url origin timed out")
    except FileNotFoundError:
        logger.debug("git executable not found on PATH")
    return None


def resolve_repo_params(owner: str = "", repo: str = "") -> RepoInfo:
    """Resolve owner and repo, inferring from git remote if not provided.

    Raises SystemExit if parameters cannot be determined or are invalid.

    Returns:
        RepoInfo with owner and repo.
    """
    if not owner or not repo:
        repo_info = get_repo_info()
        if repo_info:
            owner = owner or repo_info.owner
            repo = repo or repo_info.repo
        else:
            error_and_exit(
                "Could not infer repository info. Please provide -Owner and -Repo parameters.",
                2,
            )

    if not is_github_name_valid(owner, "Owner"):
        error_and_exit(f"Invalid GitHub owner name: {owner}", 2)
    if not is_github_name_valid(repo, "Repo"):
        error_and_exit(f"Invalid GitHub repository name: {repo}", 2)

    return RepoInfo(owner=owner, repo=repo)


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------


class GhAuthStatus(Enum):
    """Classification of a GitHub CLI authentication preflight.

    ``gh auth status`` reduces every failure to a nonzero exit. Collapsing that
    to a bool sent operators to ``gh auth login`` for a GitHub 5xx (issue #3139)
    and for an exhausted GraphQL quota (issue #4344). Each cause needs a
    different remedy, so each gets its own member.

    ``TRANSPORT_BLOCKED`` is the agent-sandbox case: ``gh`` is installed and
    carries a credential, but the session's egress policy refuses GitHub, so
    ``gh`` cannot do repository or pull-request work no matter how the token is
    repaired. ``gh auth login`` is the wrong remedy and retrying is wasted
    work; the remedy is a different transport.
    See :data:`_TRANSPORT_BLOCKED_SIGNATURE`.

    Scoped to repository and pull-request work on purpose, because "no ``gh``
    invocation can succeed" is measurably too strong. A session was observed
    on 2026-09-03 refusing ``gh api repos/{owner}/{repo}`` and every GraphQL
    query while ``gh api user`` returned the real account. An account-scoped
    endpoint surviving does not make the session usable for anything this
    repository's workflows do, and it is not grounds for reporting success.

    ``GRAPHQL_BLOCKED`` is the narrower sandbox case (issue #5693): the
    credential is valid, GraphQL is refused by policy, and a repository-scoped
    REST call (``gh api repos/{owner}/{repo}``) is served. ``gh pr`` and
    ``gh issue`` fail because they use GraphQL, but ``gh api`` REST reads and
    writes work, so the remedy is REST rather than a different transport.
    Callers that only use REST opt in through
    ``assert_gh_authenticated(rest_only=True)``; every other caller keeps
    failing. It is reached only after a repository REST call succeeds, so no
    session that refuses repository REST can receive it.

    A probe that times out proves nothing about GitHub or the token (issue
    #7886). ``CREDENTIAL_HANG`` means ``gh auth token``, which makes no network
    call, hung as well, so the fault is local. ``PROBE_TIMEOUT`` means the
    cause is unknown.
    """

    AUTHENTICATED = "authenticated"
    MISSING_GH = "missing_gh"
    INVALID_CREDENTIALS = "invalid_credentials"
    TRANSIENT_ERROR = "transient_error"
    RATE_LIMITED = "rate_limited"
    SECONDARY_RATE_LIMITED = "secondary_rate_limited"
    TRANSPORT_BLOCKED = "transport_blocked"
    GRAPHQL_BLOCKED = "graphql_blocked"
    CREDENTIAL_HANG = "credential_hang"
    PROBE_TIMEOUT = "probe_timeout"


# Statuses that share the "install or log in" remedy (exit 4). Everything else
# that is not AUTHENTICATED is an upstream or unknown condition (exit 3), except
# where exit 3, the retry signal, would mislead: TRANSPORT_BLOCKED and
# GRAPHQL_BLOCKED are environment faults (exit 2), and CREDENTIAL_HANG is a
# local credential fault (exit 4) with its own remedy. See
# describe_gh_auth_failure.
_AUTH_FAILURE_STATUSES = frozenset({GhAuthStatus.MISSING_GH, GhAuthStatus.INVALID_CREDENTIALS})

# Verdicts from a viewer probe that timed out, so GitHub answered nothing.
_TIMED_OUT_STATUSES = frozenset({GhAuthStatus.CREDENTIAL_HANG, GhAuthStatus.PROBE_TIMEOUT})

# Substrings that prove a gh failure message is a credential fault (ADR-035
# exit 4). Quoted verbatim from the canonical per-script copy in
# `.claude/skills/github/scripts/issue/close_issue.py::_AUTH_ERROR_MARKERS`
# as of commit bc179ad3a:
#
#     _AUTH_ERROR_MARKERS = (
#         "credential",
#         "not logged in",
#         "bad credentials",
#         "could not authenticate",
#         "authentication",
#         "requires authentication",
#     )
#
# The same tuple is copy-pasted into new_issue.py (with a "Copied verbatim from
# close_issue.py" comment), reopen_issue.py, get_issue_comments.py, and
# get_pr_reviews.py. This is the shared home so new callers stop adding copy
# number six; the existing copies are left alone (issue #4951 touches only
# close_issue.py).
AUTH_ERROR_MARKERS = (
    "credential",
    "not logged in",
    "bad credentials",
    "could not authenticate",
    "authentication",
    "requires authentication",
)


# GitHub's permission-denial wording for installations/apps (HTTP 403 but NOT
# rate-limit).  Checked separately from AUTH_ERROR_MARKERS because it must not
# match when the 403 is a rate-limit response (issue #4951, PR #5011).
_PERMISSION_DENIED_MARKER = "resource not accessible by integration"

# Patterns that identify a 403 as a rate-limit response rather than a
# permission denial.  When present, the text is NOT an auth failure.
_RATE_LIMIT_MARKERS = (
    "rate limit",
    "abuse detection",
    "secondary rate limit",
)


def is_auth_failure_text(text: str) -> bool:
    """Return True when gh failure text names a credential or permission fault (exit 4).

    Stricter than :func:`classify_gh_failure_text`, on purpose. That function
    classifies the output of an auth *preflight*, where the probe has already
    failed, so its fallback bucket is ``INVALID_CREDENTIALS``. Applied to an
    arbitrary API error ("Could not resolve to a PullRequest") the fallback
    would report a credential fault and send the operator to ``gh auth login``
    for an upstream problem. This predicate requires an explicit marker and
    leaves everything else to the caller, which maps it to exit 3 (external).

    GitHub returns HTTP 403 for two unrelated situations: rate-limiting and
    permission denial ("Resource not accessible by integration").  Only the
    latter is an auth/permission failure (exit 4).  Rate-limit 403s remain
    external failures (exit 3).
    """
    lowered = (text or "").lower()
    # Explicit credential markers always win.
    if any(marker in lowered for marker in AUTH_ERROR_MARKERS):
        return True
    # Permission denial marker, but only when NOT a rate-limit response.
    if _PERMISSION_DENIED_MARKER in lowered:
        if any(rl in lowered for rl in _RATE_LIMIT_MARKERS):
            return False
        return True
    return False


@dataclass(frozen=True)
class GhAuthResult:
    """Outcome of :func:`check_gh_auth` with a sanitized diagnostic detail."""

    status: GhAuthStatus
    detail: str = ""

    @property
    def is_authenticated(self) -> bool:
        return self.status is GhAuthStatus.AUTHENTICATED


# Credentials that must never reach an error envelope or log line.
_TOKEN_REDACTION_PATTERN = re.compile(
    r"gh[opru]_[A-Za-z0-9]{20,}|ghs_[A-Za-z0-9._-]{20,}"
    r"|github_pat_[A-Za-z0-9_]{20,}|\b[A-Fa-f0-9]{40}\b"
)

# Signatures that mark a transport (REST/GraphQL) as transiently degraded
# rather than proof of an invalid token: 5xx responses, the GitHub "Unicorn"
# page, timeouts, and connection failures (issue #3139).
#
# The second block is gh's own connectivity wording, captured from the binary
# rather than guessed. `gh api --hostname invalid.example.test user` on gh
# 2.97.0 prints:
#
#     dial tcp: lookup invalid.example.test on 127.0.0.53:53: no such host
#     error connecting to invalid.example.test
#     check your internet connection or https://githubstatus.com
#
# None of the first-block alternatives matches any of those lines, so a plain
# loss of connectivity used to fall through to INVALID_CREDENTIALS and send the
# operator to `gh auth login`, which is the exact #3139 symptom. gh is a Go
# program, so its transport errors carry Go's net wording ("no such host",
# "i/o timeout", "network is unreachable"), never curl's "could not resolve
# host"; both are listed because callers also shell out through other clients.
_TRANSIENT_SIGNATURE = re.compile(
    r"HTTP 5\d\d"
    r"|status(?:\s+code)?\s+5\d\d"
    r"|\b50[0-4]\b"
    r"|unicorn"
    r"|try again"
    r"|temporarily unavailable"
    r"|service unavailable"
    r"|bad gateway"
    r"|gateway time"
    r"|timed out"
    r"|timeout"
    r"|connection (?:reset|refused|error|timed out)"
    r"|could not resolve host"
    r"|server error"
    r"|no server is currently available"
    r"|error connecting to"
    r"|check your internet connection"
    r"|githubstatus\.com"
    r"|dial tcp"
    r"|no such host"
    r"|i/o timeout"
    r"|network is unreachable"
    r"|tls handshake"
    r"|unexpected eof",
    re.IGNORECASE,
)

# GitHub's secondary limit and abuse-detection wording. Checked before the
# primary pattern because both bodies say "rate limit" and the remedies differ:
# secondary clears in about a minute, primary waits for the bucket reset.
_SECONDARY_RATE_LIMIT_SIGNATURE = re.compile(r"secondary rate limit|abuse detection", re.IGNORECASE)

# Primary quota refusal, in every shape GitHub emits it: with an HTTP code
# ("... (HTTP 403)"), without one ("GraphQL: API rate limit already exceeded
# for user ID ..."), and the REST body form (issues #4326, #4344).
_RATE_LIMIT_SIGNATURE = re.compile(r"rate limit (?:already )?exceeded", re.IGNORECASE)
_RATE_LIMIT_REMAINING_HEADER = re.compile(r"(?im)^x-ratelimit-remaining:\s*(\d+)\s*$")

# An agent sandbox that proxies egress can refuse GitHub for the whole session
# while leaving `gh` installed and a GH_TOKEN set. The refusal arrives as HTTP
# 403 with no rate-limit and no transport wording, so it used to fall through
# to INVALID_CREDENTIALS and tell the operator to run `gh auth login`, which
# cannot fix it: the credential is not the thing being refused.
#
# Wording captured from the running proxy on 2026-09-03 rather than guessed
# (gh 2.98.0, Claude Code remote session). REST:
#
#     GitHub access is not enabled for this session. An org admin must connect
#     the Claude GitHub App for this organization. (HTTP 403)
#
# GraphQL refuses separately, with its own body: "This GraphQL query is not
# enabled for this session [...]" followed by a steer back to REST.
#
# The two bodies do NOT mean the same thing, and an earlier version of this
# matcher treated them as if they did (Copilot review on PR #5509). The REST
# body refuses GitHub for the session as a whole. The GraphQL body refuses one
# query shape and says in the same breath that REST is still served, so on its
# own it is not evidence that gh is unusable. Because this classifier also runs
# on individual operation failures, the broad reading let one refused GraphQL
# query suppress retries and declare the whole transport dead while other gh
# calls still worked.
#
# So the global verdict requires the global wording. Anything narrower is
# matched by _SESSION_POLICY_REFUSAL below and only counts as evidence once
# BOTH transports have been observed failing, which only the auth preflight
# can establish.
#
# This taxonomy was already measured and written down before this classifier
# existed: ADR-100 ("Retire PR size ceilings"), the "Two different 403s"
# paragraph, records that the GraphQL body is a query allowlist naming a
# working alternative while the REST body is the account-level denial that
# closes it. Read that before widening this pattern again.
_TRANSPORT_BLOCKED_SIGNATURE = re.compile(
    r"github access is not enabled for this session",
    re.IGNORECASE,
)

# Any session-policy refusal, query-scoped ones included. Never sufficient on
# its own: :func:`check_gh_auth` pairs it with the fact that REST and GraphQL
# both failed before returning TRANSPORT_BLOCKED.
_SESSION_POLICY_REFUSAL = re.compile(
    r"not enabled for this session"
    r"|docs\.anthropic\.com/en/docs/claude-code/github-actions",
    re.IGNORECASE,
)


def sanitize_failure_detail(text: object, limit: int = 200) -> str:
    """Redact tokens and collapse whitespace so detail is envelope/log safe.

    Collapsing whitespace also strips CR/LF, which is the CWE-117 log-forging
    defense ``log_safety.safe_log_str`` provides; this helper additionally
    redacts credentials and bounds the length, so remote text (a gh stderr
    body, a GraphQL error) is safe to place in an error envelope.

    Was ``_sanitize_auth_detail``. Renamed and made public in issue #4951 so
    the PR merge-state reader and the close verifier sanitize probe details
    the same way instead of each growing a copy.
    """
    redacted = _TOKEN_REDACTION_PATTERN.sub("[REDACTED]", str(text) if text else "")
    redacted = " ".join(redacted.split())
    if len(redacted) > limit:
        redacted = redacted[:limit] + "..."
    return redacted


def classify_gh_failure_text(text: str) -> GhAuthStatus:
    """Map gh failure output to the condition that produced it.

    Rate-limit wording wins over the transient signature because a quota
    refusal is often delivered as ``HTTP 403 ... API rate limit exceeded`` and
    the 403 alone would otherwise read as a permission denial.

    A sandbox refusal is checked after the quota buckets and before the
    transient signature: it is neither, and it must not reach the
    ``INVALID_CREDENTIALS`` fallback, whose remedy tells the operator to
    re-authenticate a token that is not the problem.
    """
    haystack = text or ""
    if _SECONDARY_RATE_LIMIT_SIGNATURE.search(haystack):
        return GhAuthStatus.SECONDARY_RATE_LIMITED
    if _RATE_LIMIT_SIGNATURE.search(haystack):
        remaining = _RATE_LIMIT_REMAINING_HEADER.search(haystack)
        if remaining is not None and int(remaining.group(1)) > 0:
            return GhAuthStatus.SECONDARY_RATE_LIMITED
        return GhAuthStatus.RATE_LIMITED
    if _TRANSPORT_BLOCKED_SIGNATURE.search(haystack):
        return GhAuthStatus.TRANSPORT_BLOCKED
    if _TRANSIENT_SIGNATURE.search(haystack):
        return GhAuthStatus.TRANSIENT_ERROR
    return GhAuthStatus.INVALID_CREDENTIALS


def is_rate_limit_refusal(text: str) -> bool:
    """True when gh failure text is a primary or secondary rate-limit refusal.

    GraphQL and REST carry separate quotas, so a caller that holds a REST path
    for the same data can use this to decide when to switch transports (issue
    #6391). Only rate-limit wording qualifies: a permission 403 or a 5xx does
    not, because REST would be refused or flaky for the same reason.
    """
    return classify_gh_failure_text(text) in _RETRYABLE_REFUSAL_STATUSES


def classify_gh_failure_response(
    text: str,
    headers: Mapping[str, str] | None = None,
) -> GhAuthStatus:
    """Classify a failed GitHub response from its own headers.

    ``gh api rate_limit`` is exempt from the limiter it reports, so it cannot
    prove a 403 is not throttling. The failed response's ``x-ratelimit-*``
    headers are the local evidence: remaining zero means primary exhaustion;
    remaining above zero with rate-limit wording means a secondary limiter.
    """
    status = classify_gh_failure_text(text)
    if status is not GhAuthStatus.RATE_LIMITED:
        return status

    normalized = {key.lower(): value for key, value in (headers or {}).items()}
    remaining = normalized.get("x-ratelimit-remaining")
    if remaining is None:
        return status
    try:
        remaining_count = int(remaining.strip())
    except ValueError:
        return status
    if remaining_count > 0:
        return GhAuthStatus.SECONDARY_RATE_LIMITED
    return GhAuthStatus.RATE_LIMITED


def _run_gh(args: list[str], timeout: int = 10) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["gh", *args],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def _classify_viewer_probe_timeout() -> GhAuthResult:
    """Separate a local ``gh`` credential hang from an unknown timeout.

    ``gh auth token`` reads the local credential store and makes no network
    call, so a second timeout there cannot be a GitHub outage (issue #7886).
    Any answer, including "no token", leaves the cause unknown. Its stdout is
    the token: never log it or put it in the detail.

    Returns:
        ``CREDENTIAL_HANG`` when the lookup hangs too, ``MISSING_GH`` when ``gh``
        is gone, else ``PROBE_TIMEOUT``.
    """
    detail = "GraphQL viewer probe timed out"
    try:
        result = _run_gh(["auth", "token"])
    except FileNotFoundError:
        return GhAuthResult(GhAuthStatus.MISSING_GH)
    except subprocess.TimeoutExpired:
        logger.debug("gh auth token timed out")
        return GhAuthResult(
            GhAuthStatus.CREDENTIAL_HANG, f"{detail}; local gh auth token timed out"
        )
    if result.returncode != 0:
        detail = f"{detail}; local gh auth token returned no token"
    return GhAuthResult(GhAuthStatus.PROBE_TIMEOUT, detail)


def _with_rest_evidence(rest_text: str, result: GhAuthResult) -> GhAuthResult:
    """Add what ``gh auth status`` said to a timed-out probe's detail.

    REST's answer is evidence, not a verdict: it cannot rule a credential fault
    in or out for a probe that got no answer (issue #7886).

    Returns:
        *result* with the REST text in its detail, or *result* itself when the
        probe answered or REST said nothing.
    """
    if result.status not in _TIMED_OUT_STATUSES or not rest_text.strip():
        return result
    evidence = sanitize_failure_detail(rest_text)
    return GhAuthResult(result.status, f"{result.detail}; gh auth status said: {evidence}")


def _graphql_viewer_probe() -> GhAuthResult:
    """Confirm auth over the GraphQL transport (issue #3139).

    ``gh auth status`` uses the REST transport, which can return a transient
    5xx or a quota refusal while the same token authenticates GraphQL and git.
    When REST status is inconclusive, probe ``gh api graphql`` for the viewer: a
    clean success means the token is valid and only REST was degraded.
    """
    try:
        result = _run_gh(["api", "graphql", "-f", "query=query { viewer { login } }"])
    except FileNotFoundError:
        logger.debug("GitHub CLI (gh) not found on PATH")
        return GhAuthResult(GhAuthStatus.MISSING_GH)
    except subprocess.TimeoutExpired:
        logger.debug("gh api graphql viewer probe timed out")
        return _classify_viewer_probe_timeout()

    if result.returncode == 0:
        return GhAuthResult(GhAuthStatus.AUTHENTICATED)

    combined = f"{result.stdout}\n{result.stderr}"
    return GhAuthResult(classify_gh_failure_text(combined), sanitize_failure_detail(combined))


def _rest_credential_probe() -> GhAuthResult:
    """Ask REST whether the credential itself works, via ``gh api user``.

    ``gh auth status`` is not that question. It renders any failure of its own
    call as "The token in GH_TOKEN is invalid", so a proxy that refuses one
    endpoint by policy reads as a bad token. Measured on gh 2.98.0 in a Claude
    Code remote session on 2026-09-03: ``gh auth status`` reported the token
    invalid while ``gh api user`` returned the real account, and the same
    session refused ``gh api repos/{owner}/{repo}`` and every GraphQL query.

    ``/user`` is authenticated and repository-independent, so a success proves
    the credential and a 401 disproves it. It is reached only when the GraphQL
    confirmation was refused by session policy and so tested nothing.
    """
    try:
        result = _run_gh(["api", "user"])
    except FileNotFoundError:
        logger.debug("GitHub CLI (gh) not found on PATH")
        return GhAuthResult(GhAuthStatus.MISSING_GH)
    except subprocess.TimeoutExpired:
        logger.debug("gh api user credential probe timed out")
        return GhAuthResult(GhAuthStatus.TRANSIENT_ERROR, "REST credential probe timed out")

    if result.returncode == 0:
        return GhAuthResult(GhAuthStatus.AUTHENTICATED)

    combined = f"{result.stdout}\n{result.stderr}"
    return GhAuthResult(classify_gh_failure_text(combined), sanitize_failure_detail(combined))


def _repository_rest_probe() -> GhAuthResult:
    """Ask REST whether a repository-scoped call is served (issue #5693).

    ``gh api user`` is account-scoped, so it cannot tell a session that refuses
    only GraphQL from one that refuses repository calls as well. ``gh`` expands
    ``{owner}`` and ``{repo}`` from the current checkout. Reached only after
    the credential probe succeeded and GraphQL was refused by policy, so the
    extra call lands on an already-failing path.
    """
    try:
        result = _run_gh(["api", "repos/{owner}/{repo}"])
    except FileNotFoundError:
        logger.debug("GitHub CLI (gh) not found on PATH")
        return GhAuthResult(GhAuthStatus.MISSING_GH)
    except subprocess.TimeoutExpired:
        logger.debug("gh api repository probe timed out")
        return GhAuthResult(GhAuthStatus.TRANSIENT_ERROR, "Repository REST probe timed out")

    if result.returncode == 0:
        return GhAuthResult(GhAuthStatus.AUTHENTICATED)

    combined = f"{result.stdout}\n{result.stderr}"
    return GhAuthResult(classify_gh_failure_text(combined), sanitize_failure_detail(combined))


def _is_session_wide_refusal(rest_text: str, graphql_text: str) -> bool:
    """Return True when the pair of failures proves the session is refused.

    "Both probes failed" is not that proof, and an earlier version of this
    logic accepted it (Copilot review on PR #5509). A transient REST 503
    alongside a query-scoped GraphQL refusal satisfies "either transport
    mentions a policy refusal", so it was promoted to TRANSPORT_BLOCKED and
    suppressed the REST retry ladder even though REST would have recovered.

    Two shapes qualify:

    1. REST returns the account-level denial. That closes the session on its
       own, whatever GraphQL said.
    2. Both transports report a policy refusal. Neither body alone proves more
       than its own scope; together they leave no transport unrefused.

    ADR-100's "Two different 403s" paragraph is the measurement behind the
    distinction between the two bodies.
    """
    if _TRANSPORT_BLOCKED_SIGNATURE.search(rest_text):
        return True
    return bool(
        _SESSION_POLICY_REFUSAL.search(rest_text) and _SESSION_POLICY_REFUSAL.search(graphql_text)
    )


def _resolve_policy_refused_probe(rest_text: str, probe: GhAuthResult) -> GhAuthResult:
    """Decide the verdict when GraphQL refused the query by policy.

    Extracted from :func:`check_gh_auth` so that function stays inside the
    repository's complexity ceiling; the branches and their order are
    unchanged, and the classification tests cover this path through the
    caller exactly as before.

    A policy refusal on GraphQL is evidence about the policy and none at all
    about the credential, so the confirmation ``check_gh_auth`` exists to make
    did not happen. ``INVALID_CREDENTIALS`` here is only
    :func:`classify_gh_failure_text`'s unrecognized-text fallback, and
    returning it reports REST's unconfirmed verdict as if it had been
    confirmed, which is the #3139 and #4344 shape.
    """
    if not (
        probe.status is GhAuthStatus.INVALID_CREDENTIALS
        and _SESSION_POLICY_REFUSAL.search(probe.detail)
    ):
        return probe

    # A REST failure that classifies as anything but the fallback said
    # something real. A 5xx is still retryable and a quota window still has
    # a reset, so neither is overwritten (Copilot review on PR #5509).
    rest_status = classify_gh_failure_text(rest_text)
    if rest_status is not GhAuthStatus.INVALID_CREDENTIALS:
        return GhAuthResult(rest_status, sanitize_failure_detail(rest_text))

    # Both narrators are unreliable here, so ask the one question that has
    # a decisive answer: does the credential authenticate at all?
    #
    # A credential that works, with `gh auth status` failed and GraphQL
    # refused by policy, is not "authenticated" for any caller's purpose:
    # every `gh pr` and `gh issue` command goes through GraphQL. Returning
    # AUTHENTICATED here would report success for a session that cannot
    # read a PR, and assert_gh_authenticated would pass on it.
    #
    # `/user` is account-scoped, so its success says nothing about repository
    # REST, which one observed session refused separately. A repository-scoped
    # call separates the two sessions it could be (issue #5693, Copilot review
    # on PR #5509).
    confirmation = _rest_credential_probe()
    if not confirmation.is_authenticated:
        return confirmation
    return _classify_credentialed_graphql_refusal(probe)


def _classify_credentialed_graphql_refusal(probe: GhAuthResult) -> GhAuthResult:
    """Split a valid credential plus refused GraphQL by repository REST.

    Repository REST served means GraphQL alone is refused, which is
    ``GRAPHQL_BLOCKED``: REST-only callers can still work. Anything else keeps
    the prior verdict, ``TRANSPORT_BLOCKED``: a refusal, a timeout, or an
    unanswerable probe (such as no inferable repository) is not evidence that
    repository REST works, and the conservative reading routes callers away
    from ``gh`` exactly as before this probe existed.
    """
    if _repository_rest_probe().is_authenticated:
        return GhAuthResult(GhAuthStatus.GRAPHQL_BLOCKED, probe.detail)
    return GhAuthResult(GhAuthStatus.TRANSPORT_BLOCKED, probe.detail)


def check_gh_auth() -> GhAuthResult:
    """Classify GitHub CLI auth across the REST and GraphQL transports.

    ``gh auth status`` (REST) can misreport a transient 5xx or an exhausted
    quota as an invalid token, which sent operators to ``gh auth login`` for a
    GitHub outage (issue #3139) and blocked the pr-autofix gates during a
    GraphQL quota window (issue #4344). When REST status is nonzero but ``gh``
    is installed, confirm the real state via a GraphQL viewer probe before
    declaring an auth failure.

    Returns:
        A :class:`GhAuthResult`. ``MISSING_GH``, ``INVALID_CREDENTIALS``, and
        ``CREDENTIAL_HANG`` map to auth exit 4; ``TRANSPORT_BLOCKED`` and
        ``GRAPHQL_BLOCKED`` map to config exit 2; every other non-authenticated
        status maps to external exit 3.
    """
    # Empty when REST said nothing at all, which is the timeout case below.
    # Every branch after this point reads it, so it has to exist either way.
    rest_text = ""
    try:
        result = _run_gh(["auth", "status"])
    except FileNotFoundError:
        logger.debug("GitHub CLI (gh) not found on PATH")
        return GhAuthResult(GhAuthStatus.MISSING_GH)
    except subprocess.TimeoutExpired:
        logger.debug("gh auth status timed out")
        # A REST status timeout is not proof of an invalid token, and it is not
        # proof of anything else either. Fall through with empty REST text so
        # the confirmation below still runs: returning the GraphQL probe
        # directly here skipped it, so a timeout paired with a query-scoped
        # policy refusal exited 4 recommending `gh auth login` on no credential
        # evidence at all (Copilot review on PR #5509).
        pass
    else:
        if result.returncode == 0:
            return GhAuthResult(GhAuthStatus.AUTHENTICATED)
        # REST status failed. Do not trust its verdict (it may relabel a 5xx or
        # a quota refusal as an invalid token); confirm over GraphQL below.
        rest_text = f"{result.stdout}\n{result.stderr}"

    probe = _graphql_viewer_probe()
    if probe.status is GhAuthStatus.MISSING_GH:
        return probe

    # A quota verdict clears on its own and outranks every verdict below it.
    # Checked before the account-level denial so a throttled session is not
    # relabelled as a refused one.
    if probe.status in _RETRYABLE_REFUSAL_STATUSES:
        return probe

    # The account-level denial closes the session whatever GraphQL managed, so
    # it has to be read before a successful probe can return. A viewer query is
    # not repository-scoped and can succeed against a session that denies every
    # repository call, and returning AUTHENTICATED there selects gh for a
    # workflow whose next call is a 403. This is the "the account-level wording
    # stands alone" rule; without it that rule held only when GraphQL also
    # failed (Copilot review on PR #5509).
    if _TRANSPORT_BLOCKED_SIGNATURE.search(rest_text):
        return GhAuthResult(GhAuthStatus.TRANSPORT_BLOCKED, sanitize_failure_detail(rest_text))

    if probe.is_authenticated:
        return probe

    # Both transports failed. That is the only evidence that proves a refusal
    # is session-wide rather than scoped to one query shape, so a policy
    # refusal seen on either transport is promoted to TRANSPORT_BLOCKED only
    # here (Copilot review on PR #5509).
    if probe.status is not GhAuthStatus.TRANSPORT_BLOCKED and _is_session_wide_refusal(
        rest_text, probe.detail
    ):
        return GhAuthResult(GhAuthStatus.TRANSPORT_BLOCKED, probe.detail)

    return _with_rest_evidence(rest_text, _resolve_policy_refused_probe(rest_text, probe))


def is_gh_authenticated() -> bool:
    """Return True if the GitHub token authenticates on any supported transport.

    Thin boolean wrapper over :func:`check_gh_auth` for callers that only need a
    gate. A transient REST failure (for example a 5xx "Unicorn" page) no longer
    reads as unauthenticated when the same token still works over GraphQL
    (issue #3139).
    """
    return check_gh_auth().is_authenticated


def _rate_limit_resources() -> dict:
    """Best-effort ``gh api rate_limit`` resources map, or ``{}``.

    ``gh api rate_limit`` is exempt from the quota it reports, so it keeps
    answering during a refusal. Never raises: every caller only enriches or
    shortens a diagnostic with it.
    """
    try:
        result = _run_gh(["api", "rate_limit"])
    except (OSError, subprocess.SubprocessError):
        return {}
    if result.returncode != 0:
        return {}
    try:
        return (json.loads(result.stdout) or {}).get("resources") or {}
    except json.JSONDecodeError:
        return {}


def drained_rate_limit_buckets() -> list[str]:
    """Names of buckets the exempt payload reports at zero remaining.

    Issue #4326 measured two different conditions behind the same "API rate
    limit exceeded" wording. The velocity refusal leaves every bucket healthy
    and clears in about a minute, so retrying wins. Genuine exhaustion shows in
    the payload (``core 4950/5000, graphql 0/5000, reset 34m``) and no bounded
    retry can outlast it, so retrying only burns requests. This separates them.

    An empty list means "no drained bucket observed", which includes the case
    where the payload could not be read: without evidence of exhaustion the
    caller should retry rather than fail early.
    """
    resources = _rate_limit_resources()
    drained = []
    for name, bucket in resources.items():
        if isinstance(bucket, dict) and bucket.get("remaining") == 0:
            drained.append(name)
    return sorted(drained)


def _rate_limit_reset_hint() -> str:
    """Bucket and reset evidence for a quota refusal, or ``""``."""
    resources = _rate_limit_resources()
    parts = []
    for name in ("core", "graphql"):
        bucket = resources.get(name) or {}
        if "remaining" not in bucket:
            continue
        reset = bucket.get("reset")
        reset_text = (
            datetime.fromtimestamp(reset, tz=timezone.utc).isoformat()
            if isinstance(reset, int)
            else "unknown"
        )
        parts.append(f"{name} {bucket['remaining']}/{bucket.get('limit', '?')} reset {reset_text}")
    return "; ".join(parts)


_RATE_LIMIT_REMEDY = {
    GhAuthStatus.RATE_LIMITED: (
        "GitHub refused the request for exceeding an API rate limit. This is not "
        "an authentication failure; the token is valid. Wait for the bucket reset "
        "and retry."
    ),
    GhAuthStatus.SECONDARY_RATE_LIMITED: (
        "GitHub applied a secondary rate limit. This is not an authentication "
        "failure; the token is valid. Back off for about a minute and retry."
    ),
}


_MISSING_OR_INVALID_MESSAGE = (
    "GitHub CLI (gh) is not installed or not authenticated. Run 'gh auth login' first."
)

# Named remedy for a session-wide refusal. Says what is actually wrong, what
# will not fix it, and which transport still works, because the agent reading
# this decides its next call from this string alone.
# Deliberately says repairing the credential cannot clear this, not that the
# credential is sound. Both can be true at once: an org-level denial and an
# expired token produce a REST session refusal beside a GraphQL 401, and the
# denial still dominates because no token clears it. Claiming the credential is
# fine would be false in exactly that pair (Copilot review on PR #5509).
_TRANSPORT_BLOCKED_MESSAGE = (
    "This session's environment refuses GitHub for the gh CLI, so its "
    "repository and pull-request calls fail with HTTP 403 regardless of the "
    "token. An account-scoped endpoint such as `gh api user` can still "
    "answer, and that does not make the session usable. Repairing the "
    "credential cannot clear it: 'gh auth login' and retrying are both the "
    "wrong remedy, whatever else is also wrong. Use the "
    "GitHub MCP operations for this work (spelled mcp__github__* in Claude "
    "Code, github/* in Copilot CLI), or run it where gh has "
    "direct GitHub access, such as CI. MCP is the supported path here: the "
    "proxy's request to connect the Claude GitHub App is optional, and an "
    "organization may decline it."
)


# Names the transport that works. GitHub's own refusal body says the same
# thing ("Use REST via `gh api repos/{owner}/{repo}/...` instead"), which the
# TRANSPORT_BLOCKED message above contradicts for this session shape. It does
# not claim every REST call works, only that a repository-scoped one did.
_GRAPHQL_BLOCKED_MESSAGE = (
    "This session's environment refuses GraphQL for the gh CLI, but a "
    "repository REST call was served, so the credential is sound. `gh pr` and "
    "`gh issue` use GraphQL and will fail. Use REST instead, through `gh api "
    "repos/{owner}/{repo}/...`, or use the GitHub MCP operations (spelled "
    "mcp__github__* in Claude Code, github/* in Copilot CLI). 'gh auth login' "
    "and retrying are both the wrong remedy."
)


_CREDENTIAL_HANG_MESSAGE = (
    "The local gh credential lookup hung. `gh auth token` makes no network call "
    "and still timed out, so this points to a local credential fault that a "
    "GitHub outage cannot explain. A retry will probably hang too. Look for a stuck `gh auth "
    "login` or `gh auth git-credential` process, check that the OS credential "
    "store is unlocked and responding, then confirm with `gh auth status`."
)

_PROBE_TIMEOUT_MESSAGE = (
    "The GitHub auth probe timed out, so the cause is unknown: this check cannot "
    "tell a GitHub or network outage from a local gh or credential fault. Retry "
    "once. If it times out again, check `gh auth status` and "
    "https://www.githubstatus.com."
)


# Message, exit code, and error type for each status with a fixed remedy.
# The session refusals exit 2 (config), not 3 (external): 3 invites the caller's
# retry ladder, and no number of retries makes a refused session succeed. The
# local hang exits 4 (auth) because the operator must clear it.
_FIXED_REMEDIES = {
    GhAuthStatus.TRANSPORT_BLOCKED: (_TRANSPORT_BLOCKED_MESSAGE, 2, "ApiError"),
    GhAuthStatus.GRAPHQL_BLOCKED: (_GRAPHQL_BLOCKED_MESSAGE, 2, "ApiError"),
    GhAuthStatus.CREDENTIAL_HANG: (_CREDENTIAL_HANG_MESSAGE, 4, "AuthError"),
    GhAuthStatus.PROBE_TIMEOUT: (_PROBE_TIMEOUT_MESSAGE, 3, "ApiError"),
}


def describe_gh_auth_failure(result: GhAuthResult) -> tuple[str, int, str]:
    """Message, ADR-035 exit code, and error type for a non-authenticated result.

    Single source of the auth-failure vocabulary. :func:`assert_gh_authenticated`
    prints it as plain text and exits; envelope-emitting skill scripts feed it to
    ``write_skill_error``. Before issue #4344 those scripts called
    :func:`is_gh_authenticated` and hardcoded the "run gh auth login" message, so
    a quota refusal reported as ``AuthError`` exit 4, which is the misdiagnosis
    this module exists to remove.

    Args:
        result: A non-authenticated :class:`GhAuthResult`.

    Returns:
        ``(message, exit_code, error_type)``. Missing ``gh``, confirmed
        invalid credentials, and a local credential hang map to exit 4 /
        ``AuthError``; quota refusals, transport failures, and unexplained probe
        timeouts map to exit 3 / ``ApiError`` (the envelope vocabulary
        in ADR-056 has no rate-limit member). A session-wide refusal, or a
        GraphQL-only refusal, maps to exit 2 / ``ApiError``: it is an
        environment configuration fault, and exit 3 would advertise it as
        worth retrying.
    """
    if result.status in _AUTH_FAILURE_STATUSES:
        return _MISSING_OR_INVALID_MESSAGE, 4, "AuthError"

    detail = f" ({result.detail})" if result.detail else ""
    fixed = _FIXED_REMEDIES.get(result.status)
    if fixed is not None:
        message, exit_code, error_type = fixed
        return f"{message}{detail}", exit_code, error_type

    remedy = _RATE_LIMIT_REMEDY.get(result.status)
    if remedy is None:
        return (
            "GitHub API is temporarily unavailable (transport error); this is "
            f"not an authentication failure. Retry shortly.{detail}",
            3,
            "ApiError",
        )
    reset_hint = _rate_limit_reset_hint()
    evidence = f" Buckets: {reset_hint}." if reset_hint else ""
    return f"{remedy}{detail}{evidence}", 3, "ApiError"


def assert_gh_authenticated(*, rest_only: bool = False) -> None:
    """Ensure GitHub CLI can authenticate. Raises SystemExit if not.

    Quota refusals, transient transport failures (5xx), and unexplained probe
    timeouts exit 3 (external) and name the observed condition without leaking
    credentials; missing ``gh``, confirmed invalid credentials, and a local
    credential hang (issue #7886) exit 4 (auth); a session
    whose environment refuses GitHub outright exits 2 (config) and names the
    MCP transport that still works. See :func:`check_gh_auth`, issue #3139,
    and issue #4344.

    Args:
        rest_only: Pass ``True`` from a script that reaches GitHub only through
            ``gh api`` REST calls. A ``GRAPHQL_BLOCKED`` session then passes,
            because repository REST was measured as served (issue #5693). Every
            other refusal still exits, and callers that use GraphQL must leave
            this ``False``.
    """
    result = check_gh_auth()
    if result.status is GhAuthStatus.AUTHENTICATED:
        return
    if rest_only and result.status is GhAuthStatus.GRAPHQL_BLOCKED:
        return
    message, code, _ = describe_gh_auth_failure(result)
    error_and_exit(message, code)


# ---------------------------------------------------------------------------
# API helpers
# ---------------------------------------------------------------------------

REST_PAGE_PACE_SECONDS = 3.0
REST_REFUSAL_BACKOFF_SECONDS = (300.0, 600.0)
_RETRYABLE_REST_HTTP_PATTERN = re.compile(r"\(?\bHTTP\s+(429|500|502|503|504)\b", re.IGNORECASE)
_RETRYABLE_REST_REFUSALS = frozenset(
    {GhAuthStatus.RATE_LIMITED, GhAuthStatus.SECONDARY_RATE_LIMITED}
)


def _is_retryable_rest_api_error(error_text: str) -> bool:
    """Return True when a REST page failure should be retried."""
    if _RETRYABLE_REST_HTTP_PATTERN.search(error_text):
        return True
    return classify_gh_failure_text(error_text) in _RETRYABLE_REST_REFUSALS


def _run_gh_api_page(url: str) -> subprocess.CompletedProcess[str]:
    attempts = len(REST_REFUSAL_BACKOFF_SECONDS) + 1
    for attempt in range(attempts):
        result = subprocess.run(
            ["gh", "api", url],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        if result.returncode == 0:
            return result

        error_text = result.stderr.strip() or result.stdout.strip()
        if attempt >= len(REST_REFUSAL_BACKOFF_SECONDS) or not _is_retryable_rest_api_error(
            error_text
        ):
            return result

        delay = REST_REFUSAL_BACKOFF_SECONDS[attempt]
        warnings.warn(
            "GitHub REST page request refused. "
            f"Retrying in {delay:.0f}s: {safe_log_str(error_text)}",
            stacklevel=2,
        )
        time.sleep(delay)

    raise RuntimeError("unreachable REST pagination retry loop")


def gh_api_get(endpoint: str, timeout: int = 30) -> tuple[object, str]:
    """GET one GitHub REST endpoint. Return (payload, error); payload None on error.

    Shared single-page read for skill scripts. Unlike ``gh_api_paginated`` this
    never exits, so read-only scripts can distinguish a 404 (a missing object)
    from a transport or permission failure.
    """
    try:
        result = subprocess.run(
            ["gh", "api", endpoint],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return None, f"gh api GET timed out after {timeout}s"
    except OSError as exc:
        return None, f"gh api GET could not start: {exc}"
    if result.returncode != 0:
        detail = (
            result.stderr.strip()
            or result.stdout.strip()
            or "gh api GET failed with no stderr or stdout output"
        )
        return None, detail
    try:
        return json.loads(result.stdout), ""
    except json.JSONDecodeError as exc:
        return None, f"Failed to decode response for {endpoint}: {exc}"


def gh_api_paginated(endpoint: str, page_size: int = 100) -> list[dict]:
    """Fetch all pages from a GitHub REST API endpoint.

    Args:
        endpoint: API path (e.g. "repos/owner/repo/pulls/1/comments").
        page_size: Items per page (1-100, default 100).

    Returns:
        Combined list of items across all pages.

    Exits 3 through ``error_and_exit`` when any page fails or returns invalid
    JSON. A partial list is never returned as if it were complete
    (``lossless-queue-reads.md``).
    """
    all_items: list[dict] = []
    page = 1

    while True:
        separator = "&" if "?" in endpoint else "?"
        url = f"{endpoint}{separator}per_page={page_size}&page={page}"

        result = _run_gh_api_page(url)

        if result.returncode != 0:
            error_and_exit(
                f"GitHub API request failed for endpoint '{endpoint}' "
                f"(page {page}, {len(all_items)} items read): {result.stderr}",
                3,
            )

        try:
            items = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            error_and_exit(
                f"Invalid JSON from endpoint '{endpoint}' "
                f"(page {page}, {len(all_items)} items read): {exc}",
                3,
            )
        if not items:
            break

        all_items.extend(items)
        if len(items) < page_size:
            break

        time.sleep(REST_PAGE_PACE_SECONDS)
        page += 1

    return all_items


# Bounded retry policy for transient GraphQL transport failures (issue #2631).
# release-it.md: integration points are suspect; retry only transient (5xx/429)
# failures, bounded, with exponential backoff. Permanent errors fail fast.
_GRAPHQL_MAX_ATTEMPTS = 3
_GRAPHQL_BACKOFF_BASE_SECONDS = 2.0
_TRANSIENT_HTTP_PATTERN = re.compile(r"\(?\bHTTP\s+(429|500|502|503|504)\b")

# Ceiling for the jittered wait before retrying a refusal, per attempt. Sized to
# the recovery measured on issue #4326, where "the next call of the same shape
# succeeded about a minute later". The 5xx ladder (1s then 2s) is wrong for this
# condition: full-jitter over it spends 1.5s on average and 3s at worst, so the
# three attempts land inside the same refusal window and the retry burns two
# extra requests for the same failure. Full jitter is kept, so the expected
# total is about 22s and the worst case 45s.
REFUSAL_BACKOFF_SECONDS = (15.0, 30.0)

# Quota and secondary-limit refusals clear on their own, so a bounded retry
# recovers them (issue #4326). 5xx and 429 keep their existing coverage through
# _TRANSIENT_HTTP_PATTERN; nothing else becomes retryable here.
#
# check_gh_auth reads the same set for a different question: a quota verdict
# must survive promotion to TRANSPORT_BLOCKED, because quota has a reset and a
# refused session does not. Both call sites want "this clears on its own", so
# they share one definition. A second copy was added next to check_gh_auth and
# was silently overwritten by this one at import; the values matched, so
# nothing broke, and an edit to either would have moved both behaviors at once
# (Copilot review on PR #5509).
_RETRYABLE_REFUSAL_STATUSES = frozenset(
    {GhAuthStatus.RATE_LIMITED, GhAuthStatus.SECONDARY_RATE_LIMITED}
)


def _is_transient_graphql_error(error_msg: str) -> bool:
    """Return True when the gh error text indicates a retryable upstream status.

    Transient = HTTP 429 or 5xx (500/502/503/504), plus any refusal whose body
    carries rate-limit wording. GitHub still delivers quota and secondary-limit
    refusals as HTTP 403, and as a code-less GraphQL message ("GraphQL: API rate
    limit already exceeded for user ID ..."); both cleared on their own within
    about a minute in the measurements on issue #4326, so both are retryable.

    Matching a bare 403 would be wrong: a genuine permission denial is also 403.
    The rate-limit wording is what separates the two, so it is required.

    Client errors without that wording, and GraphQL-level errors, stay permanent.
    """
    if _TRANSIENT_HTTP_PATTERN.search(error_msg) is not None:
        return True
    return classify_gh_failure_text(error_msg) in _RETRYABLE_REFUSAL_STATUSES


def _graphql_retry_ceiling(error_text: str, attempt: int) -> float | None:
    """Jitter ceiling for the next retry, or ``None`` when retry cannot help.

    A 5xx or 429 keeps the original exponential ladder. A rate-limit refusal
    gets the longer ladder sized to its measured recovery, unless the exempt
    ``rate_limit`` payload shows the bucket actually drained, in which case the
    reset is bucket-scale (34 minutes in the issue #4326 measurement) and no
    bounded retry reaches it.
    """
    if classify_gh_failure_text(error_text) not in _RETRYABLE_REFUSAL_STATUSES:
        return _GRAPHQL_BACKOFF_BASE_SECONDS ** (attempt - 1)
    if drained_rate_limit_buckets():
        return None
    return REFUSAL_BACKOFF_SECONDS[min(attempt, len(REFUSAL_BACKOFF_SECONDS)) - 1]


_RETRY_AFTER_PATTERN = re.compile(r"\bRetry-After:\s*(\d+)", re.IGNORECASE)


def _retry_after_delay(error_text: str, backoff: float) -> float:
    """Return Retry-After delay if present in error text, else jittered backoff.

    GitHub may include ``Retry-After: <seconds>`` in gh error text for HTTP 429
    responses. Honouring it avoids hammering the rate limit.
    Falls back to full-jitter exponential backoff (``random.uniform(0, backoff)``)
    to prevent synchronized retry storms (release-it.md: exponential backoff with
    jitter).
    """
    match = _RETRY_AFTER_PATTERN.search(error_text)
    if match:
        return float(match.group(1))
    return random.uniform(0, backoff)


def _build_gh_graphql_args(query: str, variables: dict) -> list[str]:
    """Assemble the ``gh api graphql`` argv with typed variable flags."""
    gh_args = ["gh", "api", "graphql", "-f", f"query={query}"]
    for key, value in variables.items():
        if isinstance(value, (int, bool)):
            gh_args.extend(["-F", f"{key}={value}"])
        else:
            gh_args.extend(["-f", f"{key}={value}"])
    return gh_args


def _extract_graphql_error(result: subprocess.CompletedProcess[str]) -> str:
    """Pull a human-readable error message out of a failed gh invocation."""
    error_msg = result.stderr.strip() or result.stdout.strip()
    msg_match = re.search(r'"message"\s*:\s*"([^"]+)"', error_msg)
    if msg_match:
        return str(msg_match.group(1))
    return error_msg


def _parse_graphql_response(stdout: str) -> dict:
    """Parse a successful gh stdout into the GraphQL ``data`` payload.

    Raises RuntimeError on unparseable output, unexpected shapes, or
    GraphQL-level errors; all are permanent (not retried by the caller).

    Shape validation (issue #4951, PR #5011): decoded JSON that is not a dict,
    or an ``errors`` list whose items are not dicts, would raise
    ``AttributeError`` on the ``.get()`` calls below.  That uncaught exception
    exits 1 (Python default), which ADR-035 reserves for verified logic
    failures.  Catching the shapes here and raising ``RuntimeError`` lets the
    caller map them to exit 3 (external/malformed).
    """
    try:
        parsed = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Failed to parse GraphQL response: {stdout}") from exc

    if not isinstance(parsed, dict):
        raise RuntimeError(f"GraphQL response is not a JSON object: {type(parsed).__name__}")

    errors = parsed.get("errors")
    if errors:
        if not isinstance(errors, list):
            raise RuntimeError(f"GraphQL 'errors' field is not a list: {type(errors).__name__}")
        messages: list[str] = []
        for entry in errors:
            if isinstance(entry, dict):
                messages.append(entry.get("message", str(entry)))
            else:
                messages.append(str(entry))
        raise RuntimeError(f"GraphQL errors: {'; '.join(messages)}")

    data: dict = parsed.get("data", {})
    return data


def gh_graphql(query: str, variables: dict | None = None) -> dict:
    """Execute a GitHub GraphQL query or mutation with bounded retry.

    Uses GraphQL variables for safe parameterization (ADR-015 compliant).
    Transient upstream failures (HTTP 429/5xx) are retried with exponential
    backoff up to ``_GRAPHQL_MAX_ATTEMPTS`` (issue #2631, release-it.md). A
    persistent transient failure, or any permanent error, still raises.

    Args:
        query: The GraphQL query string.
        variables: Dict of variables. Strings use -f, ints/bools use -F.

    Returns:
        The 'data' portion of the GraphQL response.

    Raises:
        RuntimeError: On GraphQL transport or response errors.
    """
    if variables is None:
        variables = {}

    gh_args = _build_gh_graphql_args(query, variables)

    for attempt in range(1, _GRAPHQL_MAX_ATTEMPTS + 1):
        result = subprocess.run(
            gh_args,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )

        if result.returncode == 0:
            return _parse_graphql_response(result.stdout)

        # Check transient status against raw output BEFORE extraction (issue #2631).
        # _extract_graphql_error may strip HTTP status from messages like
        # '{"message": "..."} (HTTP 504)', so transient detection must use raw text.
        raw_error = result.stderr.strip() or result.stdout.strip()
        error_msg = _extract_graphql_error(result)
        is_last = attempt == _GRAPHQL_MAX_ATTEMPTS
        if not is_last and _is_transient_graphql_error(raw_error):
            backoff = _graphql_retry_ceiling(raw_error, attempt)
            if backoff is None:
                drained = ", ".join(drained_rate_limit_buckets())
                raise RuntimeError(
                    f"GraphQL request failed: {error_msg} "
                    f"(bucket exhausted: {drained}; retry cannot outlast the reset)"
                )
            delay = _retry_after_delay(raw_error, backoff)
            logger.warning(
                "Transient GraphQL failure (attempt %d/%d), retrying in %.1fs: %s",
                attempt,
                _GRAPHQL_MAX_ATTEMPTS,
                delay,
                safe_log_str(error_msg),
            )
            time.sleep(delay)
            continue
        raise RuntimeError(f"GraphQL request failed: {error_msg}")

    # Unreachable: the loop either returns, retries, or raises on every path.
    raise RuntimeError("GraphQL request failed: retries exhausted")


_ALL_PRS_QUERY = """\
query($owner: String!, $repo: String!, $cursor: String) {
  repository(owner: $owner, name: $repo) {
    pullRequests(first: 50, orderBy: {field: UPDATED_AT, direction: DESC}, after: $cursor) {
      pageInfo {
        hasNextPage
        endCursor
      }
      nodes {
        number
        title
        state
        author {
          login
          ... on Bot { databaseId }
          ... on User { databaseId }
        }
        createdAt
        updatedAt
        mergedAt
        closedAt
        reviewThreads(first: 100) {
          nodes {
            isResolved
            isOutdated
            comments(first: 50) {
              nodes {
                id
                body
                author {
                  login
                  ... on Bot { databaseId }
                  ... on User { databaseId }
                }
                createdAt
                path
              }
            }
          }
        }
      }
    }
  }
}"""


def _extract_pull_requests_page(data: dict, owner: str, repo: str) -> dict:
    """Pull the ``pullRequests`` connection out of a GraphQL response.

    Raises RuntimeError when the repository or its pullRequests field is null,
    so the caller does not have to repeat the two None checks.
    """
    repo_data = data.get("repository")
    if repo_data is None:
        raise RuntimeError(f"Repository {owner}/{repo} not found or not accessible")
    pr_data: dict | None = repo_data.get("pullRequests")
    if pr_data is None:
        raise RuntimeError(f"Could not retrieve pull requests for {owner}/{repo}")
    return pr_data


def _collect_prs_with_comments(
    nodes: list[dict],
    since: datetime,
) -> tuple[list[dict], bool]:
    """Filter one page of PR nodes to those with comments in the time range.

    Returns ``(matched, reached_since_boundary)``. ``reached_since_boundary``
    is True once a PR older than *since* is seen; since PRs are ordered by
    updatedAt DESC, that signals the caller to stop paginating.
    """
    matched: list[dict] = []
    for pr in nodes:
        updated_at = datetime.fromisoformat(pr["updatedAt"].replace("Z", "+00:00"))
        if updated_at < since:
            return matched, True

        threads = (pr.get("reviewThreads") or {}).get("nodes") or []
        has_comments = any(len((t.get("comments") or {}).get("nodes") or []) > 0 for t in threads)
        if has_comments:
            matched.append(pr)
    return matched, False


def get_all_prs_with_comments(
    owner: str,
    repo: str,
    since: datetime,
    max_pages: int = 50,
) -> list[dict]:
    """Fetch PRs with review comments using GraphQL cursor-based pagination.

    PRs are ordered by updatedAt DESC; pagination stops when PRs fall
    outside the requested time range.

    Args:
        owner: Repository owner.
        repo: Repository name.
        since: Only include PRs updated since this datetime.
        max_pages: Safety limit (default 50, yielding up to 2500 PRs).

    Returns:
        List of PR dicts that have review comments within the time range.

    Raises:
        RuntimeError: The repository or its pull requests cannot be read, or
            ``max_pages`` pages were read and GitHub still reports a next page.
    """
    all_prs: list[dict] = []
    cursor: str | None = None
    has_next_page = True
    page_count = 0

    while has_next_page and page_count < max_pages:
        page_count += 1

        variables: dict = {"owner": owner, "repo": repo}
        if cursor:
            variables["cursor"] = cursor

        data = gh_graphql(_ALL_PRS_QUERY, variables)
        pr_data = _extract_pull_requests_page(data, owner, repo)

        matched, reached_boundary = _collect_prs_with_comments(pr_data["nodes"], since)
        all_prs.extend(matched)

        if reached_boundary:
            has_next_page = False
        else:
            has_next_page = pr_data["pageInfo"]["hasNextPage"]
            cursor = pr_data["pageInfo"]["endCursor"]

        logger.debug("Page %d processed, total PRs with comments: %d", page_count, len(all_prs))

    if has_next_page:
        # A cap hit with pages left is a partial read. Returning it would
        # report an incomplete PR set as complete (issue #7222).
        raise RuntimeError(
            f"Pagination exceeded {max_pages} pages for {owner}/{repo}; "
            "more pull requests remain unread"
        )

    return all_prs


# ---------------------------------------------------------------------------
# Issue comments
# ---------------------------------------------------------------------------

# Regex for detecting 403 permission errors (negative lookarounds prevent
# false positives on IDs like "Comment ID 4030").
_403_PATTERN = re.compile(
    r"((?<!\d)403(?!\d)|\bforbidden\b|Resource not accessible by integration)",
    re.IGNORECASE,
)

_403_GUIDANCE = """\
PERMISSION DENIED (403): Cannot update comment {comment_id} in {owner}/{repo}.

LIKELY CAUSES:
- GitHub Apps: Missing "issues": "write" permission in app manifest
- Workflow GITHUB_TOKEN: Add 'permissions: issues: write' to workflow YAML
- Fine-grained PAT: Enable 'Issues' repository permission (Read and Write)
- Classic PAT: Requires 'repo' scope for private repos or 'public_repo' for public repos
- Not the comment author: Only the comment author or repo admin can edit comments

RAW ERROR: {error}"""


def get_issue_comments(
    owner: str,
    repo: str,
    issue_number: int,
    client: GitHubClient | None = None,
) -> list[dict]:
    """Fetch all comments for a GitHub issue.

    When *client* is provided, delegates to ``client.rest_get``.
    Otherwise falls back to the existing paginated ``gh api`` subprocess call.
    """
    if client is not None:
        endpoint = f"repos/{owner}/{repo}/issues/{issue_number}/comments"
        result = client.rest_get(endpoint)
        return result if isinstance(result, list) else [result]
    return gh_api_paginated(f"repos/{owner}/{repo}/issues/{issue_number}/comments")


def update_issue_comment(owner: str, repo: str, comment_id: int, body: str) -> dict:
    """Update an existing GitHub issue comment.

    Raises SystemExit with code 4 for permission errors, code 3 for other API errors.
    """
    payload = json.dumps({"body": body})

    result = subprocess.run(
        [
            "gh",
            "api",
            f"repos/{owner}/{repo}/issues/comments/{comment_id}",
            "-X",
            "PATCH",
            "--input",
            "-",
        ],
        input=payload,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )

    if result.returncode != 0:
        error_str = result.stderr.strip() or result.stdout.strip()
        if _403_PATTERN.search(error_str):
            guidance = _403_GUIDANCE.format(
                comment_id=comment_id,
                owner=owner,
                repo=repo,
                error=error_str,
            )
            error_and_exit(guidance, 4)
        error_and_exit(f"Failed to update comment: {error_str}", 3)

    try:
        response: dict = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Comment {comment_id} may have been updated but response was not valid JSON: "
            f"{result.stdout!r}"
        ) from exc
    return response


def create_issue_comment(
    owner: str,
    repo: str,
    issue_number: int,
    body: str,
    client: GitHubClient | None = None,
) -> dict:
    """Create a new GitHub issue comment.

    When *client* is provided, delegates to ``client.rest_post``.
    Otherwise falls back to the existing ``gh api`` subprocess call.

    Raises SystemExit with code 3 on API failure (subprocess path only).
    """
    endpoint = f"repos/{owner}/{repo}/issues/{issue_number}/comments"

    if client is not None:
        return client.rest_post(endpoint, {"body": body})

    payload = json.dumps({"body": body})

    result = subprocess.run(
        ["gh", "api", endpoint, "-X", "POST", "--input", "-"],
        input=payload,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )

    if result.returncode != 0:
        error_str = result.stderr.strip() or result.stdout.strip()
        error_and_exit(f"Failed to post comment: {error_str}", 3)

    try:
        response: dict = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Comment creation succeeded but response was not valid JSON: {result.stdout!r}"
        ) from exc
    return response


# ---------------------------------------------------------------------------
# Trusted sources
# ---------------------------------------------------------------------------


def get_trusted_source_comments(
    comments: list[dict],
    trusted_users: list[str],
) -> list[dict]:
    """Filter comments to those from trusted source users.

    Args:
        comments: List of comment dicts with nested user.login.
        trusted_users: Usernames to keep.

    Returns:
        Filtered list of comments from trusted users.
    """
    if not comments:
        return []
    return [c for c in comments if c.get("user", {}).get("login") in trusted_users]


# ---------------------------------------------------------------------------
# PR event waits (gh event listen, with a sleep fallback)
# ---------------------------------------------------------------------------
# It lives here, not in its own module, because each Hermes pack carries a
# full lib/ copy and the delivery pack sits at this repository's 400-file cap.
#
# Wait for a pull request event, or sleep when event streams are unavailable.
#
# ``gh event listen`` (gh 2.105.0 and later, GitHub Event Streams preview)
# blocks until a pull request event arrives. A poll loop can call
# :func:`wait_for_pr_event` where it used to call ``time.sleep(interval)``.
# The call returns at the first event, or after ``seconds`` at the latest.
# The caller then re-reads PR state exactly as it did after a sleep.
#
# Every path returns within ``seconds``, the first-call version probe
# included: gh gets a ``--timeout`` two seconds short of the window, and the
# child is killed at the window's end. The bound matters because ``gh event
# listen`` does not replay events from before its stream attached. An event
# that lands between the caller's read and the attach is missed, and the next
# read picks it up one interval later. Polling had the same worst case.
#
# Runtime detection, with no hard dependency on the preview:
#
# - ``AI_AGENTS_PR_EVENT_LISTEN=0`` turns listening off.
# - gh is missing, or older than 2.105.0: fall back to sleeping.
# - ``GH_HOST`` names a host other than github.com: fall back. Event Streams
#   exists only on github.com. ``pr_url`` always builds a github.com URL.
# - The account is not on the waitlist (HTTP 403, "not enabled for this
#   account"), or gh has no ``event`` command: stop trying ``gh event listen``
#   for the rest of the process.
# - Any other failure (network, rate limit, HTTP 422 subscription limit, a gh
#   that outlives its own timeout): sleep the rest of the window and try again
#   next call. Three failures in a row stop listening for the process.
#
# Each change of wait mode, and each distinct failure, prints one line on
# stderr starting ``pr-event-wait:``. Stdout is never written. Nothing raises.
#
# Flags, event types, and exit 8 on timeout come from the gh 2.105.0 manual
# (https://cli.github.com/manual/gh_event_listen) and ``gh event listen
# --help`` from the 2.105.0 release binary, both read 2026-11-19.

EVENT_REVIEW_SUBMITTED = "com.github.pull_request.review.submitted.v1"
EVENT_STATE_CHANGED = "com.github.pull_request.state.changed.v1"
EVENT_HEAD_CHANGED = "com.github.pull_request.head.changed.v1"
EVENT_MERGE_CONFLICT = "com.github.pull_request.merge_conflict.v1"
# The manual: "a check suite on the head commit completed, such as a CI workflow".
EVENT_CHECK_SUITE_COMPLETED = "com.github.pull_request.check_suite.status.changed.v1"

ALL_PR_EVENTS: tuple[str, ...] = (
    EVENT_REVIEW_SUBMITTED,
    EVENT_STATE_CHANGED,
    EVENT_HEAD_CHANGED,
    EVENT_MERGE_CONFLICT,
    EVENT_CHECK_SUITE_COMPLETED,
)
CHECK_EVENTS: tuple[str, ...] = (EVENT_CHECK_SUITE_COMPLETED, EVENT_HEAD_CHANGED)

MIN_GH_VERSION = (2, 105, 0)
# `gh event listen --timeout` exits with this status when no event arrived.
LISTEN_TIMEOUT_EXIT = 8
DISABLE_ENV = "AI_AGENTS_PR_EVENT_LISTEN"
# gh's own --timeout ends this long before the window, so it can exit cleanly
# before the child is killed at the window's end.
_LISTEN_MARGIN_SECONDS = 2
_VERSION_TIMEOUT_SECONDS = 10
_MAX_CONSECUTIVE_FAILURES = 3
_STDERR_DETAIL_CHARS = 200

_VERSION_RE = re.compile(r"gh version (\d+)\.(\d+)\.(\d+)")
# stderr markers that mean listening cannot work for this account or this gh.
# Observed live on gh 2.105.0 (2026-11-19): "event subscriptions are in preview
# and not enabled for this account: HTTP 403: Event subscriptions are not
# enabled for this account". Other 403s (rate limits) count as transient.
_PERMANENT_MARKERS = (
    "not enabled for this account",
    'unknown command "event"',
)

WaitOutcome = Literal["event", "timeout", "fallback"]

# Process-wide state: the support verdict (None until probed), the count of
# failures in a row, and the stderr lines already printed.
_LISTEN_STATE: dict[str, Any] = {"available": None, "failures": 0, "announced": set()}


def pr_url(owner: str, repo: str, number: int) -> str:
    """Return the github.com web URL that ``gh event listen --resource`` takes."""
    return f"https://github.com/{owner}/{repo}/pull/{int(number)}"


def reset_listen_state() -> None:
    """Forget the cached verdict, failure count, and printed lines. For tests."""
    _LISTEN_STATE.update(available=None, failures=0, announced=set())


def _announce(message: str) -> None:
    """Print one ``pr-event-wait:`` line on stderr, once per distinct message."""
    announced: set[str] = _LISTEN_STATE["announced"]
    if message in announced:
        return
    announced.add(message)
    print(f"pr-event-wait: {message}", file=sys.stderr, flush=True)


def _disable_listening(reason: str) -> None:
    _LISTEN_STATE["available"] = False
    _announce(f"sleeping between polls for the rest of this run: {reason}")


def _first_line(text: str) -> str:
    lines = (text or "").strip().splitlines()
    return lines[0][:_STDERR_DETAIL_CHARS] if lines else "no stderr"


def _parse_gh_version(text: str) -> tuple[int, int, int] | None:
    match = _VERSION_RE.search(text)
    if match is None:
        return None
    major, minor, patch = (int(part) for part in match.groups())
    return major, minor, patch


def _probe_listen_support() -> str:
    """Return "" when gh can listen here, else the reason it cannot."""
    host = (os.environ.get("GH_HOST") or "github.com").strip().lower()
    if host != "github.com":
        return f"GH_HOST is {host}; event streams exist only on github.com"
    try:
        result = subprocess.run(
            ["gh", "--version"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=_VERSION_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "gh --version timed out"
    except OSError as exc:
        return f"could not run gh: {exc}"
    version = _parse_gh_version(result.stdout or "")
    if result.returncode != 0 or version is None:
        return "could not read the gh version"
    if version < MIN_GH_VERSION:
        return "gh {}.{}.{} is older than 2.105.0".format(*version)
    return ""


def listen_available() -> bool:
    """Return whether ``gh event listen`` may be tried.

    The off switch is read on every call. The gh probe runs once per process.
    """
    if os.environ.get(DISABLE_ENV, "").strip() == "0":
        return False
    if _LISTEN_STATE["available"] is None:
        reason = _probe_listen_support()
        if reason:
            _disable_listening(reason)
        else:
            _LISTEN_STATE["available"] = True
            _announce("waiting on gh event listen between polls")
    return bool(_LISTEN_STATE["available"])


def _is_permanent_refusal(stderr: str) -> bool:
    lowered = stderr.lower()
    return any(marker in lowered for marker in _PERMANENT_MARKERS)


def _listen_command(url: str, events: Sequence[str], seconds: int) -> list[str]:
    return [
        "gh",
        "event",
        "listen",
        "--resource",
        url,
        "--event",
        ",".join(events),
        "--timeout",
        f"{seconds}s",
    ]


def _record_failure(detail: str) -> None:
    """Count a transient failure; enough in a row stop listening."""
    _LISTEN_STATE["failures"] += 1
    if _LISTEN_STATE["failures"] >= _MAX_CONSECUTIVE_FAILURES:
        _disable_listening(f"{_MAX_CONSECUTIVE_FAILURES} listen failures in a row; last: {detail}")
    else:
        _announce(f"gh event listen failed, sleeping this window: {detail}")


def _run_listen(
    url: str, events: Sequence[str], gh_seconds: int, kill_after: float
) -> WaitOutcome | None:
    """Run one bounded listen. Return the outcome, or None when it failed."""
    try:
        result = subprocess.run(
            _listen_command(url, events, gh_seconds),
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=kill_after,
            check=False,
        )
    except subprocess.TimeoutExpired:
        _record_failure(f"gh did not exit by its {gh_seconds}s timeout and was killed")
        return None
    except OSError as exc:
        _disable_listening(f"could not run gh: {exc}")
        return None
    if result.returncode in (0, LISTEN_TIMEOUT_EXIT):
        _LISTEN_STATE["failures"] = 0
        return "event" if result.returncode == 0 else "timeout"
    detail = f"exit {result.returncode}: {_first_line(result.stderr)}"
    if _is_permanent_refusal(result.stderr or ""):
        _disable_listening(detail)
    else:
        _record_failure(detail)
    return None


def wait_for_pr_event(
    url: str,
    events: Sequence[str],
    seconds: float,
    *,
    min_seconds: float = 0.0,
    sleep: Callable[[float], None] | None = None,
    clock: Callable[[], float] | None = None,
) -> WaitOutcome:
    """Block until one of ``events`` fires on ``url``, for at most ``seconds``.

    Returns ``"event"`` when an event arrived, ``"timeout"`` when the listen
    window closed with none, and ``"fallback"`` when the wait was a sleep.
    ``min_seconds`` is a floor the caller picks for an event wake, so a burst
    of events cannot make it re-read faster than that. ``sleep`` and ``clock``
    are seams; they resolve to ``time.sleep`` and ``time.monotonic`` at call
    time so a test that patches ``time.sleep`` also patches this.
    """
    sleep = sleep if sleep is not None else time.sleep
    clock = clock if clock is not None else time.monotonic
    known_off = (
        os.environ.get(DISABLE_ENV, "").strip() == "0" or _LISTEN_STATE["available"] is False
    )
    if known_off or not events or int(seconds) <= _LISTEN_MARGIN_SECONDS:
        sleep(seconds)
        return "fallback"

    # Count the first call's gh probe inside the window.
    started = clock()
    usable = listen_available()
    budget = seconds - (clock() - started)
    gh_seconds = int(budget) - _LISTEN_MARGIN_SECONDS
    if not usable or gh_seconds < 1:
        if budget > 0:
            sleep(budget)
        return "fallback"

    outcome = _run_listen(url, events, gh_seconds, budget)
    elapsed = clock() - started
    if outcome == "event":
        floor_left = min(min_seconds, seconds) - elapsed
        if floor_left > 0:
            sleep(floor_left)
        return "event"
    # gh's own timeout ends the margin early; sleeping out the rest of the
    # window keeps the caller's poll cadence the same as before.
    left = seconds - elapsed
    if left > 0:
        sleep(left)
    return "timeout" if outcome == "timeout" else "fallback"


# "#" is required after owner/repo; without it "o/repo12" splits as repo1#2.
_TARGET_RE = re.compile(r"^(?:(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+)#|#)?(?P<number>\d+)$")

TARGET_QUERY = """
query($owner: String!, $repo: String!, $number: Int!) {
  repository(owner: $owner, name: $repo) {
    issueOrPullRequest(number: $number) {
      __typename
      ... on Issue { id number parent { number repository { nameWithOwner } } }
    }
  }
}
"""


class IssueNotFoundError(RuntimeError):
    """The repository has no issue with the requested number."""

    def __init__(self, label: str) -> None:
        super().__init__(f"{label} not found")


def query_or_not_found(query: str, variables: dict[str, str | int], label: str) -> dict[str, Any]:
    """Run a GraphQL query, mapping GitHub's unresolved-number error to not found.

    GitHub answers an unknown issue number with a GraphQL error ("Could not
    resolve to an issue"), not a null node, so gh_graphql raises.

    Returns:
        The ``data`` object of the reply.

    Raises:
        IssueNotFoundError: The number does not exist.
        RuntimeError: Any other API failure, a missing repository included.
    """
    try:
        return gh_graphql(query, variables)
    except RuntimeError as exc:
        if "could not resolve to an issue" in str(exc).lower():
            raise IssueNotFoundError(label) from exc
        raise


class UsageError(ValueError):
    """The request is malformed or conflicts with current state (exit 1)."""


class Target(NamedTuple):
    """An issue that a command names, and what GitHub says about it."""

    owner: str
    repo: str
    number: int
    node_id: str = ""
    parent: str = ""

    @property
    def key(self) -> str:
        return self.label.lower()

    @property
    def label(self) -> str:
        return f"{self.owner}/{self.repo}#{self.number}"


def parse_target(text: str, owner: str, repo: str) -> Target:
    """Parse "123", "#123", or "owner/repo#123" into a Target.

    Returns:
        The target, in ``owner/repo`` when the text names no repository.

    Raises:
        UsageError: The text has another form, or the number is zero.
    """
    match = _TARGET_RE.match(text.strip())
    if not match or int(match["number"]) <= 0:
        message = f"Invalid target '{text}'. Use 123, #123, or owner/repo#123"
        raise UsageError(message)
    return Target(match["owner"] or owner, match["repo"] or repo, int(match["number"]))


def resolve_target(target: Target, pull_request_hint: str = "") -> Target:
    """Look up the target's node id and parent; reject pull requests.

    Args:
        target: The issue reference to look up.
        pull_request_hint: What the caller tells the user to do instead when
            the number is a pull request.

    Returns:
        The target with ``node_id`` and ``parent`` filled in.

    Raises:
        IssueNotFoundError: The number does not exist.
        UsageError: The number is a pull request.
    """
    data = query_or_not_found(
        TARGET_QUERY,
        {"owner": target.owner, "repo": target.repo, "number": target.number},
        target.label,
    )
    node = (data.get("repository") or {}).get("issueOrPullRequest")
    if not node:
        raise IssueNotFoundError(target.label)
    if node["__typename"] == "Issue":
        parent = node.get("parent")
        label = f"{parent['repository']['nameWithOwner']}#{parent['number']}" if parent else ""
        return target._replace(node_id=node["id"], parent=label)
    message = f"{target.label} is a pull request, and the target must be an issue"
    raise UsageError(f"{message}. {pull_request_hint}" if pull_request_hint else message)


def comment_bodies(payload: object) -> list[str]:
    """Collect the comment texts from a paginated API reply.

    Returns:
        Every comment body, in reply order.
    """
    if isinstance(payload, dict):
        return comment_bodies(payload.get("comments"))
    if not isinstance(payload, list):
        return []
    bodies: list[str] = []
    for item in payload:
        if isinstance(item, list):
            bodies.extend(comment_bodies(item))
        elif isinstance(item, dict) and isinstance(item.get("body"), str):
            bodies.append(item["body"])
    return bodies
