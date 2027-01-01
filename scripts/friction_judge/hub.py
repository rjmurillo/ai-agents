"""Model and provider friction from the model hub's ClickHouse request log.

The hub stores one row per model request with its provider, account, status,
retry attempts, and token counts. Connection settings come from environment
variables named in the judge configuration, so no host path is assumed.
"""

from __future__ import annotations

import base64
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, TypeAlias

from scripts.failure_classifier import redact_text
from scripts.friction_judge.findings import Cost, Finding, scrub_home, slug
from scripts.friction_judge.hub_sql import (
    CLIENT_SESSIONS_SQL,
    ERROR_SQL,
    FAILOVER_SQL,
    MEDIAN_SQL,
    OUTLIER_SQL,
    PER_SESSION_SQL,
    PROVIDER_TOTALS_SQL,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from scripts.friction_judge.schema import HubRow, HubSettings

_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
_PLACEHOLDER = re.compile(r"\{(\w+)\}")
# Fresh tokens leave out cache reads. A long session re-reads its cached context on every
# request, so a total with cache reads ranks long sessions far above real failures.
FRESH_TOKENS = "input_tokens + output_tokens + cache_write_tokens"
MAX_RESPONSE_BYTES = 2_000_000
WINDOW_TEMPLATE = "ts >= toDateTime64('{start}', 6, 'UTC') AND ts < toDateTime64('{end}', 6, 'UTC')"


class HubUnavailableError(RuntimeError):
    """The hub could not be reached or refused the query."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _https_opener() -> urllib.request.OpenerDirector:
    # Proxies and HTTP errors; no file: or ftp: handler. No redirect handler: a 3xx raises
    # HTTPError, so the Basic auth header never goes to a redirect target.
    opener = urllib.request.OpenerDirector()
    for handler in (
        urllib.request.ProxyHandler(),
        urllib.request.HTTPSHandler(),
        urllib.request.HTTPDefaultErrorHandler(),
        urllib.request.HTTPErrorProcessor(),
    ):
        opener.add_handler(handler)
    return opener


class HubClient(NamedTuple):
    """A read-only ClickHouse HTTPS client. The URL must be ``https://``."""

    url: str
    password: str
    timeout: float = 120.0

    def _read(self, query: str) -> tuple[bytes, bool]:
        params = {"query": query + " FORMAT JSONEachRow", "max_result_rows": "5000"}
        token = base64.b64encode(f"reader:{self.password}".encode()).decode()
        opener = _https_opener()
        opener.addheaders += [("Authorization", "Basic " + token)]
        url = f"{self.url}/?{urllib.parse.urlencode(params)}"
        with opener.open(url, timeout=self.timeout) as response:
            body = response.read(MAX_RESPONSE_BYTES)
            return body, bool(response.read(1))

    def query(self, sql: str) -> list[HubRow]:
        """Run ``sql`` and decode its JSONEachRow answer.

        Returns:
            One row per line of the answer.

        Raises:
            HubUnavailableError: The URL is not https, or the hub is unreachable, answers
                an error, or answers too much.
        """
        if not self.url.startswith("https://"):
            message = "hub URL must start with https://"
            raise HubUnavailableError(message)
        try:
            data, oversized = self._read(sql)
        except urllib.error.HTTPError as exc:
            message = f"HTTP {exc.code}"
            raise HubUnavailableError(message) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            message = f"unreachable: {exc}"
            raise HubUnavailableError(message) from exc
        if oversized:
            message = "response over the size cap"
            raise HubUnavailableError(message)
        text = data.decode("utf-8", errors="replace")
        rows: list[HubRow] = [json.loads(line) for line in text.splitlines() if line.strip()]
        return rows


def _password(settings: HubSettings, env: Mapping[str, str]) -> str:
    password = env.get(settings["password_env"], "").strip()
    file_name = env.get(settings["password_file_env"], "").strip()
    if not password and file_name and Path(file_name).is_file():
        password = Path(file_name).read_text(encoding="utf-8").strip()
    return password


def client_from_env(settings: HubSettings, env: Mapping[str, str] | None = None) -> HubClient:
    """Build a client from the environment variables the configuration names.

    Returns:
        A client for the hub URL with the reader password.

    Raises:
        HubUnavailableError: The URL or the password is not set, or the URL is not HTTPS.
    """
    env = env if env is not None else os.environ
    url = env.get(settings["url_env"], "").strip().rstrip("/")
    if not url.startswith("https://"):
        message = f"{settings['url_env']} is not set to an https URL"
        raise HubUnavailableError(message)
    password = _password(settings, env)
    if not password:
        message = (
            f"neither {settings['password_env']} nor {settings['password_file_env']} "
            "gives a password"
        )
        raise HubUnavailableError(message)
    return HubClient(url=url, password=password)


def _bind(template: str, **values: str | int) -> str:
    """Fill ``{name}`` markers. Callers pass only integers and fragments built in this module.

    Returns:
        ``template`` with each marker replaced by its value.
    """
    return _PLACEHOLDER.sub(lambda match: str(values[match.group(1)]), template)


def _window(start: str, end: str) -> str:
    for value in (start, end):
        if not _TS_RE.match(value):
            message = f"bad timestamp: {value!r}"
            raise ValueError(message)
    return _bind(WINDOW_TEMPLATE, start=start, end=end)


def _clean(text: str) -> str:
    # Secrets and home directories leave external text before it feeds a key or a slug.
    return scrub_home(redact_text(text))


def _iso(value: str) -> str:
    return value[:19].replace(" ", "T") + "Z"


Query: TypeAlias = "Callable[[str], list[HubRow]]"

# A finding is rated over the table its counts come from. The error counts read
# ``hub.requests``. The failover counts read ``hub.requests_meta``. A total from the
# other table can sit below the count it bounds, and the finding is then refused.
ERROR_TABLE = "hub.requests"
FAILOVER_TABLE = "hub.requests_meta"
_TOTALS_TABLES = (ERROR_TABLE, FAILOVER_TABLE)


def provider_totals(query: Query, start: str, end: str, table: str) -> Counter[str]:
    """Count the requests in ``table`` in the window for each provider.

    The raw provider name is the key, before any cleaning. A request that no
    provider accepted has the provider ``""``. ``table`` is ``ERROR_TABLE`` for
    the error clusters and ``FAILOVER_TABLE`` for the failover findings.

    Returns:
        Request count by provider. A provider the query did not return counts 0.

    Raises:
        ValueError: ``table`` is neither of the two request tables.
    """
    if table not in _TOTALS_TABLES:
        message = f"unknown totals table: {table!r}"
        raise ValueError(message)
    sql = _bind(PROVIDER_TOTALS_SQL, table=table, window=_window(start, end))
    totals: Counter[str] = Counter()
    for row in query(sql):
        totals[row["provider"] or ""] += int(row["n"])
    return totals


def _requests_to(totals: Mapping[str, int], provider: str) -> int:
    # Requests to ``provider`` in the window. No provider means every request in the window.
    # 0 when the provider is absent: the finding then refuses, since no total is known.
    return Counter(totals)[provider] if provider else sum(totals.values())


def _requests_to_any(totals: Mapping[str, int], providers: set[str]) -> int:
    # Requests to any of ``providers``, each request counted once. No provider already
    # means every request in the window, so a named provider beside it adds nothing.
    if "" in providers:
        return _requests_to(totals, "")
    return sum(_requests_to(totals, name) for name in providers)


def _client(user_agent: str | None) -> str:
    return _clean((user_agent or "unknown").split("/")[0].strip())


def error_rows(query: Query, start: str, end: str, min_count: int) -> list[HubRow]:
    """Cluster failed requests by client status, provider, and error class.

    Read these before ``provider_totals``: a total read later is never below a count read earlier.

    Returns:
        One row per cluster of at least ``min_count`` failed requests.
    """
    return query(_bind(ERROR_SQL, window=_window(start, end), min_count=int(min_count)))


def _statuses(rows: list[HubRow]) -> list[str]:
    # The upstream statuses of the clusters, as text, in numeric order.
    return [str(n) for n in sorted({int(s) for row in rows for s in row["statuses"]})]


def _error_key(row: HubRow) -> str:
    provider = _clean(row["provider"] or "none")
    statuses = _statuses([row])
    msg_class = _clean(row["msg_class"] or "status-" + "-".join(statuses))
    return f"hub:error:{row['client_status']}:{slug(provider, 16)}:{slug(msg_class, 40)}"


def _distinct(values: list[str], limit: int) -> list[str]:
    return list(dict.fromkeys(v for v in values if v))[:limit]


def _error_finding(key: str, members: list[HubRow], totals: Mapping[str, int]) -> Finding:
    # The members share one key. SQL groups differ by case, punctuation, or a class past
    # the 40 character slug, so they merge here and their counts add. Sessions add as an
    # upper bound: the SQL cannot count a session that appears in two clusters once.
    lead = max(members, key=lambda row: int(row["n"]))
    provider = _clean(lead["provider"] or "none")
    statuses = _statuses(members)
    msg_class = _clean(lead["msg_class"] or "status-" + "-".join(_statuses([lead])))
    # One line: an error page line such as "Blocked by #1" must not start a body line.
    sample = " ".join(redact_text(lead["sample"] or "").split())[:400]
    # The sample is one error. Say so when the requests of this key can have another one.
    alone = len(members) == 1 and str(lead.get("errors")) == "1"
    others = "" if alone else " Requests with this key can have other errors."
    failed = sum(int(row["n"]) for row in members)
    never = sum(int(row["never_sent"]) for row in members)
    models = ", ".join(sorted(_distinct([m for row in members for m in row["models"]], 5)))
    who = "requests no provider accepted" if provider == "none" else f"{provider} requests"
    providers = {row["provider"] or "" for row in members}
    return Finding(
        key=key,
        friction_class="model-provider",
        title=f"hub returns {lead['client_status']} for {who}: {msg_class[:80]}",
        source="hub",
        cost=Cost(unit="failed_requests", value=failed),
        fix_detail=f"{provider} status {lead['client_status']}",
        root_cause=(
            f"The hub answered {lead['client_status']} "
            f"(upstream status {', '.join(statuses)}). "
            f"{never} of {failed} requests never reached a provider (attempts = 0). "
            f"Requested models: {models or 'none recorded'}. "
            f"Representative error: `{sample}`{others}"
        ),
        counts={
            "failed_runs": failed,
            "total_runs": _requests_to_any(totals, providers),
            "failed_requests": failed,
            "sessions": sum(int(row["sessions"]) for row in members),
            "never_sent": never,
        },
        first_seen=_iso(min(row["first"] for row in members)),
        last_seen=_iso(max(row["last"] for row in members)),
        ids=_distinct([i for row in members for i in row["ids"]], 10),
        search_terms=[msg_class[:60]],
    )


def error_findings(rows: list[HubRow], totals: Mapping[str, int]) -> list[Finding]:
    """One finding per error key in ``rows`` (from ``error_rows``).

    ``totals`` is ``provider_totals`` over ``ERROR_TABLE`` for the same window, read
    after ``rows``. A finding's run rate is its failed requests over the requests to its
    provider. A finding that no provider accepted is rated over every request in the window.

    Clusters that share a finding key merge into one finding, and their counts add. Two
    findings never share a key, so ``refuse_duplicate_keys`` does not refuse the plan.

    A finding with no known total for its provider is refused: ``Finding``
    raises ``FindingCountsError``.

    Returns:
        The findings, in the order of each key's first cluster.
    """
    keys = [_error_key(row) for row in rows]
    return [
        _error_finding(key, [r for r, k in zip(rows, keys, strict=True) if k == key], totals)
        for key in dict.fromkeys(keys)
    ]


def failover_rows(query: Query, start: str, end: str, min_retries: int) -> list[HubRow]:
    """Requests the hub had to retry on another attempt, per provider.

    Read these before ``provider_totals``.

    Returns:
        One row per provider with at least ``min_retries`` retries.
    """
    return query(_bind(FAILOVER_SQL, window=_window(start, end), min_retries=int(min_retries)))


def _failover_key(row: HubRow) -> str:
    return f"hub:failover:{slug(_clean(row['provider'] or 'none'), 16)}"


def _failover_finding(key: str, members: list[HubRow], totals: Mapping[str, int]) -> Finding:
    lead = max(members, key=lambda row: int(row["n"]))
    provider = _clean(lead["provider"] or "none")
    retried = sum(int(row["n"]) for row in members)
    retries = sum(int(row["retries"]) for row in members)
    return Finding(
        key=key,
        friction_class="model-provider",
        title=f"hub retries {provider} requests on a second attempt",
        source="hub",
        cost=Cost(unit="retries", value=retries),
        root_cause=(
            "The first upstream attempt failed and the hub retried. "
            "Check account cooldowns and provider status."
        ),
        fix_detail=f"{provider} failover",
        counts={
            "failed_runs": retried,
            "total_runs": _requests_to_any(totals, {row["provider"] or "" for row in members}),
            "retried_requests": retried,
            "retries": retries,
            "sessions": sum(int(row["sessions"]) for row in members),
        },
        first_seen=_iso(min(row["first"] for row in members)),
        last_seen=_iso(max(row["last"] for row in members)),
        ids=list(dict.fromkeys(i for row in members for i in row["ids"] if i)),
    )


def failover_findings(rows: list[HubRow], totals: Mapping[str, int]) -> list[Finding]:
    """One finding per failover key in ``rows`` (from ``failover_rows``).

    The run rate is the retried requests over the requests to that provider,
    from ``totals`` (``provider_totals`` over ``FAILOVER_TABLE``) read after ``rows``.
    A provider with no known total is refused: ``Finding`` raises ``FindingCountsError``.

    Rows whose providers share a key (``Codex`` and ``codex``) merge into one finding,
    and their counts add (sessions as an upper bound), so ``refuse_duplicate_keys``
    never refuses the plan.

    Returns:
        The findings, in the order of each key's first row.
    """
    keys = [_failover_key(row) for row in rows]
    return [
        _failover_finding(key, [r for r, k in zip(rows, keys, strict=True) if k == key], totals)
        for key in dict.fromkeys(keys)
    ]


class SpendRows(NamedTuple):
    """The spend outlier read: its per-session SQL, the floor it used, and the rows over it."""

    per_session: str
    median: float
    floor: int
    multiplier: float
    min_tokens: int
    rows: list[HubRow]


class ClientSessions(NamedTuple):
    """Per-client session counts over the whole window, not the sampled outlier rows."""

    total: Counter[str]
    anomalous: Counter[str]


def client_sessions(query: Query, spend: SpendRows) -> ClientSessions:
    """Count the sessions of each client in the window, and how many pass the spend floor.

    Read this after ``spend_rows``. Two user agents can clean to one client, so the counts add.
    ``spend.rows`` holds at most 100 sessions across all clients, so the anomalous count
    comes from this query and not from the length of that sample.

    Returns:
        Total and anomalous session counts by client. A client the query did not return counts 0.
    """
    total: Counter[str] = Counter()
    anomalous: Counter[str] = Counter()
    sql = _bind(CLIENT_SESSIONS_SQL, per_session=spend.per_session, floor=spend.floor)
    for row in query(sql):
        client = _client(row["ua"])
        total[client] += int(row["sessions"])
        anomalous[client] += int(row["anomalous"])
    return ClientSessions(total, anomalous)


def spend_rows(
    query: Query, start: str, end: str, multiplier: float, min_tokens: int
) -> SpendRows | None:
    """Sessions whose fresh-token spend is far above the median session.

    Fresh tokens are input, output, and cache write. Cache reads do not count.
    Read this before ``client_sessions``.

    Returns:
        The outlier rows with the floor they passed, or None when the window has no session.
    """
    per_session = _bind(PER_SESSION_SQL, total_tokens=FRESH_TOKENS, window=_window(start, end))
    median_rows = query(_bind(MEDIAN_SQL, per_session=per_session))
    if not median_rows or not median_rows[0]["n"]:
        return None
    median = float(median_rows[0]["m"])
    floor = max(int(min_tokens), int(multiplier * median))
    rows = query(_bind(OUTLIER_SQL, per_session=per_session, floor=floor))
    return SpendRows(per_session, median, floor, multiplier, int(min_tokens), rows)


def _spend_key(row: HubRow) -> str:
    return f"hub:spend-anomaly:{slug(_client(row['ua']), 32)}"


def _spend_finding(
    key: str, members: list[HubRow], spend: SpendRows, sessions: ClientSessions
) -> Finding:
    clients = list(dict.fromkeys(_client(r["ua"]) for r in members))
    client, median, floor = clients[0], int(spend.median), spend.floor
    excess = sum(int(r["t"]) - median for r in members)
    return Finding(
        key=key,
        friction_class="model-provider",
        title=f"{client} sessions spend over {floor} fresh tokens each",
        source="hub",
        cost=Cost(unit="excess_fresh_tokens", value=excess, tokens=excess),
        root_cause=(
            f"{len(members)} sessions passed the spend floor of {floor} fresh tokens "
            f"({spend.multiplier}x the median session of {median} fresh tokens, "
            f"minimum {spend.min_tokens}). "
            "Token-spend outliers usually mean long waits, polling loops, sandbox trouble, "
            "or context that grows without compaction. "
            "The scorer samples these sessions first."
        ),
        fix_detail=f"{client} session spend",
        counts={
            "failed_runs": sum(sessions.anomalous[c] for c in clients),
            "total_runs": sum(sessions.total[c] for c in clients),
            "sessions": len(members),
            "requests": sum(int(r["req"]) for r in members),
            "fresh_tokens": sum(int(r["t"]) for r in members),
            "median_session_fresh_tokens": median,
        },
        first_seen=_iso(min(r["first"] for r in members)),
        last_seen=_iso(max(r["last"] for r in members)),
        ids=[r["session_id"] for r in members],
    )


def spend_findings(spend: SpendRows, sessions: ClientSessions) -> list[Finding]:
    """One finding per client whose sessions pass the spend floor.

    The run rate is every anomalous session of that client over every session of that
    client in the window, from ``sessions`` (``client_sessions``, read after ``spend``).
    The evidence rows and their sums cover only the sampled outliers.
    A client with no known session total is refused: ``Finding`` raises
    ``FindingCountsError``.

    Clients whose names share a key (``Codex`` and ``codex``) merge into one finding, and
    their session counts add, so ``refuse_duplicate_keys`` never refuses the plan.

    Returns:
        The findings, one per client key, in the order of each key's first row.
    """
    keys = [_spend_key(row) for row in spend.rows]
    return [
        _spend_finding(
            key, [r for r, k in zip(spend.rows, keys, strict=True) if k == key], spend, sessions
        )
        for key in dict.fromkeys(keys)
    ]
