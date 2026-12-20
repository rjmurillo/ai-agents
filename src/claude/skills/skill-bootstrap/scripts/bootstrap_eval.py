#!/usr/bin/env python3
# taste-lint: ignore file-size, freeze and score share one case schema and grader validator.
"""Measure whether an authored skill makes an agent more capable.

A bootstrap run authors skills. This script measures each one: the pass rate
of an agent that has the skill minus the pass rate of the same agent without
it. Grading is deterministic (substring, regex, or set F1 over a JSON block),
so the same outputs always score the same.

Subcommands:

    freeze  Validate eval cases and write them to a file that cannot be
            changed afterwards. The file carries a SHA-256 of the sorted
            cases.
    score   Grade recorded agent outputs against a frozen file and report the
            capability delta per case, per skill, and overall, plus a
            benchmark block (mean, spread, and delta for pass rate, time, and
            tokens). `--detail` adds one graded record with evidence per run.
    check   Validate a draft cases file, where a case may carry an expected
            output and no grader yet, and report which cases still need one.
            `freeze` refuses a draft.

Cases file (`freeze --cases`):

    {"cases": [{"id": "C1", "skill": "acme-change-control",
                "source": "correction:<ref>" | "lens:<name>" | "outcome:<ref>",
                "prompt": "...", "grader": {...},
                "expected_output": "what a good answer contains, in prose"}]}

`expected_output` is optional and is for human readers; no grader reads it.
A draft case has `expected_output` and no `grader`. Run it once, read the
output, then write the grader from what you saw and freeze.

Graders:

    {"kind": "contains_all", "terms": ["a", "b"]}
        Pass when every term appears in the output (case-insensitive).
    {"kind": "regex", "pattern": "...", "ignore_case": true}
        Pass when `re.search` finds the pattern. `ignore_case` is optional.
        The search runs in a child process killed after 5 s. A timeout
        leaves that result ungraded, so its case scores `incomplete`, and
        warns on stderr. Pattern
        length and searched text are capped, and a quantified group that
        holds a quantifier or a `|` is refused at freeze time, but none of
        those caps bounds the run time; the deadline does.
    {"kind": "json_set_f1", "key": "stale", "gold": ["x"], "threshold": 0.8}
        Read the last fenced json block in the output that parses as an
        object, take the list under `key`, and compare it with `gold` as
        string sets. Pass when F1 >= threshold (default 1.0). A block that is
        not valid JSON, or not an object, is skipped. A missing key, a value
        that is not a list of strings, or no usable block fails the case.

Results file (`score --results`), JSON lines, several reps per case and
condition allowed:

    {"case_id": "C1", "condition": "baseline" | "with_skill", "output": "...",
     "duration_ms": 1234, "total_tokens": 5678}

`duration_ms` (finite, at least 0) and `total_tokens` (integer, at least 0)
are optional. A run without them adds nothing to the time and token means.

Each graded run gets a one-line evidence string: the terms found and missing
for `contains_all`, the pattern and whether it matched for `regex`, and the F1
with the missing and extra items for `json_set_f1`. `--detail` prints them.

Case signals (`signals` on each case row) map the pattern checks of the
agentskills.io evaluation guide onto the statuses below:

    never_passes         Both conditions have graded runs and neither passes
                         one. Suspect the grader or the prompt before the skill.
    unstable_baseline    Two or more graded baseline runs, mixed pass and fail.
    unstable_with_skill  The same, for with_skill. Add runs before trusting
                         the case status.

A case that passes in both conditions is `no_gap`, and one that passes only
with the skill is `gain`.

Case status in the score payload:

    gain        with_skill pass rate is above baseline.
    no_gap      baseline already passes every rep and with_skill does too, so
                the knowledge is not missing and the skill adds nothing
                measurable for this case.
    regression  with_skill pass rate is below baseline. This wins over no_gap:
                a baseline of 1.0 with a lower with_skill rate is a regression.
    flat        Equal pass rates and baseline below 1.0. One flat case among
                other statuses does not fail `score`. A skill whose cases are
                all flat fails it (owner decision D18, 2026-10-24).
    incomplete  A condition has no results, or a result could not be graded
                (a regex grader timed out).

Skill and overall means cover complete cases only, and include no_gap cases.

Exit codes:

    0  freeze wrote the file, check found a valid cases file, or score found
       every case complete (and met `--min-delta` when given).
    1  score found an incomplete case or a regression case, or the overall
       delta is below `--min-delta` (or unmeasured, when no case is complete).
       A skill whose cases are all flat also fails, in every mode: the
       payload names it under `flat_skills` and explains in `message`.
       With `--mode knowledge`, a skill whose cases are all no_gap also
       fails. The payload lists every failing case id under `failing_cases`.
    2  Configuration error: bad arguments, malformed or unreadable cases,
       results, or frozen file, a frozen file edited after freezing, an
       existing `--out` (also one that appears after the check; the sibling
       `bootstrap_mine.py` exits 3 for that race), an `--out` named `.` or
       `..`, an `--out` whose parent path runs through a file, or an `--out`
       inside a git work tree without `--allow-in-repo`.
    3  External error: git is missing, fails, or times out when it must be
       asked, the regex grader child fails, or the `--out` write fails.
       Any other stray I/O error also exits 3. The payload `error` is `git`
       for a git failure and `io` otherwise, as in `bootstrap_mine.py` and
       `bootstrap_boundary.py`.

Limits: freeze refuses to overwrite, so frozen means immutable on disk, and
the hash detects an edit to the cases at score time. It does not stop someone
from deleting the file and freezing new cases. The in-repo check asks git for
the work tree that encloses the output directory; it cannot see a path git
ignores differently from the check. Stdlib only, so the script runs from any
plugin root.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import statistics
import subprocess
import sys
from collections.abc import Callable, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, cast

FROZEN_SCHEMA = "skill-bootstrap-eval/1"
SOURCE_PREFIXES = ("correction:", "lens:", "outcome:")
CONDITIONS = ("baseline", "with_skill")
STATUSES = ("gain", "no_gap", "regression", "flat", "incomplete")
WORKFLOW_FAILING = ("regression", "incomplete")
CASE_KEYS = frozenset({"id", "skill", "source", "prompt", "grader"})
OPTIONAL_CASE_KEYS = frozenset({"expected_output"})
DRAFT_REQUIRED = CASE_KEYS - {"grader"}
EVIDENCE_TERMS_SHOWN = 8
EVIDENCE_ITEM_CHARS = 60
# The lookahead leaves each closing fence unconsumed, so a draft block that never
# closes cannot swallow the opening fence of the final block.
JSON_FENCE = re.compile(r"```json[ \t]*\r?\n(.*?)(?=```)", re.DOTALL | re.IGNORECASE)
NOT_A_REPO = "not a git repository"
MAX_PATTERN_CHARS = 256
GIT_TIMEOUT_S = 30
# `(?#...)` comments and `x` (verbose) flag groups let a quantifier hide from the nested-quantifier scan.
UNSCANNABLE_GROUP_RE = re.compile(r"\(\?(?:#|[aiLmsux-]*x[aiLmsux-]*[:)])")
MAX_SEARCHED_CHARS = 100_000
REGEX_TIMEOUT_S = 5.0
# Child-process body: read {"pattern", "ignore_case", "text"} on stdin, print 1 or 0.
REGEX_CHILD = (
    "import json, re, sys\n"
    "d = json.load(sys.stdin)\n"
    "flags = re.IGNORECASE if d['ignore_case'] else 0\n"
    "print(1 if re.search(d['pattern'], d['text'], flags) else 0)\n"
)

Payload = dict[str, Any]
# A grader returns None when it could not grade the output (a regex timeout).
Grade = Callable[[str], bool | None]


class ConfigError(Exception):
    """Bad input or a refused write: exit 2."""


class ExternalError(Exception):
    """git, the regex grader child, or a file write failed: exit 3.

    `kind` is the `error` name in the payload: `git` or `io`.
    """

    def __init__(self, message: str, kind: str = "io") -> None:
        super().__init__(message)
        self.kind = kind


# --- graders ---------------------------------------------------------------


def _check_keys(grader: Payload, allowed: set[str]) -> None:
    extra = sorted(set(grader) - allowed - {"kind"})
    if extra:
        raise ConfigError(f"grader {grader['kind']!r} has unknown keys: {', '.join(extra)}")


def _non_empty_strings(value: Any, what: str, allow_empty_list: bool = False) -> list[str]:
    if not isinstance(value, list) or (not value and not allow_empty_list):
        raise ConfigError(f"{what} must be a non-empty list of strings")
    if not all(isinstance(item, str) and item.strip() for item in value):
        raise ConfigError(f"{what} must hold only non-empty strings")
    return value


def _contains_all(grader: Payload) -> Grade:
    _check_keys(grader, {"terms"})
    terms = [t.casefold() for t in _non_empty_strings(grader.get("terms"), "terms")]
    return lambda output: all(term in output.casefold() for term in terms)


def _has_nested_quantifier(pattern: str) -> bool:
    """Conservatively detect a quantified group whose body holds `*`, `+`, `?`, or `{`.

    Character-class contents and escaped characters are literals. Over-rejects
    shapes such as `(a+b)*` on purpose: a case author can rewrite those, and a
    nested quantifier is the shape that makes `re.search` backtrack for ages.
    Also rejects a quantified group whose body holds a top-level `|`, as in
    `(a|a)*$`, whose overlapping branches backtrack exponentially. This
    over-rejects `(a|b)+` on purpose. It does not catch an alternation nested
    inside an unquantified inner group (`((a|a))*`), lookaround, or
    backreferences, and it is not a proof of linear time.
    Pairs with `_search_with_deadline`, which bounds the time of shapes this
    scan cannot see.
    Also rejects verbose mode (`(?x`, `(?ix)`) and comment groups (`(?#`): both
    hide quantifiers from this scan, as in `(?x)(a+) +$` and `(a+)(?#c)+$`.
    """
    stack = [False]  # one flag per open group: does its body hold a quantifier
    alternates = [False]  # one flag per open group: does its body hold a top-level `|`
    index = 0
    while index < len(pattern):
        char = pattern[index]
        if char == "\\":
            index += 1
        elif char == "[":
            index = _class_end(pattern, index)
        elif char == "(":
            if UNSCANNABLE_GROUP_RE.match(pattern, index):
                return True
            stack.append(False)
            alternates.append(False)
        elif char == ")" and len(stack) > 1:
            if _close_group(pattern, index, stack, alternates):
                return True
        else:
            _note_char(pattern, index, stack, alternates)
        index += 1
    return False


def _note_char(pattern: str, index: int, stack: list[bool], alternates: list[bool]) -> None:
    """Record a quantifier or `|` in the innermost open group."""
    char = pattern[index]
    if char == "|":
        alternates[-1] = True
    elif char in "*+{":
        stack[-1] = True
    elif char == "?" and not _opens_group(pattern, index):
        stack[-1] = True  # `(a?)+` backtracks like `(a*)+`


def _close_group(pattern: str, index: int, stack: list[bool], alternates: list[bool]) -> bool:
    """Pop the group closed at `index`; True when it is quantified and unsafe inside."""
    inner = stack.pop()
    has_alternation = alternates.pop()
    quantified = pattern[index + 1 : index + 2] in ("*", "+", "?", "{")
    if (inner or has_alternation) and quantified:
        return True
    stack[-1] = stack[-1] or inner or quantified
    return False


def _opens_group(pattern: str, index: int) -> bool:
    """True when the `?` at `index` is a group modifier, as in `(?:` or `(?P<name>`."""
    return pattern[index - 1 : index] == "(" and pattern[index - 2 : index - 1] != "\\"


def _class_end(pattern: str, start: int) -> int:
    """Return the index of the `]` that closes the class opened at `start`."""
    index = start + 1
    if pattern[index : index + 1] == "^":
        index += 1
    if pattern[index : index + 1] == "]":
        index += 1
    while index < len(pattern) and pattern[index] != "]":
        index += 2 if pattern[index] == "\\" else 1
    return index


def _regex(grader: Payload) -> Grade:
    _check_keys(grader, {"pattern", "ignore_case"})
    pattern = grader.get("pattern")
    ignore_case = grader.get("ignore_case", False)
    if not isinstance(pattern, str) or not pattern:
        raise ConfigError("regex pattern must be a non-empty string")
    if not isinstance(ignore_case, bool):
        raise ConfigError("regex ignore_case must be a boolean")
    if len(pattern) > MAX_PATTERN_CHARS:
        raise ConfigError(f"regex pattern is longer than {MAX_PATTERN_CHARS} characters")
    if _has_nested_quantifier(pattern):
        raise ConfigError("regex pattern has a quantified group that holds a quantifier")
    # Compile only to surface a bad pattern at freeze time; the search runs in a child.
    try:
        re.compile(pattern, re.IGNORECASE if ignore_case else 0)
    except (re.error, OverflowError, RecursionError) as exc:
        raise ConfigError(f"regex pattern does not compile: {exc}") from exc
    return lambda output: _search_with_deadline(pattern, ignore_case, output)


def _search_with_deadline(pattern: str, ignore_case: bool, output: str) -> bool | None:
    """Run `re.search` in a child process with a hard deadline.

    Shape checks cannot rule out polynomial backtracking such as `\\s*\\s*\\s*x`,
    and `signal.alarm` does not interrupt the C regex engine, so the deadline
    is a process kill. A timeout returns None, so the result stays ungraded and
    its case scores `incomplete` on either side, and prints a warning to stderr.
    """
    request = json.dumps(
        {"pattern": pattern, "ignore_case": ignore_case, "text": output[:MAX_SEARCHED_CHARS]}
    )
    try:
        done = subprocess.run(
            [sys.executable, "-I", "-c", REGEX_CHILD],
            input=request,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=REGEX_TIMEOUT_S,
            check=False,
        )
    except OSError as exc:
        raise ExternalError(f"regex grader child could not start: {exc}") from exc
    except subprocess.TimeoutExpired:
        print(f"warning: regex timed out after {REGEX_TIMEOUT_S} s: {pattern!r}", file=sys.stderr)
        return None
    if done.returncode != 0:
        raise ExternalError(f"regex grader child failed: {done.stderr.strip()[-200:]}")
    return done.stdout.strip() == "1"


def extract_last_json_object(output: str) -> Payload | None:
    """Return the last fenced json block that parses to an object, else None."""
    found = None
    for block in JSON_FENCE.findall(output):
        try:
            parsed = json.loads(block)
        except (ValueError, RecursionError):
            continue
        if isinstance(parsed, dict):
            found = parsed
    return found


def set_f1(predicted: set[str], gold: set[str]) -> float:
    """Return F1 of two string sets. Two empty sets agree perfectly."""
    if not predicted and not gold:
        return 1.0
    hits = len(predicted & gold)
    if hits == 0:
        return 0.0
    precision, recall = hits / len(predicted), hits / len(gold)
    return 2 * precision * recall / (precision + recall)


def _threshold(value: Any) -> float:
    ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    if not ok or not 0 < value <= 1:
        raise ConfigError("json_set_f1 threshold must be a number above 0 and at most 1")
    return float(value)


def _json_set_f1(grader: Payload) -> Grade:
    _check_keys(grader, {"key", "gold", "threshold"})
    key = grader.get("key")
    if not isinstance(key, str) or not key:
        raise ConfigError("json_set_f1 key must be a non-empty string")
    gold = {g.strip() for g in _non_empty_strings(grader.get("gold"), "gold", True)}
    threshold = _threshold(grader.get("threshold", 1.0))

    def grade(output: str) -> bool:
        block = extract_last_json_object(output)
        values = None if block is None else block.get(key)
        if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
            return False
        return set_f1({v.strip() for v in values}, gold) >= threshold

    return grade


GRADER_BUILDERS: dict[str, Callable[[Payload], Grade]] = {
    "contains_all": _contains_all,
    "regex": _regex,
    "json_set_f1": _json_set_f1,
}


def compile_grader(grader: Any) -> Grade:
    """Validate a grader spec and return a function from output text to pass."""
    if not isinstance(grader, dict):
        raise ConfigError("grader must be an object")
    kind = grader.get("kind")
    builder = GRADER_BUILDERS.get(kind) if isinstance(kind, str) else None
    if builder is None:
        raise ConfigError(f"unknown grader kind {kind!r}")
    return builder(grader)


# --- benchmark statistics -----------------------------------------------------
#
# The unit of observation differs by metric: `pass_rate` has one value per
# complete case (its pass rate over graded reps); `duration_ms` and
# `total_tokens` have one value per recorded run. A metric with no observations
# reports `n` 0 and a null mean. One observation has a mean and no spread, so
# `stdev` is null rather than zero.

METRICS = ("pass_rate", "duration_ms", "total_tokens")
ROUND_PLACES = 4


def is_measurement(value: object, *, integer: bool = False) -> bool:
    """True for a finite, non-negative number. A bool is not a measurement."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    if integer and not isinstance(value, int):
        return False
    try:
        return math.isfinite(value) and value >= 0
    except OverflowError:
        return False


