"""SQL text for the hub reads. Each template takes ``{name}`` placeholders bound by ``_bind``."""

from __future__ import annotations

# One cluster per finding key: client status, provider, and error class. The upstream
# statuses of a cluster are listed, not grouped on, so two clusters never share a key.
# An error with no message has no class, and the key then falls back to its status
# (see ``hub.error_findings``), so each such status stays a group of its own.
ERROR_SQL = """
    SELECT client_status, provider,
      replaceRegexpAll(lower(trimBoth(splitByChar('(', msg)[1])), '[0-9]+', '#') AS msg_class,
      groupUniqArray(status) AS statuses, any(msg) AS sample, count() AS n,
      uniqExact(replaceRegexpAll(msg, '[0-9]+', '#')) AS errors,
      uniqExact(session_id) AS sessions,
      countIf(attempts = 0) AS never_sent,
      toString(min(ts)) AS first, toString(max(ts)) AS last,
      groupUniqArray(10)(session_id) AS ids, groupUniqArray(5)(requested_model) AS models
    FROM (
      SELECT client_status, status, provider, attempts, session_id, requested_model, ts,
        extract(substring(raw, greatest(1, length(raw) - 4000)),
                '"message":"([^"]{0,400})') AS msg
      FROM hub.requests WHERE is_error = 1 AND {window}
    )
    GROUP BY client_status, provider, msg_class, if(msg_class = '', status, 0)
    HAVING n >= {min_count}
    ORDER BY n DESC LIMIT 50"""

PROVIDER_TOTALS_SQL = """
    SELECT provider, count() AS n FROM {table} WHERE {window} GROUP BY provider"""

FAILOVER_SQL = """
    SELECT provider, count() AS n, sum(attempts - 1) AS retries, uniqExact(session_id) AS sessions,
      toString(min(ts)) AS first, toString(max(ts)) AS last, groupUniqArray(10)(session_id) AS ids
    FROM hub.requests_meta WHERE attempts > 1 AND {window}
    GROUP BY provider HAVING retries >= {min_retries} ORDER BY retries DESC"""

PER_SESSION_SQL = (
    "SELECT session_id, any(user_agent) AS ua, count() AS req, sum({total_tokens}) AS t, "
    "min(ts) AS s, max(ts) AS e FROM hub.requests_meta "
    "WHERE session_id != '' AND {window} GROUP BY session_id"
)
MEDIAN_SQL = "SELECT median(t) AS m, count() AS n FROM ({per_session}) AS per_session"
CLIENT_SESSIONS_SQL = (
    "SELECT ua, count() AS sessions, countIf(t > {floor}) AS anomalous "
    "FROM ({per_session}) AS per_session GROUP BY ua"
)
OUTLIER_SQL = (
    "SELECT session_id, ua, req, t, toString(s) AS first, toString(e) AS last "
    "FROM ({per_session}) AS per_session "
    "WHERE t > {floor} ORDER BY t DESC LIMIT 100"
)
