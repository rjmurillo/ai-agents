#!/usr/bin/env python3
"""Registry, catalog, detection, and shared types for `model_watch.py` (issue #8325).

The registry names the pinned providers, the model ids already seen, and the
enrolled corpora. The catalog is third-party data, so every id is checked
against a plain-id pattern and the provider's family pattern before it can
reach an argv. A catalog that cannot be read raises WatchError, never an
empty answer.

Run directly to check a hand-edited registry:
    python3 scripts/eval/model_watch_registry.py [path]

Exit codes (AGENTS.md): 0 ok, 2 config (the registry is invalid).
"""

from __future__ import annotations

import http.client
import json
import re
import sys
import time
import urllib.parse
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import NamedTuple, TypeAlias

EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3

DEFAULT_REGISTRY = Path("evals/model-watch/registry.json")
MODEL_ID_RE = re.compile(r"^[a-z0-9][a-z0-9.-]{0,63}$", re.ASCII)
REFSPEC_RE = re.compile(r"^refs/pull/\d{1,7}/head$", re.ASCII)
RUNNER_RE = re.compile(r"^scripts/eval/[A-Za-z0-9_-]+\.py$", re.ASCII)
METRIC_PATH_RE = re.compile(r"^[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+)*$", re.ASCII)
CORPUS_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$", re.ASCII)
RELEASE_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
MAX_CATALOG_BYTES = 32 * 1024 * 1024
CATALOG_TIMEOUT_S = 30
CATALOG_DEADLINE_S = 120
READ_CHUNK = 64 * 1024
HTTP_OK = 200
TAIL_CHARS = 400

#: `fetch(url)` returns the response body. Tests inject a stub.
Fetch = Callable[[str], bytes]


JsonValue: TypeAlias = "str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None"
JsonObject: TypeAlias = "dict[str, JsonValue]"


class WatchError(Exception):
    """A run-ending problem. `exit_code` is EXIT_CONFIG or EXIT_EXTERNAL."""

    def __init__(self, message: str, exit_code: int) -> None:
        """Keep the message and the process exit code that `main` returns."""
        super().__init__(message)
        self.exit_code = exit_code


class CorpusError(Exception):
    """One corpus step failed. `reason` goes into that corpus's report row."""

    def __init__(self, reason: str) -> None:
        """Keep the one-line reason for the report."""
        super().__init__(reason)
        self.reason = reason


class Provider(NamedTuple):
    """One pinned provider: its key in the catalog and the id family to watch."""

    name: str
    catalog_key: str
    pattern: re.Pattern[str]


class Corpus(NamedTuple):
    """One enrolled corpus: how to run it and where its saved baseline lives."""

    id: str
    auto_run: bool
    runner: str
    args: tuple[str, ...]
    prepare_fetch: tuple[str, ...]
    baseline: str
    metrics: dict[str, str]
    smoke_args: tuple[str, ...] = ()
    error_paths: tuple[str, ...] = ()


class Registry(NamedTuple):
    """The parsed registry plus the raw JSON, so `auto-runs` can write it back."""

    path: Path
    catalog_url: str
    providers: list[Provider]
    known_models: frozenset[str]
    corpora: list[Corpus]
    raw: JsonObject


class NewModel(NamedTuple):
    """A catalog id in a pinned family that no registry entry or issue covers."""

    provider: str
    model: str
    name: str
    release_date: str


def _str_list(
    value: JsonValue, where: str, pattern: re.Pattern[str] | None = None
) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        msg = f"{where} must be a list of strings"
        raise WatchError(msg, EXIT_CONFIG)
    items = tuple(item for item in value if isinstance(item, str))
    bad = [item for item in items if pattern is not None and not pattern.fullmatch(item)]
    if bad:
        msg = f"{where} has invalid entries: {bad[:3]}"
        raise WatchError(msg, EXIT_CONFIG)
    return items