def spread(values: Sequence[float]) -> Payload:
    """Return `n`, `mean`, and sample `stdev` (null below two observations)."""
    if not values:
        return {"n": 0, "mean": None, "stdev": None}
    return {
        "n": len(values),
        "mean": round(statistics.fmean(values), ROUND_PLACES),
        "stdev": round(statistics.stdev(values), ROUND_PLACES) if len(values) > 1 else None,
    }


def mean_delta(base: Sequence[float], other: Sequence[float]) -> float | None:
    """Mean of `other` minus mean of `base`, rounded once from the raw values.

    Subtracting two means that `spread` already rounded would round twice and
    can differ from `overall.capability_delta` in the last place.
    """
    if not base or not other:
        return None
    return round(statistics.fmean(other) - statistics.fmean(base), ROUND_PLACES)


def configuration_stats(observations: dict[str, list[float]]) -> Payload:
    """Spread of every metric for one configuration (baseline or with_skill)."""
    return {metric: spread(observations.get(metric, [])) for metric in METRICS}


def benchmark(baseline: dict[str, list[float]], with_skill: dict[str, list[float]]) -> Payload:
    """Per-configuration spread plus `with_skill` minus `baseline` for each mean.

    A delta is null when either side has no observations, so a missing
    measurement never reads as a zero change.
    """
    base, skill = configuration_stats(baseline), configuration_stats(with_skill)
    delta: Payload = {m: mean_delta(baseline.get(m, []), with_skill.get(m, [])) for m in METRICS}
    return {"baseline": base, "with_skill": skill, "delta": delta}


