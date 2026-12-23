#!/usr/bin/env python3
"""Registry, catalog, detection, and shared types for `model_watch.py` (issue #8325).

The registry names the pinned providers, the model ids already seen, and the
enrolled corpora. The catalog is third-party data, so every id is checked
against a plain-id pattern and the provider's family pattern before it can
reach an argv. A catalog that cannot be read raises ExternalError, never an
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
import urllib.parse
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_REGISTRY = Path("evals/model-watch/registry.json")
MODEL_ID_RE = re.compile(r"^[a-z0-9][a-z0-9.-]{0,63}$")
REFSPEC_RE = re.compile(r"^refs/pull/\d{1,7}/head$")
RUNNER_RE = re.compile(r"^scripts/eval/[A-Za-z0-9_-]+\.py$")
METRIC_PATH_RE = re.compile(r"^[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+)*$")
CORPUS_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
MAX_CATALOG_BYTES = 32 * 1024 * 1024
CATALOG_TIMEOUT_S = 30
HTTP_OK = 200
TAIL_CHARS = 400

#: `fetch(url)` returns the response body. Tests inject a stub.
Fetch = Callable[[str], bytes]


class ConfigError(Exception):
    """The registry or an argument is invalid (exit 2)."""


class ExternalError(Exception):
    """The catalog or GitHub could not be read or written (exit 3)."""


@dataclass(frozen=True)
class Provider:
    """One pinned provider: its key in the catalog and the id family to watch."""

    name: str
    catalog_key: str
    pattern: re.Pattern[str]


@dataclass(frozen=True)
class Corpus:
    """One enrolled corpus: how to run it and where its saved baseline lives."""

    id: str
    auto_run: bool
    runner: str
    args: tuple[str, ...]
    prepare_fetch: tuple[str, ...]
    baseline: str
    metrics: dict[str, str]
    smoke_args: tuple[str, ...] = ()


@dataclass
class Registry:
    """The parsed registry plus the raw JSON, so `auto-runs` can write it back."""

    path: Path
    catalog_url: str
    providers: list[Provider]
    known_models: frozenset[str]
    corpora: list[Corpus]
    raw: dict[str, Any] = field(repr=False)


@dataclass(frozen=True)
class NewModel:
    """A catalog id in a pinned family that no registry entry or issue covers."""

    provider: str
    model: str
    name: str
    release_date: str


def _str_list(value: object, where: str, pattern: re.Pattern[str] | None = None) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        msg = f"{where} must be a list of strings"
        raise ConfigError(msg)
    bad = [item for item in value if pattern is not None and not pattern.match(item)]
    if bad:
        msg = f"{where} has invalid entries: {bad[:3]}"
        raise ConfigError(msg)
    return tuple(value)


def _require_str(obj: dict[str, Any], key: str, where: str) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value:
        msg = f"{where}.{key} must be a non-empty string"
        raise ConfigError(msg)
    return value


def _require_object(raw: object, where: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        msg = f"{where} must be an object"
        raise ConfigError(msg)
    return raw


def _parse_provider(raw: object, index: int) -> Provider:
    where = f"providers[{index}]"
    obj = _require_object(raw, where)
    source = _require_str(obj, "model_pattern", where)
    try:
        pattern = re.compile(source)
    except re.error as exc:
        msg = f"{where}.model_pattern does not compile: {exc}"
        raise ConfigError(msg) from exc
    return Provider(
        _require_str(obj, "name", where), _require_str(obj, "catalog_key", where), pattern
    )


def _parse_metrics(raw: object, where: str) -> dict[str, str]:
    if not isinstance(raw, dict) or not raw:
        msg = f"{where}.metrics must be a non-empty object"
        raise ConfigError(msg)
    bad = [
        name
        for name, path in raw.items()
        if not isinstance(path, str) or not METRIC_PATH_RE.match(path)
    ]
    if bad:
        msg = f"{where}.metrics.{bad[0]} must be a dotted JSON path"
        raise ConfigError(msg)
    return dict(raw)


def _check_corpus_fields(obj: dict[str, Any], where: str) -> None:
    if not CORPUS_ID_RE.match(_require_str(obj, "id", where)):
        msg = f"{where}.id {obj['id']!r} is not a lowercase slug"
        raise ConfigError(msg)
    if not RUNNER_RE.match(_require_str(obj, "runner", where)):
        msg = f"{where}.runner must be a script directly under scripts/eval/"
        raise ConfigError(msg)
    if not isinstance(obj.get("auto_run"), bool):
        msg = f"{where}.auto_run must be true or false"
        raise ConfigError(msg)


def _parse_corpus(raw: object, index: int) -> Corpus:
    where = f"corpora[{index}]"
    obj = _require_object(raw, where)
    _check_corpus_fields(obj, where)
    return Corpus(
        id=obj["id"],
        auto_run=obj["auto_run"],
        runner=obj["runner"],
        args=_str_list(obj.get("args", []), f"{where}.args"),
        prepare_fetch=_str_list(obj.get("prepare_fetch", []), f"{where}.prepare_fetch", REFSPEC_RE),
        baseline=_require_str(obj, "baseline", where),
        metrics=_parse_metrics(obj.get("metrics"), where),
        smoke_args=_str_list(obj.get("smoke_args", []), f"{where}.smoke_args"),
    )


def _read_json_object(path: Path) -> dict[str, Any]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        msg = f"cannot read registry {path}: {exc}"
        raise ConfigError(msg) from exc
    return _require_object(raw, "registry")


def load_registry(path: Path) -> Registry:
    """Parse and check the registry.

    Returns:
        The parsed registry, with the raw JSON kept for `auto-runs` writes.

    Raises:
        ConfigError: The file is unreadable or any field is invalid.
    """
    raw = _read_json_object(path)
    catalog_url = _require_str(raw, "catalog_url", "registry")
    if not catalog_url.startswith("https://"):
        msg = "registry.catalog_url must use https"
        raise ConfigError(msg)
    providers = [_parse_provider(p, i) for i, p in enumerate(raw.get("providers") or [])]
    corpora = [_parse_corpus(c, i) for i, c in enumerate(raw.get("corpora") or [])]
    if not providers or not corpora:
        msg = "registry needs at least one provider and one corpus"
        raise ConfigError(msg)
    if len({c.id for c in corpora}) != len(corpora):
        msg = "registry has duplicate corpus ids"
        raise ConfigError(msg)
    known = _str_list(raw.get("known_models", []), "registry.known_models", MODEL_ID_RE)
    return Registry(path, catalog_url, providers, frozenset(known), corpora, raw)


def fetch_url(url: str) -> bytes:
    """GET an https URL with a timeout and a size cap. This is the default `Fetch`.

    Returns:
        The response body, at most one byte past the cap so the caller can see it overflow.

    Raises:
        ExternalError: The URL is not https, or the server answers other than 200.
    """
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        msg = f"catalog URL must be https: {url}"
        raise ExternalError(msg)
    target = parts.path or "/"
    if parts.query:
        target = f"{target}?{parts.query}"
    conn = http.client.HTTPSConnection(parts.hostname, parts.port, timeout=CATALOG_TIMEOUT_S)
    try:
        conn.request(
            "GET", target, headers={"User-Agent": "model-watch", "Accept": "application/json"}
        )
        response = conn.getresponse()
        body = response.read(MAX_CATALOG_BYTES + 1)
    finally:
        conn.close()
    if response.status != HTTP_OK:
        msg = f"catalog answered HTTP {response.status}"
        raise ExternalError(msg)
    return body


def _read_source(source: str, fetch: Fetch) -> bytes:
    if source.startswith("https://"):
        return fetch(source)
    if "://" in source:
        msg = f"catalog source must be https or a file path: {source}"
        raise ExternalError(msg)
    return Path(source).read_bytes()


def load_catalog(source: str, fetch: Fetch = fetch_url) -> dict[str, Any]:
    """Read the catalog from an https URL or a local file.

    Returns:
        The catalog as a JSON object.

    Raises:
        ExternalError: The catalog is unavailable, too large, or not a JSON object.
    """
    try:
        body = _read_source(source, fetch)
    except (OSError, http.client.HTTPException) as exc:
        msg = f"catalog UNAVAILABLE: {exc}"
        raise ExternalError(msg) from exc
    if len(body) > MAX_CATALOG_BYTES:
        msg = f"catalog is larger than {MAX_CATALOG_BYTES} bytes"
        raise ExternalError(msg)
    try:
        data = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        msg = f"catalog is not JSON: {exc}"
        raise ExternalError(msg) from exc
    if not isinstance(data, dict):
        msg = "catalog is not a JSON object"
        raise ExternalError(msg)
    return data


def _provider_models(catalog: dict[str, Any], provider: Provider) -> dict[str, Any]:
    entry = catalog.get(provider.catalog_key)
    models = entry.get("models") if isinstance(entry, dict) else None
    if not isinstance(models, dict) or not models:
        msg = f"catalog has no models for pinned provider {provider.catalog_key!r}"
        raise ExternalError(msg)
    return models


def detect(registry: Registry, catalog: dict[str, Any], handled: Iterable[str]) -> list[NewModel]:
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
                or not MODEL_ID_RE.match(model_id)
                or not provider.pattern.match(model_id)
            ):
                continue
            info = raw_info if isinstance(raw_info, dict) else {}
            name = str(info.get("name") or model_id)[:80]
            released = str(info.get("release_date") or "unknown")[:10]
            found.append(NewModel(provider.name, model_id, name, released))
    return sorted(found, key=lambda m: (m.release_date, m.model))


def forced_models(registry: Registry, ids: Sequence[str]) -> list[NewModel]:
    """Turn `--model` ids into targets.

    Returns:
        One target per id, with no catalog name or release date.

    Raises:
        ConfigError: An id is not a plain id in a pinned family.
    """
    targets = []
    for model_id in ids:
        provider = next((p for p in registry.providers if p.pattern.match(model_id)), None)
        if not MODEL_ID_RE.match(model_id) or provider is None:
            msg = f"--model {model_id!r} is not an id in a pinned family"
            raise ConfigError(msg)
        targets.append(NewModel(provider.name, model_id, model_id, "unknown"))
    return targets


def metric_at(data: object, path: str) -> float | None:
    """Read the number at a dotted JSON path.

    Returns:
        The number, or None when a step is missing or the leaf is not a number.
    """
    node = data
    for key in path.split("."):
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    if isinstance(node, bool) or not isinstance(node, int | float):
        return None
    return float(node)


@dataclass(frozen=True)
class RunResult:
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
        0 when the registry is valid, 2 when it is not.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    path = Path(args[0]) if args else DEFAULT_REGISTRY
    try:
        registry = load_registry(path)
    except ConfigError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(f"{path}: {len(registry.corpora)} corpora, {len(registry.known_models)} known models")
    return 0


if __name__ == "__main__":
    sys.exit(main())