def parse_json(text: str | bytes) -> JsonValue:
    """Parse JSON that a child, a file, or the network produced.

    Returns:
        The parsed value.

    Raises:
        ValueError: The text is not JSON, has an oversized number, or nests too deeply.
    """
    try:
        value: JsonValue = json.loads(text)
    except RecursionError as exc:
        msg = "JSON nests too deeply"
        raise ValueError(msg) from exc
    return value


def _optional_str_list(
    obj: JsonObject, key: str, where: str, pattern: re.Pattern[str] | None = None
) -> tuple[str, ...]:
    if key not in obj:
        return ()
    return _str_list(obj[key], f"{where}.{key}", pattern)


def _object_list(obj: JsonObject, key: str) -> list[JsonValue]:
    value = obj.get(key)
    if not value:
        return []
    if not isinstance(value, list):
        msg = f"registry.{key} must be a list"
        raise WatchError(msg, EXIT_CONFIG)
    return value


def _require_str(obj: JsonObject, key: str, where: str) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value:
        msg = f"{where}.{key} must be a non-empty string"
        raise WatchError(msg, EXIT_CONFIG)
    return value


def _require_bool(obj: JsonObject, key: str, where: str) -> bool:
    match obj.get(key):
        case bool() as flag:
            return flag
        case _:
            msg = f"{where}.{key} must be true or false"
            raise WatchError(msg, EXIT_CONFIG)


def _require_object(raw: JsonValue, where: str) -> JsonObject:
    if not isinstance(raw, dict):
        msg = f"{where} must be an object"
        raise WatchError(msg, EXIT_CONFIG)
    return raw


def _parse_provider(raw: JsonValue, index: int) -> Provider:
    where = f"providers[{index}]"
    obj = _require_object(raw, where)
    source = _require_str(obj, "model_pattern", where)
    try:
        pattern = re.compile(source, re.ASCII)
    except re.error as exc:
        msg = f"{where}.model_pattern does not compile: {exc}"
        raise WatchError(msg, EXIT_CONFIG) from exc
    return Provider(
        _require_str(obj, "name", where), _require_str(obj, "catalog_key", where), pattern
    )


def _parse_metrics(raw: JsonValue, where: str) -> dict[str, str]:
    if not isinstance(raw, dict) or not raw:
        msg = f"{where}.metrics must be a non-empty object"
        raise WatchError(msg, EXIT_CONFIG)
    paths = {name: path for name, path in raw.items() if isinstance(path, str)}
    bad = [name for name in raw if name not in paths or not METRIC_PATH_RE.fullmatch(paths[name])]
    if bad:
        msg = f"{where}.metrics.{bad[0]} must be a dotted JSON path"
        raise WatchError(msg, EXIT_CONFIG)
    return paths


def _parse_corpus(raw: JsonValue, index: int) -> Corpus:
    where = f"corpora[{index}]"
    obj = _require_object(raw, where)
    corpus_id = _require_str(obj, "id", where)
    if not CORPUS_ID_RE.fullmatch(corpus_id):
        msg = f"{where}.id {corpus_id!r} is not a lowercase slug"
        raise WatchError(msg, EXIT_CONFIG)
    runner = _require_str(obj, "runner", where)
    if not RUNNER_RE.fullmatch(runner):
        msg = f"{where}.runner must be a script directly under scripts/eval/"
        raise WatchError(msg, EXIT_CONFIG)
    return Corpus(
        id=corpus_id,
        auto_run=_require_bool(obj, "auto_run", where),
        runner=runner,
        args=_optional_str_list(obj, "args", where),
        prepare_fetch=_optional_str_list(obj, "prepare_fetch", where, REFSPEC_RE),
        baseline=_require_str(obj, "baseline", where),
        metrics=_parse_metrics(obj.get("metrics"), where),
        smoke_args=_optional_str_list(obj, "smoke_args", where),
        error_paths=_optional_str_list(obj, "error_paths", where, METRIC_PATH_RE),
    )


def _read_json_object(path: Path) -> JsonObject:
    try:
        raw = parse_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        msg = f"cannot read registry {path}: {exc}"
        raise WatchError(msg, EXIT_CONFIG) from exc
    return _require_object(raw, "registry")


