"""A shared agent source can include the partials its templates render (issue #8117).

A new agent used to need its body twice: once in a partial for the Claude and Copilot
templates, and once in ``<stem>.shared.md`` for VS Code. The structural debt ratchet
counted the pair as new debt, and a branch cannot raise that ceiling. These tests
follow a new agent through each reader of the shared source.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
for _extra in ("build", "build/scripts", "scripts/validation", "scripts/eval"):
    if str(_REPO_ROOT / _extra) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT / _extra))

import _agent_source  # noqa: E402
import agent_templates  # noqa: E402
import check_agent_source_parity as parity  # noqa: E402
import check_nl_structural_debt as debt  # noqa: E402
import eval_third_party_gap_replay as gap_replay  # noqa: E402
import generate_agent_catalog as catalog  # noqa: E402
import generate_agents  # noqa: E402

from tests.validation.capability_graph_helpers import _block, _tree  # noqa: E402
from tests.validation.capability_graph_helpers import gate as graph  # noqa: E402

_FRONT = (
    "---\n"
    "role: support\n"
    "description: Compares ledger rows.\n"
    "argument-hint: Name the rows\n"
    "tools_vscode:\n  - read\n"
    "tools_copilot:\n  - read\n"
    "---\n"
)
_BODY = "\n# Widget Agent\n\n## Checks\n\n" + "".join(
    f"- Compare ledger row number {n} with its source and name each difference.\n" for n in range(8)
)
_TAG = "{{> widget-body}}\n"
_SHARED = "templates/agents/widget.shared.md"
_PARTIAL = "templates/agents/partials/widget-body.mustache"


def _write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _add_agent(root: Path, shared: str) -> Path:
    """Add the three sources of one agent whose body lives in a partial."""
    _write(root, _PARTIAL, _BODY)
    _write(root, "templates/agents/widget.copilot.md.tmpl", _FRONT + _TAG)
    _write(
        root,
        "templates/agents/widget.claude.md.tmpl",
        "---\nname: widget\ndescription: Compares ledger rows.\nmetadata:\n  role: support\n"
        "argument-hint: Name the rows\ntools:\n  - Read\n---\n" + _TAG,
    )
    return _write(root, _SHARED, shared)


# The reader ---------------------------------------------------------------


def test_include_expands_to_the_verbatim_text(tmp_path: Path) -> None:
    shared = _add_agent(tmp_path, _FRONT + _TAG)
    assert agent_templates.read_shared_source(shared) == _FRONT + _BODY


def test_a_body_without_a_partial_tag_is_returned_unchanged(tmp_path: Path) -> None:
    text = _FRONT + "\ngroup: ${{ github.workflow }}\n"
    assert agent_templates.read_shared_source(_write(tmp_path, _SHARED, text)) == text


@pytest.mark.parametrize(
    ("shared", "error"),
    [
        (_FRONT + "{{> absent}}\n", agent_templates.MissingPartialError),
        (_FRONT + "See {{> widget-body}} here.\n", agent_templates.TemplateGrammarError),
        (_FRONT + "{{> Bad_Slug}}\n", agent_templates.TemplateGrammarError),
        (_FRONT + "{{ > widget-body}}\n", agent_templates.TemplateGrammarError),
        ("---\nrole: support\n" + _TAG, agent_templates.TemplateGrammarError),
        ("---\n" + _TAG + "role: support\n---\nBody.\n", agent_templates.TemplateGrammarError),
        (_TAG, agent_templates.TemplateGrammarError),
    ],
    ids=[
        "missing",
        "inline",
        "bad-slug",
        "spaced",
        "no-closing-fence",
        "in-frontmatter",
        "no-frontmatter",
    ],
)
def test_a_bad_include_raises(tmp_path: Path, shared: str, error: type[Exception]) -> None:
    with pytest.raises(error):
        agent_templates.read_shared_source(_add_agent(tmp_path, shared))


# The generator ------------------------------------------------------------


def _generator_repo(root: Path, shared: str) -> Path:
    _add_agent(root, shared)
    _write(
        root,
        "templates/platforms/vscode.yaml",
        (_REPO_ROOT / "templates/platforms/vscode.yaml").read_text(encoding="utf-8"),
    )
    _write(
        root,
        "templates/toolsets.yaml",
        (_REPO_ROOT / "templates/toolsets.yaml").read_text(encoding="utf-8"),
    )
    return root


def _generate(root: Path, *, validate: bool = False) -> int:
    return generate_agents.generate_agents(
        templates_path=root / "templates",
        output_root=root / "src",
        repo_root=root,
        validate=validate,
    )


def test_vscode_output_is_the_same_for_both_layouts(tmp_path: Path) -> None:
    outputs = []
    for name, shared in (("verbatim", _FRONT + _BODY), ("include", _FRONT + _TAG)):
        root = _generator_repo(tmp_path / name, shared)
        assert _generate(root) == 0
        outputs.append((root / "src/vs-code-agents/widget.agent.md").read_bytes())
    assert outputs[0] == outputs[1]
    assert b"name each difference" in outputs[0]


@pytest.mark.parametrize("validate", [False, True])
def test_a_missing_partial_stops_the_generator(tmp_path: Path, validate: bool) -> None:
    root = _generator_repo(tmp_path, _FRONT + "{{> absent}}\n")
    assert _generate(root, validate=validate) == 2
    assert not (root / "src").exists()


# The gates ----------------------------------------------------------------


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@pytest.fixture
def feature_branch(tmp_path: Path) -> Path:
    """A repository with an empty debt baseline on ``main``, on a feature branch."""
    _write(tmp_path, "templates/rules/a.md", "---\nname: a\n---\nAlpha.\n")
    (tmp_path / "templates/skills").mkdir()
    _write(tmp_path, debt.BASELINE_PATH, '{"cardinality": {}, "duplicate_blocks": {}}\n')
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "t")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "base")
    _git(tmp_path, "checkout", "-q", "-b", "feature")
    return tmp_path


def test_a_new_agent_that_includes_its_body_passes_the_debt_ceiling(feature_branch: Path) -> None:
    _add_agent(feature_branch, _FRONT + _TAG)
    assert debt.run(feature_branch, update=False, base_ref="main") == 0


def test_a_new_agent_that_copies_its_body_still_fails_the_debt_ceiling(
    feature_branch: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Control: the ratchet is not weaker. A verbatim copy is new debt."""
    _add_agent(feature_branch, _FRONT + _BODY)
    assert debt.run(feature_branch, update=False, base_ref="main") == 1
    assert f"duplicate block {_PARTIAL}|{_SHARED}" in capsys.readouterr().err


