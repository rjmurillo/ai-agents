#!/usr/bin/env python3
"""Proving run for the skill-bootstrap past-bug replay stage on this repository.

The shipped skill (`bootstrap_replay.py`) mines, freezes, builds prompts, and
scores. It calls no model. This repo-local runner supplies the three steps a
bootstrap run hands to an agent, so the stage can be measured end to end here:

    convert  Turn evals/code-review-catch-rate/corpus.json (32 vetted pairs from
             PR #7302) into the replay `vetted` schema. Field renames only.
    author   Write a candidate review rule from the train view ONLY. The author is
             one model call with no tools, whose whole input is the train view,
             so it cannot read a held-out case: isolation by construction.
    run      Send every prompt from one or more `build-prompts` files to the model
             and append one JSON line per (case, condition, trial). Resume only
             missing trials. Keep errors as evidence. Retry in a separate file.

Method and results: evals/skill-bootstrap-replay/README.md.

Exit codes:
    0 - ok
    2 - bad arguments or input
    3 - every model call failed
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(
    0, str(Path(__file__).resolve().parents[2] / "src/claude/skills/skill-bootstrap/scripts")
)

import replay_score
import replay_snapshot

if TYPE_CHECKING:
    from bootstrap_mine import Payload

_anthropic_api = import_module("_anthropic_api")
_providers = import_module("_providers")
_transport_record = import_module("_transport_record")
NON_SCOREABLE_TERMINATIONS = import_module("_anthropic_response").NON_SCOREABLE_TERMINATIONS
DEFAULT_MODEL: str = _anthropic_api.DEFAULT_MODEL

load_api_key_for_selected_provider = _anthropic_api.load_api_key_for_selected_provider

MAX_TOKENS = 4000
AUTHOR_MAX_TOKENS = 6000

AUTHOR_SYSTEM = """\
You write project review guidance for a code reviewer. You receive bugs that past \
changes in one repository introduced and later fixes corrected. Write guidance that \
helps a reviewer catch the SAME KINDS of bugs in FUTURE changes that you have not seen.

