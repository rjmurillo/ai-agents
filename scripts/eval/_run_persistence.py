# taste-lint: ignore complexity (the line-based branch counter crossed the limit after ruff format)
# taste-lint: ignore file-size
#
# file-size suppression rationale: this module is the single owner of the
# runs.jsonl on-disk contract, and most of its bulk is the documentation of
# that contract: every corrupt shape, failure mode, and exit-code mapping is
# recorded next to the guard that enforces it. Splitting the parse path from
# the write path to satisfy a line count would separate the two halves of one
# round-trip invariant. If the module grows real new responsibilities, split
# by responsibility then, not by line count.
"""RunPersistence: idempotent JSONL writer for eval-agent-vs-baseline.

DESIGN-004 §5.5, REQ-004 AC-9. Records are appended one per line to
`runs.jsonl` under `evals/security-spike/runs/<RUN_ID>/`. The
`(fixture_id, variant, run_index)` triple is the idempotency key.

Two modes (DESIGN-004 §Failure Modes):
- **Fresh-run**: opening an already-populated `runs.jsonl` raises
  `RunDirectoryNotFreshError`. Any later collision in the loop raises
  `DuplicateRunError`. An unsupported `schemaVersion` raises
  `_eval_agent_types.SchemaVersionError`. A `runs.jsonl` line that does not parse, or
  parses but lacks an identity field, raises
  `MalformedRunRecordError`. The runner maps `DuplicateRunError` to
  exit 1 (logic) and `_eval_agent_types.SchemaVersionError` plus
  `MalformedRunRecordError` to exit 2 (config) per AGENTS.md
  exit-code contract and DESIGN-004 §Failure Modes.
- **Resume**: existing records are loaded; `is_completed(...)` reports
  True only for triples whose prior record was `outcome="success"`.
  Errored triples are retried by default. The writer skips silently
  when the same successful triple is asked to write a second time.

Atomic write: each append happens via write-temp-then-rename of the
JSONL file (small, append-only) to avoid partial lines when the process
is interrupted between bytes.
"""

from __future__ import annotations

import dataclasses
import io
import json
import math
import os
import stat
import sys
import time
import uuid
from collections.abc import Iterable
from contextlib import ExitStack, contextmanager, suppress
from dataclasses import asdict
from itertools import groupby
from operator import attrgetter
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import _copilot_windows_files
import _eval_agent_types
import _plan_runner
import _report_aggregator
import _report_writer
from _eval_agent_types import RunRecord

if TYPE_CHECKING:
    from collections.abc import Callable, Generator


class DuplicateRunError(Exception):
    """Raised when a fresh-run mode write hits an already-recorded triple.

    Maps to runner exit code 1 (logic). The cause is in-process: two
    write attempts at the same `(fixture_id, variant, run_index)`
    triple within one runner invocation. An on-disk format defect
    (corrupt JSON, missing identity field) is a different failure
    class; see `MalformedRunRecordError`.
    """


class MalformedRunRecordError(Exception):
    """Raised when an existing `runs.jsonl` line cannot be parsed back
    into a `RunRecord`.

    Triggers: invalid JSON; a top-level record missing one of the
    identity fields (`fixture_id`, `variant`, `run_index`). Maps to
    runner exit code 2 (config) per DESIGN-004 §Failure Modes; this is
    on-disk corruption, not a logic-class duplicate. Includes the
    JSONL path, the offending line number, and the missing field name
    so an operator can repair the file.
    """


class RunDirectoryNotFreshError(Exception):
    """Raised when fresh-run mode opens a run dir whose `runs.jsonl` is
    already populated. Mixed prompt SHAs and silently skipped triples are
    only safe under explicit `--resume`."""


class RunSeedMismatchError(Exception):
    """Raised when resume attempts to mix records written with another seed."""