def _shown(items: list[str]) -> str:
    """Comma-join up to EVIDENCE_TERMS_SHOWN items, each clipped; say how many were left out."""
    clipped = [
        i if len(i) <= EVIDENCE_ITEM_CHARS else i[:EVIDENCE_ITEM_CHARS] + "..." for i in items
    ]
    extra = len(clipped) - EVIDENCE_TERMS_SHOWN
    # An empty item (a whitespace-only list entry) must stay visible, not read as "none".
    shown = [item or "(empty)" for item in clipped[:EVIDENCE_TERMS_SHOWN]]
    text = ", ".join(shown) or "none"
    return text if extra <= 0 else f"{text} (+{extra} more)"


def _json_evidence(grader: Payload, output: str) -> str:
    block = extract_last_json_object(output)
    values = None if block is None else block.get(grader["key"])
    if block is None:
        return "no fenced json object in the output"
    if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
        return f"key {grader['key']!r} is missing or not a list of strings"
    predicted, gold = {v.strip() for v in values}, {g.strip() for g in grader["gold"]}
    return (
        f"f1 {set_f1(predicted, gold):.2f} (threshold {grader.get('threshold', 1.0)}); "
        f"missing: {_shown(sorted(gold - predicted))}; extra: {_shown(sorted(predicted - gold))}"
    )


