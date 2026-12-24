#!/usr/bin/env python3
"""Catalog reading and new-model detection for `model_watch.py` (issue #8325).

The catalog is third-party data. Every id is checked against a plain-id
pattern and the provider's family pattern before it can reach an argv, a
release date is kept only when it is a plain date, and a catalog that cannot
be read raises WatchError, never an empty answer. A pinned provider whose
known models still exist but whose pattern now matches nothing also raises:
the naming scheme may have changed, and an empty scan would read as "no new
model".

Stdlib only: this runs under a bare `python3` in CI.
"""

from __future__ import annotations

import http.client
import re
import time
import urllib.parse
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import NamedTuple

from model_watch_registry import (
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    MODEL_ID_RE,
    JsonObject,
    NewModel,
    Provider,
    Registry,
    WatchError,
    parse_json,
)

RELEASE_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
MAX_CATALOG_BYTES = 32 * 1024 * 1024
CATALOG_TIMEOUT_S = 30
CATALOG_DEADLINE_S = 120
READ_CHUNK = 64 * 1024
HTTP_OK = 200

#: `fetch(url)` returns the response body. Tests inject a stub.
Fetch = Callable[[str], bytes]


class ProviderScan(NamedTuple):
    """How many catalog ids a provider had, and how many were in its pinned family."""

    provider: str
    catalog_ids: int
    matched: int


class Scan(NamedTuple):
    """The new models and the per-provider evidence that the scan saw the family."""

    models: list[NewModel]
    providers: list[ProviderScan]


def _read_capped(
    conn: http.client.HTTPSConnection,
    response: http.client.HTTPResponse,
    deadline: float,
    clock: Callable[[], float],
) -> bytes:
    sock = getattr(conn, "sock", None)
    chunks: list[bytes] = []
    size = 0
    while size <= MAX_CATALOG_BYTES:
        left = deadline - clock()
        if left < 0:
            msg = f"catalog UNAVAILABLE: read passed the {CATALOG_DEADLINE_S}s deadline"
            raise WatchError(msg, EXIT_EXTERNAL)
        if sock is not None:
            sock.settimeout(max(0.1, min(CATALOG_TIMEOUT_S, left)))
        chunk = response.read1(min(READ_CHUNK, MAX_CATALOG_BYTES + 1 - size))
        if not chunk:
            break
        chunks.append(chunk)
        size += len(chunk)
    return b"".join(chunks)


def fetch_url(
    url: str,
    *,
    clock: Callable[[], float] = time.monotonic,
    connect: Callable[..., http.client.HTTPSConnection] = http.client.HTTPSConnection,
) -> bytes:
    """GET an https URL with a timeout, a wall-clock deadline, and a size cap. The default `Fetch`.

    `clock` and `connect` are test seams.

    Returns:
        The response body, at most one byte past the cap so the caller can see it overflow.

    Raises:
        WatchError: The URL is not https or does not parse, the server answers other than
            200, or the read passes `CATALOG_DEADLINE_S` (exit code 3).
    """
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port
    except ValueError as exc:
        msg = f"catalog URL does not parse: {url}: {exc}"
        raise WatchError(msg, EXIT_EXTERNAL) from exc
    if parts.scheme != "https" or not parts.hostname:
        msg = f"catalog URL must be https: {url}"
        raise WatchError(msg, EXIT_EXTERNAL)
    target = parts.path or "/"
    if parts.query:
        target = f"{target}?{parts.query}"
    # Connect and the request headers are bounded by the CATALOG_TIMEOUT_S socket
    # timeout, not by the deadline. The deadline bounds the body read loop, where
    # each read gets a socket timeout that never outlasts the time left.
    deadline = clock() + CATALOG_DEADLINE_S
    conn = connect(parts.hostname, port, timeout=CATALOG_TIMEOUT_S)
    try:
        conn.request(
            "GET", target, headers={"User-Agent": "model-watch", "Accept": "application/json"}
        )
        response = conn.getresponse()
        if response.status != HTTP_OK:
            msg = f"catalog answered HTTP {response.status}"
            raise WatchError(msg, EXIT_EXTERNAL)
        return _read_capped(conn, response, deadline, clock)
    finally:
        conn.close()


def _read_source(source: str, fetch: Fetch) -> bytes:
    if source.startswith("https://"):
        return fetch(source)
    if "://" in source:
        msg = f"catalog source must be https or a file path: {source}"
        raise WatchError(msg, EXIT_EXTERNAL)
    with Path(source).open("rb") as handle:
        return handle.read(MAX_CATALOG_BYTES + 1)