# Public to make the format obvious at the call site and to give tests a
# stable name to reference.
RUNS_FILENAME = "runs.jsonl"
SUPPORTED_RUN_RECORD_SCHEMA_VERSIONS = (1, _eval_agent_types.RUN_RECORD_SCHEMA_VERSION)
_REQUIRED_RUN_RECORD_FIELDS = (
    "fixture_id",
    "variant",
    "run_index",
    "model_id",
    "prompt_sha",
    "prompt_ref",
    "fixture_sha",
    "raw_response",
    "assertions",
    "outcome",
    "latency_ms",
    "tokens_in",
    "tokens_out",
    "error_category",
    "attempts",
    "tokens_estimated",
)


def _record_key(record: RunRecord) -> tuple[str, str, int]:
    return (record.fixture_id, record.variant, record.run_index)


def _record_to_json_line(record: RunRecord) -> str:
    """Serialize a RunRecord to one JSON line. `assertions` is a list of
    _eval_agent_types.AssertionResult dataclasses; flatten via `asdict` so the JSON shape
    matches DESIGN-004 §5.5 verbatim. `schemaVersion` is renamed from the
    internal `schema_version` attribute on serialization."""
    payload: dict[str, Any] = asdict(record)
    payload["schemaVersion"] = payload.pop("schema_version")
    # _eval_agent_types.AssertionKind is a `str, Enum` mixin (not stdlib StrEnum); asdict
    # leaves it as the enum object on nested dataclasses, which json
    # cannot serialize. Coerce to its string value here.
    for assertion in payload.get("assertions", []):
        kind = assertion.get("kind")
        if hasattr(kind, "value"):
            assertion["kind"] = kind.value
    return json.dumps(payload, sort_keys=True)


def _strict_bool(payload: dict[str, Any], field: str, line_context: str) -> bool:
    value = payload.get(field)
    if not isinstance(value, bool):
        raise MalformedRunRecordError(
            f"{line_context} field {field!r} has wrong type "
            f"(expected bool, got {type(value).__name__})"
        )
    return value


def _strict_int(payload: dict[str, Any], field: str, line_context: str) -> int:
    value = payload.get(field)
    if not isinstance(value, int) or isinstance(value, bool):
        raise MalformedRunRecordError(
            f"{line_context} field {field!r} has wrong type "
            f"(expected int, got {type(value).__name__})"
        )
    return value


def _strict_number(payload: dict[str, Any], field: str, line_context: str) -> int | float:
    value = payload.get(field)
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        raise MalformedRunRecordError(
            f"{line_context} field {field!r} has wrong type "
            f"(expected finite number, got {type(value).__name__})"
        )
    return value


def _strict_str(payload: dict[str, Any], field: str, line_context: str) -> str:
    value = payload.get(field)
    if not isinstance(value, str):
        raise MalformedRunRecordError(
            f"{line_context} field {field!r} has wrong type "
            f"(expected str, got {type(value).__name__})"
        )
    return value


def _strict_optional_str(payload: dict[str, Any], field: str, line_context: str) -> str | None:
    value = payload.get(field)
    if value is not None and not isinstance(value, str):
        raise MalformedRunRecordError(
            f"{line_context} field {field!r} has wrong type "
            f"(expected str or null, got {type(value).__name__})"
        )
    return value


def _normalize_seed(payload: dict[str, Any], schema_version: int) -> None:
    if schema_version == 1 and "seed" not in payload:
        payload["seed"] = 0


def _validate_assertions(
    payload: dict[str, Any], line_context: str
) -> list[_eval_agent_types.AssertionResult]:
    raw_assertions = payload.get("assertions")
    if not isinstance(raw_assertions, list):
        raise MalformedRunRecordError(
            f"{line_context} field 'assertions' has wrong type "
            f"(expected list, got {type(raw_assertions).__name__})"
        )
    if payload.get("outcome") == "success" and not raw_assertions:
        raise MalformedRunRecordError(
            f"{line_context} successful record must include non-empty assertions"
        )
    assertions: list[_eval_agent_types.AssertionResult] = []
    for index, assertion in enumerate(raw_assertions):
        if not isinstance(assertion, dict):
            raise MalformedRunRecordError(
                f"{line_context} assertion {index} has wrong type "
                f"(expected object, got {type(assertion).__name__})"
            )
        if "kind" not in assertion:
            raise MalformedRunRecordError(f"{line_context} assertion {index} missing field: kind")
        assertions.append(
            _eval_agent_types.AssertionResult(
                kind=_eval_agent_types.AssertionKind(assertion["kind"]),
                pattern=assertion.get("pattern"),
                expected_value=assertion.get("expected_value"),
                passed=_strict_bool(assertion, "passed", f"{line_context} assertion {index}"),
                extracted=assertion.get("extracted"),
            )
        )
    return assertions


