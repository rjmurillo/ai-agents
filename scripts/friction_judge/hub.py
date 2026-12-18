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
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.failure_classifier import redact_text
from scripts.friction_judge.findings import Cost, Finding, slug

_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
TOTAL_TOKENS = "input_tokens + output_tokens + cache_read_tokens + cache_write_tokens"
MAX_RESPONSE_BYTES = 2_000_000


class HubUnavailableError(RuntimeError):
    """The hub could not be reached or refused the query."""


@dataclass(frozen=True)
class HubClient:
    url: str
    password: str
    timeout: float = 120.0

    def query(self, sql: str) -> list[dict[str, Any]]:
        params = {"query": sql + " FORMAT JSONEachRow", "max_result_rows": "5000"}
        request = urllib.request.Request(self.url + "/?" + urllib.parse.urlencode(params))
        token = base64.b64encode(f"reader:{self.password}".encode()).decode()
        request.add_header("Authorization", "Basic " + token)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = response.read(MAX_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as exc:
            raise HubUnavailableError(f"HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise HubUnavailableError(f"unreachable: {exc}") from exc
        if len(data) > MAX_RESPONSE_BYTES:
            raise HubUnavailableError("response over the size cap")
        text = data.decode("utf-8", errors="replace")
        return [json.loads(line) for line in text.splitlines() if line.strip()]


def client_from_env(settings: Mapping[str, str], env: Mapping[str, str] | None = None) -> HubClient:
    """Build a client from the environment variables the configuration names.

    Raises:
        HubUnavailableError: The URL or the password is not set, or the URL is not HTTPS.
    """
    env = os.environ if env is None else env
    url = env.get(settings["url_env"], "").strip().rstrip("/")
    if not url.startswith("https://"):
        raise HubUnavailableError(f"{settings['url_env']} is not set to an https URL")
    password = env.get(settings["password_env"], "").strip()
    if not password:
        file_name = env.get(settings["password_file_env"], "").strip()
        if file_name and Path(file_name).is_file():
            password = Path(file_name).read_text(encoding="utf-8").strip()
    if not password:
        raise HubUnavailableError(
            f"neither {settings['password_env']} nor {settings['password_file_env']} "
            "gives a password"
        )
    return HubClient(url=url, password=password)


def _window(start: str, end: str) -> str:
    for value in (start, end):
        if not _TS_RE.match(value):
            raise ValueError(f"bad timestamp: {value!r}")
    return f"ts >= toDateTime64('{start}', 6, 'UTC') AND ts < toDateTime64('{end}', 6, 'UTC')"


def _iso(value: str) -> str:
    return value[:19].replace(" ", "T") + "Z"


Query = Callable[[str], list[dict[str, Any]]]


def error_findings(query: Query, start: str, end: str, min_count: int) -> list[Finding]:
    """Cluster failed requests by client status, provider, and error class."""
    sql = f"""
    SELECT client_status, status, provider,
      replaceRegexpAll(lower(trimBoth(splitByChar('(', msg)[1])), '[0-9]+', '#') AS msg_class,
      any(msg) AS sample, count() AS n, uniqExact(session_id) AS sessions,
      countIf(attempts = 0) AS never_sent,
      toString(min(ts)) AS first, toString(max(ts)) AS last,
      groupUniqArray(10)(session_id) AS ids, groupUniqArray(5)(requested_model) AS models
    FROM (
      SELECT client_status, status, provider, attempts, session_id, requested_model, ts,
        extract(substring(raw, greatest(1, length(raw) - 4000)),
                '"message":"([^"]{{0,400}})') AS msg
      FROM hub.requests WHERE is_error = 1 AND {_window(start, end)}
    )
    GROUP BY client_status, status, provider, msg_class
    HAVING n >= {int(min_count)}
    ORDER BY n DESC LIMIT 50"""
    findings = []
    for row in query(sql):
        provider = row["provider"] or "none"
        msg_class = redact_text(row["msg_class"] or f"status-{row['status']}")
        key = f"hub:error:{row['client_status']}:{slug(provider, 16)}:{slug(msg_class, 40)}"
        sample = redact_text(row["sample"] or "")[:400]
        never = int(row["never_sent"])
        models = ", ".join(sorted(m for m in row["models"] if m)) or "none recorded"
        who = "requests no provider accepted" if provider == "none" else f"{provider} requests"
        findings.append(
            Finding(
                key=key,
                friction_class="model-provider",
                title=f"hub returns {row['client_status']} for {who}: {msg_class[:80]}",
                source="hub",
                cost=Cost(unit="failed_requests", value=int(row["n"])),
                root_cause=(
                    f"The hub answered {row['client_status']} (upstream status {row['status']}). "
                    f"{never} of {row['n']} requests never reached a provider (attempts = 0). "
                    f"Requested models: {models}. Representative error: `{sample}`"
                ),
                counts={
                    "failed_requests": int(row["n"]),
                    "sessions": int(row["sessions"]),
                    "never_sent": never,
                },
                first_seen=_iso(row["first"]),
                last_seen=_iso(row["last"]),
                ids=[i for i in row["ids"] if i],
                search_terms=[msg_class[:60]],
            )
        )
    return findings


def failover_findings(query: Query, start: str, end: str, min_retries: int) -> list[Finding]:
    """Requests the hub had to retry on another attempt, per provider."""
    sql = f"""
    SELECT provider, count() AS n, sum(attempts - 1) AS retries, uniqExact(session_id) AS sessions,
      toString(min(ts)) AS first, toString(max(ts)) AS last, groupUniqArray(10)(session_id) AS ids
    FROM hub.requests_meta WHERE attempts > 1 AND {_window(start, end)}
    GROUP BY provider HAVING retries >= {int(min_retries)} ORDER BY retries DESC"""
    return [
        Finding(
            key=f"hub:failover:{slug(row['provider'] or 'none', 16)}",
            friction_class="model-provider",
            title=f"hub retries {row['provider']} requests on a second attempt",
            source="hub",
            cost=Cost(unit="retries", value=int(row["retries"])),
            root_cause=(
                "The first upstream attempt failed and the hub retried. "
                "Check account cooldowns and provider status."
            ),
            counts={
                "retried_requests": int(row["n"]),
                "retries": int(row["retries"]),
                "sessions": int(row["sessions"]),
            },
            first_seen=_iso(row["first"]),
            last_seen=_iso(row["last"]),
            ids=[i for i in row["ids"] if i],
        )
        for row in query(sql)
    ]


def spend_findings(
    query: Query, start: str, end: str, multiplier: float, min_tokens: int
) -> list[Finding]:
    """Sessions whose token spend is far above the median session, per client."""
    window = _window(start, end)
    per_session = (
        f"SELECT session_id, any(user_agent) AS ua, count() AS req, sum({TOTAL_TOKENS}) AS t, "
        f"min(ts) AS s, max(ts) AS e FROM hub.requests_meta "
        f"WHERE session_id != '' AND {window} GROUP BY session_id"
    )
    median_rows = query(f"SELECT median(t) AS m, count() AS n FROM ({per_session}) AS per_session")
    if not median_rows or not median_rows[0]["n"]:
        return []
    median = float(median_rows[0]["m"])
    floor = max(int(min_tokens), int(multiplier * median))
    rows = query(
        f"SELECT session_id, ua, req, t, toString(s) AS first, toString(e) AS last "
        f"FROM ({per_session}) AS per_session "
        f"WHERE t > {floor} ORDER BY t DESC LIMIT 100"
    )
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        client = (row["ua"] or "unknown").split("/")[0].strip()
        groups.setdefault(client, []).append(row)
    findings = []
    for client, members in groups.items():
        excess = sum(int(r["t"]) - int(median) for r in members)
        findings.append(
            Finding(
                key=f"hub:spend-anomaly:{slug(client, 32)}",
                friction_class="model-provider",
                title=f"{client} sessions spend over {floor} tokens each",
                source="hub",
                cost=Cost(unit="excess_tokens", value=excess, tokens=excess),
                root_cause=(
                    f"{len(members)} sessions passed the spend floor of {floor} tokens "
                    f"({multiplier}x the median session of {int(median)} tokens, "
                    f"minimum {min_tokens}). "
                    "Token-spend outliers usually mean long waits, polling loops, sandbox trouble, "
                    "or context that grows without compaction. "
                    "The scorer samples these sessions first."
                ),
                counts={
                    "sessions": len(members),
                    "requests": sum(int(r["req"]) for r in members),
                    "tokens": sum(int(r["t"]) for r in members),
                    "median_session_tokens": int(median),
                },
                first_seen=_iso(min(r["first"] for r in members)),
                last_seen=_iso(max(r["last"] for r in members)),
                ids=[r["session_id"] for r in members],
            )
        )
    return findings