def load_registry(path: Path) -> Registry:
    """Parse and check the registry.

    Returns:
        The parsed registry, with the raw JSON kept for `auto-runs` writes.

    Raises:
        WatchError: The file is unreadable or any field is invalid (exit code 2).
    """
    raw = _read_json_object(path)
    catalog_url = _require_str(raw, "catalog_url", "registry")
    if not catalog_url.startswith("https://"):
        msg = "registry.catalog_url must use https"
        raise WatchError(msg, EXIT_CONFIG)
    providers = [_parse_provider(p, i) for i, p in enumerate(_object_list(raw, "providers"))]
    corpora = [_parse_corpus(c, i) for i, c in enumerate(_object_list(raw, "corpora"))]
    if not providers or not corpora:
        msg = "registry needs at least one provider and one corpus"
        raise WatchError(msg, EXIT_CONFIG)
    if len({c.id for c in corpora}) != len(corpora):
        msg = "registry has duplicate corpus ids"
        raise WatchError(msg, EXIT_CONFIG)
    known = _optional_str_list(raw, "known_models", "registry", MODEL_ID_RE)
    return Registry(path, catalog_url, providers, frozenset(known), corpora, raw)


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
        WatchError: The URL is not https, the server answers other than 200, or the read
            passes `CATALOG_DEADLINE_S` (exit code 3).
    """
    parts = urllib.parse.urlsplit(url)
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
    conn = connect(parts.hostname, parts.port, timeout=CATALOG_TIMEOUT_S)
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
    return Path(source).read_bytes()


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


def detect(registry: Registry, catalog: JsonObject, handled: Iterable[str]) -> list[NewModel]:
    """Find the ids in each pinned family that no registry entry or watch issue covers.

    A pinned provider that is absent from the catalog fails closed: an empty
    answer there would read as "no new model" when nothing was checked.

    Returns:
        The new models, oldest release first.
    """
    seen = set(registry.known_models) | set(handled)
    found: list[NewModel] = []
    for provider in registry.providers:
        for model_id, raw_info in _provider_models(catalog, provider).items():
            if (
                model_id in seen
                or not MODEL_ID_RE.fullmatch(model_id)
                or not provider.pattern.fullmatch(model_id)
            ):
                continue
            info = raw_info if isinstance(raw_info, dict) else {}
            name = str(info.get("name") or model_id)[:80]
            date = info.get("release_date")
            released = (
                date if isinstance(date, str) and RELEASE_DATE_RE.fullmatch(date) else "unknown"
            )
            found.append(NewModel(provider.name, model_id, name, released))
    return sorted(found, key=lambda m: (m.release_date, m.model))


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


def metric_at(data: JsonValue, path: str) -> float | None:
    """Read the number at a dotted JSON path.

    Returns:
        The number, or None when a step is missing or the leaf is not a number.
    """
    node = data
    for key in path.split("."):
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    match node:
        case bool():
            return None
        case int() | float():
            return float(node)
        case _:
            return None


class RunResult(NamedTuple):
    """Exit code and captured output of one command."""

    returncode: int
    stdout: str
    stderr: str


#: `run_cmd(argv, timeout_s)` runs one fixed argv with no shell. Tests inject a stub.
RunCmd = Callable[[Sequence[str], int], RunResult]


def tail_text(text: str) -> str:
    """Collapse whitespace and keep the last `TAIL_CHARS` characters.

    Returns:
        The tail, safe to put in a one-line report cell.
    """
    return " ".join(text.split())[-TAIL_CHARS:]


def main(argv: Sequence[str] | None = None) -> int:
    """Check one registry file and print its corpus count.

    Returns:
        EXIT_OK when the registry is valid, EXIT_CONFIG when it is not.
    """
    args = list(argv if argv is not None else sys.argv[1:])
    path = Path(args[0]) if args else DEFAULT_REGISTRY
    try:
        registry = load_registry(path)
    except WatchError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return exc.exit_code
    print(f"{path}: {len(registry.corpora)} corpora, {len(registry.known_models)} known models")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