def _validate_payload(payload: dict[str, Any], line_context: str) -> None:
    missing = [field for field in _REQUIRED_RUN_RECORD_FIELDS if field not in payload]
    if missing:
        raise MalformedRunRecordError(
            f"{line_context} missing required field(s): {', '.join(missing)}"
        )
    _strict_str(payload, "fixture_id", line_context)
    _strict_str(payload, "variant", line_context)
    _strict_int(payload, "run_index", line_context)
    _strict_str(payload, "model_id", line_context)
    _strict_str(payload, "prompt_sha", line_context)
    _strict_str(payload, "prompt_ref", line_context)
    _strict_str(payload, "fixture_sha", line_context)
    # `RunRecord.raw_response` is `str | None` (DESIGN-004): error-path
    # records are written with `raw_response=None`, so requiring `str`
    # here would fail closed on legitimate error records during resume.
    _strict_optional_str(payload, "raw_response", line_context)
    _strict_str(payload, "outcome", line_context)
    _strict_number(payload, "latency_ms", line_context)
    _strict_int(payload, "tokens_in", line_context)
    _strict_int(payload, "tokens_out", line_context)
    _strict_int(payload, "attempts", line_context)
    _strict_bool(payload, "tokens_estimated", line_context)
    seed = payload.get("seed")
    if seed is not None and (not isinstance(seed, int) or isinstance(seed, bool)):
        raise MalformedRunRecordError(
            f"{line_context} field 'seed' has wrong type "
            f"(expected int or null, got {type(seed).__name__})"
        )
    fingerprint = payload.get("system_fingerprint")
    if fingerprint is not None and not isinstance(fingerprint, str):
        raise MalformedRunRecordError(
            f"{line_context} field 'system_fingerprint' has wrong type "
            f"(expected str or null, got {type(fingerprint).__name__})"
        )


def _parse_record(line: str) -> RunRecord | None:
    """Parse one JSONL line back to a RunRecord. Returns None on blank lines.

    Re-hydrates `_eval_agent_types.AssertionResult` from the nested dicts so downstream
    consumers (the report aggregator) can call `.passed` directly.

    Raises `_eval_agent_types.SchemaVersionError` on incompatible `schemaVersion`. Version 1 is
    read for compatibility and normalized with v2 optional provenance defaults.

    Raises `MalformedRunRecordError` when the line parses as JSON but does not
    describe a record. Everything below the `json.loads` is decoding untrusted
    on-disk data, so a wrong shape is an operator-repair problem, which the CLI
    maps to EXIT_CONFIG. Without the guard those shapes escaped as bare
    `ValueError`, `KeyError`, or `TypeError` and bypassed that contract.
    """
    line = line.strip()
    if not line:
        return None
    payload = json.loads(line)
    if not isinstance(payload, dict):
        raise MalformedRunRecordError(
            f"record does not describe a run: top-level JSON is "
            f"{type(payload).__name__}, expected object"
        )
    schema_version = payload.pop("schemaVersion", None)
    if schema_version not in SUPPORTED_RUN_RECORD_SCHEMA_VERSIONS:
        raise _eval_agent_types.SchemaVersionError(
            f"unsupported schemaVersion={schema_version!r} on record "
            f"(supported: {sorted(SUPPORTED_RUN_RECORD_SCHEMA_VERSIONS)})"
        )
    if isinstance(schema_version, bool):
        raise _eval_agent_types.SchemaVersionError(
            f"unsupported schemaVersion={schema_version!r} on record "
            f"(supported: {sorted(SUPPORTED_RUN_RECORD_SCHEMA_VERSIONS)})"
        )
    payload["schema_version"] = schema_version
    payload.setdefault("system_fingerprint", None)
    _normalize_seed(payload, schema_version)
    payload.setdefault("seed", None)
    try:
        _validate_payload(payload, "record")
        payload["assertions"] = _validate_assertions(payload, "record")
        return RunRecord(**payload)
    except (ValueError, KeyError, TypeError) as exc:
        # The rejected detail is echoed for diagnosis and capped, because a
        # corrupt record is attacker-influenced input to the operator's log.
        raise MalformedRunRecordError(
            f"record does not describe a run: {type(exc).__name__}: {str(exc)!r:.160}"
        ) from exc


