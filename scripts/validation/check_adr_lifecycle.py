#!/usr/bin/env python3
# taste-lint: ignore file-size
#
# file-size suppression rationale: the rule's own remediation is to split into
# `_helpers.py`, `_types.py`, and `_constants.py`. That is the wrong shape here.
# This is one CLI that owns three coupled invariants (scan the corpus, compare
# per-record violation identities against a frozen baseline, rewrite that baseline atomically),
# and `.claude/rules/unified-software-engineering.md` rejects "shallow
# pass-through layers" and "wrappers that add names but no simplification".
# Splitting an eight-check gate across four modules would put the check list, the
# violation type, and the ratchet arithmetic in different files that must be
# read together to answer any question about the gate. The executable code
# alone, with every docstring stripped, is still well over the 500-line
# ceiling (a volatile exact count is deliberately not repeated here: an
# earlier version pinned this suppression's evidence to a specific line
# count and a specific "eight-check" claim, and both drifted stale on the
# very next edit, Copilot, PR #5209 round-10 review), and those docstrings
# carry the ADR-073 schema reference and the `_split_frontmatter`
# divergence section that `.claude/rules/canonical-source-mirror.md`
# requires. Precedent in this directory: `check_doc_interpreter_portability.py`
# carries the same suppression for the same reason, "one CLI owns scan,
# ratchet, and atomic update invariants". Issue #3779 documents this escape;
# issue #5191 is the work.
"""Ratcheted lifecycle gate over `.project-toolkit/architecture/ADR-NNN-*.md` (issue #5191).

`check_adr_uniqueness.py` is the only other deterministic ADR gate and it reads
filenames alone, so nothing reads what an ADR says about its own lifecycle state.
Every defect in the issue #5191 audit reached `main` unopposed: 59 of 98 records
carry no frontmatter, 6 are `proposed` while `implemented: true`, ADR-091 claims
to supersede ADR-079 while ADR-079 names ADR-092 as its successor, and 7 records
carry frontmatter with no `## Status` section. This gate closes the first,
second, and third of those (`frontmatter-parses`, `implemented-implies-decided`,
restored 2026-11-01, and `supersession-target-exists`). The fourth is
intentionally not a violation: `prose-frontmatter-agree` skips a record with no
`## Status` section instead of flagging it, since ADR-073 makes the frontmatter
enum authoritative (Copilot, PR #5209 round-7 review).

The schema enforced here is ADR-073 (`ADR-073-adr-lifecycle-frontmatter.md`),
which owns the frontmatter block and the rule that the frontmatter wins over
prose on disagreement. This module does not copy either. `LIFECYCLE_STATUSES`
is held to the ADR-073 status enum by
`test_lifecycle_statuses_conform_to_adr_073`. This gate is read-only. It opens
ADR files and never writes one.

Stricter/looser/different than canonical: ADR-073 defers enforcement to
"Phases 3 to 4 (enforce; deferred, consumer-gated)" and warns that a gate
"becomes a tripwire on any un-migrated record". This gate is looser than that
enforcement in the way the ADR's own Phase-2 concern demands: it is a per-check
RATCHET, not a cliff. Every current violation is recorded in
`adr_lifecycle_baseline.json` as a `(check, path)` identity and passes; a
violation whose identity the baseline does not hold fails, even when the
check's total is unchanged (issue #5273). Fixing one record while breaking
another under the same check is a swap, not an improvement. The identity is
`(check, path)` with a multiplicity, so two violations of one check in one
record count twice, but one fixed and one introduced in the same record
under the same check still nets to a pass: `detail` is prose that changes
whenever a message is reworded, so it is not part of the key.
Each run prints which checks sit at zero and could be flipped to zero-tolerance.

Checks, each named so the baseline tracks them separately:

    frontmatter-parses           leading `---` block exists and safe_loads to a mapping
    id-matches-filename          frontmatter `id` equals the filename's ADR number
    status-enum                  status is one of the five lifecycle values
    supersession-reciprocal      X.superseded-by: Y implies Y.supersedes contains X
                                  (both directions), plus no supersession cycles
    supersession-target-exists   every named id resolves to a file; no self-supersession
    proposed-cannot-supersede    a `proposed` record may not declare `supersedes`
    implemented-implies-decided  `implemented: true` requires a status other than `proposed`
    prose-frontmatter-agree      a `## Status` section, when present, opens with the frontmatter
                                  enum and says more than that word (ADR-073, amended 2026-09-29)
    status-edge-consistency      status: superseded iff a superseded-by edge resolves
    cited-paths-exist            an `accepted` record's Decision and Implementation Notes
                                  cite only files that are still tracked (issue #5194)
    section-structure            Context, Decision, and Consequences are each present under a
                                  sanctioned heading: the canonical set or the MADR set
                                  (issue #5196)
    size-cap                     a record may not run past 500 lines; a record already past the
                                  cap may not grow into a further 50-line step
    review-by-format             an optional `review-by` is a calendar date written YYYY-MM-DD
                                  (issue #5193)
    review-by-past-due           a `proposed` or `accepted` record whose `review-by` date has
                                  passed is overdue for its revisit (issue #5193)
    review-by-prose-date         a live record's `review-by` date is also stated in its prose,
                                  so the two places a deadline is written cannot drift apart
                                  (issue #5193)
    proposed-needs-review-by     a `proposed` record carries a `review-by` date, so an
                                  undecided record expires instead of staying open forever
                                  (issue #7638)

`review-by-past-due` and `implemented-implies-decided` are zero-tolerance
(`ZERO_TOLERANCE_CHECKS`): the baseline cannot hold them (issue #7638). An overdue
review fails every run until one edit lands: a `review-by` of today or later that
the prose also states, `accepted` with `review-by: null`, or a closed status. Holding
the review alone does not clear it; record its outcome in the prose. A shipped
record that still reads `proposed` fails until its status moves.
The other checks are ratcheted.

`status-edge-consistency` closes a gap `supersession-reciprocal` leaves open
(Copilot, PR #5209): reciprocity validates edges against each other, never
against the status enum, so a record can read `status: accepted` while its
own `superseded-by` names a live successor, or read `status: superseded`
with no successor at all. `deprecated` is deliberately exempt from the
"superseded needs an edge" direction: ADR-098 documents that status for a
record that shipped and was later abandoned with no specific named
successor, not a supersession.

`cited-paths-exist` closes the gap behind issue #5194: ADR-050 stayed `accepted`
after the script it mandates was deleted, because no check resolved a file path
named in an accepted record. The extraction rules live in `adr_cited_paths.py`.
Only `accepted` records are read; `superseded`, `deprecated`, `rejected`, and
`proposed` records are history or not yet binding, and a gate firing on them is
the tripwire ADR-073 warns about.

`review-by` is the ADR-073 field for a record whose prose commits to a calendar
revisit date. It exists because ADR-002 and ADR-039 sat seven months past a
provisional window that only prose recorded (issue #5193). The two date checks read
the wall clock, so `scan()` and `run()` take an injectable ``today``; the command line
has no flag for it, because a flag would let a branch dodge the gate. A record whose
status is `superseded`, `deprecated`, or `rejected` is history, so its date is moot
and only the format check reads it. For an `accepted` record the field stays optional:
a condition-triggered revisit ("if the eval sets change") is not a date and carries no
`review-by`. A `proposed` record must carry one (`proposed-needs-review-by`, ADR-073
amendment 2026-11-26, issue #7638): an undecided record with no deadline never comes
up for decision, so it can stay `proposed` forever.

`implemented-implies-decided` (`implemented: true` with `status: proposed`) was
removed in PR #5209 on the argument that ADR-073 defines `implemented` as flipping at
first merged change, independent of decision state, and ADR-098 called the pairing
deliberate. The repository owner reversed that on 2026-11-01: sixteen records sat in
that state, so `proposed` no longer said whether the decision was in force. The check
is back. `implemented` still flips at first merged change; what the gate now refuses is
a record that is shipped and still reads `proposed`. Issue #7636 moved the last such
records out of `proposed`, so the check is zero-tolerance and no record can be
grandfathered (issue #7638). See `_check_implemented_implies_decided`.

Checks 2 to 10 need parseable frontmatter, so a record failing `frontmatter-parses`
contributes one violation, not ten. The same containment runs downstream:
`prose-frontmatter-agree` is skipped when the status section is absent
(the record simply has no prose status, which ADR-073 prefers to a
restatement) or the enum value is invalid (`status-enum` owns that), and
`supersession-reciprocal` ignores an edge that
`supersession-target-exists` already rejected. Without it one defect would
inflate several counts and the baseline would move for reasons the author did
not cause.

Exit codes (per ADR-035):
    0 - no violation outside the baseline (improvements pass and are reported)
    1 - at least one violation identity is absent from the baseline
    2 - config error (ADR directory missing, baseline missing/malformed/stale)
    3 - the base refresh timed out twice, so nothing was compared
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.ci.count_ratchet import baseline_absent_at_ref, git_environment
from scripts.utils.markdown_parser import blank_non_prose_block_lines_cached

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from checks_common import (  # noqa: E402
    BaseRefreshTimeoutError,
    _refresh_remote_base,
    _resolve_default_base_ref,
    _run_subprocess,
)

from scripts.hook_utilities.frontmatter_block import (  # noqa: E402
    FrontmatterStatus,
    decode_frontmatter_yaml,
    load_frontmatter,
)
from scripts.hook_utilities.frontmatter_block import (  # noqa: E402
    parse_frontmatter as _parse_frontmatter_block,
)

# Imported, not redefined, so the two ADR gates never disagree about which files are ADRs.
from scripts.validation.adr_cited_paths import (  # noqa: E402
    extract_cited_paths,
    missing_paths,
    tracked_paths,
)
from scripts.validation.check_adr_uniqueness import ADR_FILENAME_RE  # noqa: E402

EXIT_OK = 0
EXIT_REGRESSION = 1
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3

CHECKS: tuple[str, ...] = (
    "frontmatter-parses",
    "id-matches-filename",
    "status-enum",
    "supersession-reciprocal",
    "supersession-target-exists",
    "proposed-cannot-supersede",
    "implemented-implies-decided",
    "prose-frontmatter-agree",
    "status-edge-consistency",
    "cited-paths-exist",
    "section-structure",
    "size-cap",
    "review-by-format",
    "review-by-past-due",
    "review-by-prose-date",
    "proposed-needs-review-by",
)

# Checks the baseline may not grandfather (issue #7638). A violation of one of
# these fails the run even when the baseline lists its record, and
# `--write-baseline` records an empty mapping for it.
# - `review-by-past-due`: the clock, not a branch, creates its violations. A
#   baseline entry for it only lets a missed review stay missed, as ADR-077 did.
# - `implemented-implies-decided`: its debt reached zero in issue #7636. An entry
#   would let shipped work read `proposed`, so readers cannot tell what binds.
ZERO_TOLERANCE_CHECKS: frozenset[str] = frozenset(
    {"review-by-past-due", "implemented-implies-decided"}
)

# The ADR-073 status enum. `test_lifecycle_statuses_conform_to_adr_073` fails when
# the ADR and this set disagree.
LIFECYCLE_STATUSES: frozenset[str] = frozenset(
    {"proposed", "accepted", "rejected", "deprecated", "superseded"}
)

# An id reference inside frontmatter: "ADR-091", "adr-91", or a bare integer.
_ADR_REFERENCE_RE = re.compile(r"^ADR[-_ ]?(\d{1,4})$", re.IGNORECASE)

# `## Status`, optionally indented, on its own line. Level two only: a
# `### Status` is a subsection of whatever contains it, never the record's own.
# See `_status_prose` for why this one is searched across the whole body while
# the inline form below stays bounded to the record header.
_STATUS_HEADING_RE = re.compile(r"(?m)^[ \t]{0,3}##[ \t]+Status[ \t]*$", re.IGNORECASE)

# The inline form ADR-055 uses: `**Status**: Accepted (supersedes ADR-024, ...)`.
# The bold marker is required. A bare body line reading `status: x` is prose or a
# code sample, not a status declaration, and must not be read as one.
_INLINE_STATUS_RE = re.compile(r"(?m)^[ \t]{0,3}\*\*Status\*\*[ \t]*:[ \t]*(.+)$")

# Level-2 headings only. `_record_header` uses these to bound the *inline*
# status search; the `## Status` section search is not bounded this way.
_LEVEL_TWO_HEADING_RE = re.compile(r"(?m)^[ \t]{0,3}##[ \t]+(.+?)[ \t]*$")

# Leading lifecycle word through any decoration: "**Accepted**", "> Superseded
# by ADR-094 (2026-08-15)", "`Proposed`. Supersedes ADR-036."
_LEAD_WORD_RE = re.compile(r"^[*_`~>\[\s]*([A-Za-z]+)")

# Sanctioned section structures (issue #5196). The corpus runs two shapes: the
# canonical set from `.project-toolkit/architecture/ADR-TEMPLATE.md` and the MADR
# set (`## Context and Problem Statement`, `## Decision Outcome`, with
# `### Consequences` nested under the outcome). Both are legal. The mapping is
# per concept, so a consumer asking for "the Decision" resolves either heading.
# This tuple is the machine-readable form of the table in ADR-TEMPLATE.md.
# Each entry: concept name, accepted lowercased heading texts, accepted levels.
SECTION_EQUIVALENTS: tuple[tuple[str, frozenset[str], tuple[int, ...]], ...] = (
    ("Context", frozenset({"context", "context and problem statement"}), (2,)),
    ("Decision", frozenset({"decision", "decision outcome"}), (2,)),
    ("Consequences", frozenset({"consequences"}), (2, 3)),
)

# `##` and `###` ATX headings, optionally indented up to three spaces, with an
# optional closing hash run. Level one is the title; level four and below are
# never a record's own section.
_SECTION_HEADING_RE = re.compile(r"(?m)^[ \t]{0,3}(#{2,3})[ \t]+(.+?)[ \t]*#*[ \t]*$")

# Size cap (`size-cap`). 500 is the repository's file-size ceiling (the taste ratchet
# counts every tracked file past it), and it sits at the 87th percentile of the 120
# records on 2026-11-01: median 267 lines, p75 391, p90 525, 104 of 120 at or under 500.
# The 16 records past it are grandfathered in `adr_lifecycle_baseline.json`. A record
# past the cap yields one violation per started step of `SIZE_STEP_LINES` lines over it,
# so the baseline holds a record's size as well as its name. Growing into the next step
# is a new violation identity count and fails; shrinking passes. A bare one-per-record
# violation would let a grandfathered ADR grow without limit, which is the drift this
# check exists to stop.
SIZE_CAP_LINES = 500
SIZE_STEP_LINES = 50

_BASELINE_PATH = Path(__file__).with_name("adr_lifecycle_baseline.json")

_BASELINE_SCHEMA_VERSION = "2"

_BASELINE_DESCRIPTION = (
    "ADR lifecycle violation ceiling, one entry per check and record path "
    "(issues #5191 and #5273). An entry may be removed or lowered, never added "
    "or raised. Regenerate with: uv run python "
    "scripts/validation/check_adr_lifecycle.py --write-baseline"
)

# check name -> record path -> violation count. Every check is a key, so an
# empty mapping still reads as "this check is at zero".
Baseline = dict[str, dict[str, int]]


@dataclass(frozen=True, slots=True)
class Violation:
    """One finding, attributed to exactly one check name."""

    check: str
    path: str
    detail: str

    def render(self) -> str:
        return f"{self.path}: [{self.check}] {self.detail}"


@dataclass(frozen=True, slots=True)
class Record:
    """One ADR file, parsed as far as it could be."""

    number: int
    path: str
    frontmatter: dict[str, Any] | None
    body: str
    lines: int = 0


def _split_frontmatter(text: str) -> tuple[str | None, str]:
    r"""Return ``(raw frontmatter block, body)``; the block is None when absent.

    Delegates to ``scripts/hook_utilities/frontmatter_block.parse_frontmatter``,
    the repository's one parser. This function used to
    carry its own boundary arithmetic, taken from
    ``_parse_yaml_frontmatter`` in the deleted ``scripts/validation/yaml_utils.py``::

        end_index = text.find("\n---", 3)

    Issue #5275 measured what that cost. ``text.find("\n---", 3)`` is a
    substring search, so it accepted any line merely starting with three
    dashes, including ``--- trailing text``, while
    ``build/scripts/generate_adr_index.py`` required the fence to be three
    dashes and a newline exactly. A closing fence padded with one trailing
    space therefore passed this gate, with all seven lifecycle checks running
    against real values, and crashed the index build on the same file.

    Stricter/looser/different than canonical
    ----------------------------------------

    Stricter on trailing text: ``--- nope`` is no longer read as a close, so a
    record using it is now reported as unterminated rather than silently
    accepted. Looser on padding: a fence followed by spaces, a tab, or extra
    dashes is now a close, which is what the index generator already refused
    and this gate already allowed. Both directions come from one shared
    contract, so the two cannot disagree again.

    ``raw`` is returned unstripped now; every consumer either feeds it to a
    YAML loader or scans it for duplicate keys, and both tolerate the leading
    newline the block carries.
    """
    result = _parse_frontmatter_block(text, yaml, allow_duplicate_keys=True)
    if not result.present or result.status is FrontmatterStatus.UNTERMINATED:
        return None, result.body
    return result.raw, result.body


def _frontmatter_reason(text: str) -> str:
    """Human-readable reason a frontmatter block is unusable.

    ``load_frontmatter`` collapses "absent", "malformed", and "not a
    mapping" into one None and discards the YAML parser error. Re-deriving the
    reason follows the precedent of ``_frontmatter_error`` in
    ``scripts/validation/validate_copilot_agent_frontmatter.py``, whose comment
    states the same rationale: "that helper swallows the error to None, but
    issue #2500 requires the YAML parser error in the message".

    The split returns no block for two different defects, and the shared
    parser's status is what separates them. ``_split_frontmatter`` returns
    None when the file does not start with ``---`` (the block is absent) and
    also when it starts with ``---`` but no closing fence follows (the block is
    unterminated). Reporting both as
    "no leading `---` frontmatter block" sends an author to add frontmatter that
    is already there: a record can open with ``---`` and carry ``id``,
    ``status`` and ``date``, and still be told its schema is absent. The record
    was always reported, so this is a wrong diagnosis rather than a silent drop,
    and no count moves.

    The two branches test exactly what ``_split_frontmatter`` tested, so the
    message always describes why the split returned None. It deliberately does
    not re-derive markdown semantics: a leading ``----`` horizontal rule is
    reported as an unterminated block because that is how the splitter, and the
    canonical helper it mirrors, classify it.
    """
    result = _parse_frontmatter_block(text, yaml, allow_duplicate_keys=True)
    if result.status is FrontmatterStatus.ABSENT:
        return "no leading `---` frontmatter block (ADR-073 schema absent)"
    if result.status is FrontmatterStatus.UNTERMINATED:
        return (
            "frontmatter block opens with `---` but no closing `---` fence "
            "follows, so the whole block is unreadable (ADR-073 schema unparsed)"
        )
    if result.status is FrontmatterStatus.EMPTY:
        return "frontmatter block is empty"
    if result.status is FrontmatterStatus.MALFORMED:
        detail = " ".join(str(result.error or "").split())
        return f"frontmatter YAML did not parse: {detail}"
    return f"frontmatter is a {result.value_type}, not a YAML mapping"


class _DuplicateKey(yaml.YAMLError):
    """A frontmatter mapping declared the same key twice. Carries the key."""

    def __init__(self, key: object) -> None:
        super().__init__(f"duplicate key {key!r}")
        self.key = key


class _StrictLoader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate mapping keys instead of taking the last."""