def load_catalog(source: str, fetch: Fetch = fetch_url) -> JsonObject:
    """Read the catalog from an https URL or a local file.

    Returns:
        The catalog as a JSON object.

    Raises:
        WatchError: The catalog is unavailable, too large, or not a JSON object (exit code 3).
    """
    try:
        body = _read_source(source, fetch)
    except (OSError, http.client.HTTPException) as exc:
        msg = f"catalog UNAVAILABLE: {exc}"
        raise WatchError(msg, EXIT_EXTERNAL) from exc
    if len(body) > MAX_CATALOG_BYTES:
        msg = f"catalog is larger than {MAX_CATALOG_BYTES} bytes"
        raise WatchError(msg, EXIT_EXTERNAL)
    try:
        data = parse_json(body)
    except ValueError as exc:
        msg = f"catalog UNAVAILABLE: not valid JSON: {exc}"
        raise WatchError(msg, EXIT_EXTERNAL) from exc
    if not isinstance(data, dict):
        msg = "catalog is not a JSON object"
        raise WatchError(msg, EXIT_EXTERNAL)
    return data


def _provider_models(catalog: JsonObject, provider: Provider) -> JsonObject:
    entry = catalog.get(provider.catalog_key)
    models = entry.get("models") if isinstance(entry, dict) else None
    if not isinstance(models, dict) or not models:
        msg = f"catalog has no models for pinned provider {provider.catalog_key!r}"
        raise WatchError(msg, EXIT_EXTERNAL)
    return models


def _require_family(registry: Registry, provider: Provider, matched: int) -> None:
    known = any(provider.pattern.fullmatch(model_id) for model_id in registry.known_models)
    if known and matched == 0:
        msg = (
            f"provider {provider.name}: model_pattern matched 0 catalog ids; "
            "the naming scheme may have changed"
        )
        raise WatchError(msg, EXIT_EXTERNAL)


def scan(registry: Registry, catalog: JsonObject, handled: Iterable[str]) -> Scan:
    """Find the ids in each pinned family that no registry entry or watch issue covers.

    A pinned provider that is absent from the catalog fails closed: an empty
    answer there would read as "no new model" when nothing was checked. So
    does a provider with known models whose pattern matches no catalog id
    (a `WatchError` with exit code 3 in both cases).

    Returns:
        The new models, oldest release first, and each provider's id counts.
    """
    seen = set(registry.known_models) | set(handled)
    found: list[NewModel] = []
    counts: list[ProviderScan] = []
    for provider in registry.providers:
        models = _provider_models(catalog, provider)
        matched = 0
        for model_id, raw_info in models.items():
            if not MODEL_ID_RE.fullmatch(model_id) or not provider.pattern.fullmatch(model_id):
                continue
            matched += 1
            if model_id in seen:
                continue
            info = raw_info if isinstance(raw_info, dict) else {}
            name = str(info.get("name") or model_id)[:80]
            date = info.get("release_date")
            released = (
                date if isinstance(date, str) and RELEASE_DATE_RE.fullmatch(date) else "unknown"
            )
            found.append(NewModel(provider.name, model_id, name, released))
        _require_family(registry, provider, matched)
        counts.append(ProviderScan(provider.name, len(models), matched))
    return Scan(sorted(found, key=lambda m: (m.release_date, m.model)), counts)


def detect(registry: Registry, catalog: JsonObject, handled: Iterable[str]) -> list[NewModel]:
    """Find the new models only. See `scan`.

    Returns:
        The new models, oldest release first.
    """
    return scan(registry, catalog, handled).models


def forced_models(registry: Registry, ids: Sequence[str]) -> list[NewModel]:
    """Turn `--model` ids into targets.

    Returns:
        One target per id, with no catalog name or release date.

    Raises:
        WatchError: An id is not a plain id in a pinned family (exit code 2).
    """
    targets: list[NewModel] = []
    for model_id in ids:
        provider = next((p for p in registry.providers if p.pattern.fullmatch(model_id)), None)
        if not MODEL_ID_RE.fullmatch(model_id) or provider is None:
            msg = f"--model {model_id!r} is not an id in a pinned family"
            raise WatchError(msg, EXIT_CONFIG)
        targets.append(NewModel(provider.name, model_id, model_id, "unknown"))
    return targets
