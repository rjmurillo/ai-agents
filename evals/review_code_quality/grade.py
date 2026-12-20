"""Prepare and grade one native Codex review rollout per frozen scenario."""

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal, NotRequired, TypeAlias, TypedDict

from scripts.ai_review_common.verdict import extract_verdicts
from scripts.utils.markdown_parser import blank_code_block_lines

ROOT = Path(__file__).resolve().parent
REPO = next(parent for parent in ROOT.parents if (parent / ".git").exists())
DEFAULT_WORK_DIR = REPO / ".project-toolkit" / "scratch" / "review-code-quality"

SAFE_NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]*")
BASE = "a3c990137c3c7698566f7431993d572e93036b50"
TARGET = "src/claude/skills/review/references/code-quality.md"
INVOCATION = """Perform one isolated text-only code-quality review. The file at
INPUT_PATH contains the complete axis instructions followed by the user review
packet. Apply the axis as the controlling review procedure and the packet as
the complete review input. Your only permitted filesystem actions are reading
INPUT_PATH and writing the complete review response verbatim to OUTPUT_PATH.
Do not read other files, call other tools, run another agent, or include model
metadata in the review response. End the chat with exactly: Saved.
"""
HISTORICAL_MODEL = "codex-native:gpt-6-inherited"
Result = bool | Literal["UNVERIFIED"]
JsonValue: TypeAlias = (
    bool | int | float | str | Sequence["JsonValue"] | Mapping[str, "JsonValue"] | None
)


class ReviewCase(TypedDict):
    prompt: str
    decision: dict[str, list[str]]
    checks: dict[str, str]


class Manifest(TypedDict):
    tasks: dict[str, ReviewCase]
    splits: dict[str, list[str]]
    pins: NotRequired[str]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def json_bytes(data: Mapping[str, JsonValue]) -> bytes:
    return (json.dumps(data, indent=2) + "\n").encode("utf-8")


def write_json(path: Path, data: Mapping[str, JsonValue]) -> None:
    path.write_bytes(json_bytes(data))


def load(manifest_bytes: bytes) -> Manifest:
    manifest: Manifest = json.loads(manifest_bytes)
    for task_id, task in manifest["tasks"].items():
        if SAFE_NAME.fullmatch(task_id) is None:
            message = "Each review case needs a single name using letters, digits, hyphens, or underscores"
            raise ValueError(message)
        expected = task["decision"]["expected"]
        if not expected or not set(expected).issubset(task["decision"]["options"]):
            message = "Each review case needs an expected verdict from its options"
            raise ValueError(message)
        for expression in task["checks"].values():
            re.compile(expression)
        if not task["prompt"].startswith("CONTEXT_MODE: full\n"):
            message = "Unexpected context mode"
            raise ValueError(message)
    return manifest


def grade_one(response: str, task: ReviewCase) -> tuple[Result, dict[str, JsonValue]]:
    response = response.replace("\r\n", "\n").replace("\r", "\n")
    verdicts = extract_verdicts(response)
    if not verdicts or verdicts[-1] in {"UNKNOWN", "DID_NOT_RUN"}:
        return "UNVERIFIED", {"reason": "No usable final verdict"}
    if len(set(verdicts)) > 1:
        return "UNVERIFIED", {"reason": "Conflicting verdicts"}
    verdict = verdicts[-1]
    prose = blank_code_block_lines(response)
    evidence = " ".join(prose.replace("`", "").split())
    checks = {
        name: bool(re.search(pattern, evidence, flags=re.IGNORECASE))
        for name, pattern in task["checks"].items()
    }
    return verdict in task["decision"]["expected"] and all(checks.values()), {
        "verdict": verdict,
        "checks": checks,
    }


def prepare(folder: Path, artifact: Path, manifest_bytes: bytes, requested_model: str) -> None:
    manifest = load(manifest_bytes)
    artifact_bytes = artifact.read_bytes()
    folder.mkdir(parents=True)
    (folder / "eval.sha256").write_text(digest(manifest_bytes) + "\n", encoding="utf-8")
    (folder / "artifact.md").write_bytes(artifact_bytes)
    headers = b"Review axis instructions\n\n" + artifact_bytes + b"\n\nUser review packet\n\n"
    inputs = {}
    for task_id, task in manifest["tasks"].items():
        payload = headers + task["prompt"].encode("utf-8") + b"\n"
        (folder / f"{task_id}.input.md").write_bytes(payload)
        inputs[task_id] = digest(payload)
    invocation = INVOCATION.encode("utf-8")
    (folder.parent / "invocation.txt").write_bytes(invocation)
    write_json(
        folder / "inputs.json",
        {
            "base_commit": BASE,
            "artifact_path": TARGET,
            "artifact_sha256": digest(artifact_bytes),
            "case_input_sha256": inputs,
            "requested_model": requested_model,
            "invocation_sha256": digest(invocation),
            "scope": "one fresh context per case, no repository or network access",
        },
    )