def _reject_duplicate_keys(loader: yaml.SafeLoader, node: yaml.MappingNode) -> dict[Any, Any]:
    """Raise `_DuplicateKey`, carrying the key, when a mapping repeats a key.

    `_read_record` names the key in the violation. `build/scripts/generate_adr_index.py`
    no longer has its own duplicate-key loader: the three ADR parsers share the
    parser in `scripts/hook_utilities/frontmatter_block.py`, so this loader is the only one here.

    A list compared with `==`, not a set: a YAML key need not be hashable
    (`? [a, b]` builds a list key), and a set raises `TypeError` on it.
    """
    seen: list[Any] = []
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=True)
        if any(key == earlier for earlier in seen):
            raise _DuplicateKey(key)
        seen.append(key)
    mapping: dict[Any, Any] = loader.construct_mapping(node, deep=True)
    return mapping


_StrictLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _reject_duplicate_keys
)


def _duplicate_key(raw: str | None) -> str | None:
    """Return the first key declared twice, rendered for the message, or None.

    PyYAML resolves duplicates last-wins and reports nothing, so a record
    carrying `status: proposed` near the top and `status: accepted` lower in the
    same block parses as accepted while reading as proposed to anyone scanning
    the first lines. For a lifecycle gate that is a forgery vector, not a
    formatting nit: the declaration a human sees and the one tooling enforces
    are different values.

    Detected at the parser, not by scanning lines. An earlier revision compared
    raw line prefixes, which asks a different question than YAML does: `status`
    and `"status"` are one key to the parser and two distinct strings to a line
    scan. Measured on that revision, two of four spellings walked straight
    through the guard while `yaml.safe_load` enforced `accepted` for all four:

        status: proposed  / status: accepted      caught
        "status": proposed / status: accepted     MISSED
        status : proposed / status: accepted      caught
        'status': proposed / status: accepted     MISSED

    A guard against forgery that the forger can evade by adding quotation marks
    is worse than none, because it reports clean. Copilot found it on PR #5230.

    Widened by the same change: the parser sees nested mappings too, so a
    duplicate inside a mapping value is now caught. A line scan structurally
    cannot do that, which is why the three ADR readers no longer each use a
    different mechanism.

    Malformed YAML returns None rather than raising. This runs before
    `_parse_yaml_frontmatter`, and `_frontmatter_reason` owns the parse-failure
    message; reporting it here too would count one defect twice.
    """
    if raw is None:
        return None
    try:
        decode_frontmatter_yaml(raw, yaml, loader=_StrictLoader)
    except _DuplicateKey as exc:
        return exc.key if isinstance(exc.key, str) else repr(exc.key)
    except yaml.YAMLError:
        return None
    return None


