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
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

import replay_split
from replay_mine import ConfigError as ConfigError

TOP_N = 5
LINE_WINDOW = 25
CONDITIONS = ("baseline", "with_skill", "current_skill", "null_control")
REFERENCES = ("baseline", "current_skill")
OVERFIT_GAP_WARN = 0.25
SPAM_VOLUME_RATIO = 2.0
SPAM_PRECISION_DROP = 0.15
Z95 = 1.959963984540054

_FINDING = re.compile(
    r"^\s*(?:[-*]\s*)?(?:\*\*)?FINDING(?:\*\*)?\s*:\s*"
    r"(?P<location>[^|]+?)\s*\|\s*(?P<klass>[A-Za-z][A-Za-z -]*?)\s*\|\s*(?P<text>.+?)\s*$",
    re.IGNORECASE,
)
_LINE_SUFFIX = re.compile(r":(\d+)(?:-\d+)?$|:(?:\?|-)$")
_MIN_PATH_LEN = 3

Payload = dict[str, Any]


# ---------------------------------------------------------------- one review


def parse_findings(raw: str) -> list[Payload]:
    """Every `FINDING:` line in answer order as {path, line, klass}."""
    found = []
    for row in raw.splitlines():
        match = _FINDING.match(row)
        if match is None:
            continue
        location = match.group("location").strip().strip("`").strip().replace("\\", "/")
        suffix = _LINE_SUFFIX.search(location)
        line = int(suffix.group(1)) if suffix and suffix.group(1) else None
        path = _LINE_SUFFIX.sub("", location)
        found.append(
            {
                "path": path[2:] if path.startswith("./") else path,
                "line": line,
                "klass": match.group("klass").strip().lower().replace(" ", "-"),
            }
        )
    return found


def same_file(a: str, b: str) -> bool:
    """Equal paths, or one a suffix of the other at a `/` boundary (3 characters or more)."""
    if not a or not b:
        return False
    if a == b:
        return True
    shorter, longer = sorted((a, b), key=len)
    return len(shorter) >= _MIN_PATH_LEN and longer.endswith("/" + shorter)


def grade(output: str, expected: Mapping[str, Any]) -> Payload:
    """Outcome of one review against one expected finding."""
    findings = parse_findings(output)
    top = findings[:TOP_N]
    files, klass = expected["defect_files"], expected["defect_class"]
    blamed = {b["file"]: b["lines"] for b in expected.get("blame_lines", [])}
    caught = near = line_hit = False
    for finding in top:
        hit = [f for f in files if same_file(finding["path"], f)]
        if not hit:
            continue
        if finding["klass"] != klass:
            near = True
            continue
        caught = True
        if finding["line"] is not None:
            lines = [n for f in hit for n in blamed.get(f, [])]
            line_hit = line_hit or any(abs(finding["line"] - n) <= LINE_WINDOW for n in lines)
    return {
        "valid_review": output.strip().upper() == "NO FINDINGS"
        or bool(findings)
        and all(f["path"] and f["klass"] in replay_split.DEFECT_CLASSES for f in findings),
        "caught": caught,
        "near_miss": near and not caught,
        "file_hit": caught or near,
        "line_hit": line_hit,
        "findings": len(top),
        "extra_findings": max(0, len(findings) - TOP_N),
    }


# ---------------------------------------------------------------- results


def _run_key(row: Payload, cases: Mapping[str, Payload], where: str) -> tuple[str, str, int]:
    case_id, condition, trial = row.get("case_id"), row.get("condition"), row.get("trial", 0)
    if not isinstance(case_id, str) or case_id not in cases:
        raise ConfigError(f"{where}: unknown case_id {case_id!r}")
    if not isinstance(condition, str) or condition not in CONDITIONS:
        raise ConfigError(f"{where}: condition must be one of {', '.join(CONDITIONS)}")
    if type(trial) is not int or trial < 0:
        raise ConfigError(f"{where}: trial must be a whole number")
    return case_id, condition, trial


def _review(row: Payload, expected: Payload, where: str) -> Payload:
    output = row.get("output")
    result: Payload = {"grade": None}
    if row.get("error") is None:
        if not isinstance(output, str):
            raise ConfigError(f"{where}: a run needs a string output or an error")
        result["grade"] = grade(output, expected)
    if "trial" not in row:
        result["implicit_trial"] = True
    for field in ("model", "served_model", "prompt_sha256"):
        if field in row:
            if not isinstance(row[field], str) or not row[field].strip():
                raise ConfigError(f"{where}: invalid {field}")
            result[field] = row[field]
    return result


