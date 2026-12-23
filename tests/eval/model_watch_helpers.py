"""Shared builders for the model_watch tests (issue #8325).

The run seam (`run_cmd`), the catalog seam (`fetch`), and the environment are
all injected, so no test spends a model call, reaches the network, runs git
or gh for real, or reads the caller's CI variables.
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from types import ModuleType

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "scripts" / "eval"
PATTERN = r"^claude-(opus|sonnet|haiku|fable)-\d+(-\d{1,2})?$"


def _load_model_watch() -> ModuleType:
    if str(EVAL_DIR) not in sys.path:
        sys.path.insert(0, str(EVAL_DIR))
    spec = importlib.util.spec_from_file_location("model_watch", EVAL_DIR / "model_watch.py")
    if spec is None or spec.loader is None:
        msg = "cannot load scripts/eval/model_watch.py"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules["model_watch"] = module
    spec.loader.exec_module(module)
    return module


mw = _load_model_watch()
mwr = importlib.import_module("model_watch_registry")
mwrep = importlib.import_module("model_watch_report")


def catalog(**models: str) -> dict[str, object]:
    """Build a catalog with one Anthropic entry per `id=release_date` pair.

    Returns:
        The catalog JSON object.
    """
    rows = {mid: {"name": mid.upper(), "release_date": date} for mid, date in models.items()}
    return {"anthropic": {"models": rows}}


def corpus_entry(corpus_id: str = "alpha", **overrides: object) -> dict[str, object]:
    """Build one registry corpus entry whose baseline sits under `evals/<id>/`.

    Returns:
        The corpus entry, with `overrides` applied.
    """
    base: dict[str, object] = {
        "id": corpus_id,
        "auto_run": True,
        "runner": "scripts/eval/eval_alpha.py",
        "args": ["--split", "heldout"],
        "prepare_fetch": [],
        "baseline": f"evals/{corpus_id}/baseline.json",
        "metrics": {"caught": "aggregate.caught.rate"},
        "smoke_args": ["--entries", "A1"],
    }
    return base | overrides


def registry_dict(
    corpora: list[dict[str, object]] | None = None, **overrides: object
) -> dict[str, object]:
    """Build a valid registry that knows only `claude-opus-5-5`.

    Returns:
        The registry JSON object, with `overrides` applied.
    """
    base: dict[str, object] = {
        "catalog_url": "https://example.test/api.json",
        "providers": [{"name": "anthropic", "catalog_key": "anthropic", "model_pattern": PATTERN}],
        "known_models": ["claude-opus-5-5"],
        "corpora": corpora if corpora is not None else [corpus_entry()],
    }
    return base | overrides


def write_registry(tmp_path: Path, data: dict[str, object]) -> Path:
    """Write `data` as the registry file.

    Returns:
        The registry path.
    """
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def write_baseline(root: Path, corpus_id: str = "alpha", rate: float = 0.25) -> None:
    """Write a saved baseline whose headline `caught` rate is `rate`."""
    path = root / "evals" / corpus_id / "baseline.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"aggregate": {"caught": {"rate": rate}}}), encoding="utf-8")


@dataclass
class StubRun:
    """Record each argv and answer dry runs, live runs, git, and gh from canned results.

    `environ` is the process environment `check` sees through `run_main`.
    """

    dry_rc: int = 0
    dry_out: str = '{"planned_calls": 4}'
    live_rc: int = 0
    live_rate: float | None = 0.5
    fetch_rc: int = 0
    gh_list: str = "[]"
    gh_rc: int = 0
    environ: Mapping[str, str] = field(default_factory=dict)
    calls: list[list[str]] = field(default_factory=list)
    timeouts: list[int] = field(default_factory=list)

    def __call__(self, argv: Sequence[str], timeout_s: int) -> object:
        """Answer one command.

        Returns:
            A `model_watch.RunResult` for the command kind.
        """
        command = list(argv)
        self.calls.append(command)
        self.timeouts.append(timeout_s)
        if command[0] == "git":
            return mw.RunResult(self.fetch_rc, "", "fatal: no such ref")
        if command[0] == "gh":
            out = self.gh_list if command[1:3] == ["issue", "list"] else ""
            return mw.RunResult(self.gh_rc, out, "HTTP 403")
        if "--dry-run" in command:
            return mw.RunResult(self.dry_rc, self.dry_out, "ERROR: corpus ref missing")
        out_path = Path(command[command.index("--output") + 1])
        if self.live_rc == 0 and self.live_rate is not None:
            out_path.write_text(
                json.dumps({"aggregate": {"caught": {"rate": self.live_rate}}}), encoding="utf-8"
            )
        return mw.RunResult(self.live_rc, "", "ERROR loading credentials")


def no_fetch(url: str) -> bytes:
    """Fail the test: no test may reach the network.

    Raises:
        AssertionError: Always.
    """
    msg = f"unexpected network fetch of {url}"
    raise AssertionError(msg)


def run_main(
    tmp_path: Path,
    registry: dict[str, object],
    catalog_data: dict[str, object],
    *extra: str,
    run: StubRun,
) -> int:
    """Run `model_watch check` against a temp registry, catalog file, and baseline root.

    `run.environ` is the environment `check` sees.

    Returns:
        The exit code.
    """
    reg = write_registry(tmp_path, registry)
    cat = tmp_path / "catalog.json"
    cat.write_text(json.dumps(catalog_data), encoding="utf-8")
    argv = [
        "--registry",
        str(reg),
        "check",
        "--catalog",
        str(cat),
        "--out-dir",
        str(tmp_path / "out"),
    ]
    argv += ["--root", str(tmp_path), *extra]
    return mw.main(argv, run_cmd=run, fetch=no_fetch, environ=run.environ)


def read_report(tmp_path: Path) -> dict[str, object]:
    """Read the report.json that `run_main` wrote.

    Returns:
        The report JSON object.
    """
    return json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))


def read_markdown(tmp_path: Path) -> str:
    """Read the report.md that `run_main` wrote.

    Returns:
        The Markdown text.
    """
    return (tmp_path / "out" / "report.md").read_text(encoding="utf-8")


def rows_of(tmp_path: Path, index: int = 0) -> list[dict[str, object]]:
    """Read the corpus rows for the new model at `index` in the report.

    Returns:
        The rows, one per enrolled corpus.
    """
    return read_report(tmp_path)["new_models"][index]["corpora"]