def _read_record(path: Path, number: int, rel: str) -> tuple[Record, Violation | None]:
    """Parse one ADR. The violation is non-None when the frontmatter is unusable."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        empty = Record(number, rel, None, "")
        return empty, Violation("frontmatter-parses", rel, f"could not be read: {exc}")
    except UnicodeDecodeError as exc:
        # UnicodeDecodeError subclasses ValueError, not OSError, so the handler
        # above never sees it. Without this arm one record with a stray byte
        # aborts the whole gate with a traceback, which reports nothing about
        # the other 97 records and reads as tooling breakage rather than as a
        # finding about the corpus. Reported as its own violation with a
        # distinct message, because "not valid UTF-8" and "could not be read"
        # call for different fixes.
        empty = Record(number, rel, None, "")
        return empty, Violation("frontmatter-parses", rel, f"is not valid UTF-8: {exc}")
    raw, body = _split_frontmatter(text)
    lines = len(text.splitlines())
    duplicate = _duplicate_key(raw)
    if duplicate is not None:
        return (
            Record(number, rel, None, body, lines),
            Violation(
                "frontmatter-parses",
                rel,
                f"declares `{duplicate}` twice; PyYAML keeps the last value "
                f"silently, so the visible declaration and the enforced one differ",
            ),
        )
    frontmatter = load_frontmatter(text, yaml)
    if frontmatter is None:
        return (
            Record(number, rel, None, body, lines),
            Violation("frontmatter-parses", rel, _frontmatter_reason(text)),
        )
    return Record(number, rel, frontmatter, body, lines), None


def collect_records(adr_dir: Path, repo_root: Path) -> tuple[list[Record], list[Violation]]:
    """Read every `ADR-NNN-*.md` under ``adr_dir``, in filename order."""
    records: list[Record] = []
    violations: list[Violation] = []
    for md in sorted(adr_dir.glob("ADR-*.md")):
        match = ADR_FILENAME_RE.match(md.name)
        if not match:
            continue
        try:
            rel = md.relative_to(repo_root).as_posix()
        except ValueError:
            rel = md.name
        record, violation = _read_record(md, int(match.group(1)), rel)
        records.append(record)
        if violation is not None:
            violations.append(violation)
    return records, violations


def _frontmatter_of(record: Record) -> dict[str, Any]:
    """The parsed mapping. Callers must have filtered unparseable records."""
    if record.frontmatter is None:
        raise ValueError(f"{record.path} has no parsed frontmatter")
    return record.frontmatter


def _status_of(record: Record) -> str:
    """Lowercased frontmatter status, or "" when absent or non-scalar."""
    value = _frontmatter_of(record).get("status")
    if value is None or isinstance(value, (list, dict)):
        return ""
    return str(value).strip().lower()


def _normalize_reference(value: object) -> int | None:
    """ADR number named by a frontmatter reference, or None when unparseable."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if not isinstance(value, str):
        return None
    match = _ADR_REFERENCE_RE.match(value.strip())
    return int(match.group(1)) if match else None


def _supersedes_entries(record: Record) -> list[Any] | None:
    """Raw ``supersedes`` entries, or None when the field is not list-shaped.

    A bare scalar is accepted as a one-element list. Authors write
    ``supersedes: ADR-004`` often enough that rejecting it would report a schema
    complaint where the intent is unambiguous.
    """
    value = _frontmatter_of(record).get("supersedes")
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, (str, int)) and not isinstance(value, bool):
        return [value]
    return None


def _check_identity(record: Record) -> list[Violation]:
    """`id-matches-filename` and `status-enum` for one parsed record."""
    found: list[Violation] = []
    raw_id = _frontmatter_of(record).get("id")
    number = _normalize_reference(raw_id)
    if number is None:
        detail = f"frontmatter `id` is {raw_id!r}; expected ADR-{record.number:03d}"
        found.append(Violation("id-matches-filename", record.path, detail))
    elif number != record.number:
        detail = (
            f"frontmatter `id` names ADR-{number:03d} but the filename says ADR-{record.number:03d}"
        )
        found.append(Violation("id-matches-filename", record.path, detail))
    if _status_of(record) not in LIFECYCLE_STATUSES:
        detail = (
            f"status is {_frontmatter_of(record).get('status')!r}; ADR-073 allows "
            + " | ".join(sorted(LIFECYCLE_STATUSES))
        )
        found.append(Violation("status-enum", record.path, detail))
    return found


def _record_header(body: str) -> str:
    """The region where a bold `**Status**:` label states the record's status.

    Everything from the top of the body up to the first level-2 heading that is
    not `## Status`. Used by `_status_prose` for the inline form only; the
    `## Status` section is an explicit declaration and is searched everywhere.

    This bound is not cosmetic for the inline form. Without it the search runs
    the whole document and takes the first match anywhere, which is how
    ADR-055's `**Status**: COMPLETE` at line 119 (a phase result) and
    `**Status**: APPROVED` at line 168 (an exception ruling) were read as that
    record's lifecycle status. Both were masked while a real `## Status` section
    sat higher in the file and surfaced the moment it was removed.

    That is the same defect this campaign filed as issue #5189 against
    `_get_adr_status`, which regexed `^status:` across an entire ADR instead of
    its frontmatter. Scoping the search to the region that can legitimately hold
    the answer is the fix in both cases.

    Bounding *every* form this way was an over-correction that opened a bypass;
    see `_status_prose`. ADR-042's `### Status` at line 171 is excluded by
    `_STATUS_HEADING_RE` matching level two only, not by this bound.
    """
    for match in _LEVEL_TWO_HEADING_RE.finditer(body):
        if match.group(1).strip().lower() != "status":
            return body[: match.start()]
    return body


def _status_prose(body: str) -> str | None:
    """First non-blank line of the record's status section, or None when absent.

    A `## Status` heading with nothing under it returns "", which keeps
    prose present while `prose-frontmatter-agree` reports
    the missing lifecycle word.

    Three forms, scoped by what each one *is* rather than by where it sits.
    An earlier revision bounded every form to the record header, which fixed
    one bug and opened another: a `## Status` section placed after `## Context`
    became invisible, so moving the section silently bypassed the drift check.
    Nothing in ADR-073 or issue #5191 constrains section order. Copilot found it.

    `## Status`, level two, is searched across the **whole body**. It is an
    explicit section heading declaring the record's lifecycle state, and it
    means that wherever an author puts it.

    `**Status**: X`, a bold inline label, is searched in the **header region
    only**. A bold label is not a section, and it reads as the record's status
    only at the top, which is how the older records state it (ADR-006 line 3,
    ADR-035 line 5, both predating `## Status` sections). Deeper occurrences are
    something else: ADR-055 carries `**Status**: COMPLETE` at line 119 as a
    phase result and `**Status**: APPROVED` at line 168 as an exception ruling,
    and both were read as that record's lifecycle status before this bound.

    Fenced and indented code blocks, and HTML blocks/comments, are blanked
    before any of this runs, so a `## Status` inside a markdown sample or a
    hidden HTML comment is not read as the record's own. ADR-022 carries a
    fenced sample at line 521, inside an ADR template it documents. It is
    masked today only because ADR-022's real `## Status` sits at line 3 and
    the search takes the first match; removing that section, which is the
    direction this campaign is already moving in, would expose it. A
    whole-body search without this is the same whole-file-scan defect the
    search was widened to fix, one layer down. Copilot found it on PR #5230.

    A block-level HTML comment such as `<!--\n## Status\nAccepted\n-->` is
    also blanked, not only fenced code: `blank_code_block_lines` (used until
    this fix) deliberately leaves HTML content visible for a different caller
    (`check_skill_md_portability.py`), so a heading hidden inside an
    `html_block` token, such as the one ADR-TEMPLATE.md carries documenting a
    former `## Status` section, would otherwise survive and be read as the
    record's real status ahead of one placed later in the body. Copilot found
    this gap independently on both PR #5230 and the PR #5209 review, in the
    same round as the fenced-sample fix above. `blank_non_prose_block_lines`
    (`scripts/utils/markdown_parser.py`) closes both at once, without
    touching the other caller's contract.

    `### Status`, level three, is **never** matched. A level-three heading is a
    subsection of whatever contains it. ADR-042 carries one at line 171 reading
    "Proposed" inside a migration phase while its frontmatter says `accepted`;
    matching it manufactured a drift violation out of a correct record.

    Raises whatever `blank_non_prose_block_lines` raises on an unparseable
    body. That helper's own contract (`scripts/utils/markdown_parser.py`,
    `_blank_block_lines`) requires the exception to propagate rather than be
    treated as clean prose; catching it here and returning `None` would do
    exactly that, since `None` means "no status section" to every caller and
    silently exempts the record from `prose-frontmatter-agree`. Callers that
    need per-record diagnostics catch this at the call site (see
    `_check_prose`) and turn it into a violation, not into a skip. Copilot
    found this on PR #5209.
    """
    prose = blank_non_prose_block_lines_cached(body)
    heading = _STATUS_HEADING_RE.search(prose)
    if heading is not None:
        for line in prose[heading.end() :].splitlines():
            stripped = line.strip()
            if _LEVEL_TWO_HEADING_RE.match(line):
                return ""
            if stripped:
                return stripped
        return ""
    inline = _INLINE_STATUS_RE.search(_record_header(prose))
    return inline.group(1).strip() if inline is not None else None