def explain(grader: Payload, output: str, passed: bool | None) -> str:
    """Return one line saying why a run passed or failed.

    `passed` comes from the grader and is never recomputed here, so the
    evidence cannot disagree with the score. It reads the same output the
    grader read, with the same helpers where the grader has them.
    """
    if passed is None:
        return "ungraded: the regex grader timed out"
    kind = grader["kind"]
    if kind == "contains_all":
        folded = output.casefold()
        found = [t for t in grader["terms"] if t.casefold() in folded]
        lost = [t for t in grader["terms"] if t.casefold() not in folded]
        return f"found: {_shown(found)}; missing: {_shown(lost)}"
    if kind == "regex":
        verdict = "matched" if passed else "did not match"
        return f"pattern {_shown([grader['pattern']])} {verdict}"
    return _json_evidence(grader, output)


# --- cases and frozen file --------------------------------------------------


def _read_json(path: str, what: str) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as exc:
        raise ConfigError(f"cannot read {what} {path}: {exc}") from exc


def _validate_case(case: Any, position: int, allow_draft: bool = False) -> Payload:
    if not isinstance(case, dict):
        raise ConfigError(f"case {position} is not an object")
    required = DRAFT_REQUIRED if allow_draft else CASE_KEYS
    missing = sorted(required - set(case))
    extra = sorted(set(case) - CASE_KEYS - OPTIONAL_CASE_KEYS)
    if missing == ["grader"] and not extra and "expected_output" in case:
        raise ConfigError(
            f"case {position} is a draft with no grader; run it, read the output, "
            "write the grader, then freeze"
        )
    if missing or extra:
        raise ConfigError(f"case {position} keys: missing {missing}, unknown {extra}")
    for key in ("id", "skill", "prompt", *(k for k in OPTIONAL_CASE_KEYS if k in case)):
        if not isinstance(case[key], str) or not case[key].strip():
            raise ConfigError(f"case {position} {key} must be a non-empty string")
    source = case["source"]
    prefix = next(
        (p for p in SOURCE_PREFIXES if isinstance(source, str) and source.startswith(p)), ""
    )
    if not prefix or not source[len(prefix) :].strip():
        raise ConfigError(
            f"case {case['id']} source must be {' | '.join(p + '<ref>' for p in SOURCE_PREFIXES)}"
        )
    if "grader" not in case:
        if "expected_output" not in case:
            raise ConfigError(f"case {case['id']} is a draft and needs expected_output")
        return case
    try:
        compile_grader(case["grader"])
    except ConfigError as exc:
        raise ConfigError(f"case {case['id']}: {exc}") from exc
    return case