def read_records(path: Path) -> Iterable[RunRecord]:
    """Read one JSONL snapshot without creating or claiming a run directory.

    Yields:
        Each complete record in snapshot order.
    """
    try:
        fh = path.open(encoding="utf-8")
    except FileNotFoundError:
        return
    with fh:
        yield from _decode_records(fh, path)


def _decode_records(lines: Iterable[str], path: Path) -> Iterable[RunRecord]:
    for line_no, line in enumerate(lines, 1):
        try:
            record = _parse_record(line)
        except (_eval_agent_types.SchemaVersionError, MalformedRunRecordError) as exc:
            raise type(exc)(f"{path}: line {line_no}: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise MalformedRunRecordError(
                f"{path}: line {line_no} is not valid JSON ({exc})"
            ) from exc
        if record is not None:
            yield record


@dataclasses.dataclass
class _Counters:
    written: int = 0
    skipped_resume: int = 0


class RunPersistence:
    """JSONL writer with idempotency guard. DESIGN-004 §5.5."""

    def __init__(self, run_dir: Path, *, resume: bool = False, seed: int | None = None) -> None:
        self._run_dir = run_dir
        self._resume = resume
        self._seed = seed
        self._jsonl_path = run_dir / RUNS_FILENAME
        # All triples that already exist on disk, regardless of outcome.
        self._seen: set[tuple[str, str, int]] = set()
        # Triples whose prior outcome was `success`. Drives `is_completed`
        # so `--resume` retries errored runs by default.
        self._completed: set[tuple[str, str, int]] = set()
        self._counters = _Counters()
        run_dir.mkdir(parents=True, exist_ok=True)
        if self._jsonl_path.exists():
            self._load_existing_keys()
            # Fresh-run mode against a non-empty run dir is a protocol
            # violation: it would mix prompt SHAs and silently skip prior
            # triples. Resume must be opt-in.
            if not self._resume and self._seen:
                raise RunDirectoryNotFreshError(
                    f"{self._jsonl_path} already contains "
                    f"{len(self._seen)} record(s); refusing to write in "
                    f"fresh-run mode. Pass --resume <RUN_ID> to continue, "
                    f"or choose a new run directory."
                )

    @property
    def run_dir(self) -> Path:
        return self._run_dir

    @property
    def jsonl_path(self) -> Path:
        return self._jsonl_path

    @property
    def resume_mode(self) -> bool:
        return self._resume

    def _load_existing_keys(self) -> None:
        with self._jsonl_path.open("r", encoding="utf-8") as fh:
            for line_no, line in enumerate(fh, 1):
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    payload = json.loads(stripped)
                except json.JSONDecodeError as exc:
                    raise MalformedRunRecordError(
                        f"{self._jsonl_path}: line {line_no} is not valid JSON ({exc})"
                    ) from exc
                if not isinstance(payload, dict):
                    raise MalformedRunRecordError(
                        f"{self._jsonl_path}: line {line_no} is not a JSON object "
                        f"(got {type(payload).__name__})"
                    )
                # Reject incompatible schemas at resume time, before
                # `_seen`/`_completed` get seeded with rows whose shape
                # the writer would otherwise accept.
                schema_version = payload.get("schemaVersion")
                if schema_version not in SUPPORTED_RUN_RECORD_SCHEMA_VERSIONS or isinstance(
                    schema_version, bool
                ):
                    raise _eval_agent_types.SchemaVersionError(
                        f"{self._jsonl_path}: line {line_no} has "
                        f"schemaVersion={schema_version!r} (supported: "
                        f"{sorted(SUPPORTED_RUN_RECORD_SCHEMA_VERSIONS)})"
                    )
                line_context = f"{self._jsonl_path}: line {line_no}"
                _normalize_seed(payload, cast(int, schema_version))
                existing_seed = payload.get("seed")
                if self._resume and self._seed is not None and existing_seed != self._seed:
                    raise RunSeedMismatchError(
                        f"{self._jsonl_path}: line {line_no} has seed="
                        f"{existing_seed!r}, current seed={self._seed!r}"
                    )
                identity_fields = ("fixture_id", "variant", "run_index")
                key = tuple(payload.get(name) for name in identity_fields)
                if None in key:
                    missing = [
                        name
                        for name, value in zip(identity_fields, key, strict=True)
                        if value is None
                    ]
                    raise MalformedRunRecordError(
                        f"{self._jsonl_path}: line {line_no} missing identity "
                        f"field(s): {', '.join(missing)}"
                    )
                # Identity contract: in-memory keys are (str, str, int)
                # per `_record_key`. A line that types `run_index` as a
                # string (or `fixture_id` as a number) would create a
                # tuple that does not match writes from this process and
                # let an idempotency-equivalent triple slip past the
                # `_seen` guard. Validate types here (after the presence
                # check above so the missing-field error stays multi-field).
                identity_types: tuple[tuple[str, type, object], ...] = (
                    ("fixture_id", str, key[0]),
                    ("variant", str, key[1]),
                    ("run_index", int, key[2]),
                )
                for name, expected_type, value in identity_types:
                    # `bool` is a subclass of `int`; reject it explicitly so
                    # `"run_index": true` cannot pass the int check.
                    if not isinstance(value, expected_type) or (
                        expected_type is int and isinstance(value, bool)
                    ):
                        raise MalformedRunRecordError(
                            f"{self._jsonl_path}: line {line_no} identity field "
                            f"{name!r} has wrong type (expected "
                            f"{expected_type.__name__}, got {type(value).__name__})"
                        )
                record_key = cast(tuple[str, str, int], key)
                if record_key in self._seen:
                    raise MalformedRunRecordError(
                        f"{self._jsonl_path}: line {line_no} duplicates identity {record_key!r}"
                    )
                _validate_payload(payload, line_context)
                _validate_assertions(payload, line_context)
                self._seen.add(record_key)
                if payload.get("outcome") == "success":
                    self._completed.add(record_key)

    def is_completed(self, fixture_id: str, variant: str, run_index: int) -> bool:
        """True only when the prior record was `outcome="success"`.

        Errored triples are NOT considered completed. Under `--resume`,
        callers see them as still-to-run and retry them.
        """
        return (fixture_id, variant, run_index) in self._completed

    def write_record(self, record: RunRecord) -> bool:
        """Append a record. Returns True on write, False on resume-skip.

        Raises `DuplicateRunError` in fresh-run mode if the key already
        exists. Validates `schemaVersion` matches the supported version,
        raising `_eval_agent_types.SchemaVersionError` on mismatch (DESIGN-004 §Failure
        Modes; runner exits with code 2).

        In resume mode, a key whose prior record was `outcome="success"`
        is skipped (returns False). A key whose prior record was
        `outcome="error"` is replaced in place: the errored line is
        removed and the new record is appended.
        """
        if record.schema_version != _eval_agent_types.RUN_RECORD_SCHEMA_VERSION:
            raise _eval_agent_types.SchemaVersionError(
                f"cannot write schemaVersion={record.schema_version}; "
                f"writer requires current version {_eval_agent_types.RUN_RECORD_SCHEMA_VERSION}"
            )
        key = _record_key(record)
        if key in self._seen:
            if self._resume:
                if key in self._completed:
                    self._counters.skipped_resume += 1
                    return False
                # Errored prior record: replace it with the retry.
                self._atomic_replace(key, record)
                if record.outcome == "success":
                    self._completed.add(key)
                self._counters.written += 1
                return True
            raise DuplicateRunError(
                f"duplicate {key} in {self._jsonl_path}; "
                f"each (fixture_id, variant, run_index) must be unique"
            )
        line = _record_to_json_line(record)
        self._atomic_append(line + "\n")
        self._seen.add(key)
        if record.outcome == "success":
            self._completed.add(key)
        self._counters.written += 1
        return True

    def has_records(self) -> bool:
        return bool(self._seen)

    def written_count(self) -> int:
        return self._counters.written

    def skipped_count(self) -> int:
        return self._counters.skipped_resume

    def iter_records(self) -> Iterable[RunRecord]:
        return read_records(self._jsonl_path)

    def _atomic_append(self, payload: str) -> None:
        """Append with write-temp-then-rename.

        Reads the existing file (if any), writes existing+new to a sibling
        temp file, then renames over the original. Avoids torn writes if
        the process is killed between syscalls.
        """
        existing = self._jsonl_path.read_text(encoding="utf-8") if self._jsonl_path.exists() else ""
        _report_writer.write_atomic(self._jsonl_path, existing + payload)

    def _atomic_replace(self, key: tuple[str, str, int], record: RunRecord) -> None:
        """Replace any record matching `key` with `record`, atomically.

        Used when `--resume` retries a triple whose prior outcome was
        `error`. Reads the file, drops every line whose identity triple
        matches, appends the new line, then renames over the original.
        """
        new_line = _record_to_json_line(record) + "\n"
        kept: list[str] = []
        if self._jsonl_path.exists():
            with self._jsonl_path.open("r", encoding="utf-8") as fh:
                for line_no, raw_line in enumerate(fh, 1):
                    stripped = raw_line.strip()
                    if not stripped:
                        continue
                    # Same MalformedRunRecordError contract that
                    # `_load_existing_keys` and `iter_records` honor
                    # (DESIGN-004 §Failure Modes). A partial-write or
                    # corrupt line in `runs.jsonl` MUST surface as a
                    # config-class error, not as an unhandled
                    # `JSONDecodeError` from the resume-retry path.
                    try:
                        payload = json.loads(stripped)
                    except json.JSONDecodeError as exc:
                        raise MalformedRunRecordError(
                            f"{self._jsonl_path}: line {line_no} is not valid JSON ({exc})"
                        ) from exc
                    # Validate identity fields the same way
                    # `_load_existing_keys` does, so a corrupt line
                    # cannot silently slip into `kept` and round-trip
                    # to disk.
                    existing_key = (
                        payload.get("fixture_id"),
                        payload.get("variant"),
                        payload.get("run_index"),
                    )
                    if None in existing_key:
                        raise MalformedRunRecordError(
                            f"{self._jsonl_path}: line {line_no} missing identity field"
                        )
                    if existing_key == key:
                        continue
                    if not raw_line.endswith("\n"):
                        raw_line += "\n"
                    kept.append(raw_line)

        _report_writer.write_atomic(self._jsonl_path, "".join(kept) + new_line)