# A status section that says nothing the frontmatter does not: the enum word,
# optionally with a date or the supersession target, and closing punctuation.
# ADR-073 amendment 2026-09-29 (issue #5242): such a section is forbidden.
_RESTATEMENT_DATE = r"(?:on\s+)?\(?\d{4}-\d{2}-\d{2}\)?[\s.,]*"
_RESTATEMENT_RE = re.compile(
    r"^[*_`~>\[\s]*(?P<word>[A-Za-z]+)[*_`~\]\s.,]*"
    rf"(?P<d1>{_RESTATEMENT_DATE})?"
    r"(?P<succ>by\s+\[?ADR-\d+\]?(?:\([^)\s]*\))?[\s.,]*)?"
    rf"(?P<d2>{_RESTATEMENT_DATE})?$",
    re.IGNORECASE,
)


# A real restatement is a word, a date and a successor id. The cap keeps the
# regex from backtracking over a long run of spaces inside one line, which
# measured 4.3s at 32k spaces.
_MAX_RESTATEMENT_LINE = 200


def _status_section_lines(body: str) -> list[str]:
    """Non-blank lines under the `## Status` heading, or empty when absent.

    Same heading rule and code-block blanking as `_status_prose`, so the two
    never disagree about which section is the record's own. The inline
    `**Status**:` form is not a section and returns empty here.
    """
    prose = blank_non_prose_block_lines_cached(body)
    heading = _STATUS_HEADING_RE.search(prose)
    if heading is None:
        return []
    lines: list[str] = []
    for line in prose[heading.end() :].splitlines():
        if _LEVEL_TWO_HEADING_RE.match(line):
            break
        if line.strip():
            lines.append(line.strip())
    return lines


def _restates_status(lines: list[str]) -> bool:
    """True when the whole section is one enum-word line and nothing else.

    The caller has already proved the line's lead word equals the frontmatter
    status, so this only decides whether anything follows the word: at most one
    date (optionally after "on"), and for `superseded` a successor id or link.
    """
    if len(lines) != 1 or len(lines[0]) > _MAX_RESTATEMENT_LINE:
        return False
    match = _RESTATEMENT_RE.match(lines[0])
    if match is None or (match.group("d1") and match.group("d2")):
        return False
    # A successor is part of a restatement only for `superseded`; "Accepted by
    # ADR-042" names a different fact than the frontmatter carries.
    return not match.group("succ") or match.group("word").lower() == "superseded"


def _check_prose(record: Record) -> list[Violation]:
    """`prose-frontmatter-agree` for one record.

    A record with no prose status section is NOT a violation. An earlier revision
    of this gate required one (`status-section-present`) and the repo owner
    rejected it on review of ADR-005: with `status: superseded` and
    `superseded-by: ADR-042` in frontmatter, a prose line reading "Superseded by
    ADR-042" is duplication, and duplication is a drift surface rather than a
    service to the reader.

    ADR-073 as amended on 2026-09-29 (issue #5242, owner decision A) makes the
    prose section optional. It is permitted when it carries nuance the enum
    cannot, and forbidden when it only restates the frontmatter. Presence is
    still not required, so this gate reads the section wherever it appears and
    never asks for one. An earlier reading turned "may carry" in line 57 into a
    MUST; the amendment rewrote that line so the rule is written down instead
    of inferred.

    Two rules apply when a section exists. When prose and frontmatter disagree,
    frontmatter wins and the author reconciles the prose. When the section is
    one enum-word line (optionally dated or naming the successor), it restates
    the frontmatter and is reported for deletion.
    Records like ADR-042 and ADR-055, whose prose carries debate-log citations and
    supersession reasoning, keep their sections and are still checked here.

    A record whose markdown will not parse is reported as a violation of this
    same check, not silently skipped. `_status_prose` lets the parser's
    exception propagate rather than swallow it into "no status section";
    catching it here and returning a violation is the difference between a
    counted finding and a record that quietly bypasses drift detection because
    its markdown happens to be unparseable (Copilot, PR #5209).
    """
    try:
        prose = _status_prose(record.body)
    except Exception as exc:
        detail = f"status prose could not be parsed: {exc}"
        return [Violation("prose-frontmatter-agree", record.path, detail)]
    if prose is None:
        return []
    status = _status_of(record)
    if status not in LIFECYCLE_STATUSES:
        # `status-enum` owns this defect; comparing prose against an invalid enum
        # value would report the same problem a second time.
        return []
    lead = _LEAD_WORD_RE.match(prose)
    if (lead.group(1).lower() if lead is not None else "") == status:
        if _restates_status(_status_section_lines(record.body)):
            detail = (
                f"the `## Status` section only restates frontmatter status: {status}. "
                "ADR-073 (amended 2026-09-29) makes the section optional and forbids "
                "a bare restatement. Delete it, or keep it only for nuance the enum "
                "cannot carry."
            )
            return [Violation("prose-frontmatter-agree", record.path, detail)]
        return []
    detail = (
        f"frontmatter says status: {status}, but the status section opens with "
        f"{prose[:70]!r}. Frontmatter wins; edit the prose to match (ADR-073: the "
        "gate never rewrites prose)."
    )
    return [Violation("prose-frontmatter-agree", record.path, detail)]


def _check_lifecycle_rules(record: Record) -> list[Violation]:
    """`proposed-cannot-supersede`."""
    if _status_of(record) != "proposed":
        return []
    entries = _supersedes_entries(record)
    if not entries:
        return []
    detail = (
        f"status is proposed but it declares supersedes: {entries}. A proposal "
        "cannot retire an accepted decision."
    )
    return [Violation("proposed-cannot-supersede", record.path, detail)]


def _check_implemented_implies_decided(record: Record) -> list[Violation]:
    """`implemented-implies-decided`: shipped work cannot still read `proposed`.

    Only a boolean `true` counts. ADR-073 defines `implemented` as a boolean that
    flips at first merged change, so a quoted "true" is not the field's value. No
    check in this gate validates the type of `implemented`, so review owns that
    defect. A record that is `proposed` and `implemented: false` is the normal
    pre-merge state and passes.

    History: this check existed, was removed in PR #5209 as contradicting ADR-073
    and ADR-098, and was restored on 2026-11-01 by the repository owner. The fix
    for a hit is to move the record to `accepted` (or `rejected`, `deprecated`,
    `superseded`), or to set `implemented: false` when nothing has merged.
    """
    if _frontmatter_of(record).get("implemented") is not True:
        return []
    if _status_of(record) != "proposed":
        return []
    detail = (
        "status is proposed but implemented is true, so the decision is already in "
        "force. Move status to accepted (the debate log or owner approval is the "
        "evidence), or set implemented: false if nothing has merged."
    )
    return [Violation("implemented-implies-decided", record.path, detail)]