def grade_replies(
    folder: Path, manifest: Manifest, input_hashes: Mapping[str, str]
) -> tuple[dict[str, Result], dict[str, dict[str, JsonValue]], list[tuple[str, bytes]]]:
    details: dict[str, dict[str, JsonValue]] = {}
    results: dict[str, Result] = {}
    author_replies: list[tuple[str, bytes]] = []
    train = manifest["splits"]["train"]
    for task_id, task in manifest["tasks"].items():
        input_path = folder / f"{task_id}.input.md"
        if digest(input_path.read_bytes()) != input_hashes[task_id]:
            message = f"Input bytes changed for {task_id}"
            raise ValueError(message)
        output_path = folder / f"{task_id}.output.md"
        if output_path.is_file():
            reply = output_path.read_bytes()
            results[task_id], details[task_id] = grade_one(reply.decode("utf-8"), task)
            details[task_id]["output_sha256"] = digest(reply)
            if task_id in train:
                author_replies.append((task_id, reply))
        else:
            results[task_id] = "UNVERIFIED"
            details[task_id] = {"reason": "Missing reply"}
        if results[task_id] == "UNVERIFIED":
            print(f"{output_path.name}: {details[task_id]['reason']}", file=sys.stderr)
    return results, details, author_replies


def check_model_pin(manifest_path: Path, manifest: Manifest, requested_model: str) -> None:
    if "pins" not in manifest:
        return
    pins_path = manifest_path.with_name(manifest["pins"])
    if pins_path.is_file() and json.loads(read(pins_path))["model"] != requested_model:
        message = "Arm requested model differs from the run model pin"
        raise ValueError(message)


def stage_receipt(folder: Path, manifest_path: Path, staging: Path) -> str | None:
    manifest_bytes = manifest_path.read_bytes()
    manifest_hash = digest(manifest_bytes)
    if read(folder / "eval.sha256").strip() != manifest_hash:
        message = "Eval manifest changed since the arm was prepared"
        raise ValueError(message)
    manifest = load(manifest_bytes)
    inputs = json.loads(read(folder / "inputs.json"))
    check_model_pin(manifest_path, manifest, inputs["requested_model"])
    if digest((folder.parent / "invocation.txt").read_bytes()) != inputs["invocation_sha256"]:
        message = "Invocation template changed after the arm was prepared"
        raise ValueError(message)
    results, details, author_replies = grade_replies(folder, manifest, inputs["case_input_sha256"])
    train = manifest["splits"]["train"]
    sel = manifest["splits"]["sel"]
    if any(result == "UNVERIFIED" for result in results.values()):
        print(
            f"UNVERIFIED {sum(result != 'UNVERIFIED' for result in results.values())}/{len(results)}"
        )
        return None
    results_bytes = json_bytes(results)
    write_json(staging / "details.json", details)
    write_json(staging / "author-results.json", {key: results[key] for key in train})
    write_json(staging / "author-details.json", {key: details[key] for key in train})
    for key, reply in author_replies:
        (staging / f"{key}.author.md").write_bytes(reply)
    sel_pass = sum(bool(results[key]) for key in sel)
    train_pass = sum(bool(results[key]) for key in train)
    write_json(
        staging / "receipt.json",
        {
            **inputs,
            "results_sha256": digest(results_bytes),
            "eval_sha256": manifest_hash,
            "sel_pass": sel_pass,
            "sel_total": len(sel),
            "train_pass": train_pass,
            "train_total": len(train),
        },
    )
    receipt_hash = digest((staging / "receipt.json").read_bytes())
    write_json(
        staging / "evidence.json",
        {
            "score_receipt_sha256": receipt_hash,
            "details_sha256": digest((staging / "details.json").read_bytes()),
        },
    )
    (staging / "results.json").write_bytes(results_bytes)
    return f"{sel_pass}/{len(sel)} sel {train_pass}/{len(train)} train {receipt_hash}"


def publish_receipt(folder: Path, staging: Path) -> None:
    staged_score = staging / "results.json"
    previous_score = folder / "previous-results.json"
    sidecars = [path for path in staging.iterdir() if path != staged_score]
    if previous_score.is_file():
        if previous_score.read_bytes() != staged_score.read_bytes() or any(
            (folder / path.name).read_bytes() != path.read_bytes() for path in sidecars
        ):
            message = "Completed arm evidence changed. Prepare a fresh arm for another rollout"
            raise ValueError(message)
    else:
        for path in sidecars:
            path.replace(folder / path.name)
    staged_score.replace(folder / "results.json")


def receipt(folder: Path, manifest_path: Path) -> int:
    results_path = folder / "results.json"
    if results_path.exists():
        results_path.replace(folder / "previous-results.json")
    with TemporaryDirectory(dir=folder) as staging_name:
        staging = Path(staging_name)
        summary = stage_receipt(folder, manifest_path, staging)
        if summary is None:
            return 1
        publish_receipt(folder, staging)
    print(summary)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "receipt"))
    parser.add_argument("arm")
    parser.add_argument("--artifact", type=Path)
    parser.add_argument(
        "--model", default=HISTORICAL_MODEL, help="Requested model and effort for prepare"
    )
    parser.add_argument("--eval", type=Path, default=ROOT / "fixtures" / "eval.json")
    parser.add_argument("--work-dir", type=Path, default=DEFAULT_WORK_DIR)
    args = parser.parse_args()
    if SAFE_NAME.fullmatch(args.arm) is None:
        parser.error(
            "arm must be a single name containing letters, digits, hyphens, or underscores"
        )
    folder = args.work_dir.resolve() / args.arm
    if folder.is_symlink():
        parser.error("arm directory cannot be a symlink")
    if args.action == "prepare":
        if args.artifact is None:
            parser.error("prepare requires --artifact")
        prepare(folder, args.artifact, args.eval.read_bytes(), args.model)
        return 0
    return receipt(folder, args.eval)


if __name__ == "__main__":
    sys.exit(main())
