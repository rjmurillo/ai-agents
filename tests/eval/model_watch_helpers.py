"""Shared builders for the model_watch tests (issue #8325).

The run seam (`run_cmd`), the catalog seam (`fetch`), and the environment are
all injected, so no test spends a model call, reaches the network, runs git
or gh for real, or reads the caller's CI variables.
"""

from __future__ import annotations

import importlib
import json
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from model_watch_registry import JsonObject, JsonValue, RunResult
    from model_watch_report import CorpusRow, Report

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO / "scripts" / "eval"
PATTERN = r"^claude-(opus|sonnet|haiku|fable)-\d+(-\d{1,2})?$"


if str(EVAL_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_DIR))

mw = importlib.import_module("model_watch")
mwr = importlib.import_module("model_watch_registry")
mwrep = importlib.import_module("model_watch_report")
mwrun = importlib.import_module("model_watch_run")
mwcat = importlib.import_module("model_watch_catalog")
mwc = importlib.import_module("model_watch_corpus")


def catalog(**models: str) -> JsonObject:
    """Build a catalog with one Anthropic entry per `id=release_date` pair.

    Returns:
        The catalog JSON object.
    """
    rows = {mid: {"name": mid.upper(), "release_date": date} for mid, date in models.items()}
    return {"anthropic": {"models": rows}}


