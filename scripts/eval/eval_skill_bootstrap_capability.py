#!/usr/bin/env python3
# taste-lint: ignore file-size, run, score, and the base-commit check share one task schema.
"""Capability eval for skill-bootstrap: before/after on real repository tasks.

Runs each frozen task in `evals/skill-bootstrap-capability/fixtures/tasks.json` through
the Claude CLI inside a checkout that carries one version of the skill, then
grades the final JSON answer against gold derived independently of the new
scripts (REPORT.md records a mid-run T2 gold correction and T4 added after
round one). The
condition differs only by the checkout, so the score difference measures the
capability the skill version gives the agent, not what the agent knows alone.

Usage:
    python3 scripts/eval/eval_skill_bootstrap_capability.py run \\
        --checkout <worktree> --condition before --reps 3 --out before.jsonl
    python3 scripts/eval/eval_skill_bootstrap_capability.py score \\
        --runs before.jsonl after.jsonl --out report.json

`run` compares the checkout HEAD with the tasks file `base_commit`, where the gold
was derived, and warns on stderr when they differ.

A tasks file may name another skill with `skill` (default `skill-bootstrap`) and
grant it more read-only tools with `allowed_tools`, so one runner serves the
before/after eval of any skill that answers questions about this repository.

`run` refuses (exit 2) a checkout that holds the tasks file or whose refs reach a
commit that touched it, because the agent could then read or `git show` the gold.
A linked worktree shares its main repository's refs, so run from a standalone clone.

Exit codes:
    0 ok
    1 logic (a CLI error in any cell; means would compare unequal samples)
    2 config (bad tasks file, missing checkout, unreadable runs file,
      or runs that do not cover every task under both before and after)
    3 external (Claude CLI missing, or git HEAD unreadable)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TASKS = REPO_ROOT / "evals" / "skill-bootstrap-capability" / "fixtures" / "tasks.json"
DEFAULT_MODEL = "claude-haiku-5-5"
RUN_TIMEOUT_S = 1200
GIT_TIMEOUT_S = 30
STDERR_TAIL_CHARS = 2000
GRADER_KINDS = ("pairs_f1", "set_f1_prefix", "set_f1")
BASE_COMMIT_RE = re.compile(r"[0-9a-f]{40}")
DEFAULT_SKILL = "skill-bootstrap"
SKILL_NAME_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
# Deny flags the prefix grants accept: --allow-commands runs repo argv; the rest write
# files. Claude Code 2.1.302 probe (2026-10-17): drift rule refuses; without it, runs.
_SCRIPT_DIR = "python3 .claude/skills/skill-bootstrap/scripts"
DENY_DRIFT_COMMANDS = f"Bash({_SCRIPT_DIR}/bootstrap_drift.py *--allow-commands*)"
DENY_EVAL_IN_REPO = f"Bash({_SCRIPT_DIR}/bootstrap_eval.py *--allow-in-repo*)"
DENY_WRITES = (
    "Bash(git *--output*)",
    f"Bash({_SCRIPT_DIR}/bootstrap_mine.py *--out*)",
    f"Bash({_SCRIPT_DIR}/bootstrap_eval.py *--out*)",
    f"Bash({_SCRIPT_DIR}/bootstrap_replay.py *--out*)",  # includes --out-dir
    f"Bash({_SCRIPT_DIR}/bootstrap_replay.py *--train-out*)",
    f"Bash({_SCRIPT_DIR}/bootstrap_replay.py *--allow-in-repo*)",
    f"Bash({_SCRIPT_DIR}/bootstrap_boundary.py *--out*)",
    f"Bash({_SCRIPT_DIR}/bootstrap_sweep.py *--out*)",
    f"Bash({_SCRIPT_DIR}/bootstrap_adr.py *--out*)",  # scan and draft write; locate does not
)
_SKILL_SCRIPTS = (  # not a sandbox: print mode refuses unlisted tools; use a worktree
    "bootstrap_mine",
    "bootstrap_forms",
    "bootstrap_eval",
    "bootstrap_replay",
    "bootstrap_drift",
    "bootstrap_boundary",
    "bootstrap_sweep",
    "bootstrap_adr",
)
READ_ONLY_TOOLS = (
    "Read",
    "Grep",
    "Glob",
    "Bash(git log:*)",
    "Bash(git show:*)",
    "Bash(git ls-tree:*)",
    "Bash(git rev-parse:*)",
    "Bash(git rev-list:*)",
    "Bash(git diff-tree:*)",
    *(f"Bash({_SCRIPT_DIR}/{name}.py:*)" for name in _SKILL_SCRIPTS),
)
WRITE_TOOLS = ("Edit", "MultiEdit", "Write", "NotebookEdit")
CONDITIONS = ("before", "after")
# Each fenced block ends at the next fence without consuming it, so an unterminated
# draft block cannot swallow the opening fence of the final block.
JSON_BLOCK = re.compile(r"```json[ \t]*\r?\n(.*?)(?=```)", re.DOTALL | re.IGNORECASE)


def _check_task(path: Path, task: object, seen: set[str]) -> None:
    if not isinstance(task, dict):
        raise ValueError(f"{path}: every task must be an object")
    for key in ("id", "prompt", "grader", "gold", "answer_key"):
        if key not in task:
            raise ValueError(f"{path}: task missing '{key}'")
    if task["grader"] not in GRADER_KINDS:
        raise ValueError(
            f"{path}: task {task['id']!r} has unknown grader {task['grader']!r}; "
            f"expected one of {', '.join(GRADER_KINDS)}"
        )
    if not task["gold"]:
        raise ValueError(f"{path}: task {task['id']!r} has an empty gold")
    if task["id"] in seen:
        raise ValueError(f"{path}: duplicate task id {task['id']!r}")
    seen.add(task["id"])


INTERPRETERS = frozenset({"python", "python3", "node", "perl", "ruby"})
# A script grant must name a script reviewed to only read the checkout and print.
# No static check can prove a script is read-only, so add a script here after review.
REVIEWED_SCRIPTS = frozenset({".claude/skills/chestertons-fence/scripts/investigate.py"})
# A git grant must name one of these subcommands; reset, checkout, clean, and the
# rest could move HEAD or change the tree that later repetitions share.
GIT_READ_ONLY = frozenset({"log", "show", "ls-tree", "rev-parse", "rev-list", "diff-tree", "blame"})


def _is_script(word: str) -> bool:
    return word.removeprefix("./") in REVIEWED_SCRIPTS


def _loose_bash_grant(tool: str) -> bool:
    """True for a Bash grant outside the read-only allowlist.

    A Bash grant passes only as a git subcommand from GIT_READ_ONLY, a script from
    REVIEWED_SCRIPTS, or an interpreter whose first argument is such a script.
    Anything else, such as `rm`, `find`, a shell, or a script that writes files,
    could change the checkout that later runs share.
    """
    if tool == "Bash":
        return True
    if not (tool.startswith("Bash(") and tool.endswith(")")):
        return False
    words = tool[5:-1].removesuffix(":*").split()
    if not words:
        return True
    head = words[0].rsplit("/", 1)[-1]
    if head == "git":
        return len(words) < 2 or words[1] not in GIT_READ_ONLY
    if head in INTERPRETERS:
        return len(words) < 2 or not _is_script(words[1])
    return not _is_script(words[0])


def load_tasks(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: top level must be a JSON object")
    if not isinstance(data.get("preamble"), str) or not data["preamble"].strip():
        raise ValueError(f"{path}: 'preamble' must be a non-empty string")
    if not isinstance(data.get("tasks"), list) or not data["tasks"]:
        raise ValueError(f"{path}: 'tasks' must be a non-empty list")
    base = data.get("base_commit")
    if base is not None and not (isinstance(base, str) and BASE_COMMIT_RE.fullmatch(base)):
        raise ValueError(f"{path}: 'base_commit' must be a 40-character lowercase hex SHA")
    skill = data.get("skill", DEFAULT_SKILL)
    if not (isinstance(skill, str) and SKILL_NAME_RE.fullmatch(skill)):
        raise ValueError(f"{path}: 'skill' must be a lowercase hyphenated skill name")
    extra = data.get("allowed_tools", [])
    if not (isinstance(extra, list) and all(isinstance(t, str) and t.strip() for t in extra)):
        raise ValueError(f"{path}: 'allowed_tools' must be a list of non-empty strings")
    if any(t.split("(", 1)[0].strip() in WRITE_TOOLS for t in extra):
        raise ValueError(f"{path}: 'allowed_tools' must not grant {', '.join(WRITE_TOOLS)}")
    if loose := [t for t in extra if _loose_bash_grant(t.strip())]:
        raise ValueError(
            f"{path}: 'allowed_tools' Bash grants must be read-only git or a script: {loose}"
        )
    seen: set[str] = set()
    for task in data["tasks"]:
        _check_task(path, task, seen)
    return data


def extract_answer(text: str) -> dict[str, Any] | None:
    """Return the last fenced JSON object in `text`, or None."""
    for raw in reversed(JSON_BLOCK.findall(text or "")):
        try:
            value = json.loads(raw)
        except (ValueError, RecursionError):  # JSONDecodeError is a ValueError
            continue
        if isinstance(value, dict):
            return value
    return None


def _f1(predicted: set[str], gold: set[str]) -> dict[str, float]:
    # Differs from `bootstrap_eval.set_f1`, which scores two empty sets as 1.0
    # (nothing expected, nothing found). Here load_tasks rejects an empty gold, so
    # an empty prediction against a non-empty gold is always a miss, and 0.0 stands.
    hits = len(predicted & gold)
    precision = hits / len(predicted) if predicted else 0.0
    recall = hits / len(gold) if gold else 0.0
    f1 = 2 * precision * recall / (precision + recall) if hits else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}


def _norm_path(value: str) -> str:
    return re.split(r"::|:\d", value.strip().strip("`"), maxsplit=1)[0].rstrip("/")


def grade(task: dict[str, Any], answer: dict[str, Any] | None) -> dict[str, float]:
    # Only the field the task's prompt names counts; any other key earns nothing.
    values = (answer or {}).get(task["answer_key"])
    if not isinstance(values, list):
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0}
    kind = task["grader"]
    if kind == "pairs_f1":
        fields = task.get("answer_fields", ["skill", "path"])

        def key(item: dict[str, Any]) -> str:
            parts = [str(item.get(f, "")).strip() for f in fields]
            if fields[-1] == "path":
                parts[-1] = _norm_path(parts[-1])
            return "|".join(parts)

        ignore = {key(i) for i in task.get("ignore", [])}
        gold = {key(g) for g in task["gold"]}
        predicted = {key(i) for i in values if isinstance(i, dict)} - ignore
        return _f1(predicted, gold)
    if kind == "set_f1_prefix":
        predicted = {str(v).strip().lower()[:9] for v in values if len(str(v).strip()) >= 7}
        gold = {str(g).strip().lower()[:9] for g in task["gold"]}

        def hits(a: str, b: str) -> bool:
            return a.startswith(b) or b.startswith(a)

        matched_gold = {g for g in gold if any(hits(g, p) for p in predicted)}
        matched_pred = {p for p in predicted if any(hits(p, g) for g in gold)}
        precision = len(matched_pred) / len(predicted) if predicted else 0.0
        recall = len(matched_gold) / len(gold)
        f1 = 2 * precision * recall / (precision + recall) if matched_gold else 0.0
        return {"precision": precision, "recall": recall, "f1": f1}
    if kind == "set_f1":
        return _f1({_norm_path(str(v)) for v in values}, set(task["gold"]))
    raise ValueError(f"unknown grader '{kind}'")


def _tail(value: object) -> str:
    """Last STDERR_TAIL_CHARS of captured output; subprocess may hand back bytes on timeout."""
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    return value[-STDERR_TAIL_CHARS:] if isinstance(value, str) else ""


def _failure_record(
    kind: str, elapsed: float, returncode: int | None, stderr: object, result: str = ""
) -> dict[str, Any]:
    return {
        "result": result,
        "is_error": True,
        "error_kind": kind,
        "returncode": returncode,
        "stderr": _tail(stderr),
        "num_turns": None,
        "cost_usd": None,
        "output_tokens": None,
        "wall_s": round(elapsed, 1),
    }


def _kill_group(child: subprocess.Popen[str]) -> None:
    """Kill the child's whole process group, then reap the child."""
    if hasattr(os, "killpg"):
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except OSError:
            pass  # group already gone
    child.kill()
    try:
        child.communicate(timeout=GIT_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        pass  # a process outside the group still holds the pipes; leave it


def run_one(
    checkout: Path, prompt: str, model: str, extra_tools: tuple[str, ...] = ()
) -> dict[str, Any]:
    started = time.monotonic()
    command = [
        "claude",
        "-p",
        prompt,
        "--model",
        model,
        "--output-format",
        "json",
        "--allowedTools",
        *READ_ONLY_TOOLS,
        *extra_tools,
        "--disallowedTools",
        *WRITE_TOOLS,
        DENY_DRIFT_COMMANDS,
        DENY_EVAL_IN_REPO,
        *DENY_WRITES,
    ]
    # Own session, so a timeout can kill the CLI and every tool process it spawned.
    child = subprocess.Popen(
        command,
        cwd=checkout,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdin=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        stdout, stderr = child.communicate(timeout=RUN_TIMEOUT_S)
    except subprocess.TimeoutExpired as exc:
        _kill_group(child)
        return _failure_record("timeout", time.monotonic() - started, None, exc.stderr)
    proc = subprocess.CompletedProcess(command, child.returncode, stdout, stderr)
    elapsed = time.monotonic() - started
    try:
        meta = json.loads(proc.stdout)
    except json.JSONDecodeError:
        meta = None
    if not isinstance(meta, dict):
        return _failure_record(
            "bad_json", elapsed, proc.returncode, proc.stderr, proc.stdout[-STDERR_TAIL_CHARS:]
        )
    usage = meta.get("usage") or {}
    record = {
        "result": meta.get("result", ""),
        "is_error": bool(meta.get("is_error")) or proc.returncode != 0,
        "num_turns": meta.get("num_turns"),
        "cost_usd": meta.get("total_cost_usd"),
        "output_tokens": usage.get("output_tokens"),
        "wall_s": round(elapsed, 1),
    }
    if record["is_error"]:
        record.update(error_kind="cli_error", returncode=proc.returncode, stderr=_tail(proc.stderr))
    return record


class HeadError(Exception):
    """git could not report the checkout's HEAD."""


def _git_in(checkout: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=checkout,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=GIT_TIMEOUT_S,
        check=False,
    )


def _checkout_head(checkout: Path) -> str:
    """Return `git rev-parse HEAD` for the checkout, or raise HeadError with the cause."""
    try:
        proc = _git_in(checkout, "rev-parse", "HEAD")
    except subprocess.TimeoutExpired as exc:
        raise HeadError(f"git rev-parse HEAD timed out after {GIT_TIMEOUT_S} s") from exc
    except OSError as exc:
        raise HeadError(f"git could not run: {exc}") from exc
    head = proc.stdout.strip()
    if proc.returncode != 0 or not head:
        detail = proc.stderr.strip() or f"exit {proc.returncode}, empty output"
        raise HeadError(f"git rev-parse HEAD failed: {detail}")
    return head


_REPO_ROOT = Path(__file__).resolve().parents[2]


def _gold_exposure(checkout: Path, tasks_path: Path) -> str | None:
    """Return why the checkout can see the gold, else None.

    The tasks file holds the gold answers. A checkout that holds the file, or any of
    whose refs ever touched it, lets the agent read or `git show` the answer key. A
    linked worktree shares every ref of its main repository, so use a standalone
    clone. A tasks file inside the checkout always fails. A tasks file outside both
    the checkout and this repository has no history check. A failed history check
    fails, because `--all` reads refs that `_checkout_head` never reads.
    """
    resolved = tasks_path.resolve()
    if resolved.is_relative_to(checkout.resolve()):
        return f"{checkout} holds {resolved}, so the agent can read the gold"
    try:
        rel = resolved.relative_to(_REPO_ROOT).as_posix()
    except ValueError:
        return None
    if (checkout / rel).exists():
        return f"{checkout} holds {rel}, so the agent can read the gold"
    try:
        proc = _git_in(checkout, "log", "--all", "--full-history", "-1", "--format=%h", "--", rel)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"could not check {checkout} history for {rel}: {exc}"
    if proc.returncode != 0:
        detail = proc.stderr.strip() or f"exit {proc.returncode}"
        return f"could not check {checkout} history for {rel}: {detail}"
    if sha := proc.stdout.strip():
        return f"{checkout} refs reach {rel} at {sha}, so git show can reveal the gold"
    return None


def _base_commit_warning(checkout: Path, head: str, base: str | None) -> str | None:
    """Return a warning when the gold's base commit is not the checkout's HEAD, else None.

    The gold was derived at `base_commit`. A checkout that has moved on may have fixed
    or added the references the gold names, and then it scores against the wrong gold.
    """
    if base is None:
        return "tasks file has no 'base_commit'; cannot tell whether the gold matches this checkout"
    if head == base:
        return None
    try:
        proc = _git_in(checkout, "merge-base", "--is-ancestor", base, head)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"could not compare HEAD {head[:9]} with base_commit {base[:9]}: {exc}"
    if proc.returncode == 0:
        relation = "is ahead of"
    elif proc.returncode == 1:
        relation = "does not descend from"
    else:
        detail = proc.stderr.strip() or f"exit {proc.returncode}"
        return f"could not compare HEAD {head[:9]} with base_commit {base[:9]}: {detail}"
    return (
        f"checkout HEAD {head[:9]} {relation} base_commit {base[:9]}; the gold was derived at"
        " base_commit, so edits since may make it stale"
    )


def _checkout_problem(checkout: Path, skill: str, tasks_path: Path) -> str | None:
    """Return why the checkout cannot host this eval, else None."""
    if not (checkout / ".claude" / "skills" / skill / "SKILL.md").is_file():
        return f"{checkout} carries no {skill}"
    if exposure := _gold_exposure(checkout, tasks_path):
        return f"{exposure}; run from a standalone clone without the tasks file"
    return None


def cmd_run(args: argparse.Namespace) -> int:
    if shutil.which("claude") is None:
        print("ERROR: claude CLI not found", file=sys.stderr)
        return 3
    checkout = Path(args.checkout).resolve()
    data = load_tasks(Path(args.tasks))
    if problem := _checkout_problem(checkout, data.get("skill", DEFAULT_SKILL), Path(args.tasks)):
        print(f"ERROR: {problem}", file=sys.stderr)
        return 2
    extra_tools = tuple(data.get("allowed_tools", []))
    unknown = sorted(set(args.task or ()) - {t["id"] for t in data["tasks"]})
    if unknown or args.reps < 1:
        print(
            f"ERROR: unknown task(s) {unknown}" if unknown else "ERROR: --reps must be >= 1",
            file=sys.stderr,
        )
        return 2
    selected = [t for t in data["tasks"] if not args.task or t["id"] in args.task]
    try:
        head = _checkout_head(checkout)
    except HeadError as exc:
        print(f"ERROR: cannot read git HEAD of {checkout}: {exc}", file=sys.stderr)
        return 3
    if warning := _base_commit_warning(checkout, head, data.get("base_commit")):
        print(f"warning: {warning}", file=sys.stderr)
    with Path(args.out).open("a", encoding="utf-8") as out:
        for rep in range(args.reps):
            for task in selected:
                prompt = f"{data['preamble']}\n\n{task['prompt']}"
                record = run_one(checkout, prompt, args.model, extra_tools)
                answer = extract_answer(record["result"])
                record.update(
                    condition=args.condition,
                    task=task["id"],
                    rep=rep,
                    model=args.model,
                    checkout_head=head,
                    answer=answer,
                    score=grade(task, answer),
                )
                out.write(json.dumps(record) + "\n")
                out.flush()
                outcome = (
                    f"err={record['error_kind']}"
                    if record["is_error"]
                    else f"f1={record['score']['f1']:.2f}"
                )
                print(
                    f"{args.condition} {task['id']} rep{rep} {outcome} "
                    f"turns={record['num_turns']} wall={record['wall_s']}s",
                    flush=True,
                )
    return 0


def _mean(values: list[float]) -> float | None:
    return round(statistics.fmean(values), 3) if values else None


# Field -> accepted types. `bool` is excluded from the numeric fields explicitly below.
RECORD_TYPES: dict[str, tuple[type, ...]] = {
    "task": (str,),
    "condition": (str,),
    "model": (str,),
    "checkout_head": (str,),
    "answer": (dict, type(None)),
    "is_error": (bool,),
    "num_turns": (int, type(None)),
    "cost_usd": (int, float, type(None)),
    "wall_s": (int, float),
}


def _record_error(rec: object) -> str | None:
    if not isinstance(rec, dict):
        return "not a run record"
    for key, types in RECORD_TYPES.items():
        if key not in rec:
            return f"missing '{key}'"
        value = rec[key]
        if not isinstance(value, types) or (bool not in types and isinstance(value, bool)):
            return f"'{key}' has type {type(value).__name__}"
    return None


def load_records(path: str, task_ids: set[str]) -> list[dict[str, Any]]:
    """Parse one run file; raise ValueError on any line that is not a usable record."""
    text = Path(path).read_text(encoding="utf-8")
    records: list[dict[str, Any]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        rec = json.loads(line)
        if error := _record_error(rec):
            raise ValueError(f"{path}:{number}: {error}")
        if rec["task"] not in task_ids:
            raise ValueError(f"{path}:{number}: unknown task {rec['task']!r}")
        records.append(rec)
    return records


def _matrix_error(records: list[dict[str, Any]], tasks: dict[str, Any]) -> str | None:
    """Name the first gap in the task x condition matrix, or None when it is complete."""
    unexpected = sorted({str(r["condition"]) for r in records} - set(CONDITIONS))
    if unexpected:
        return f"unexpected condition(s) {unexpected}; expected {list(CONDITIONS)}"
    present = {(r["task"], r["condition"]) for r in records}
    missing = [f"{t}/{c}" for t in sorted(tasks) for c in CONDITIONS if (t, c) not in present]
    if missing:
        return f"no runs for {', '.join(missing)}"
    return _confound_error(records)


def _confound_error(records: list[dict[str, Any]]) -> str | None:
    """Refuse a comparison that varies anything but the checkout between conditions.

    One model across every run, one checkout per task and condition, and a
    different checkout for `before` and `after` on each task. Different tasks may
    use different `after` checkouts, as the recorded T4 runs did.
    """
    models = sorted({r["model"] for r in records})
    if len(models) > 1:
        return f"runs mix models {models}"
    heads: dict[tuple[str, str], set[str]] = {}
    for r in records:
        heads.setdefault((r["task"], r["condition"]), set()).add(r["checkout_head"])
    for (task, condition), seen in sorted(heads.items()):
        if len(seen) > 1:
            return f"{task}/{condition} ran on {len(seen)} checkouts"
    for task in sorted({t for t, _ in heads}):
        if heads[(task, "before")] == heads[(task, "after")]:
            return f"{task} ran before and after on the same checkout"
    return None


def _summarize(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Group records by task and condition, and aggregate the graded ones."""
    report: dict[str, Any] = {}
    for rec in records:
        cell = report.setdefault(rec["task"], {}).setdefault(rec["condition"], [])
        cell.append(rec)
    summary: dict[str, Any] = {}
    for task, conditions in sorted(report.items()):
        summary[task] = {}
        for condition, recs in sorted(conditions.items()):
            # A failed CLI call is a harness error, not a wrong answer: count it, score the rest.
            graded = [r for r in recs if not r["is_error"]]
            summary[task][condition] = {
                "runs": len(recs),
                "errors": len(recs) - len(graded),
                "f1": _mean([r["score"]["f1"] for r in graded]),
                "precision": _mean([r["score"]["precision"] for r in graded]),
                "recall": _mean([r["score"]["recall"] for r in graded]),
                "turns": _mean([r["num_turns"] for r in graded if r["num_turns"] is not None]),
                "cost_usd": _mean([r["cost_usd"] for r in graded if r["cost_usd"] is not None]),
                "wall_s": _mean([r["wall_s"] for r in graded]),
            }
    return summary


def _warn_on_errors(summary: dict[str, Any]) -> None:
    for task, conditions in summary.items():
        for condition, cell in conditions.items():
            if cell["errors"] > 0:
                msg = f"{cell['errors']} of {cell['runs']} runs had CLI errors, excluded from means"
                print(f"warning: {task}/{condition}: {msg}", file=sys.stderr)


def cmd_score(args: argparse.Namespace) -> int:
    tasks = {t["id"]: t for t in load_tasks(Path(args.tasks))["tasks"]}
    records: list[dict[str, Any]] = []
    for path in args.runs:
        try:
            records.extend(load_records(path, set(tasks)))
        except (OSError, ValueError) as exc:
            print(f"ERROR: cannot read {path}: {exc}", file=sys.stderr)
            return 2
    if error := _matrix_error(records, tasks):
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    # Re-grade stored answers so a gold correction applies to every condition alike.
    for rec in records:
        answer = rec["answer"] if isinstance(rec["answer"], dict) else None
        rec["score"] = grade(tasks[rec["task"]], answer)
    summary = _summarize(records)
    _warn_on_errors(summary)
    text = json.dumps(summary, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    errored = any(c["errors"] > 0 for t in summary.values() for c in t.values())
    return 1 if errored else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(allow_abbrev=False, description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_run = sub.add_parser("run", allow_abbrev=False, help="run tasks in one checkout")
    p_run.add_argument("--checkout", required=True)
    p_run.add_argument("--condition", required=True, choices=CONDITIONS)
    p_run.add_argument("--tasks", default=str(DEFAULT_TASKS))
    p_run.add_argument("--task", action="append", help="limit to these task ids")
    p_run.add_argument("--model", default=DEFAULT_MODEL)
    p_run.add_argument("--reps", type=int, default=3)
    p_run.add_argument("--out", required=True)
    p_score = sub.add_parser("score", allow_abbrev=False, help="aggregate run records")
    p_score.add_argument("--runs", nargs="+", required=True)
    p_score.add_argument("--tasks", default=str(DEFAULT_TASKS))
    p_score.add_argument("--out")
    args = parser.parse_args(argv)
    try:
        return cmd_run(args) if args.cmd == "run" else cmd_score(args)
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
