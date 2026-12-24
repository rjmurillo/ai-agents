"""An eval prompt holds the agent body, never a partial tag (issue #8117)."""

import argparse
import importlib
import importlib.util
import inspect
import sys
from pathlib import Path
from types import ModuleType

import pytest

EVAL_DIR = Path(__file__).resolve().parents[2] / "scripts" / "eval"


def load_runner(stem: str) -> ModuleType:
    """Load a runner whose file name has hyphens. Call it with ``EVAL_DIR`` on ``sys.path``.

    Returns:
        The loaded module.
    """
    name = f"partials_{stem.replace('-', '_')}"
    spec = importlib.util.spec_from_file_location(name, EVAL_DIR / f"{stem}.py")
    if spec is None or spec.loader is None:
        pytest.fail(f"cannot load {stem}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_SAVED_PATH = list(sys.path)
sys.path.insert(0, str(EVAL_DIR))
try:
    RUNNERS = [load_runner(stem) for stem in ("variance-control", "eval-agent-vs-baseline")]
    source = importlib.import_module("scripts.utils.agent_source")
    ROLES = importlib.import_module("_adr_catch_rate_core").ROLES
finally:
    sys.path[:] = _SAVED_PATH

FRONT = "---\ndescription: Compares ledger rows.\n---\n"
BODY = "\n# Widget Agent\n\nCompare each row.\n"


def add_agent(root: Path, body: str) -> Path:
    (root / "partials").mkdir()
    (root / "partials" / "widget-body.mustache").write_text(BODY, encoding="utf-8")
    shared = root / "widget.shared.md"
    shared.write_text(FRONT + body, encoding="utf-8")
    return shared


def test_the_prompt_holds_the_expanded_body(tmp_path: Path) -> None:
    prompt = source.read_agent_source(add_agent(tmp_path, "{{> widget-body}}\n"))
    if prompt != FRONT + BODY:
        pytest.fail(f"the include was not expanded: {prompt!r}")


def test_a_missing_partial_stops_the_run(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="cannot expand agent source"):
        source.read_agent_source(add_agent(tmp_path, "{{> absent}}\n"))


def test_a_verbatim_body_needs_no_renderer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The eval docs start these scripts with a plain ``python3``, which has no chevron."""
    monkeypatch.setitem(sys.modules, "skill_template_grammar", None)
    body = BODY + "\ngroup: ${{ github.ref }}\n"
    prompt = source.read_agent_source(add_agent(tmp_path, body))
    if prompt != FRONT + body:
        pytest.fail(f"a verbatim body changed: {prompt!r}")


@pytest.mark.parametrize("runner", RUNNERS, ids=lambda module: module.__name__)
def test_each_runner_sends_the_expanded_body(
    runner: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    agents = tmp_path / "templates" / "agents"
    agents.mkdir(parents=True)
    add_agent(agents, "{{> widget-body}}\n")
    monkeypatch.setattr(runner, "REPO_ROOT", tmp_path)
    prompt = str(vars(runner)["_read_agent_prompt"]("widget"))
    if "Compare each row." not in prompt or "{{" in prompt:
        pytest.fail(f"the runner sends an unexpanded prompt: {prompt!r}")


@pytest.mark.parametrize("entry", ["_run_live", "_run_pilot"])
def test_a_bad_include_is_a_config_exit(
    entry: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = RUNNERS[1]
    agents = tmp_path / "templates" / "agents"
    agents.mkdir(parents=True)
    add_agent(agents, "{{> absent}}\n")
    monkeypatch.setattr(runner, "REPO_ROOT", tmp_path)
    run = vars(runner)[entry]
    unused = dict.fromkeys(inspect.signature(run).parameters)
    code = run(**{**unused, "args": argparse.Namespace(agent="widget")})
    if code != vars(runner)["EXIT_CONFIG"]:
        pytest.fail(f"{entry} returned {code}")
    if "cannot expand agent source" not in capsys.readouterr().err:
        pytest.fail("the error does not name the cause")


def test_a_missing_renderer_stops_the_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A runner maps ``ValueError`` to exit 2. An ``ImportError`` would be a traceback."""
    monkeypatch.setitem(sys.modules, "skill_template_grammar", None)
    with pytest.raises(ValueError, match="cannot load the partial renderer"):
        source.read_agent_source(add_agent(tmp_path, "{{> widget-body}}\n"))


@pytest.mark.parametrize(
    "agent",
    sorted({"critic", "qa", "implementer", "code-reviewer"} | set(ROLES)),
)
def test_agents_that_an_eval_reads_raw_keep_a_verbatim_body(agent: str) -> None:
    """Four runners read these files raw, or with ``git show``, and expand nothing.

    They are eval-reviewer-asymmetry.py, eval_third_party_gap_replay.py,
    eval_code_review_catch_rate.py, and eval_adr_review_catch_rate.py. Before one of
    these agents includes a partial, make its runner expand it.
    """
    shared = Path(__file__).resolve().parents[2] / "templates" / "agents" / f"{agent}.shared.md"
    if "{{>" in shared.read_text(encoding="utf-8"):
        pytest.fail(f"{shared.name} includes a partial, but its eval runner reads it raw")