def corpus_entry(corpus_id: str = "alpha", **overrides: JsonValue) -> JsonObject:
    """Build one registry corpus entry whose baseline sits under `evals/<id>/`.

    Returns:
        The corpus entry, with `overrides` applied.
    """
    base: JsonObject = {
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


def registry_dict(corpora: list[JsonObject] | None = None, **overrides: JsonValue) -> JsonObject:
    """Build a valid registry that knows only `claude-opus-5-5`.

    Returns:
        The registry JSON object, with `overrides` applied.
    """
    base: JsonObject = {
        "catalog_url": "https://example.test/api.json",
        "providers": [{"name": "anthropic", "catalog_key": "anthropic", "model_pattern": PATTERN}],
        "known_models": ["claude-opus-5-5"],
        "corpora": corpora if corpora is not None else [corpus_entry()],
    }
    return base | overrides


def write_registry(tmp_path: Path, data: JsonObject) -> Path:
    """Write `data` as the registry file.

    Returns:
        The registry path.
    """
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def write_baseline(
    root: Path, corpus_id: str = "alpha", rate: float = 0.25, provider: str | None = None
) -> None:
    """Write a saved baseline whose headline `caught` rate is `rate`.

    `provider`, when given, is recorded as the baseline's `meta.provider`.
    """
    path = root / "evals" / corpus_id / "baseline.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    data: JsonObject = {"aggregate": {"caught": {"rate": rate}}}
    if provider is not None:
        data["meta"] = {"provider": provider}
    path.write_text(json.dumps(data), encoding="utf-8")


class Canned(NamedTuple):
    """The answers a `StubRun` gives: dry runs, live runs, git fetches, and gh calls."""

    dry_rc: int = 0
    dry_out: str = '{"planned_calls": 4}'
    dry_err: str = "ERROR: corpus ref missing"
    live_rc: int = 0
    live_rate: float | None = 0.5
    live_json: str | None = None
    live_err: str = "ERROR loading credentials"
    fetch_rc: int = 0
    fetch_err: str = "fatal: no such ref"
    gh_list: str = "[]"
    gh_rc: int = 0
    gh_err: str = "HTTP 403"


DEFAULT_ANSWERS = Canned()
ISSUE_URL = "https://github.test/o/r/issues/7"


class StubRun:
    """Record each argv and timeout, and answer commands from a `Canned` set.

    `environ` is the process environment `check` sees through `run_main`.
    """

    def __init__(
        self, canned: Canned = DEFAULT_ANSWERS, environ: dict[str, str] | None = None
    ) -> None:
        """Bind the canned answers and the environment."""
        self.canned = canned
        self.environ: Mapping[str, str] = environ if environ is not None else {}
        self._log: list[tuple[list[str], int]] = []

    @property
    def calls(self) -> list[list[str]]:
        """Every argv this stub ran, in order."""
        return [argv for argv, _ in self._log]

    @property
    def timeouts(self) -> list[int]:
        """The timeout each argv ran with, in order."""
        return [timeout_s for _, timeout_s in self._log]

    def __call__(self, argv: Sequence[str], timeout_s: int) -> RunResult:
        """Answer one command.

        Returns:
            A `model_watch.RunResult` for the command kind.
        """
        command = list(argv)
        self._log.append((command, timeout_s))
        canned = self.canned
        if command[0] == "git":
            return mwr.RunResult(canned.fetch_rc, "", canned.fetch_err)
        if command[0] == "gh":
            out = canned.gh_list if command[1:3] == ["issue", "list"] else ""
            if command[1:3] == ["issue", "create"]:
                out = ISSUE_URL + "\n"
            return mwr.RunResult(canned.gh_rc, out, canned.gh_err)
        if "--dry-run" in command:
            return mwr.RunResult(canned.dry_rc, canned.dry_out, canned.dry_err)
        out_path = Path(command[command.index("--output") + 1])
        if canned.live_rc == 0 and canned.live_json is not None:
            out_path.write_text(canned.live_json, encoding="utf-8")
        elif canned.live_rc == 0 and canned.live_rate is not None:
            out_path.write_text(
                json.dumps({"aggregate": {"caught": {"rate": canned.live_rate}}}), encoding="utf-8"
            )
        return mwr.RunResult(canned.live_rc, "", canned.live_err)


def is_live(call: list[str]) -> bool:
    """Say whether a recorded argv is a live corpus run.

    Returns:
        True when the argv writes a result with `--output`.
    """
    return "--output" in call


def no_fetch(url: str) -> bytes:
    """Fail the test: no test may reach the network.

    Raises:
        AssertionError: Always.
    """
    msg = f"unexpected network fetch of {url}"
    raise AssertionError(msg)


def run_main(
    tmp_path: Path,
    registry: JsonObject,
    catalog_data: JsonObject,
    *extra: str,
    run: StubRun,
    clock: Callable[[], float] = time.monotonic,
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
    return mw.main(argv, run_cmd=run, fetch=no_fetch, environ=run.environ, clock=clock)


def read_report(tmp_path: Path) -> Report:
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


def rows_of(tmp_path: Path, index: int = 0) -> list[CorpusRow]:
    """Read the corpus rows for the new model at `index` in the report.

    Returns:
        The rows, one per enrolled corpus.
    """
    return read_report(tmp_path)["new_models"][index]["corpora"]


class RecordingRun(StubRun):
    """Keep what each issue body file held at the moment of the gh call, and fail on request."""

    def __init__(
        self,
        canned: Canned = DEFAULT_ANSWERS,
        *,
        fail: str = "",
        environ: dict[str, str] | None = None,
    ) -> None:
        """Bind the canned answers and the gh subcommand (`create` or `edit`) to fail."""
        super().__init__(canned, environ)
        self.fail = fail
        self.bodies: list[tuple[str, str]] = []

    def __call__(self, argv: Sequence[str], timeout_s: int) -> RunResult:
        """Answer like StubRun, recording bodies and failing the chosen subcommand.

        Returns:
            The StubRun result, or a failed result for the chosen subcommand.
        """
        command = list(argv)
        if command[:2] == ["gh", "issue"] and command[2] in {"create", "edit"}:
            body = Path(command[command.index("--body-file") + 1]).read_text(encoding="utf-8")
            self.bodies.append((command[2], body))
            if command[2] == self.fail:
                self._log.append((command, timeout_s))
                return mwr.RunResult(1, "", "HTTP 500")
        return super().__call__(argv, timeout_s)


class LiveBoom(RecordingRun):
    """The live run raises something that is not a WatchError."""

    message = "kaboom"

    def __call__(self, argv: Sequence[str], timeout_s: int) -> RunResult:
        """Answer like RecordingRun, except the live run raises.

        Returns:
            The RecordingRun result.

        Raises:
            RuntimeError: On the live run.
        """
        if is_live(list(argv)):
            self._log.append((list(argv), timeout_s))
            raise RuntimeError(self.message)
        return super().__call__(argv, timeout_s)
