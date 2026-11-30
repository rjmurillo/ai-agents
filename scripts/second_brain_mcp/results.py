"""Compact result shaping and provenance for the MCP contract."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable
from typing import cast

from .client import ServiceError, invalid_upstream
from .models import FactType, VaultReadInput, document_path

MAX_RESULT_BYTES = 24 * 1024
MAX_FACT_CHARS = 2000


def compact(payload: dict[str, object]) -> str:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def wire_size(payload: dict[str, object]) -> int:
    return len(compact(payload).encode("utf-8"))


def object_value(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise invalid_upstream()
    return cast("dict[str, object]", value)


def rows(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        raise invalid_upstream()
    return [object_value(row) for row in value]


def required_text(value: object) -> str:
    if not isinstance(value, str):
        raise invalid_upstream()
    return value


def reference(value: object, max_chars: int = 256) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > max_chars:
        raise invalid_upstream()
    if not value.strip() or any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise invalid_upstream()
    return value


def source_reference(item: dict[str, object]) -> str | None:
    metadata = item.get("metadata")
    if isinstance(metadata, dict):
        return reference(metadata.get("source"), 512)
    return None


def fact_type(item: dict[str, object], allowed: list[FactType]) -> str | None:
    value = item.get("type")
    if value is None:
        return None
    if not isinstance(value, str) or value not in allowed:
        raise invalid_upstream()
    return value


def fact_text(item: dict[str, object]) -> tuple[str, bool]:
    value = required_text(item.get("text"))
    return value[:MAX_FACT_CHARS], len(value) > MAX_FACT_CHARS


def pack_rows(
    base: dict[str, object],
    key: str,
    candidates: Iterable[dict[str, object]],
    limit: int,
    *,
    truncated: bool = False,
) -> dict[str, object]:
    selected: list[dict[str, object]] = []
    result = {**base, key: selected, "truncated": False}
    if wire_size(result) > MAX_RESULT_BYTES:
        raise invalid_upstream()
    for item in candidates:
        if len(selected) >= limit:
            truncated = True
            break
        if wire_size(item) > MAX_RESULT_BYTES:
            raise invalid_upstream()
        selected.append(item)
        if wire_size(result) > MAX_RESULT_BYTES:
            selected.pop()
            truncated = True
            break
        if item.get("text_truncated") is True or item.get("source_facts_truncated") is True:
            truncated = True
    result["truncated"] = truncated
    return result


def recall_item(row: dict[str, object], allowed: list[FactType]) -> dict[str, object]:
    fact_id = reference(row.get("id"))
    if fact_id is None:
        raise invalid_upstream()
    text, clipped = fact_text(row)
    result: dict[str, object] = {
        "id": fact_id,
        "type": fact_type(row, allowed),
        "text": text,
        "document_id": reference(row.get("document_id"), 1024),
        "chunk_id": reference(row.get("chunk_id")),
        "occurred_start": reference(row.get("occurred_start")),
        "occurred_end": reference(row.get("occurred_end")),
        "mentioned_at": reference(row.get("mentioned_at")),
    }
    if clipped:
        result["text_truncated"] = True
    source = source_reference(row)
    if source is not None:
        result["source"] = source
    facts = row.get("source_fact_ids")
    if facts is not None:
        if not isinstance(facts, list):
            raise invalid_upstream()
        result["source_fact_ids"] = [reference(value) for value in facts[:8]]
        if len(facts) > 8:
            result["source_facts_truncated"] = True
    return result


def recall_result(
    data: dict[str, object], bank: str, allowed: list[FactType], limit: int
) -> dict[str, object]:
    return pack_rows(
        {"bank": bank, "fact_types": allowed},
        "items",
        (recall_item(row, allowed) for row in rows(data.get("results"))),
        limit,
    )


def reflection_sources(
    data: dict[str, object], allowed: list[FactType]
) -> tuple[list[dict[str, object]], int]:
    based_on = data.get("based_on")
    if based_on is None:
        return [], 0
    evidence = object_value(based_on)
    sources: list[dict[str, object]] = []
    unidentified = 0
    for kind, key in (
        ("memory", "memories"),
        ("mental_model", "mental_models"),
        ("directive", "directives"),
    ):
        for item in rows(evidence.get(key, [])):
            source_id = reference(item.get("id"))
            document_id = reference(item.get("document_id"), 1024)
            chunk_id = reference(item.get("chunk_id"))
            if source_id is None and document_id is None and chunk_id is None:
                unidentified += 1
                continue
            entry: dict[str, object] = {"kind": kind, "id": source_id}
            if kind == "memory":
                entry.update(
                    type=fact_type(item, allowed), document_id=document_id, chunk_id=chunk_id
                )
                source = source_reference(item)
                if source is not None:
                    entry["source"] = source
            sources.append(entry)
    return sources, unidentified


def reflect_result(
    data: dict[str, object], bank: str, allowed: list[FactType]
) -> dict[str, object]:
    answer = required_text(data.get("text"))
    sources, unidentified = reflection_sources(data, allowed)
    base: dict[str, object] = {
        "bank": bank,
        "fact_types": allowed,
        "unidentified_sources": unidentified,
    }

    # Fit the generated answer before adding source references. Keep its prefix
    # whole in Unicode code points and expose clipping in the result.
    def candidate(length: int) -> dict[str, object]:
        return {**base, "answer": answer[:length], "sources": sources[:1], "truncated": False}

    length = fitting_prefix(answer, candidate)
    return pack_rows(
        {**base, "answer": answer[:length]},
        "sources",
        sources,
        24,
        truncated=length < len(answer) or unidentified > 0,
    )


def vault_search_result(data: dict[str, object], bank: str, limit: int) -> dict[str, object]:
    allowed: list[FactType] = ["world", "experience", "observation"]
    found: set[str] = set()
    candidates: list[dict[str, object]] = []
    for row in rows(data.get("results")):
        document_id = row.get("document_id")
        if document_id is None:
            continue
        if not isinstance(document_id, str):
            raise invalid_upstream()
        if document_id in found:
            continue
        try:
            document_path(document_id)
        except ValueError:
            continue
        fact_id = reference(row.get("id"))
        if fact_id is None:
            raise invalid_upstream()
        text, clipped = fact_text(row)
        found.add(document_id)
        entry: dict[str, object] = {
            "document_id": document_id,
            "fact_id": fact_id,
            "type": fact_type(row, allowed),
            "fact_text": text,
        }
        if clipped:
            entry["text_truncated"] = True
        candidates.append(entry)
    return pack_rows({"bank": bank}, "items", candidates, limit)


def fitting_prefix(text: str, render: Callable[[int], dict[str, object]]) -> int:
    """Find the largest complete-character prefix fitting the JSON byte limit."""
    if wire_size(render(0)) > MAX_RESULT_BYTES:
        raise invalid_upstream()
    if wire_size(render(len(text))) <= MAX_RESULT_BYTES:
        return len(text)
    low, high = 0, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if wire_size(render(middle)) <= MAX_RESULT_BYTES:
            low = middle
        else:
            high = middle - 1
    return low


def vault_read_result(
    data: dict[str, object], bank: str, request: VaultReadInput
) -> dict[str, object]:
    if data.get("id") != request.document_id or data.get("bank_id") != bank:
        raise invalid_upstream()
    if "original_text" not in data:
        raise invalid_upstream()
    value = data["original_text"]
    if value is None:
        raise ServiceError("document_text_unavailable", "Remote document has no original text")
    text = required_text(value)
    content_hash = reference(data.get("content_hash"))
    hash_source = "upstream"
    if content_hash is None:
        content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        hash_source = "derived"
    if request.expected_content_hash is not None and request.expected_content_hash != content_hash:
        raise ServiceError(
            "revision_changed", "Remote document revision changed; restart at offset zero"
        )
    if request.offset > len(text):
        raise ServiceError("invalid_input", "Offset exceeds remote document length")
    next_text = text[request.offset : request.offset + request.max_chars]
    base: dict[str, object] = {
        "bank": bank,
        "document_id": request.document_id,
        "content_hash": content_hash,
        "hash_source": hash_source,
        "updated_at": reference(data.get("updated_at")),
        "offset": request.offset,
        "total_chars": len(text),
    }

    def candidate(length: int) -> dict[str, object]:
        next_offset = request.offset + length
        return {
            **base,
            "text": next_text[:length],
            "next_offset": next_offset if next_offset < len(text) else None,
        }

    length = fitting_prefix(next_text, candidate)
    if next_text and length == 0:
        raise invalid_upstream()
    return candidate(length)
