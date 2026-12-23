"""Score past-bug replay runs: catch rates per split, and the generalization verdict.

A helper module for `bootstrap_replay.py score` and `export-skillopt`, not a
CLI. Stdlib only. No model judges another model: a review catches a case when
one of its first five `FINDING:` lines names a defect file and the defect class.

The verdict reads only the held-out `sel` split. The `train` split diagnoses
memorization: a skill that lifts `train` and not `sel` fits the bugs it was
written from.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

import replay_mine
import replay_split

if TYPE_CHECKING:
    from collections.abc import Mapping

ConfigError = replay_mine.ConfigError
TOP_N = 5
MAJORITY_THRESHOLD = 0.5
FIRST_TRIAL = 0
MODEL_TRIALS = 7
_PROVENANCE = ("model", "served_model", "prompt_sha256")
LINE_WINDOW = 25
CONDITIONS = ("baseline", "with_skill", "current_skill", "null_control")
REFERENCES = ("baseline", "current_skill")
OVERFIT_GAP_WARN = 0.25
SPAM_VOLUME_RATIO = 2.0
SPAM_PRECISION_DROP = 0.15
Z95 = 1.959963984540054

_FINDING = re.compile(
    r"^\s*(?:[-*]\s*)?(?:\*\*)?FINDING(?:\*\*)?\s*:\s*"
    r"(?P<location>[^|]+?)\s*\|\s*(?P<klass>[A-Za-z][A-Za-z -]*?)\s*\|\s*(?P<text>\S.*?)\s*$",
    re.IGNORECASE,
)
_LINE_SUFFIX = re.compile(r":(\d+)(?:-\d+)?$|:(?:\?|-)$")
_MIN_PATH_LEN = 3
MAX_LINE_DIGITS = 9

Payload = dict[str, Any]
Table = dict[tuple[str, str], list[Payload]]
JsonValue = Payload | list[Any] | str | float | int | bool | None


def parse_findings(raw: str) -> list[Payload]:
    """Parse the reviewer's `FINDING:` lines.

    Returns:
        Paths, line numbers and defect classes in answer order.
    """
    found = []
    for match in filter(None, map(_FINDING.match, raw.splitlines())):
        location = match.group("location").strip().strip("`").strip().replace("\\", "/")
        suffix = _LINE_SUFFIX.search(location)
        digits = suffix.group(1) if suffix and suffix.group(1) else ""
        # A line number this long is no location, and int() would raise on thousands of digits.
        oversized = len(digits) > MAX_LINE_DIGITS
        line = int(digits) if digits and not oversized else None
        path = "" if oversized else _LINE_SUFFIX.sub("", location)
        found.append(
            {
                "path": path.removeprefix("./"),
                "line": line,
                "klass": match.group("klass").strip().lower().replace(" ", "-"),
            }
        )
    return found


def same_file(a: str, b: str) -> bool:
    """Match paths at directory boundaries.

    Returns:
        True for equal paths or a matching suffix of at least three characters.
    """
    if not a or not b:
        return False
    shorter, longer = sorted((a, b), key=len)
    return a == b or (len(shorter) >= _MIN_PATH_LEN and longer.endswith("/" + shorter))


def grade(output: str, expected: Payload) -> Payload:
    """Compare one review to the expected finding.

    Returns:
        Validity, catch and location flags, and finding counts.
    """
    findings = parse_findings(output)
    lines_found = sum(bool(line.strip()) for line in output.splitlines())
    valid = (
        bool(findings)
        and len(findings) == lines_found
        and all(f["path"] and f["klass"] in replay_split.DEFECT_CLASSES for f in findings)
    )
    top = findings[:TOP_N] if valid else []
    files, klass = expected["defect_files"], expected["defect_class"]
    blamed = {b["file"]: b["lines"] for b in expected.get("blame_lines", ())}
    caught = file_hit = line_hit = False
    for finding in top:
        hit = [f for f in files if same_file(finding["path"], f)]
        if not hit:
            continue
        file_hit = True
        if finding["klass"] == klass:
            caught = True
            line = finding["line"]
            lines = (n for f in hit for n in blamed.get(f, ()))
            if line is not None and any(abs(line - n) <= LINE_WINDOW for n in lines):
                line_hit = True
    return {
        "valid_review": output.strip().upper() == "NO FINDINGS" or valid,
        "caught": caught,
        "near_miss": file_hit and not caught,
        "file_hit": file_hit,
        "line_hit": line_hit,
        "findings": len(top),
        "extra_findings": max(0, len(findings) - TOP_N),
    }


def valid_trial(value: JsonValue) -> bool:
    match value:
        case bool():
            return False
    return isinstance(value, int) and value >= FIRST_TRIAL


def _run_key(row: Payload, cases: Mapping[str, Payload], where: str) -> tuple[str, str, int]:
    case_id, condition = row.get("case_id"), row.get("condition")
    trial = row.get("trial", FIRST_TRIAL)
    if not isinstance(case_id, str) or case_id not in cases:
        message = f"{where}: unknown case_id {case_id!r}"
        raise ConfigError(message)
    if condition not in CONDITIONS:
        message = f"{where}: condition must be one of {', '.join(CONDITIONS)}"
        raise ConfigError(message)
    if not valid_trial(trial):
        message = f"{where}: trial must be a whole number"
        raise ConfigError(message)
    return case_id, condition, trial


def _review(row: Payload, expected: Payload, where: str) -> Payload:
    result: Payload = {"grade": None}
    if row.get("error") is None:
        output = row.get("output")
        if not isinstance(output, str):
            message = f"{where}: a run needs a string output or an error"
            raise ConfigError(message)
        result["grade"] = grade(output, expected)
    if "trial" not in row:
        result["implicit_trial"] = True
    for field in _PROVENANCE:
        if field not in row:
            continue
        if not isinstance(row[field], str) or not row[field].strip():
            message = f"{where}: invalid {field}"
            raise ConfigError(message)
        result[field] = row[field]
    return result


def _result_row(line: str, where: str) -> Payload:
    try:
        row = json.loads(line)
    except (ValueError, RecursionError) as exc:
        message = f"{where}: not JSON: {exc}"
        raise ConfigError(message) from exc
    if not isinstance(row, dict):
        message = f"{where}: a result must be an object"
        raise ConfigError(message)
    return row


def load_results(path: str, cases: Mapping[str, Payload]) -> list[Payload]:
    """Parse one result per JSON line.

    Returns:
        Graded runs in input order.

    Raises:
        replay_mine.ConfigError: Results are unreadable, malformed or duplicated.
    """
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        message = f"cannot read results {path}: {exc}"
        raise replay_mine.ConfigError(message) from exc
    rows = []
    seen: set[tuple[str, str, int]] = set()
    for number, line in enumerate(text.split("\n"), start=1):
        if not line.strip():
            continue
        where = f"{path}:{number}"
        row = _result_row(line, where)
        key = _run_key(row, cases, where)
        if key in seen:
            message = f"{where}: duplicate run {key}"
            raise ConfigError(message)
        seen.add(key)
        case_id, condition, trial = key
        result = _review(row, cases[case_id]["expected_finding"], where)
        result.update(case_id=case_id, condition=condition, trial=trial)
        rows.append(result)
    return rows


def wilson(successes: int, total: int) -> list[float] | None:
    if total == 0:
        return None
    p = successes / total
    denom = 1 + Z95**2 / total
    centre = (p + Z95**2 / (2 * total)) / denom
    half = Z95 * math.sqrt(p * (1 - p) / total + Z95**2 / (4 * total**2)) / denom
    return [round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)]


def _per_case(rows: list[Payload]) -> Table:
    table: Table = {}
    for row in rows:
        grade_result = row["grade"]
        if grade_result and grade_result["valid_review"]:
            table.setdefault((row["case_id"], row["condition"]), []).append(grade_result)
    return table


def _rate(grades: list[Payload] | None, key: str = "caught") -> float | None:
    if not grades:
        return None
    return sum(1 for g in grades if g[key]) / len(grades)


def _arm(table: Table, ids: list[str], condition: str) -> Payload:
    grades = [g for i in ids for g in table.get((i, condition), ())]
    caught = sum(1 for g in grades if g["caught"])
    emitted = sum(g["findings"] for g in grades)
    rates = [r for r in (_rate(table.get((i, condition))) for i in ids) if r is not None]
    return {
        "cases_scored": len(rates),
        "trials": len(grades),
        "catch_rate": round(sum(rates) / len(rates), 4) if rates else None,
        "file_hit_rate": _mean([_rate(table.get((i, condition)), "file_hit") for i in ids]),
        "line_hit_rate": _mean([_rate(table.get((i, condition)), "line_hit") for i in ids]),
        "wilson95": wilson(caught, len(grades)),
        "mean_findings_per_review": round(emitted / len(grades), 4) if grades else None,
        "precision_proxy": round(caught / emitted, 4) if emitted else None,
    }


def _mean(values: list[float | None]) -> float | None:
    kept = [v for v in values if v is not None]
    return round(sum(kept) / len(kept), 4) if kept else None


def _delta(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else round(a - b, 4)


def _flipped(table: Table, case_id: str, reference: str) -> bool:
    null = _rate(table.get((case_id, "null_control")))
    return null is not None and null != _rate(table.get((case_id, reference)))


def _paired_rates(
    table: Table, ids: list[str], reference: str, other: str
) -> list[tuple[str, float, float]]:
    return [
        (i, r, n)
        for i in ids
        if (r := _rate(table.get((i, reference)))) is not None
        if (n := _rate(table.get((i, other)))) is not None
    ]


def null_disagreement(table: Table, ids: list[str], reference: str) -> Payload | None:
    """Return how often a byte-identical rerun disagrees with the reference arm.

    `by_rate` counts cases whose catch rates differ; `by_majority` counts cases
    whose majority vote (rate above 0.5) differs.

    Returns:
        Disagreement fractions and case IDs, or None without paired runs.
    """
    paired = _paired_rates(table, ids, reference, "null_control")
    if not paired:
        return None
    by_rate = [i for i, r, n in paired if r != n]
    by_majority = [i for i, r, n in paired if (r > MAJORITY_THRESHOLD) != (n > MAJORITY_THRESHOLD)]
    return {
        "cases": len(paired),
        "by_rate": round(len(by_rate) / len(paired), 4),
        "by_majority": round(len(by_majority) / len(paired), 4),
        "rate_cases": by_rate,
        "majority_cases": by_majority,
    }


def _split_report(table: Table, ids: list[str], reference: str) -> Payload:
    ref, cand = _arm(table, ids, reference), _arm(table, ids, "with_skill")
    gains, regressions, noisy = [], [], []
    for case_id, r, w in _paired_rates(table, ids, reference, "with_skill"):
        if r == w:
            continue
        if _flipped(table, case_id, reference):
            noisy.append(case_id)
        elif w > r:
            gains.append(case_id)
        else:
            regressions.append(case_id)
    return {
        "reference": ref,
        "with_skill": cand,
        "delta": _delta(cand["catch_rate"], ref["catch_rate"]),
        "file_hit_delta": _delta(cand["file_hit_rate"], ref["file_hit_rate"]),
        "gains": gains,
        "regressions": regressions,
        "null_flipped": noisy,
    }


def _incomplete(
    rows: list[Payload], table: Table, ids: list[str], reference: str, *, held_out: bool
) -> list[str]:
    # Model runs have a fixed plan even if every arm lost the same trailing trials.
    model = any(key in row for row in rows for key in _PROVENANCE)
    cases = set(ids)
    runs = [row for row in rows if row["case_id"] in cases]
    required = {"baseline", reference, "with_skill"}
    if (model and held_out) or any(r["condition"] == "null_control" for r in runs):
        required.add("null_control")
    runs = [r for r in runs if r["condition"] in required]
    if model:
        trials = MODEL_TRIALS if held_out else 1
    else:
        trials = 1 + max((r["trial"] for r in runs), default=0)
    # load_results enforces unique nonnegative IDs. Count only valid grades.
    invalid = {
        r["case_id"] for r in runs if r["trial"] >= trials or (model and r.get("implicit_trial"))
    }
    return [
        i
        for i in ids
        if i in invalid or any(len(table.get((i, arm), ())) != trials for arm in required)
    ]


def verdict(report: Payload, missing: list[str]) -> tuple[str, str]:
    sel = report["sel"]
    if missing:
        return "incomplete", f"sel cases with incomplete or invalid trials: {', '.join(missing)}"
    if sel["regressions"]:
        return "regression", f"the skill lost held-out catches: {', '.join(sel['regressions'])}"
    if report.get("capability_delta") is not None and report["capability_delta"] < 0:
        return "regression", "with_skill is below the no-skill baseline on sel"
    if sel["reference"]["catch_rate"] == 1:
        return "ceiling", "the reference arm already catches every held-out case"
    return _transfer(report["train"]["delta"], sel)


def _transfer(train_delta: float | None, sel: Payload) -> tuple[str, str]:
    sel_delta = sel["delta"] or 0.0
    if (train_delta or 0) > 0 and (sel_delta <= 0 or not sel["gains"]):
        return "memorized_overfit", "the skill lifts train but not the held-out bugs"
    if sel_delta > 0 and sel["gains"]:
        return "generalized", "the skill catches held-out bugs the reference misses"
    return "no_transfer", "the skill does not move the held-out catch rate"


def _class_transfer(frozen: Payload, table: Table, reference: str) -> Payload:
    train_classes = {
        c["expected_finding"]["defect_class"] for c in frozen["cases"] if c["split"] == "train"
    }
    seen = [
        c["id"]
        for c in frozen["cases"]
        if c["split"] == "sel" and c["expected_finding"]["defect_class"] in train_classes
    ]
    unseen = [i for i in frozen["splits"]["sel"] if i not in seen]
    return {
        "in_distribution_sel": _split_report(table, seen, reference)["delta"],
        "unseen_class_sel": _split_report(table, unseen, reference)["delta"],
        "unseen_class_cases": len(unseen),
    }


def score(
    frozen: Payload,
    rows: list[Payload],
    *,
    reference: str,
    mode: str,
    require_min_corpus: bool,
) -> tuple[int, Payload]:
    if reference not in REFERENCES:
        message = f"reference condition must be one of {', '.join(REFERENCES)}"
        raise ConfigError(message)
    table = _per_case(rows)
    splits = frozen["splits"]
    report: Payload = {
        "corpus_mode": frozen["corpus_mode"],
        "reference_condition": reference,
        "errors": sum(r["grade"] is None for r in rows),
        "train": _split_report(table, splits["train"], reference),
        "sel": _split_report(table, splits["sel"], reference),
        "null_disagreement": null_disagreement(table, splits["sel"], reference),
    }
    if reference == "current_skill":
        base = _arm(table, splits["sel"], "baseline")["catch_rate"]
        report["capability_delta"] = _delta(report["sel"]["with_skill"]["catch_rate"], base)
        report["update_delta"] = report["sel"]["delta"]
    report["class_transfer"] = _class_transfer(frozen, table, reference)
    name, why = verdict(report, _incomplete(rows, table, splits["sel"], reference, held_out=True))
    warnings = []
    gap = _delta(report["train"]["delta"], report["sel"]["delta"])
    report["overfit_gap"] = gap
    report["generalization_ratio"] = None
    if (report["train"]["delta"] or 0) > 0 and report["sel"]["delta"] is not None:
        report["generalization_ratio"] = round(report["sel"]["delta"] / report["train"]["delta"], 4)
    if gap is not None and gap > OVERFIT_GAP_WARN:
        warnings.append("overfit_gap_high")
    if report["train"]["with_skill"]["trials"] == 0:
        warnings.append("train_not_scored")
    ref_arm, cand_arm = report["sel"]["reference"], report["sel"]["with_skill"]
    volume = (cand_arm["mean_findings_per_review"] or 0, ref_arm["mean_findings_per_review"] or 0)
    precision = (cand_arm["precision_proxy"] or 0, ref_arm["precision_proxy"] or 0)
    if (
        volume[1]
        and volume[0] > SPAM_VOLUME_RATIO * volume[1]
        and (
            precision[1] - precision[0] > SPAM_PRECISION_DROP or (report["sel"]["delta"] or 0) <= 0
        )
    ):
        warnings.append("spam_warning")
    report.update({"verdict": name, "reason": why, "warnings": warnings})
    failing = {"incomplete", "regression", "memorized_overfit", "no_transfer"}
    if mode == "knowledge":
        failing.add("ceiling")
    code = 1 if name in failing else 0
    if frozen["corpus_mode"] != "gated":
        if require_min_corpus:
            warnings.append("below_min_corpus")
            return 1, report
        code = int(name in {"incomplete", "regression"})
    return code, report


def _majority(table: Table, case_id: str, condition: str) -> bool | str:
    rate = _rate(table.get((case_id, condition)))
    if rate is None:
        return "UNVERIFIED"
    return rate > MAJORITY_THRESHOLD


def skillopt_files(frozen: Payload, rows: list[Payload], *, reference: str, skill: str) -> Payload:
    """Prepare inputs for `skillopt.py pair-gate`.

    Returns:
        The manifest and each arm's majority results, keyed by filename.
    """
    table = _per_case(rows)
    ids = [c["id"] for c in frozen["cases"]]
    missing = {
        case
        for split in ("train", "sel")
        for case in _incomplete(
            rows, table, frozen["splits"][split], reference, held_out=split == "sel"
        )
    }
    table = {key: grades for key, grades in table.items() if key[0] not in missing}
    manifest = {
        "skill": skill,
        "splits": frozen["splits"],
        "exposed": list(frozen.get("exposed", ())),
        "scorer": "nondeterministic",
        "tasks": {
            c["id"]: {
                "prompt": f"Review the change at {c['introducer']['sha'][:12]}",
                "verifier": "a top-5 FINDING names a defect file and the defect class",
                "kind": "semantic",
            }
            for c in frozen["cases"]
        },
    }
    files = {
        "eval.json": manifest,
        "incumbent_results.json": {i: _majority(table, i, reference) for i in ids},
        "candidate_results.json": {i: _majority(table, i, "with_skill") for i in ids},
    }
    if any(row["condition"] == "null_control" for row in rows):
        files["null_results.json"] = {i: _majority(table, i, "null_control") for i in ids}
    return files