POLL_SECONDS = 1.0
WATCH_STATE_FILENAME = "watch.json"
WATCH_EXIT_CODES = frozenset({0, 1, 2, 3, 4, 130})
_WATCH_READ_FLAGS = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)


def terminal_text(value: str | Path | BaseException) -> str:
    return "".join(char if char.isprintable() else ascii(char)[1:-1] for char in str(value))


def _watch_artifact_info(path: Path) -> os.stat_result | None:
    try:
        with os.fdopen(_open_watch_artifact(path), "rb") as stream:
            return _check_watch_descriptor(stream.fileno(), path)
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise WatchArtifactError(path, str(exc)) from exc


@contextmanager
def _pin_watch_parent(path: Path) -> Generator[int, None, None]:
    # Resolve each component relative to a verified directory handle.
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    with ExitStack() as stack:
        directory = os.open(path.anchor, directory_flags)
        stack.callback(os.close, directory)
        for part in path.parts[1:-1]:
            directory = os.open(part, directory_flags, dir_fd=directory)
            stack.callback(os.close, directory)
        yield directory


def _open_watch_artifact(path: Path) -> int:
    if os.name == "nt":
        return cast("int", _copilot_windows_files.open_windows_watch_artifact(path))
    with _pin_watch_parent(path) as directory:
        return os.open(path.name, _WATCH_READ_FLAGS, dir_fd=directory)