def load_results(path: str, cases: Mapping[str, Payload]) -> list[Payload]:
    """Parse JSON lines {case_id, condition, trial, output | error, ...} and grade each."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ConfigError(f"cannot read results {path}: {exc}") from exc
    rows = []
    seen: set[tuple[str, str, int]] = set()
    for number, line in enumerate(text.split("\n"), start=1):
        if not line.strip():
            continue
        where = f"{path}:{number}"
        try:
            row = json.loads(line)
        except ValueError as exc:
            raise ConfigError(f"{where}: not JSON: {exc}") from exc
        if not isinstance(row, dict):
            raise ConfigError(f"{where}: a result must be an object")
        key = _run_key(row, cases, where)
        if key in seen:
            raise ConfigError(f"{where}: duplicate run {key}")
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


def _per_case(rows: list[Payload]) -> dict[tuple[str, str], list[Payload]]:
    table: dict[tuple[str, str], list[Payload]] = {}
    for row in rows:
        if row["grade"] is not None and row["grade"]["valid_review"]:
            table.setdefault((row["case_id"], row["condition"]), []).append(row["grade"])
    return table


def _rate(grades: list[Payload] | None, key: str = "caught") -> float | None:
    if not grades:
        return None
    return sum(1 for g in grades if g[key]) / len(grades)


def _arm(table: dict[tuple[str, str], list[Payload]], ids: list[str], condition: str) -> Payload:
    grades = [g for i in ids for g in table.get((i, condition), [])]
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


def _flipped(table: dict[tuple[str, str], list[Payload]], case_id: str, reference: str) -> bool:
    """True when a byte-identical rerun of the reference arm disagrees with it on this case."""
    null = _rate(table.get((case_id, "null_control")))
    return null is not None and null != _rate(table.get((case_id, reference)))


def null_disagreement(
    table: dict[tuple[str, str], list[Payload]], ids: list[str], reference: str
) -> Payload | None:
    """How often a byte-identical rerun of the reference arm disagrees with it, over every case.

    `by_rate` counts cases whose catch rates differ; `by_majority` counts cases
    whose majority vote (rate above 0.5) differs. None when no null control ran.
    """
    paired = [
        (i, _rate(table.get((i, reference))), _rate(table.get((i, "null_control")))) for i in ids
    ]
    paired = [(i, r, n) for i, r, n in paired if r is not None and n is not None]
    if not paired:
        return None
    by_rate = [i for i, r, n in paired if r != n]
    by_majority = [i for i, r, n in paired if (cast(float, r) > 0.5) != (cast(float, n) > 0.5)]
    return {
        "cases": len(paired),
        "by_rate": round(len(by_rate) / len(paired), 4),
        "by_majority": round(len(by_majority) / len(paired), 4),
        "rate_cases": by_rate,
        "majority_cases": by_majority,
    }


def _split_report(
    table: dict[tuple[str, str], list[Payload]], ids: list[str], reference: str
) -> Payload:
    ref, cand = _arm(table, ids, reference), _arm(table, ids, "with_skill")
    gains, regressions, noisy = [], [], []
    for case_id in ids:
        r, w = _rate(table.get((case_id, reference))), _rate(table.get((case_id, "with_skill")))
        if r is None or w is None or r == w:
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


def verdict(
    report: Payload, sel_ids: list[str], table: dict[tuple[str, str], list[Payload]], reference: str
) -> tuple[str, str]:
    sel, train = report["sel"], report["train"]
    required = {"baseline", reference, "with_skill"}
    missing = [i for i in sel_ids if any(not table.get((i, arm)) for arm in required)]
    if missing:
        return (
            "incomplete",
            f"sel cases without graded runs in all required arms: {', '.join(missing)}",
        )
    if sel["regressions"]:
        return "regression", f"the skill lost held-out catches: {', '.join(sel['regressions'])}"
    if report.get("capability_delta") is not None and report["capability_delta"] < 0:
        return "regression", "with_skill is below the no-skill baseline on sel"
    if sel["reference"]["catch_rate"] == 1.0:
        return "ceiling", "the reference arm already catches every held-out case"
    train_delta, sel_delta = train["delta"], sel["delta"] or 0.0
    if train_delta is not None and train_delta > 0 and (sel_delta <= 0 or not sel["gains"]):
        return "memorized_overfit", "the skill lifts train but not the held-out bugs"
    if sel_delta > 0 and sel["gains"]:
        return "generalized", "the skill catches held-out bugs the reference misses"
    return "no_transfer", "the skill does not move the held-out catch rate"


def score(
    frozen: Payload,
    rows: list[Payload],
    *,
    reference: str,
    mode: str,
    require_min_corpus: bool,
) -> tuple[int, Payload]:
    if reference not in REFERENCES:
        raise ConfigError(f"reference condition must be one of {', '.join(REFERENCES)}")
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
    train_classes = {
        c["expected_finding"]["defect_class"] for c in frozen["cases"] if c["split"] == "train"
    }
    seen = [
        c["id"]
        for c in frozen["cases"]
        if c["split"] == "sel" and c["expected_finding"]["defect_class"] in train_classes
    ]
    unseen = [i for i in splits["sel"] if i not in seen]
    report["class_transfer"] = {
        "in_distribution_sel": _split_report(table, seen, reference)["delta"],
        "unseen_class_sel": _split_report(table, unseen, reference)["delta"],
        "unseen_class_cases": len(unseen),
    }
    name, why = verdict(report, splits["sel"], table, reference)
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
    if (
        frozen["corpus_mode"] != "gated"
        and name not in {"incomplete", "regression"}
        and not require_min_corpus
    ):
        code = 0
    if require_min_corpus and frozen["corpus_mode"] != "gated":
        code = 1
        warnings.append("below_min_corpus")
    return code, report


# ---------------------------------------------------------------- skillopt bridge


def _majority(
    table: dict[tuple[str, str], list[Payload]], case_id: str, condition: str
) -> bool | str:
    rate = _rate(table.get((case_id, condition)))
    return "UNVERIFIED" if rate is None else rate > 0.5


def skillopt_files(frozen: Payload, rows: list[Payload], *, reference: str, skill: str) -> Payload:
    """eval.json plus incumbent, candidate, and (when run) null results for `skillopt.py pair-gate`."""
    table = _per_case(rows)
    ids = [c["id"] for c in frozen["cases"]]
    manifest = {
        "skill": skill,
        "splits": frozen["splits"],
        "exposed": list(frozen.get("exposed", [])),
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
    if any(condition == "null_control" for _, condition in table):
        files["null_results.json"] = {i: _majority(table, i, "null_control") for i in ids}
    return files
