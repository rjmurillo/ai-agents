"""Read-only pins: eval set, verifier, tracer, and model configuration.

Re-exported from `_skillopt_evidence`, so callers keep importing from there.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from _skillopt_bundle import path_sha256
from _skillopt_patching import SkillOptError

SHA256_RE = re.compile(r"[0-9a-f]{64}")
PINS_SCHEMA = "skillopt-pins/1"


def _require_schema(doc: Any, schema: str, label: str) -> dict[str, Any]:
    if not isinstance(doc, dict):
        raise SkillOptError(f"{label} must be a JSON object")
    if doc.get("schema") != schema:
        raise SkillOptError(f"{label} 'schema' must be {schema!r}")
    return doc


def _hashable(path: Path) -> bool:
    """A regular file or a directory; a FIFO or device would block or mislead the hash."""
    return path.is_file() or path.is_dir()


def _kind(path: Path) -> str:
    return "dir" if path.is_dir() else "file"


def _digest(path: Path) -> str | None:
    """Digest of a pinned surface, or None when it now holds a link or special file."""
    try:
        return path_sha256(path.resolve())
    except SkillOptError:
        return None


def make_pins(surfaces: dict[str, Path], model: str) -> dict[str, Any]:
    """Record sha256 digests of the read-only surfaces and the model in use."""
    if "eval" not in surfaces:
        raise SkillOptError("pin needs an 'eval' surface (the eval.json manifest)")
    if not isinstance(model, str) or not model.strip():
        raise SkillOptError("pin needs --model, the model configuration the run uses")
    pinned: dict[str, Any] = {}
    for name, path in sorted(surfaces.items()):
        if not path.exists():
            raise SkillOptError(f"read-only surface {name!r} does not exist: {path}")
        if not _hashable(path):
            raise SkillOptError(f"read-only surface {name!r} is not a regular file or directory")
        pinned[name] = {
            "path": str(path.absolute()),
            "target": str(path.resolve()),
            "sha256": path_sha256(path.resolve()),
            "kind": _kind(path),
        }
    return {"schema": PINS_SCHEMA, "model": model.strip(), "surfaces": pinned}


def check_pins(pins: Any, model: str | None = None) -> dict[str, Any]:
    """Recompute each pinned digest. Any change, or a different model, is a mismatch."""
    doc = _require_schema(pins, PINS_SCHEMA, "pins file")
    surfaces = doc.get("surfaces")
    if not isinstance(surfaces, dict) or "eval" not in surfaces:
        raise SkillOptError("pins file 'surfaces' must be an object with an 'eval' entry")
    changed: list[str] = []
    for name, entry in sorted(surfaces.items()):
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            raise SkillOptError(f"pins surface {name!r} must have a 'path' string")
        if not isinstance(entry.get("sha256"), str) or not SHA256_RE.fullmatch(entry["sha256"]):
            raise SkillOptError(f"pins surface {name!r} must have a 64-hex 'sha256'")
        path = Path(entry["path"])
        retargeted = "target" in entry and str(path.resolve()) != entry["target"]
        rekinded = "kind" in entry and _kind(path) != entry["kind"]
        if retargeted or rekinded or not _hashable(path) or _digest(path) != entry["sha256"]:
            changed.append(name)
    model_changed = model is not None and model.strip() != doc.get("model")
    return {
        "verdict": "MISMATCH" if changed or model_changed else "MATCH",
        "changed_surfaces": changed,
        "model_changed": model_changed,
        "pinned_model": doc.get("model"),
    }


def assert_declared_pins(eval_path: Path, eval_set: dict[str, Any]) -> None:
    """When eval.json names a pins file, refuse to gate unless every pin still matches."""
    if "pins" not in eval_set:
        return
    declared = eval_set["pins"]
    if not isinstance(declared, str) or not declared.strip():
        raise SkillOptError("eval set 'pins' must be a path string to a pins file")
    pins_path = (eval_path.parent / declared).resolve()
    if not pins_path.is_file():
        raise SkillOptError(f"eval set names pins file {declared!r}, which does not exist")
    pins = json.loads(pins_path.read_bytes().decode("utf-8"))
    report = check_pins(pins)
    pinned_eval = Path(pins["surfaces"]["eval"]["path"]).resolve()
    if pinned_eval != eval_path.resolve():
        raise SkillOptError(
            f"pins file pins eval set {pinned_eval}, not the one being gated "
            f"({eval_path.resolve()}); pin this run's files again"
        )
    if report["verdict"] != "MATCH":
        raise SkillOptError(
            "read-only surface changed since baseline: "
            f"{', '.join(report['changed_surfaces'])}; gains would not be attributable to the edit"
        )