def _check_watch_descriptor(descriptor: int, path: Path) -> os.stat_result:
    info = os.fstat(descriptor)
    # An atomic replacement can unlink the old snapshot while it is open.
    if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
        raise WatchArtifactError(path, "expected a regular run artifact with at most one link")
    return info


def _read_watch_text(path: Path) -> str | None:
    try:
        with os.fdopen(_open_watch_artifact(path), encoding="utf-8") as stream:
            _check_watch_descriptor(stream.fileno(), path)
            return stream.read()
    except FileNotFoundError:
        return None
    except (UnicodeError, OSError) as exc:
        raise WatchArtifactError(path, str(exc)) from exc


def _write_watch_state(
    path: Path, basis: str | None, *, exit_code: int | None = None, report_written: bool = False
) -> None:
    contents = json.dumps(
        {"cost_basis": basis, "exit_code": exit_code, "report_written": report_written}
    )
    if os.name == "nt":
        _copilot_windows_files.replace_windows_status(path, contents)
        return

    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    with _pin_watch_parent(path) as directory:
        temporary = f".{path.name}.{uuid.uuid4().hex}.tmp"
        descriptor = os.open(temporary, flags, 0o600, dir_fd=directory)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                stream.write(contents)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path.name, src_dir_fd=directory, dst_dir_fd=directory)
        finally:
            with suppress(FileNotFoundError):
                os.unlink(temporary, dir_fd=directory)