def _check_size(record: Record) -> list[Violation]:
    """`size-cap` for one record.

    A record at or under `SIZE_CAP_LINES` passes. A record over it yields one
    violation per started `SIZE_STEP_LINES` lines past the cap, so 501 lines is
    one violation, 551 is two, and the baseline pins how far past the cap a
    grandfathered record already runs. The count is read from the file as
    written, frontmatter included, so it matches what a reader scrolls and what
    the whole-tree file-size ratchet counts. Applies to every record that can be
    read and decoded as UTF-8, parseable frontmatter or not; an unreadable or
    undecodable record has no line count and reports only `frontmatter-parses`.
    """
    over = record.lines - SIZE_CAP_LINES
    if over <= 0:
        return []
    steps = -(-over // SIZE_STEP_LINES)
    return [
        Violation(
            "size-cap",
            record.path,
            f"{record.lines} lines against the {SIZE_CAP_LINES}-line cap "
            f"(step {step} of {steps}, {SIZE_STEP_LINES} lines each); "
            "split it, or move detail to an analysis or critique file and link it",
        )
        for step in range(1, steps + 1)
    ]


def _check_structure(record: Record) -> list[Violation]:
    """`section-structure` for one record (issue #5196).

    A record passes when Context, Decision, and Consequences are each present
    under a heading from the canonical set or the MADR set (see
    `SECTION_EQUIVALENTS`). Resolution is per concept, so a record that opens
    with `## Context` and decides under `## Decision Outcome` still passes:
    a consumer reading "the Decision" finds it either way. `## Status` and
    `## Date` are not required; ADR-073 (amended 2026-09-29) made the prose
    status optional and the frontmatter carries both fields.

    Headings inside fenced code and block-level HTML do not count, the same
    masking `_status_prose` applies, so a template sample cannot satisfy the
    check. A body the markdown parser rejects is reported, not skipped,
    for the reason `_check_prose` gives.
    """
    try:
        prose = blank_non_prose_block_lines_cached(record.body)
    except Exception as exc:
        detail = f"section structure could not be parsed: {exc}"
        return [Violation("section-structure", record.path, detail)]
    present = {
        (len(match.group(1)), match.group(2).strip().lower())
        for match in _SECTION_HEADING_RE.finditer(prose)
    }
    missing = [
        concept
        for concept, names, levels in SECTION_EQUIVALENTS
        if not any((level, name) in present for level in levels for name in names)
    ]
    if not missing:
        return []
    detail = (
        f"missing {', '.join(missing)}. Use the canonical headings (`## Context`, "
        "`## Decision`, `## Consequences`) or the MADR headings "
        "(`## Context and Problem Statement`, `## Decision Outcome`, "
        "`### Consequences`); see ADR-TEMPLATE.md."
    )
    return [Violation("section-structure", record.path, detail)]


def _check_cited_paths(
    record: Record, repo_root: Path, tracked: frozenset[str] | None
) -> list[Violation]:
    """`cited-paths-exist`: an accepted record names only files that still exist."""
    if _status_of(record) != "accepted":
        return []
    try:
        cited = extract_cited_paths(record.body)
    except Exception as exc:
        # Same rule as `_check_prose`: a body the markdown parser refuses is a
        # counted finding, never a record that quietly skips the check.
        detail = f"Decision and Implementation Notes could not be parsed: {exc}"
        return [Violation("cited-paths-exist", record.path, detail)]
    return [
        Violation(
            "cited-paths-exist",
            record.path,
            f"cites `{path}` in Decision or Implementation Notes, but no such file "
            "is tracked. Deprecate or supersede the record, or correct the citation.",
        )
        for path in missing_paths(cited, repo_root, tracked)
    ]


# Statuses whose `review-by` still binds. A `superseded`, `deprecated`, or
# `rejected` record is history: the revisit it promised is moot, and a gate that
# fired on it would force an author to delete a field from a closed record.
_LIVE_STATUSES: frozenset[str] = frozenset({"proposed", "accepted"})

_ISO_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _parse_review_by(value: object) -> date:
    """The calendar date a ``review-by`` value names, or ``ValueError``.

    YAML resolves an unquoted ``2026-09-27`` to ``datetime.date`` and a quoted one
    to ``str``; both are accepted. ``datetime`` subclasses ``date`` and is refused
    first, because a time of day is not a calendar deadline. A number, a list, a
    boolean, or a string that is not ``YYYY-MM-DD`` is refused too: a malformed
    value that was skipped silently would never fire, which is the seven-month miss
    this field exists to prevent.
    """
    if isinstance(value, (datetime, bool)):
        raise ValueError(f"{value!r} is not a calendar date")
    if isinstance(value, date):
        return value
    if isinstance(value, str) and _ISO_DATE_RE.fullmatch(value.strip()):
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            raise ValueError(f"{value!r} is not a real calendar date") from None
    raise ValueError(f"{value!r} is not a YYYY-MM-DD date")


def _prose_states_date(body: str, due: date) -> bool:
    """True when the record's prose, outside code and HTML blocks, names ``due``."""
    prose = blank_non_prose_block_lines_cached(body)
    return re.search(rf"(?<!\d){re.escape(due.isoformat())}(?!\d)", prose) is not None


def _check_review_by(record: Record, today: date) -> list[Violation]:
    """`review-by-format`, `review-by-past-due`, and `review-by-prose-date` for one record.

    An absent or null ``review-by`` is no violation: the field is optional and a
    decision with no deadline carries none (ADR-073, amended for issue #5193). A
    malformed value is one format finding and stops there, so one typo does not
    also report a missing prose date. Past due means strictly before ``today``: a
    record due today is still on time.
    """
    value = _frontmatter_of(record).get("review-by")
    if value is None:
        return []
    try:
        due = _parse_review_by(value)
    except ValueError as exc:
        detail = f"review-by {exc}. Write the revisit date as YYYY-MM-DD, or set it to null."
        return [Violation("review-by-format", record.path, detail)]
    if _status_of(record) not in _LIVE_STATUSES:
        return []
    found: list[Violation] = []
    if due < today:
        late = (today - due).days
        found.append(
            Violation(
                "review-by-past-due",
                record.path,
                f"review-by {due.isoformat()} passed {late} day(s) before {today.isoformat()}. "
                "Hold the review and record its outcome in the prose. Then set review-by "
                "to today or later (also stated in the prose), set null on acceptance, "
                "or move the status to rejected, deprecated, or superseded.",
            )
        )
    try:
        stated = _prose_states_date(record.body, due)
    except Exception as exc:
        detail = f"review-by prose could not be parsed: {exc}"
        return [*found, Violation("review-by-prose-date", record.path, detail)]
    if not stated:
        found.append(
            Violation(
                "review-by-prose-date",
                record.path,
                f"review-by {due.isoformat()} appears in frontmatter only. State the same "
                "date as YYYY-MM-DD in the prose so a reader sees the deadline and the "
                "two places cannot drift.",
            )
        )
    return found


def _check_proposed_needs_review_by(record: Record) -> list[Violation]:
    """`proposed-needs-review-by`: an undecided record must name its decision date.

    A `proposed` record with an absent or null ``review-by`` never expires, so
    `review-by-past-due` can never fire on it (issue #7638). A present but
    malformed value is `review-by-format`'s finding, not this one, so one typo
    yields one violation. Every other status passes: an
    `accepted` record may still carry no date when its revisit is condition-
    triggered, and closed records are history.
    """
    if _status_of(record) != "proposed":
        return []
    if _frontmatter_of(record).get("review-by") is not None:
        return []
    detail = (
        "status is proposed but review-by is absent or null, so the record never "
        "comes due. Set review-by to the YYYY-MM-DD date the decision must be made "
        "and state the same date in the prose, or move the status out of proposed."
    )
    return [Violation("proposed-needs-review-by", record.path, detail)]


def _edge_targets(
    record: Record, raw_entries: list[Any], field: str, known: set[int]
) -> tuple[list[int], list[Violation]]:
    """Resolve id references into usable targets plus target-exists findings."""
    targets: list[int] = []
    found: list[Violation] = []
    for entry in raw_entries:
        number = _normalize_reference(entry)
        if number is None:
            detail = f"`{field}` entry {entry!r} is not an ADR id"
        elif number == record.number:
            detail = f"`{field}` names itself (ADR-{number:03d}); a record cannot supersede itself"
        elif number not in known:
            detail = (
                f"`{field}` names ADR-{number:03d}, which has no file under "
                ".project-toolkit/architecture/"
            )
        else:
            targets.append(number)
            continue
        found.append(Violation("supersession-target-exists", record.path, detail))
    return targets, found


@dataclass(frozen=True, slots=True)
class _Graph:
    """Resolved supersession edges plus the findings that resolving them produced."""

    successor: dict[int, int]
    predecessors: dict[int, set[int]]
    findings: list[Violation]


def _build_graph(by_number: dict[int, Record], known: set[int]) -> _Graph:
    """Resolve every `supersedes` and `superseded-by` edge in the corpus."""
    successor: dict[int, int] = {}
    predecessors: dict[int, set[int]] = {}
    findings: list[Violation] = []
    for number in sorted(by_number):
        record = by_number[number]
        entries = _supersedes_entries(record)
        if entries is None:
            shape = type(_frontmatter_of(record)["supersedes"]).__name__
            detail = f"`supersedes` is a {shape}; ADR-073 defines it as a list of ADR ids"
            findings.append(Violation("supersession-target-exists", record.path, detail))
            entries = []
        targets, target_findings = _edge_targets(record, entries, "supersedes", known)
        findings.extend(target_findings)
        predecessors[number] = set(targets)

        raw = _frontmatter_of(record).get("superseded-by")
        if raw is None:
            continue
        resolved, successor_findings = _edge_targets(record, [raw], "superseded-by", known)
        findings.extend(successor_findings)
        if resolved:
            successor[number] = resolved[0]
    return _Graph(successor, predecessors, findings)


def _find_cycles(successor: dict[int, int]) -> list[list[int]]:
    """Every cycle in the ``superseded-by`` graph, each reported once.

    The graph has out-degree at most one, so a walk with a per-path index
    terminates on the first repeat. ``settled`` stops a walk from re-entering a
    node an earlier walk resolved, which bounds the scan at O(n) and is what
    keeps a cyclic corpus from hanging the gate.
    """
    settled: set[int] = set()
    cycles: list[list[int]] = []
    for start in sorted(successor):
        if start in settled:
            continue
        path: list[int] = []
        seen: dict[int, int] = {}
        node: int | None = start
        while node is not None and node not in settled:
            if node in seen:
                cycle = path[seen[node] :]
                rotate = cycle.index(min(cycle))
                cycles.append(cycle[rotate:] + cycle[:rotate])
                break
            seen[node] = len(path)
            path.append(node)
            node = successor.get(node)
        settled.update(path)
    return cycles


def _reciprocity_findings(by_number: dict[int, Record], graph: _Graph) -> list[Violation]:
    """`supersession-reciprocal` findings for both edge directions, plus cycles."""
    found: list[Violation] = []
    for number, target in sorted(graph.successor.items()):
        if number in graph.predecessors.get(target, set()):
            continue
        detail = (
            f"declares superseded-by: ADR-{target:03d}, but ADR-{target:03d} does not "
            "list it under `supersedes`"
        )
        found.append(Violation("supersession-reciprocal", by_number[number].path, detail))
    for number in sorted(graph.predecessors):
        for target in sorted(graph.predecessors[number]):
            if graph.successor.get(target) == number:
                continue
            named = graph.successor.get(target)
            actual = f"ADR-{named:03d}" if named is not None else "null"
            detail = (
                f"declares supersedes: ADR-{target:03d}, but that record's "
                f"`superseded-by` is {actual}. `superseded-by` names the immediate "
                "successor."
            )
            found.append(Violation("supersession-reciprocal", by_number[number].path, detail))
    for cycle in _find_cycles(graph.successor):
        chain = " -> ".join(f"ADR-{n:03d}" for n in [*cycle, cycle[0]])
        detail = f"`superseded-by` forms a cycle: {chain}. A supersession chain must terminate."
        found.append(Violation("supersession-reciprocal", by_number[cycle[0]].path, detail))
    return found


def _status_edge_findings(by_number: dict[int, Record], graph: _Graph) -> list[Violation]:
    """`status-edge-consistency`: `status: superseded` iff a resolved `superseded-by` edge exists.

    `supersession-reciprocal` validates `supersedes`/`superseded-by` edges
    against each other; it never checks either against the `status` enum
    (Copilot, PR #5209). Without this check a record can read
    `status: accepted` while its own `superseded-by` names a live successor
    (the generated index would list it under Accepted while the graph says
    retired), or read `status: superseded` with no successor at all (the
    index's Retired table would show `not recorded` for a reader who has no
    way to resolve it). `graph.successor` already carries only RESOLVED
    edges: an unresolved or malformed `superseded-by` is reported once, by
    `supersession-target-exists`, and does not double-report here.

    `deprecated` is deliberately outside the "superseded requires an edge"
    direction: ADR-073's schema and ADR-098's own record document
    `deprecated` for a decision that shipped and was later abandoned with no
    specific named successor, a self-deprecation rather than a supersession.

    The "superseded but no successor" direction only fires when
    `superseded-by` was never declared (``raw is None``), not merely
    unresolved: a record naming a dangling or malformed id already gets a
    `supersession-target-exists` finding for that same defect, and counting
    it again here would inflate one root cause into two check totals, the
    same containment `supersession-reciprocal` already applies against
    `supersession-target-exists` (see the module docstring).
    """
    found: list[Violation] = []
    for number in sorted(by_number):
        record = by_number[number]
        status = _status_of(record)
        target = graph.successor.get(number)
        raw = _frontmatter_of(record).get("superseded-by")
        if status == "superseded" and target is None and raw is None:
            detail = (
                "status is superseded but `superseded-by` is null; a retired "
                "record must name what replaced it"
            )
            found.append(Violation("status-edge-consistency", record.path, detail))
        elif status != "superseded" and target is not None:
            detail = (
                f"status is {status} but `superseded-by: ADR-{target:03d}` names a "
                "live successor; a record with a resolved superseded-by edge must "
                "read status: superseded"
            )
            found.append(Violation("status-edge-consistency", record.path, detail))
    return found


def _utc_today() -> date:
    return datetime.now(UTC).date()


def scan(adr_dir: Path, repo_root: Path, today: date | None = None) -> list[Violation]:
    """Every lifecycle violation in the corpus, in check-then-path order.

    ``today`` is the date the ``review-by`` checks compare against. It defaults
    to the current UTC date; tests pass a fixed one so no result depends on the
    day the suite runs.
    """
    today = today if today is not None else _utc_today()
    records, violations = collect_records(adr_dir, repo_root)
    known = {record.number for record in records}
    tracked = tracked_paths(repo_root)
    for record in records:
        violations.extend(_check_size(record))
        if record.frontmatter is None:
            continue
        violations.extend(_check_identity(record))
        violations.extend(_check_cited_paths(record, repo_root, tracked))
        violations.extend(_check_prose(record))
        violations.extend(_check_lifecycle_rules(record))
        violations.extend(_check_implemented_implies_decided(record))
        violations.extend(_check_structure(record))
        violations.extend(_check_review_by(record, today))
        violations.extend(_check_proposed_needs_review_by(record))
    by_number = {r.number: r for r in records if r.frontmatter is not None}
    graph = _build_graph(by_number, known)
    violations.extend(graph.findings)
    violations.extend(_reciprocity_findings(by_number, graph))
    violations.extend(_status_edge_findings(by_number, graph))
    return sorted(violations, key=lambda v: (CHECKS.index(v.check), v.path, v.detail))


def identities(violations: list[Violation]) -> Baseline:
    """Violations grouped as ``check -> path -> count``; every check appears."""
    found: Baseline = {name: {} for name in CHECKS}
    for violation in violations:
        paths = found[violation.check]
        paths[violation.path] = paths.get(violation.path, 0) + 1
    return found


def _total(entries: dict[str, int]) -> int:
    return sum(entries.values())


def _excess(current: Baseline, allowed: Baseline) -> Baseline:
    """Per check, the paths whose count in ``current`` beats ``allowed``.

    A path ``allowed`` does not hold has an allowance of zero, so a violation
    in a record the baseline never recorded is excess even when the check's
    total fell (issue #5273). A check ``allowed`` does not name at all has no
    excess: only the baseline read at the base ref lacks a check, because the
    branch under test is the one adding it (issue #5194), and a live baseline
    is validated to name every check before it reaches here.

    A check in ``ZERO_TOLERANCE_CHECKS`` has an allowance of zero for every
    path, whatever ``allowed`` holds and even when ``allowed`` omits it, so
    every violation of it is excess (issue #7638).
    """
    return {
        name: dict(current[name])
        if name in ZERO_TOLERANCE_CHECKS
        else {
            path: count
            for path, count in current[name].items()
            if count > allowed[name].get(path, 0)
        }
        if name in allowed
        else {}
        for name in CHECKS
    }


def _check_list_problem(names: set[str], source: str, *, new_checks_ok: bool) -> str | None:
    missing = [] if new_checks_ok else sorted(set(CHECKS) - names)
    unknown = sorted(names - set(CHECKS))
    if not missing and not unknown:
        return None
    return (
        f"baseline {source} does not match the check list (missing: "
        f"{missing or 'none'}, unknown: {unknown or 'none'}). "
        "Regenerate it with --write-baseline."
    )


def _paths_problem(name: str, paths: object, source: str) -> str | None:
    if not isinstance(paths, dict):
        return f"baseline {source} entry {name} is {paths!r}, not a mapping of path to count"
    for path, count in paths.items():
        if not path:
            return f"baseline {source} entry {name} has the path {path!r}, not a record path"
        if not isinstance(count, int) or isinstance(count, bool) or count < 1:
            return f"baseline {source} entry {name} for {path} is {count!r}, not a count"
    return None


def _zero_tolerance_problem(entries: dict[str, Any], source: str) -> str | None:
    """A reason the live baseline lists a zero-tolerance check, or None.

    Such an entry grants nothing (``_excess`` ignores it), so leaving it in place
    would make the file claim a ceiling the gate does not apply. The base-ref
    baseline is exempt: it may predate the check's move to zero-tolerance.
    """
    held = sorted(name for name in ZERO_TOLERANCE_CHECKS if entries.get(name))
    if not held:
        return None
    return (
        f"baseline {source} lists records under the zero-tolerance check(s) "
        f"{', '.join(held)}, which the baseline cannot grandfather. Fix those "
        "records, then regenerate it with --write-baseline."
    )


def _legacy_baseline(payload: dict[str, Any], source: str, zero_ok: bool) -> Baseline | str:
    """Schema 1 (per-check counts), usable only when it names no violation.

    A count of zero says exactly which records violate (none), so it converts
    losslessly. A nonzero count cannot name its records, so no identity set
    can be derived from it; the author regenerates instead (issue #5273).
    ``zero_ok`` is True only for the baseline read at the base ref, which
    predates the schema change on the pull request that introduces it.
    """
    counts = payload["counts"]
    all_zero = (
        isinstance(counts, dict)
        and set(counts) == set(CHECKS)
        and all(type(value) is int and value == 0 for value in counts.values())
    )
    if zero_ok and all_zero:
        return {name: {} for name in CHECKS}
    return (
        f"baseline {source} uses schema 1 (per-check counts), which cannot name the "
        "records behind a count. Regenerate it with --write-baseline."
    )


def _parse_baseline_payload(
    text: str, source: str, *, legacy_zero_ok: bool = False, new_checks_ok: bool = False
) -> Baseline | str:
    """Validate baseline JSON already read from ``source``, or a one-line reason.

    Split out of :func:`read_baseline` so :func:`_baseline_at_ref` can run the
    identical schema check against text read from ``git show <ref>:<path>``
    instead of a live file. The two callers differ only in how the bytes
    reached them; the validation a baseline must pass is one rule, not two.

    ``new_checks_ok`` is for the baseline read at the base ref, like
    ``legacy_zero_ok``. A check the branch under test adds is absent there, so
    the missing names are left out of the result instead of failing the read
    (issue #5194 added the first such check). A live baseline never gets this
    leniency: it must name every check.
    """
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        return f"baseline {source} is not valid JSON: {exc}"
    if isinstance(payload, dict) and "counts" in payload and "violations" not in payload:
        return _legacy_baseline(payload, source, legacy_zero_ok)
    entries = payload.get("violations") if isinstance(payload, dict) else None
    if not isinstance(entries, dict):
        return f"baseline {source} has no `violations` mapping"
    problem = _check_list_problem(set(entries), source, new_checks_ok=new_checks_ok)
    for name in CHECKS:
        if name in entries:
            problem = problem or _paths_problem(name, entries[name], source)
    if not new_checks_ok:
        problem = problem or _zero_tolerance_problem(entries, source)
    if problem:
        return problem
    return {name: dict(entries[name]) for name in CHECKS if name in entries}


def _symlink_on_baseline_path(repo_root: Path, baseline_path: Path) -> Path | None:
    """The first symlink from ``repo_root`` down to ``baseline_path``, or None.

    The base-ref comparison resolves the baseline path and skips itself when the
    result leaves the repository. A symlinked baseline that points outside would
    therefore turn the comparison off, and a branch could then raise the ceiling
    in the committed target (issue #6506). The walk starts at the shallowest
    ancestor of ``baseline_path`` that is the repository root by identity
    (``samefile``), so a resolved ``repo_root`` and a baseline reached through a
    symlinked parent of the checkout, which is how ``main`` builds the two
    defaults, still line up. ``..`` segments are kept, not collapsed, so
    ``repo/link/../x.json`` is still walked through ``link``. A baseline with no
    ancestor that is the repository root, which the comparison deliberately
    skips, is not affected.
    """
    target = baseline_path if baseline_path.is_absolute() else Path.cwd() / baseline_path
    for anchor in reversed(target.parents):
        try:
            if not anchor.samefile(repo_root):
                continue
        except OSError:
            continue
        current = anchor
        for part in target.relative_to(anchor).parts:
            current = current / part
            if current.is_symlink():
                return current
        return None
    return None


def read_baseline(path: Path) -> Baseline | str:
    """Baseline identities, or a one-line reason the file cannot be used."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return f"baseline {path} could not be read: {exc}"
    except UnicodeDecodeError as exc:
        # Same class as _read_record above: ValueError, not OSError. A corrupt
        # baseline must degrade to the same one-line reason every other
        # unusable-baseline path returns, so the caller keeps its single
        # decision point instead of meeting a traceback.
        return f"baseline {path} is not valid UTF-8: {exc}"
    return _parse_baseline_payload(text, str(path))


def _base_ref_refusal(
    repo_root: Path, baseline_path: Path, candidate: Baseline, writing: bool
) -> tuple[int, str] | None:
    """Return ``(exit_code, message)`` when ``candidate`` adds a violation the base ref lacks.

    ``candidate`` is the identities a run would record (``--write-baseline``)
    or the identities already committed (a plain run). Both must be a subset
    of the baseline recorded at the fork point, or a branch launders its own
    regression by editing the ceiling (issues #5270 and #5273). Returns None when the
    comparison is skipped: the baseline lies outside the repository, no ref
    resolves, or the baseline does not exist at the base ref yet (bootstrap).
    """
    try:
        baseline_path.resolve().relative_to(repo_root.resolve())
    except ValueError:
        return None
    base_ref = _resolve_default_base_ref(repo_root)
    if base_ref is None:
        return None
    _refresh_remote_base(base_ref, repo_root)
    fork = _fork_point(repo_root, base_ref)
    if fork is None:
        return (
            EXIT_CONFIG,
            f"[CONFIG] no merge base between HEAD and {base_ref}, so the baseline "
            "cannot be compared with its fork point. Fetch enough history "
            f"(git fetch --unshallow, or deepen the clone) and rerun.",
        )
    if baseline_absent_at_ref(repo_root, fork, baseline_path):
        return None
    base = _baseline_at_ref(repo_root, fork, baseline_path)
    if base is None:
        return (
            EXIT_CONFIG,
            f"[CONFIG] could not read the baseline {baseline_path} at {base_ref} "
            "to verify it is not raised above the base ref",
        )
    excess = _excess(candidate, base)
    raised = [name for name in CHECKS if excess[name]]
    if not raised:
        return None
    tag, code, lead = (
        ("CONFIG", EXIT_CONFIG, "--write-baseline would add to")
        if writing
        else ("FAIL", EXIT_REGRESSION, "the committed baseline adds to")
    )
    return (
        code,
        f"[{tag}] {lead} {', '.join(raised)} beyond {base_ref}'s recorded baseline. The baseline "
        "may only shrink; fix the regression instead of recording it.",
    )


def _fork_point(repo_root: Path, base_ref: str) -> str | None:
    """Merge base of HEAD and ``base_ref``, or None when git cannot name one.

    The ref tip moves when the base branch lowers its baseline after this
    branch forked; comparing to the tip would call that a raise by this branch.
    A shallow checkout can hold both refs but not their shared ancestor, so a
    missing fork is reported, never replaced with the tip. The environment is
    stripped of ``GIT_*`` because an exported ``GIT_DIR`` (set by ``git push``
    for a linked worktree) beats ``-C`` and would read another checkout's HEAD.
    """
    exit_code, stdout, _stderr = _run_subprocess(
        ["git", "-C", str(repo_root), "merge-base", "HEAD", base_ref],
        timeout=10,
        env=git_environment(),
    )
    revision = stdout.strip()
    return revision if exit_code == 0 and revision else None


def _baseline_at_ref(repo_root: Path, ref: str, baseline_path: Path) -> Baseline | None:
    """Violation identities recorded at ``ref``, or None when unreadable.

    Follows ``baseline_at_ref`` in ``scripts/ci/count_ratchet.py``, whose git
    plumbing is the canonical form; this function does not restate it.

    Stricter/looser/different than canonical: that helper parses a bare
    integer because every other count ratchet in this repo baselines a
    single number. This gate baselines one mapping of record paths per
    check, so the final parse step is widened to
    :func:`_parse_baseline_payload` instead of ``int()``; the git plumbing
    (resolve the path relative to ``repo_root``, ``git show ref:rel``) is
    unchanged. A schema 1 file at ``ref`` is accepted when every count is
    zero, because the pull request that introduces schema 2 forks from it.
    """
    try:
        rel = baseline_path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        rel = baseline_path.as_posix()
    exit_code, stdout, _stderr = _run_subprocess(
        ["git", "-C", str(repo_root), "show", f"{ref}:{rel}"],
        timeout=10,
        env=git_environment(),
    )
    if exit_code != 0:
        return None
    parsed = _parse_baseline_payload(
        stdout, f"{ref}:{rel}", legacy_zero_ok=True, new_checks_ok=True
    )
    return parsed if isinstance(parsed, dict) else None


def recordable(found: Baseline) -> Baseline:
    """The part of ``found`` a baseline may hold: zero-tolerance checks empty."""
    return {name: {} if name in ZERO_TOLERANCE_CHECKS else dict(found[name]) for name in CHECKS}


def write_baseline(path: Path, found: Baseline) -> None:
    """Record ``found`` as the new ceiling. Fixed key order keeps diffs small.

    Writes through a temporary sibling file plus ``os.replace()`` rather than
    truncating ``path`` directly. The temp-file-then-swap technique is
    ``_atomic_write_text`` in ``scripts/ai_review_common/cache_guard.py``, so a
    crash or two concurrent writers cannot leave the file half-written. A direct
    ``path.write_text()`` interrupted mid-write (a killed process, a full
    disk) leaves invalid JSON in place, and this file is the ratchet ceiling
    every subsequent ``pre_pr.py`` run reads: a corrupted baseline blocks every
    push until someone reconstructs it by hand (Copilot, PR #5209 round-10 review).
    """
    payload = {
        "schema_version": _BASELINE_SCHEMA_VERSION,
        "description": _BASELINE_DESCRIPTION,
        "violations": {
            name: dict(sorted(entries.items())) for name, entries in recordable(found).items()
        },
    }
    text = json.dumps(payload, indent=2) + "\n"
    directory = path.parent
    fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _print_violations(selected: list[Violation], limit: int) -> None:
    for violation in selected[:limit]:
        print(f"  - {violation.render()}")
    if len(selected) > limit:
        print(f"  ... and {len(selected) - limit} more")


def _marker(current: int, allowed: int, gained: int, *, zero_tolerance: bool = False) -> str:
    if zero_tolerance:
        return "zero-tolerance, FAILING" if current else "zero-tolerance"
    if current > allowed:
        return "RAISED"
    if gained:
        return "SWAPPED, a record outside the baseline now violates"
    if current < allowed:
        return "improved, record with --write-baseline"
    return "clean, ready for zero-tolerance" if current == 0 else "at baseline"


def _report(found: Baseline, baseline: Baseline) -> tuple[Baseline, set[str]]:
    """Print the per-check table. Returns ``(excess, at_zero)``.

    ``excess`` holds, per check, the record paths whose violation count beats
    the baseline's allowance for that path. It is non-empty for a check when
    a violation appeared in a record the baseline did not list, even if the
    check's total fell or stayed flat: the swap that issue #5273 describes.
    """
    excess = _excess(found, baseline)
    width = max(len(name) for name in CHECKS)
    print("ADR lifecycle checks (current / baseline):")
    for name in CHECKS:
        current, allowed = _total(found[name]), _total(baseline[name])
        marker = _marker(
            current, allowed, len(excess[name]), zero_tolerance=name in ZERO_TOLERANCE_CHECKS
        )
        print(f"  {name:<{width}}  {current:>3} / {allowed:<3}  {marker}")
    return (
        excess,
        {
            name
            for name in CHECKS
            if name not in ZERO_TOLERANCE_CHECKS and not found[name] and not baseline[name]
        },
    )


def _new_violations(violations: list[Violation], excess: Baseline) -> list[Violation]:
    """The violations whose record the baseline does not cover."""
    return [v for v in violations if v.path in excess[v.check]]


def run(
    adr_dir: Path,
    repo_root: Path,
    baseline_path: Path,
    args: argparse.Namespace,
    *,
    repo_root_is_default: bool = False,
    today: date | None = None,
) -> int:
    """Scan, then either write the baseline or compare against it.

    ``repo_root_is_default`` is True only when the caller did not pass
    ``--repo-root`` explicitly (see ``main()``); it gates the worktree-identity
    check below.
    """
    symlink = _symlink_on_baseline_path(repo_root, baseline_path)
    if symlink is not None:
        print(
            f"[CONFIG] baseline {baseline_path} resolves through the symlink {symlink}. "
            "A symlinked baseline can point outside the repository and switch off the "
            "base-ref ceiling check. Replace the symlink with a regular file.",
            file=sys.stderr,
        )
        return EXIT_CONFIG
    violations = scan(adr_dir, repo_root, today)
    found = identities(violations)
    # Read once, separately from scan()'s own collect_records() call, only for
    # the pass-report's examined-record count below: an existing but emptied
    # or narrowed corpus would otherwise print the identical
    # "[PASS] 0 violation(s)" as a completed scan of the real one (Copilot,
    # PR #5209 round-8 review). main() already rejects a fully empty corpus
    # before run() is ever called, so this count is always >= 1 here; it
    # exists to catch a narrowed-but-nonzero scope that guard cannot.
    examined = len(collect_records(adr_dir, repo_root)[0])

    if args.write_baseline:
        # .claude/skills/ai-agents-validation-and-qa/references/rule-ci-scripts.md
        # MUST 7: a script that resolves the repository root and then writes to it
        # must confirm the caller's cwd sits inside that root before the first
        # write. Follows the cwd check in scripts/generate_third_party_notices.py.
        #
        # Stricter/looser/different than canonical: the canonical script's
        # PROJECT_ROOT has no CLI override, so every invocation is the risky
        # case. Here --repo-root is an explicit, user-stated argument that
        # tests deliberately point at a synthetic tmp_path corpus unrelated to
        # cwd (tests/validation/test_check_adr_lifecycle.py's `_run()` helper
        # does exactly this for every case, including
        # test_write_baseline_round_trips_and_then_passes). An explicit
        # --repo-root carries no worktree-identity risk: the caller named the
        # write target directly. The risk this check guards is narrower: the
        # *default*, which resolves via __file__ (build_parser() below), not
        # cwd, so running this script with no --repo-root override from an
        # unexpected cwd would otherwise write the baseline into that
        # __file__-derived checkout silently. So the check only fires when
        # repo_root_is_default is True.
        #
        # Re-raised (Copilot, PR #5209 round-9 review): "does not exempt
        # explicit CLI targets," reading "running from worktree A with
        # --repo-root pointing at worktree B can still overwrite B's
        # baseline" as the cross-worktree write MUST 7 exists to prevent.
        # It is not: MUST 7's own stated threat is a script's *implicit*
        # resolution being silently redirected by state the caller cannot
        # see, as
        # `.claude/skills/ai-agents-validation-and-qa/references/rule-ci-scripts.md`
        # MUST 7 explains: a redirection set by `core.worktree` or `GIT_WORK_TREE`
        # is invisible to a script that inherits it. A caller-typed `--repo-root`
        # is the opposite of that: nothing is inherited or hidden, the target is
        # exactly what was written on the command line. Worktree A/B is a possible
        # *user* mistake, not an undetectable one, and no mechanism here could tell
        # a mistaken B from an intentional one without breaking every test above
        # that intentionally points --repo-root at an unrelated tmp_path fixture.
        if repo_root_is_default and not Path.cwd().resolve().is_relative_to(repo_root.resolve()):
            print(
                f"[CONFIG] current directory is outside repo root {repo_root}: {Path.cwd()}",
                file=sys.stderr,
            )
            return EXIT_CONFIG

        # issue #5191 (Copilot, PR #5209 round-11 review): "--write-baseline
        # writes the current counts and exits 0 before reading either the
        # existing baseline or its value at the base ref. A branch can
        # therefore add a lifecycle violation, run the documented updater,
        # commit the raised counts, and make pre_pr pass, despite this
        # gate's 'may fall but never rise' contract." Every other count
        # ratchet in this repo already refuses exactly this
        # (scripts/ci/count_ratchet.py's `_base_ref_verdict`, invoked by
        # `checks_ratchet.py` with `--base-ref`); this gate had no
        # equivalent because it predates that shared module and writes a
        # per-check JSON mapping instead of one scalar. `base_ref` is None
        # only when no git ref resolves at all (this function's own test
        # suite runs `--repo-root` against synthetic non-git `tmp_path`
        # fixtures, per the worktree-identity comment above); the check is
        # then a no-op rather than a hard failure, since "no ref resolves"
        # is the harness the rest of this module already treats as
        # permissive, not the raise this comparison exists to catch.
        #
        # `--baseline` is a separate flag from `--repo-root` (build_parser()
        # above), so a caller may point it outside repo_root entirely, as
        # test_write_baseline_with_default_repo_root_succeeds_when_cwd_is_inside_it
        # does with a bare tmp_path file. A path with no tracked history in
        # THIS repository has no "value at the base ref" to compare against;
        # `git show`/`git ls-tree` against an out-of-repo pathspec fails
        # outright rather than reporting "absent" (Copilot would have caught
        # this as a false CONFIG failure had a test not already covered the
        # case), so this is checked before asking git anything.
        refusal = _base_ref_refusal(repo_root, baseline_path, recordable(found), writing=True)
        if refusal is not None:
            print(refusal[1], file=sys.stderr)
            return refusal[0]
        recorded = recordable(found)
        write_baseline(baseline_path, found)
        print(
            f"[OK] Wrote {baseline_path} from {len(violations)} violation(s) "
            f"across {examined} ADR record(s):"
        )
        failing = 0
        for name in CHECKS:
            if name in ZERO_TOLERANCE_CHECKS:
                live = _total(found[name])
                failing += live
                state = f", {live} live and FAILING" if live else ""
                note = f" (zero-tolerance, never recorded{state})"
            else:
                note = ""
            print(f"  {name}: {_total(recorded[name])}{note}")
        if failing:
            # The file is written, but a zero-tolerance violation is still live, so
            # the next plain run fails. Exit non-zero now so the caller sees it.
            print(
                f"[FAIL] {failing} zero-tolerance violation(s) the baseline cannot hold. "
                "Fix those records; the next plain run fails until then.",
                file=sys.stderr,
            )
            return EXIT_REGRESSION
        return EXIT_OK

    baseline = read_baseline(baseline_path)
    if isinstance(baseline, str):
        print(f"[CONFIG] {baseline}", file=sys.stderr)
        return EXIT_CONFIG

    refusal = _base_ref_refusal(repo_root, baseline_path, baseline, writing=False)
    if refusal is not None:
        print(refusal[1], file=sys.stderr)
        return refusal[0]

    excess, at_zero = _report(found, baseline)
    regressed = {name for name in CHECKS if excess[name]}
    if at_zero:
        print(f"Checks at zero and flippable to zero-tolerance: {', '.join(sorted(at_zero))}")
    else:
        print("No check is at zero yet; none can be flipped to zero-tolerance.")

    if args.show_all and violations:
        print(f"\nAll {len(violations)} violation(s):")
        _print_violations(violations, args.limit)

    if not regressed:
        print(
            f"\n[PASS] {len(violations)} violation(s) across {examined} ADR record(s), "
            "none outside the baseline."
        )
        return EXIT_OK

    print(f"\n[FAIL] {len(regressed)} check(s) gained a violation the baseline does not hold:")
    for name in sorted(regressed):
        print(f"  {name}: {_total(baseline[name])} -> {_total(found[name])}")
    if not args.show_all:
        _print_violations(_new_violations(violations, excess), args.limit)
    print(
        "\nFix the ADR frontmatter or prose behind each violation above. Fixing a "
        "different record does not offset it. Do NOT raise the baseline to clear "
        "this: the ratchet exists to stop new lifecycle drift, and raising it "
        "defeats the gate (issues #5191 and #5273)."
    )
    return EXIT_REGRESSION


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Ratcheted ADR lifecycle gate (issue #5191).")
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=None,
        help="Repository root (defaults to two levels above this script).",
    )
    parser.add_argument(
        "--baseline",
        type=Path,
        default=None,
        help=f"Baseline JSON path (default: {_BASELINE_PATH.name} beside this script).",
    )
    parser.add_argument(
        "--write-baseline",
        action="store_true",
        help=(
            "Record the current violations, per check and record, as the new ceiling. "
            "Exits 1 when a zero-tolerance violation is live, since none is recorded."
        ),
    )
    parser.add_argument(
        "--show-all",
        action="store_true",
        help="Print every violation, not only those under a regressed check.",
    )
    parser.add_argument("--limit", type=int, default=40, help="Max violations to print.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    repo_root_is_default = args.repo_root is None
    repo_root = (
        args.repo_root if args.repo_root is not None else Path(__file__).resolve().parents[2]
    )
    adr_dir = repo_root / ".project-toolkit" / "architecture"
    if not adr_dir.is_dir():
        print(f"[CONFIG] ADR directory not found: {adr_dir}", file=sys.stderr)
        return EXIT_CONFIG
    # An emptied or misrouted corpus (wrong --repo-root, or every record moved
    # out) still passes the `is_dir()` check above. `scan()` would then walk
    # zero records, `identities()` would report every check empty, and `run()` would
    # print "[PASS] 0 violation(s)": a missing corpus reads as a clean corpus
    # instead of failing loudly. `ADR_FILENAME_RE` excludes ADR-TEMPLATE.md, so
    # a template sitting alone does not count as evidence records were
    # examined (Copilot, PR #5209 round-7 review).
    if not any(ADR_FILENAME_RE.match(md.name) for md in adr_dir.glob("ADR-*.md")):
        print(f"[CONFIG] no ADR records found: {adr_dir}", file=sys.stderr)
        return EXIT_CONFIG
    if args.limit < 1:
        print("[CONFIG] --limit must be at least 1", file=sys.stderr)
        return EXIT_CONFIG
    return run(
        adr_dir,
        repo_root,
        args.baseline or _BASELINE_PATH,
        args,
        repo_root_is_default=repo_root_is_default,
    )


def validate_adr_lifecycle(repo_root: Path) -> bool:
    """Pre-PR gate adapter: True when no violation falls outside its baseline.

    A config error (exit 2) returns False. A gate that cannot read its own
    baseline has not run, and reporting that as a pass is the silent-pass failure
    `.claude/skills/ai-agents-validation-and-qa/references/rule-ci-scripts.md` MUST 11 and 12 exist
    to stop. A base refresh that times out raises ``BaseRefreshTimeoutError``,
    which the runner records as BLOCKED (issue #7863).
    """
    return main(["--repo-root", str(repo_root)]) == EXIT_OK


def cli(argv: list[str] | None = None) -> int:
    """Run :func:`main` for the command line, where a refresh timeout is exit 3.

    Returns:
        The process exit code.
    """
    try:
        return main(argv)
    except BaseRefreshTimeoutError as exc:
        print(f"[BLOCKED] ADR lifecycle: {exc}", file=sys.stderr)
        return EXIT_EXTERNAL


if __name__ == "__main__":
    sys.exit(cli())