def test_source_parity_compares_the_expanded_body(tmp_path: Path) -> None:
    _write(tmp_path, "pyproject.toml", "[project]\nname='x'\n")
    _add_agent(tmp_path, _FRONT + _TAG)
    assert parity.main(["--repo-root", str(tmp_path)]) == parity.EXIT_OK
    _write(tmp_path, "templates/agents/partials/other.mustache", "\n- Never check a row.\n")
    _write(tmp_path, _SHARED, _FRONT + "{{> other}}\n")
    assert parity.main(["--repo-root", str(tmp_path)]) == parity.EXIT_DIVERGED


def test_source_parity_reports_a_missing_partial_as_a_config_error(tmp_path: Path) -> None:
    _write(tmp_path, "pyproject.toml", "[project]\nname='x'\n")
    _add_agent(tmp_path, _FRONT + "{{> absent}}\n")
    assert parity.main(["--repo-root", str(tmp_path)]) == 2


_POLICY = "".join(
    f"Policy sentence {n} binds every consumer of this capability in full.\n" for n in range(4)
)


def _capability_agent(root: Path, tag: str) -> None:
    _tree(root)
    owner = _block(kind="cross-cutting-rule", owns=["policy"])
    _write(root, "templates/rules/owner.md", f"---\n{owner}\n---\n\n{_POLICY}")
    consumer = _block(kind="reusable-primitive", owns=["widget-cap"], depends_on=["policy"])
    _write(root, "templates/agents/partials/pasted.mustache", _POLICY)
    _write(root, _SHARED, f"---\n{consumer}\n---\n{tag}\n")