def _cost_per_task(model: str, records: list[RunRecord], basis: str | None) -> str:
    tasks = len(records)
    match basis:
        case "requests":
            return f"{sum(record.attempts for record in records) / tasks:.2f} requests"
        case "usd":
            try:
                cost = _plan_runner.estimate_cost_usd(
                    model,
                    sum(record.tokens_in for record in records),
                    sum(record.tokens_out for record in records),
                )
            except _plan_runner.UnsupportedModelError:
                return "unknown"
            return f"${cost / tasks:.6f} USD"
        case _:
            return "unknown"


def _render_model(model: str, records: list[RunRecord], basis: str | None) -> str:
    score = sum(_report_aggregator.per_run_pass_rate(record) for record in records) / len(records)
    cost = _cost_per_task(model, records, basis)
    label = terminal_text(model)
    return f"{label}\t{len(records)}\t{score:.2%}\t{cost}"


def _render_snapshot(records_path: Path, basis: str | None) -> str:
    # Close the journal before scoring so a Windows reader releases the writer's path.
    contents = _read_watch_text(records_path) or ""
    model_id = attrgetter("model_id")
    records = sorted(_decode_records(io.StringIO(contents), records_path), key=model_id)
    if not records:
        return "Waiting for the first task..."
    rows = (_render_model(model, list(group), basis) for model, group in groupby(records, model_id))
    return "\n".join(("Model\tTasks\tMean score\tEstimated cost/task", *rows))


def _snapshot_stamp(path: Path) -> tuple[int, int, int] | None:
    info = _watch_artifact_info(path)
    return (info.st_ino, info.st_mtime_ns, info.st_size) if info else None


WatchMetadata = dict[str, str | int | bool | None]


def _read_object(path: Path) -> WatchMetadata | None:
    contents = _read_watch_text(path)
    if contents is None:
        return None
    try:
        value: WatchMetadata = json.loads(contents)
    except json.JSONDecodeError as exc:
        raise WatchArtifactError(path, str(exc)) from exc
    match value:
        case dict():
            return value
        case _:
            raise WatchArtifactError(path, "expected a JSON object")


def _artifact_basis(metadata: WatchMetadata | None) -> str | None:
    match metadata:
        case {"cost_basis": ("usd" | "requests") as basis}:
            return basis
        case _:
            return None


