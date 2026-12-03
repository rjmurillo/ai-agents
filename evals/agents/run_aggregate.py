"""Agent evidence aggregate of `evals/agents/run.py`.

A paid `--agent` pass stores the host result with each with-arm run class under `skilloptClass`
(ADR-057 Amendment 2026-12-02), read from the local traces. `run.py` loads this file by path.
"""

from __future__ import annotations

import importlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from types import ModuleType

SKILLOPT_SCRIPTS = (
    Path(__file__).resolve().parents[2] / "src" / "claude" / "skills" / "skillopt" / "scripts"
)
EXIT_OK = 0
EXIT_EXTERNAL = 3
AGGREGATE_FILE = "aggregate-result.json"
JsonDict = dict[str, Any]


def skillopt_module(name: str) -> ModuleType:
    """Import a module of the skillopt skill scripts."""
    if str(SKILLOPT_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SKILLOPT_SCRIPTS))
    return importlib.import_module(name)


def host_model(rest: list[str]) -> str | None:
    """The last `--model` value among the host flags after `--`, else None."""
    host = rest[rest.index("--") + 1 :] if "--" in rest else []
    model = None
    for i, flag in enumerate(host):
        if flag == "--model" and i + 1 < len(host):
            model = host[i + 1]
        elif flag.startswith("--model="):
            model = flag.split("=", 1)[1]
    return model.strip() or None if model is not None else None


def _read_result(source: Path) -> JsonDict | None:
    """The host result object, or None after a printed reason."""
    try:
        result = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"aggregate: cannot read {source}: {exc}", file=sys.stderr)
        return None
    if not isinstance(result, dict):
        print(f"aggregate: {source} is not an object", file=sys.stderr)
        return None
    return result


def write_agent_aggregate(out: Path, pinned_model: str | None = None) -> int:
    """Store the agent evidence aggregate from `<out>/result.json` while the traces are local.

    *pinned_model* is the host `--model` of the pass. It is stored as `pinned_model` before
    the aggregate is hashed, so an unverified served model can match it. Without it the field
    is absent, and a receipt with an unverified served model is refused.

    Returns:
        0 when written, 3 when the result is missing, unreadable, not an object, holds a case
        or run of the wrong shape, or the write fails.
    """
    source = out / "result.json"
    result = _read_result(source)
    if result is None:
        return EXIT_EXTERNAL
    taxonomy = skillopt_module("_skillopt_taxonomy")
    receipt = skillopt_module("_skillopt_evidence_receipt")
    agent_classes = skillopt_module("_skillopt_agent_classes")
    try:
        document = receipt.normalize_aggregate(agent_classes.annotate_classes(result), out)
    except (AttributeError, TypeError, ValueError) as exc:
        print(f"aggregate: {source} holds a case or run of the wrong shape: {exc}", file=sys.stderr)
        return EXIT_EXTERNAL
    if pinned_model:
        document["pinned_model"] = pinned_model
    target = out / AGGREGATE_FILE
    try:
        target.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8", newline="\n")
    except OSError as exc:
        print(f"FAILED: cannot write {target}: {exc}", file=sys.stderr)
        return EXIT_EXTERNAL
    classes = Counter(
        str(run.get(taxonomy.CLASS_KEY))
        for case in result.get("cases") or []
        for run in (case.get("arms") or {}).get("with") or []
        if isinstance(run, dict)
    )
    counts = ", ".join(f"{name}={n}" for name, n in sorted(classes.items())) or "no runs"
    print(f"aggregate: {target} stores the class of each run ({counts})")
    unknown = classes[taxonomy.UNKNOWN]
    if unknown:
        print(
            f"aggregate: WARNING {unknown} run(s) are unknown, most often a missing trace; "
            "this pass cannot certify a change",
            file=sys.stderr,
        )
    return EXIT_OK