Rules for the guidance:
- State each rule as a class-level check a reviewer can apply to any diff: what to \
look for, why it breaks, and which defect class to report it under.
- Do not name the specific commits, pull requests, or incidents. Generalize from them.
- Group rules by defect class, using exactly these class names: {classes}.
- Keep it under 900 words. Output only the guidance in Markdown, no preamble.
"""


def convert(corpus: Payload) -> Payload:
    """Rename catch-rate corpus fields to the replay vetted schema. No pair is added or dropped.

    Returns:
        Vetted pairs with their original selection evidence.
    """
    pairs = [
        {
            "id": entry["id"],
            "introducer": entry["introducer"],
            "fix": entry["fix"],
            "defect_class": entry["defect_class"],
            "defect_summary": entry["defect"],
            "defect_files": entry["defect_files"],
            "link_evidence": entry.get("link_evidence", ""),
            "confidence": entry.get("confidence", ""),
        }
        for entry in corpus["entries"]
    ]
    selection = dict(corpus["selection"])
    selection["source"] = "evals/code-review-catch-rate/corpus.json (PR #7302)"
    return {"schema": "skill-bootstrap-replay-vetted/1", "selection": selection, "pairs": pairs}


def author_prompt(view: Payload, classes: list[str]) -> tuple[str, str]:
    if view.get("schema") != "skill-bootstrap-replay-train-view/1":
        message = "author input must be a train view, never the frozen file"
        raise ValueError(message)
    bugs = [
        {
            "change": case["introducer"]["subject"],
            "files": case["expected_finding"]["defect_files"],
            "defect_class": case["expected_finding"]["defect_class"],
            "defect": case["expected_finding"]["defect_summary"],
        }
        for case in view["cases"]
    ]
    user = "Past bugs (train set):\n\n```json\n" + json.dumps(bugs, indent=2) + "\n```\n"
    return AUTHOR_SYSTEM.format(classes=", ".join(classes)), user


def _failure_kind(exc: Exception) -> str:
    # Only emit fixed labels. Headers and provider text can contain credentials.
    detail = str(exc)
    if isinstance(exc, TimeoutError) or "timed out" in detail or "error=timeout;" in detail:
        return "timeout"
    if "error=rate_limit;" in detail:
        return "rate_limit"
    return type(exc).__name__


def _call(api_key: str, model: str, system: str, user: str, max_tokens: int) -> tuple[str, Payload]:
    metadata: Payload = {}
    try:
        text = _anthropic_api.call_api(
            api_key,
            [{"role": "user", "content": user}],
            system=system,
            model=model,
            max_tokens=max_tokens,
            metadata=metadata,
        )
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        message = f"provider request failed ({_failure_kind(exc)})"
        raise RuntimeError(message) from None
    termination = metadata.get("termination")
    if termination in NON_SCOREABLE_TERMINATIONS:
        message = f"unusable model response: {termination}"
        raise RuntimeError(message)
    # Capped HTTP providers report completion separately from termination.
    if (
        termination != "completed"
        and metadata.get("max_tokens_applied")
        and metadata.get("finish_reason") not in {"stop", "end_turn", "stop_sequence"}
    ):
        message = "capped provider did not confirm a complete response"
        raise RuntimeError(message)
    return text, metadata


def _prompt_key(row: Payload) -> tuple[str, str]:
    if not isinstance(row, dict) or not isinstance(row.get("case_id"), str) or not row["case_id"]:
        message = "expected a replay object with a case_id"
        raise ValueError(message)
    if row.get("condition") not in replay_score.CONDITIONS:
        message = "unknown replay condition"
        raise ValueError(message)
    return row["case_id"], row["condition"]


def _prompt_digests(prompts: list[Payload]) -> dict[tuple[str, str], str]:
    expected = {}
    for prompt in prompts:
        key = _prompt_key(prompt)
        if key in expected:
            message = f"duplicate prompt for {key}"
            raise ValueError(message)
        expected[key] = replay_snapshot.prompt_digest(prompt)
    return expected


def _completed(
    out: Path, expected: dict[tuple[str, str], str], model: str, provider: str
) -> set[tuple[str, str, int]]:
    done: set[tuple[str, str, int]] = set()
    if not out.exists():
        return done
    for line in out.read_text(encoding="utf-8").split("\n"):
        if not line.strip():
            continue
        row = json.loads(line)
        key = _prompt_key(row)
        if row.get("model") != model:
            message = f"{key}: resume model mismatch"
            raise ValueError(message)
        # Rows written before the provider field existed carry none and still resume.
        if row.get("provider", provider) != provider:
            message = f"{key}: resume provider mismatch"
            raise ValueError(message)
        if key not in expected or row.get("prompt_sha256") != expected[key]:
            message = f"{key}: resume prompt digest mismatch"
            raise ValueError(message)
        if not replay_score.valid_trial(row.get("trial")):
            message = f"{key}: invalid stored trial"
            raise ValueError(message)
        if not any(isinstance(row.get(field), str) for field in ("output", "error")):
            message = f"{key}: stored row has neither output nor error"
            raise ValueError(message)
        identity = (*key, row["trial"])
        if identity in done:
            message = f"duplicate stored trial {identity}"
            raise ValueError(message)
        # A failed call also consumed this trial. Retries need a separate file.
        done.add(identity)
    return done


def _terminate_last_row(out: Path) -> None:
    if out.exists() and out.stat().st_size:
        with out.open("rb+") as stream:
            stream.seek(-1, 2)
            if stream.read() != b"\n":
                stream.write(b"\n")


def _writable_parent(path: str) -> Path:
    """Fail before a paid call when the response has nowhere to go.

    Returns:
        The output path, with its parent directory present and writable.

    Raises:
        OSError: The parent cannot be created, or the path cannot be written.
    """
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.is_dir():
        reason = "it is a directory"
    elif out.exists() and not os.access(out, os.W_OK):
        reason = "the file is not writable"
    elif not os.access(out.parent, os.W_OK | os.X_OK):
        reason = "its directory is not writable"
    else:
        return out
    message = f"cannot write {out}: {reason}"
    raise OSError(message)


def _positive(value: str) -> int:
    count = int(value)
    if count < 1:
        message = "trial and worker counts must be positive"
        raise argparse.ArgumentTypeError(message)
    return count


def _refuse_codex_cli() -> None:
    # Replay sends historical patches, which are untrusted text. `codex exec` runs with a
    # read-only sandbox, not without tools, so the reviewer could read local files into the
    # request. actionability_predict.py refuses the same transport for the same reason.
    selected = os.environ.get("EVAL_PROVIDER")
    if _providers.transport_name(selected) == "codex_cli":
        message = (
            f"EVAL_PROVIDER {selected!r} cannot run replay: `codex exec` has no option that "
            "disables its shell and file tools, so a prompt-injected patch could read local "
            "files into the request. Use another provider"
        )
        raise ValueError(message)


def run(args: argparse.Namespace) -> int:
    _refuse_codex_cli()
    prompts = [
        json.loads(line)
        for path in args.prompts
        for line in Path(path).read_text(encoding="utf-8").split("\n")
        if line.strip()
    ]
    out = Path(args.out)
    expected = _prompt_digests(prompts)
    provider = _providers.transport_name()
    done = _completed(out, expected, args.model, provider)
    jobs = [
        (prompt, trial)
        for prompt in prompts
        for trial in range(args.sel_trials if prompt["split"] == "sel" else args.train_trials)
        if (prompt["case_id"], prompt["condition"], trial) not in done
    ]
    print(json.dumps({"jobs": len(jobs), "already_done": len(done)}), file=sys.stderr)
    if args.dry_run:
        return 0
    if not jobs:
        print(json.dumps({"calls": 0, "errors": 0, "output_tokens": 0}), file=sys.stderr)
        return 0
    out = _writable_parent(args.out)
    api_key = load_api_key_for_selected_provider()
    _terminate_last_row(out)
    lock = threading.Lock()
    errors = output_tokens = 0

    def work(job: tuple[Payload, int]) -> None:
        nonlocal errors, output_tokens
        prompt, trial = job
        row: Payload = {
            "case_id": prompt["case_id"],
            "condition": prompt["condition"],
            "trial": trial,
            "model": args.model,
            "provider": provider,
            "prompt_sha256": expected[prompt["case_id"], prompt["condition"]],
        }
        start = time.monotonic()
        try:
            text, meta = _call(api_key, args.model, prompt["system"], prompt["user"], MAX_TOKENS)
        except (OSError, RuntimeError, ValueError, KeyError) as exc:
            row["error"] = f"{type(exc).__name__}: {exc}"[:300]
        else:
            row["output"] = text
            if meta.get("system_fingerprint"):
                row["served_model"] = meta["system_fingerprint"]
            if isinstance(meta.get("output_tokens"), int):
                row["output_tokens"] = meta["output_tokens"]
        row["duration_ms"] = int((time.monotonic() - start) * 1000)
        row["transport"] = _transport_record.transport_record()
        with lock:
            errors += "error" in row
            if "output_tokens" in row:
                output_tokens += row["output_tokens"]
            with out.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row, sort_keys=True) + "\n")

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(work, jobs))
    _transport_record.reported_transport()
    print(
        json.dumps({"calls": len(jobs), "errors": errors, "output_tokens": output_tokens}),
        file=sys.stderr,
    )
    return 3 if jobs and errors == len(jobs) else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("convert")
    p.add_argument("--corpus", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("author")
    p.add_argument("--train-view", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--model", default=DEFAULT_MODEL)
    p = sub.add_parser("run")
    p.add_argument("--prompts", nargs="+", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--train-trials", type=_positive, default=1)
    # The scorer rejects a held-out grid with fewer trials as incomplete.
    p.add_argument("--sel-trials", type=_positive, default=replay_score.MODEL_TRIALS)
    p.add_argument("--workers", type=_positive, default=4)
    p.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        return _dispatch(args)
    except RuntimeError as exc:
        print(json.dumps({"error": "provider", "message": str(exc)}), file=sys.stderr)
        return 3
    except (OSError, ValueError, KeyError) as exc:
        print(json.dumps({"error": "config", "message": str(exc)}), file=sys.stderr)
        return 2


def _load_object(path: str) -> Payload:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    match value:
        case dict():
            return value
        case _:
            message = f"{path}: expected a JSON object"
            raise ValueError(message)


def _dispatch(args: argparse.Namespace) -> int:
    if args.command == "convert":
        corpus = _load_object(args.corpus)
        Path(args.out).write_text(json.dumps(convert(corpus), indent=2) + "\n", "utf-8")
        return 0
    if args.command == "author":
        _refuse_codex_cli()
        view = _load_object(args.train_view)
        classes = sorted(
            {c["expected_finding"]["defect_class"] for c in view["cases"]}
            | {
                "logic-error",
                "edge-case",
                "error-handling",
                "security",
                "concurrency",
                "api-contract",
                "test-defect",
                "config-wiring",
                "resource-handling",
            }
        )
        system, user = author_prompt(view, classes)
        out = _writable_parent(args.out)
        text, meta = _call(
            load_api_key_for_selected_provider(), args.model, system, user, AUTHOR_MAX_TOKENS
        )
        out.write_text(text.strip() + "\n", encoding="utf-8")
        report = {
            "written": args.out,
            "output_tokens": meta.get("output_tokens"),
            "transport": _transport_record.reported_transport(),
        }
        print(json.dumps(report))
        return 0
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