def _legacy_report_metadata(report_path: Path) -> WatchMetadata | None:
    try:
        return _read_object(report_path.with_name("report.json"))
    except (OSError, WatchArtifactError) as exc:
        print(f"warning: {terminal_text(exc)}", file=sys.stderr)
        return None


def _saved_cost_basis(state_path: Path, report_path: Path) -> str | None:
    try:
        state = _read_object(state_path)
    except (OSError, WatchArtifactError):
        # A missing or damaged billing receipt must not invalidate saved grades.
        return None
    if state is None:
        return _artifact_basis(_legacy_report_metadata(report_path))
    return _artifact_basis(state)


def _terminal_status(state: WatchMetadata, path: Path) -> tuple[bool, int | None]:
    match state:
        case {"exit_code": True | False}:
            pass
        case {"report_written": bool() as written, "exit_code": (int() | None) as code} if (
            code is None or code in WATCH_EXIT_CODES
        ):
            return written, code
    raise WatchArtifactError(path, "invalid run status")


def _legacy_status(report_path: Path) -> tuple[bool, int | None, str | None]:
    if _watch_artifact_info(report_path) is None:
        return False, None, None
    metadata = _legacy_report_metadata(report_path)
    exit_code = 0
    match metadata:
        case {"recommendation": "halt-due-to-flakiness" | "form-factor-invalid"}:
            exit_code = 1
    return True, exit_code, _artifact_basis(metadata)


def watch_run(records_path: Path, state_path: Path, report_path: Path) -> int:
    """Refresh when the atomic JSONL snapshot changes, including on resume.

    Returns:
        The recorded runner exit code, inferred from the report for legacy runs.

    """
    previous = None
    while True:
        state = _read_object(state_path)
        if state is None:
            # Legacy runs use the final Markdown file as the completion signal.
            report_written, exit_code, basis = _legacy_status(report_path)
        else:
            report_written, exit_code = _terminal_status(state, state_path)
            basis = _artifact_basis(state)
        info = _watch_artifact_info(records_path)
        stamp = (info.st_ino, info.st_mtime_ns, info.st_size) if info is not None else None
        snapshot = (stamp, basis)
        if snapshot != previous:
            print(_render_snapshot(records_path, basis), flush=True)
            previous = snapshot
        if exit_code is not None:
            if report_written and _watch_artifact_info(report_path) is not None:
                print(f"Report: {terminal_text(report_path)}", flush=True)
            if exit_code:
                print(f"Eval run exited with code {exit_code}.", file=sys.stderr)
            return exit_code
        time.sleep(POLL_SECONDS)


class WatchArtifactError(MalformedRunRecordError):
    """A JSON report or watch status could not be decoded."""

    def __init__(self, path: Path, detail: str) -> None:
        super().__init__(f"{path}: {detail}")


class RunWatch:
    """Publish billing and completion for a producer the watcher can follow."""

    def __init__(self) -> None:
        self._finish: Callable[[int], None] | None = None

    def start(self, persistence: RunPersistence, report_path: Path, basis: str) -> None:
        state_path = persistence.run_dir / WATCH_STATE_FILENAME
        prior_report = _snapshot_stamp(report_path)
        prior_records = _snapshot_stamp(persistence.jsonl_path)
        previous_basis = (
            _saved_cost_basis(state_path, report_path) if persistence.has_records() else basis
        )
        # A resume may mix billing units when it adds new results.
        live_basis = basis if previous_basis == basis else None

        def finish(exit_code: int) -> None:
            report = _snapshot_stamp(report_path)
            # An interrupt may land after rename and before the in-memory counter updates.
            records_changed = _snapshot_stamp(persistence.jsonl_path) != prior_records
            _write_watch_state(
                state_path,
                live_basis if records_changed else previous_basis,
                exit_code=exit_code,
                report_written=report is not None and report != prior_report,
            )

        self._finish = finish
        _write_watch_state(state_path, live_basis)

    def finish(self, exit_code: int) -> None:
        if self._finish is not None:
            self._finish(exit_code)