def test_owner_policy_pasted_into_an_agent_partial_is_still_found(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _capability_agent(tmp_path, "{{> pasted}}")
    assert graph.validate_capability_graph(tmp_path) is False
    assert f"{_SHARED}: repeats a block of `policy`" in capsys.readouterr().err


def test_a_capability_agent_with_a_missing_partial_is_a_defect(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _capability_agent(tmp_path, "{{> absent}}")
    assert graph.validate_capability_graph(tmp_path) is False
    assert f"{_SHARED}: partials cannot be expanded" in capsys.readouterr().err


# The evals ----------------------------------------------------------------


def test_an_eval_prompt_holds_the_expanded_body(tmp_path: Path) -> None:
    shared = _add_agent(tmp_path, _FRONT + _TAG)
    assert _agent_source.read_agent_source(shared) == _FRONT + _BODY


def test_an_eval_prompt_with_a_missing_partial_stops_the_run(tmp_path: Path) -> None:
    shared = _add_agent(tmp_path, _FRONT + "{{> absent}}\n")
    with pytest.raises(ValueError, match="cannot expand agent source"):
        _agent_source.read_agent_source(shared)


def test_a_verbatim_eval_prompt_needs_no_renderer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The eval docs run these scripts with a plain ``python3``, which has no chevron."""
    monkeypatch.setitem(sys.modules, "agent_templates", None)
    shared = _add_agent(tmp_path, _FRONT + _BODY)
    assert _agent_source.read_agent_source(shared) == _FRONT + _BODY


def test_a_git_ref_read_refuses_a_partial_and_keeps_a_literal_brace() -> None:
    literal = "group: ${{ github.ref }}\n"
    assert _agent_source.require_no_partial(literal, "main:x") == literal
    with pytest.raises(ValueError, match="main:x includes a partial"):
        _agent_source.require_no_partial(_FRONT + _TAG, "main:x")


def _asymmetry_module() -> ModuleType:
    path = _REPO_ROOT / "scripts/eval/eval-reviewer-asymmetry.py"
    spec = importlib.util.spec_from_file_location("eval_reviewer_asymmetry_8117", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_reviewer_asymmetry_expands_the_working_copy_and_refuses_a_ref(
    feature_branch: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = _asymmetry_module()
    monkeypatch.setattr(module, "REPO_ROOT", feature_branch)
    _add_agent(feature_branch, _FRONT + _TAG)
    _git(feature_branch, "add", "-A")
    _git(feature_branch, "commit", "-q", "-m", "agent")
    assert module.load_template(_SHARED, None) == _FRONT + _BODY
    with pytest.raises(RuntimeError, match="includes a partial"):
        module.load_template(_SHARED, "HEAD")
    _write(feature_branch, _SHARED, _FRONT + "{{> absent}}\n")
    with pytest.raises(RuntimeError, match="cannot expand agent source"):
        module.load_template(_SHARED, None)


def test_gap_replay_expands_the_working_copy_and_refuses_a_ref(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(gap_replay, "REPO_ROOT", tmp_path)
    _add_agent(tmp_path, _FRONT + _TAG)
    assert gap_replay.read_prompt_file(_SHARED, None, lambda _: None) == _FRONT + _BODY
    with pytest.raises(gap_replay.core.CorpusError, match="includes a partial"):
        gap_replay.read_prompt_file(_SHARED, "HEAD", lambda _: _FRONT + _TAG)
    with pytest.raises(gap_replay.core.CorpusError, match="cannot read"):
        gap_replay.read_prompt_file(_SHARED, "HEAD", lambda _: None)


# The catalog --------------------------------------------------------------


def test_the_catalog_counts_the_expanded_body(tmp_path: Path) -> None:
    include = catalog.build_entry(_add_agent(tmp_path / "a", _FRONT + _TAG))
    verbatim = catalog.build_entry(_add_agent(tmp_path / "b", _FRONT + _BODY))
    assert include.loc == verbatim.loc == len((_FRONT + _BODY).splitlines())


def test_the_catalog_reports_a_missing_partial(tmp_path: Path) -> None:
    with pytest.raises(catalog.CatalogError, match="cannot read"):
        catalog.build_entry(_add_agent(tmp_path, _FRONT + "{{> absent}}\n"))