def validate_cases(raw: Any, allow_draft: bool = False) -> list[Payload]:
    """Return the cases sorted by id, or raise ConfigError on any defect.

    A draft case has `expected_output` and no `grader`. Only `check` allows it:
    a frozen file holds graded cases, so gold is fixed before any run is scored.
    """
    cases = raw.get("cases") if isinstance(raw, dict) else None
    if not isinstance(cases, list) or not cases:
        raise ConfigError('input must be {"cases": [...]} with at least one case')
    checked = [_validate_case(case, i, allow_draft) for i, case in enumerate(cases)]
    ids = [case["id"] for case in checked]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise ConfigError(f"duplicate case ids: {', '.join(duplicates)}")
    return sorted(checked, key=lambda case: case["id"])


def cases_digest(cases: list[Payload]) -> str:
    """Return the SHA-256 of the canonical JSON of the cases list."""
    canonical = json.dumps(cases, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def enclosing_repo(directory: Path) -> Path | None:
    """Return the git work tree that contains `directory`, or None when there is none.

    The directory may not exist yet, so ask from its nearest existing ancestor.
    Fails closed: any git failure other than "not a repository" raises.
    """
    probe = directory.resolve()
    while not probe.exists():
        probe = probe.parent
    try:
        proc = subprocess.run(
            ["git", "-C", str(probe), "rev-parse", "--show-toplevel"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=GIT_TIMEOUT_S,
            env={**os.environ, "LC_ALL": "C"},  # the "not a git repository" test needs English
        )
    except FileNotFoundError as exc:
        raise ExternalError("git is not on PATH, so the in-repo check cannot run", "git") from exc
    except subprocess.TimeoutExpired as exc:
        raise ExternalError(
            f"git rev-parse timed out after {GIT_TIMEOUT_S} s for {probe}", "git"
        ) from exc
    except OSError as exc:
        raise ExternalError(f"git could not run for {probe}: {exc}", "git") from exc
    if proc.returncode == 0:
        return Path(proc.stdout.strip()).resolve()
    if NOT_A_REPO in proc.stderr.lower():
        return None
    raise ExternalError(f"git rev-parse failed for {probe}: {proc.stderr.strip()}", "git")


def _is_occupied(out: Path) -> bool:
    """True when `out` exists, counting a dangling symlink as present."""
    return out.is_symlink() or out.exists()


def _already_exists(out: Path) -> ConfigError:
    return ConfigError(f"{out} already exists; a frozen file is immutable, pick a new path")


def check_out_path(requested: Path, allow_in_repo: bool) -> Path:
    """Return the path to write, or raise ConfigError when `requested` is not allowed.

    One owner for the --out policy. The parent is resolved and the final
    component is not, so a symlink at --out is refused, not followed.
    """
    if requested.name in ("", ".", ".."):
        raise ConfigError(f"--out {str(requested)!r} must end in a file name")
    out = requested.parent.resolve() / requested.name
    if _is_occupied(out):
        raise _already_exists(out)
    ancestor = out.parent
    while not ancestor.exists():
        if ancestor.parent == ancestor:
            # A drive or share root is its own parent, so the walk must stop here.
            raise ConfigError(f"{out} cannot be created: {ancestor} does not exist")
        ancestor = ancestor.parent
    if not ancestor.is_dir():
        raise ConfigError(f"{out} cannot be created: {ancestor} is a file, not a directory")
    repo = None if allow_in_repo else enclosing_repo(out.parent)
    if repo is not None:
        raise ConfigError(
            f"{out} is inside the git work tree {repo}; write outside it, or pass"
            " --allow-in-repo to commit the eval cases on purpose"
        )
    return out


# Preserve the original helper name for callers that predate the replay CLI.
_check_out_path = check_out_path


def freeze(args: argparse.Namespace) -> tuple[int, Payload]:
    cases = validate_cases(_read_json(args.cases, "cases file"))
    out = check_out_path(Path(args.out), args.allow_in_repo)
    record = {
        "schema": FROZEN_SCHEMA,
        "frozen_at": datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z"),
        "sha256": cases_digest(cases),
        "cases": cases,
    }
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        # Mode "x" refuses an --out that appeared since the check.
        with out.open("x", encoding="utf-8") as handle:
            handle.write(json.dumps(record, indent=2, sort_keys=True) + "\n")
    except FileExistsError as exc:
        if _is_occupied(out):
            raise _already_exists(out) from exc
        raise ExternalError(f"cannot write {out}: {exc}") from exc
    except OSError as exc:
        raise ExternalError(f"cannot write {out}: {exc}") from exc
    return 0, {
        "frozen": out.as_posix(),
        "sha256": record["sha256"],
        "skills": sorted({case["skill"] for case in cases}),
        "examined": {"cases": len(cases)},
    }


def check(args: argparse.Namespace) -> tuple[int, Payload]:
    """Validate a cases file that may hold drafts, and list the cases still without a grader."""
    cases = validate_cases(_read_json(args.cases, "cases file"), allow_draft=True)
    drafts = [case["id"] for case in cases if "grader" not in case]
    return 0, {
        "valid": True,
        "skills": sorted({case["skill"] for case in cases}),
        "examined": {
            "cases": len(cases),
            "graded": len(cases) - len(drafts),
            "drafts": len(drafts),
        },
        "draft_ids": drafts,
    }


# --- scoring ----------------------------------------------------------------


def load_frozen(path: str) -> list[Payload]:
    """Return the frozen cases after checking the schema and the hash."""
    record = _read_json(path, "frozen file")
    if not isinstance(record, dict) or record.get("schema") != FROZEN_SCHEMA:
        raise ConfigError(f"{path} is not a {FROZEN_SCHEMA} file")
    cases = validate_cases({"cases": record.get("cases")})
    if cases_digest(cases) != record.get("sha256"):
        raise ConfigError(f"frozen file was edited after freezing: {path}")
    return cases


def _timing(row: Payload, key: str, number: int, *, integer: bool = False) -> float | None:
    value = row.get(key)
    if value is None:
        return None
    if not is_measurement(value, integer=integer):
        kind = "an integer" if integer else "a number"
        raise ConfigError(f"results line {number}: {key} must be {kind} of at least 0")
    return cast("float | None", value)


def _parse_result(line: str, number: int, cases: dict[str, Payload]) -> Payload:
    try:
        row = json.loads(line)
    except (ValueError, RecursionError) as exc:
        raise ConfigError(f"results line {number} is not JSON: {exc}") from exc
    if not isinstance(row, dict):
        raise ConfigError(f"results line {number} is not an object")
    case_id, condition, output = row.get("case_id"), row.get("condition"), row.get("output")
    if not isinstance(case_id, str) or case_id not in cases:
        raise ConfigError(f"results line {number}: unknown case_id {case_id!r}")
    if condition not in CONDITIONS:
        raise ConfigError(f"results line {number}: unknown condition {condition!r}")
    if not isinstance(output, str):
        raise ConfigError(f"results line {number}: output must be a string")
    return {
        "case_id": case_id,
        "condition": condition,
        "output": output,
        "duration_ms": _timing(row, "duration_ms", number),
        "total_tokens": _timing(row, "total_tokens", number, integer=True),
    }


def grade_results(
    path: str, cases: list[Payload]
) -> tuple[dict[tuple[str, str], list[bool | None]], list[Payload]]:
    """Grade every result line.

    Return pass flags per (case, condition) and one record per run with its
    rep number, pass flag, evidence, and recorded time and tokens.
    """
    by_id = {case["id"]: case for case in cases}
    graders = {case_id: compile_grader(case["grader"]) for case_id, case in by_id.items()}
    try:
        # Split on "\n" only: str.splitlines also splits on U+2028 and U+0085, which JSON
        # allows raw inside a string.
        lines = Path(path).read_text(encoding="utf-8").split("\n")
    except (OSError, ValueError) as exc:
        raise ConfigError(f"cannot read results {path}: {exc}") from exc
    tally: dict[tuple[str, str], list[bool | None]] = {}
    runs: list[Payload] = []
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        run = _parse_result(line, number, by_id)
        passed = graders[run["case_id"]](run["output"])
        flags = tally.setdefault((run["case_id"], run["condition"]), [])
        flags.append(passed)
        runs.append(_run_record(run, by_id[run["case_id"]], passed, rep=len(flags)))
    return tally, runs


def _run_record(run: Payload, case: Payload, passed: bool | None, rep: int) -> Payload:
    return {
        "case_id": run["case_id"],
        "condition": run["condition"],
        "rep": rep,
        "passed": passed,
        "evidence": explain(case["grader"], run["output"], passed),
        "duration_ms": run["duration_ms"],
        "total_tokens": run["total_tokens"],
    }


def _rate(flags: list[bool | None]) -> float | None:
    graded = _graded(flags)
    return sum(graded) / len(graded) if graded else None


def _status(baseline: float | None, with_skill: float | None) -> str:
    if baseline is None or with_skill is None:
        return "incomplete"
    if with_skill > baseline:
        return "gain"
    if with_skill < baseline:
        return "regression"
    return "no_gap" if baseline == 1.0 else "flat"


def _signals(base_flags: list[bool | None], with_flags: list[bool | None]) -> list[str]:
    """Pattern-analysis flags for one case. See the module docstring."""
    graded = {"baseline": _graded(base_flags), "with_skill": _graded(with_flags)}
    signals = []
    if all(flags and not any(flags) for flags in graded.values()):
        signals.append("never_passes")
    for condition, name in (
        ("baseline", "unstable_baseline"),
        ("with_skill", "unstable_with_skill"),
    ):
        flags = graded[condition]
        if len(flags) > 1 and any(flags) and not all(flags):
            signals.append(name)
    return signals


def _graded(flags: list[bool | None]) -> list[bool]:
    return [flag for flag in flags if flag is not None]


def _case_row(case: Payload, tally: dict[tuple[str, str], list[bool | None]]) -> Payload:
    base_flags = tally.get((case["id"], "baseline"), [])
    with_flags = tally.get((case["id"], "with_skill"), [])
    baseline, with_skill = _rate(base_flags), _rate(with_flags)
    delta = with_skill - baseline if baseline is not None and with_skill is not None else None
    ungraded = (base_flags + with_flags).count(None)
    return {
        "id": case["id"],
        "skill": case["skill"],
        "baseline_pass_rate": baseline,
        "with_skill_pass_rate": with_skill,
        "delta": delta,
        # An ungraded result on either side could hide a pass, so the case is incomplete.
        "status": "incomplete" if ungraded else _status(baseline, with_skill),
        "ungraded_runs": ungraded,
        "baseline_runs": len(base_flags),
        "with_skill_runs": len(with_flags),
        "signals": _signals(base_flags, with_flags),
    }


def _summary(rows: list[Payload]) -> Payload:
    """Means over complete rows, the capability delta, and counts by status."""
    complete = [row for row in rows if row["status"] != "incomplete"]
    counts = {status: sum(1 for row in rows if row["status"] == status) for status in STATUSES}
    if not complete:
        return {"baseline": None, "with_skill": None, "capability_delta": None, "statuses": counts}
    baseline = sum(row["baseline_pass_rate"] for row in complete) / len(complete)
    with_skill = sum(row["with_skill_pass_rate"] for row in complete) / len(complete)
    return {
        "baseline": round(baseline, 4),
        "with_skill": round(with_skill, 4),
        "capability_delta": round(with_skill - baseline, 4),
        "statuses": counts,
    }


def _observations(
    rows: list[Payload], runs: list[Payload], condition: str
) -> dict[str, list[float]]:
    """Pass rate per complete case, plus time and tokens per recorded run."""
    rate_key = "baseline_pass_rate" if condition == "baseline" else "with_skill_pass_rate"
    complete = {row["id"] for row in rows if row["status"] != "incomplete"}
    mine = [run for run in runs if run["condition"] == condition]
    return {
        "pass_rate": [row[rate_key] for row in rows if row["id"] in complete],
        "duration_ms": [r["duration_ms"] for r in mine if r["duration_ms"] is not None],
        "total_tokens": [r["total_tokens"] for r in mine if r["total_tokens"] is not None],
    }


def _rounded(rows: list[Payload]) -> list[Payload]:
    keys = ("baseline_pass_rate", "with_skill_pass_rate", "delta")
    return [
        {k: (round(v, 4) if k in keys and v is not None else v) for k, v in row.items()}
        for row in rows
    ]


def _failing_cases(
    rows: list[Payload], skills: dict[str, Payload], mode: str
) -> tuple[list[str], list[str]]:
    """Return the ids that fail the gate and the skills whose every case is flat."""
    failing_cases = [row["id"] for row in rows if row["status"] in WORKFLOW_FAILING]
    if mode == "knowledge":
        # A lens passes when one frozen case fails at baseline, so only a skill whose
        # cases are all no_gap fails; one no_gap case among gains does not.
        for name in skills:
            own = [row for row in rows if row["skill"] == name]
            if all(row["status"] == "no_gap" for row in own):
                failing_cases += [row["id"] for row in own]
    # Every case flat means the skill moved no pass rate and the baseline still misses
    # cases, so the skill does not transfer. One flat case among other statuses passes.
    flat_skills = [
        name
        for name in skills
        if all(row["status"] == "flat" for row in rows if row["skill"] == name)
    ]
    for name in flat_skills:
        failing_cases += [row["id"] for row in rows if row["skill"] == name]
    return failing_cases, flat_skills


def score(args: argparse.Namespace) -> tuple[int, Payload]:
    cases = load_frozen(args.frozen)
    tally, runs = grade_results(args.results, cases)
    rows = [_case_row(case, tally) for case in cases]
    skills = {
        name: _summary([row for row in rows if row["skill"] == name])
        for name in sorted({row["skill"] for row in rows})
    }
    overall = _summary(rows)
    failing_cases, flat_skills = _failing_cases(rows, skills, args.mode)
    failing = bool(failing_cases)
    payload: Payload = {
        "mode": args.mode,
        "failing_cases": failing_cases,
        "flat_skills": flat_skills,
        "cases": _rounded(rows),
        "skills": skills,
        "overall": overall,
        "benchmark": benchmark(
            _observations(rows, runs, "baseline"), _observations(rows, runs, "with_skill")
        ),
        "examined": {"cases": len(cases), "results": len(runs)},
    }
    if args.detail:
        payload["runs"] = runs
    if flat_skills:
        message = (
            f"every case is flat for skill(s): {', '.join(flat_skills)}. "
            "Equal pass rates below 1.0 mean the skill does not transfer. "
            "Fix the skill or the case."
        )
        payload["message"] = message
        print(f"bootstrap_eval: {message}", file=sys.stderr)
    if args.min_delta is not None:
        delta = overall["capability_delta"]
        met = delta is not None and delta >= args.min_delta
        payload["min_delta"] = {"required": args.min_delta, "met": met}
        failing = failing or not met
    return (1 if failing else 0), payload


# --- CLI --------------------------------------------------------------------


_HELP_EPILOG = """\
examples:
  %(prog)s freeze --cases cases.json --out ~/frozen.json
  %(prog)s check --cases cases.json

exit codes:
  0  freeze wrote the file, cases are valid, or every case scored complete
  1  incomplete or regression case, delta below --min-delta, or a flat skill
  2  bad arguments, bad cases or results, edited frozen file, or unsafe --out
  3  git failed, the grader failed, or the --out write failed
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        allow_abbrev=False,
        prog="bootstrap_eval",
        description=__doc__.split("\n\n")[0],
        epilog=_HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_freeze = sub.add_parser(
        "freeze", allow_abbrev=False, help="validate cases and write an immutable frozen file"
    )
    p_freeze.add_argument("--cases", required=True, help="cases JSON file")
    p_freeze.add_argument("--out", required=True, help="frozen file to create (must not exist)")
    p_freeze.add_argument(
        "--allow-in-repo",
        action="store_true",
        help="allow --out inside a git work tree, to commit the eval cases on purpose",
    )

    p_check = sub.add_parser(
        "check", allow_abbrev=False, help="validate a cases file that may hold ungraded drafts"
    )
    p_check.add_argument("--cases", required=True, help="cases JSON file")

    p_score = sub.add_parser(
        "score", allow_abbrev=False, help="grade results and report the capability delta"
    )
    p_score.add_argument("--frozen", required=True, help="frozen file from freeze")
    p_score.add_argument("--results", required=True, help="JSON lines of agent outputs")
    p_score.add_argument(
        "--min-delta", type=float, help="exit 1 when the overall capability delta is below this"
    )
    p_score.add_argument(
        "--detail",
        action="store_true",
        help="add one record per run (pass flag, evidence, time, tokens) under `runs`",
    )
    p_score.add_argument(
        "--mode",
        choices=("workflow", "knowledge"),
        default="workflow",
        help="knowledge mode also fails a skill whose cases are all no_gap",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    handlers = {"freeze": freeze, "check": check, "score": score}
    try:
        if getattr(args, "min_delta", None) is not None and not math.isfinite(args.min_delta):
            raise ConfigError("--min-delta must be a finite number")
        code, payload = handlers[args.command](args)
    except ConfigError as exc:
        print(json.dumps({"error": "config", "message": str(exc)}))
        return 2
    except ExternalError as exc:
        print(json.dumps({"error": exc.kind, "message": str(exc)}))
        return 3
    except OSError as exc:
        print(json.dumps({"error": "io", "message": str(exc)}))
        return 3
    print(json.dumps(payload, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
