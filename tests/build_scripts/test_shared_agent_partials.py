"""A shared agent source can include the partials its templates render (issue #8117).

A new agent used to need its body twice: once in a partial for the Claude and Copilot
templates, and once in ``<stem>.shared.md`` for VS Code. The structural debt ratchet
counted the pair as new debt, and a branch cannot raise that ceiling. These tests
follow a new agent through each reader of the shared source.
"""

import sys
from pathlib import Path

import pytest

from tests.validation.test_nl_structural_debt_base_ref import repo

_ROOT = Path(__file__).resolve().parents[2]
_SAVED_PATH = list(sys.path)
sys.path[:0] = [str(_ROOT / d) for d in ("scripts/validation", "build/scripts", "build")]
try:
    import check_agent_source_parity as parity
    import check_capability_graph as graph
    import check_nl_structural_debt as debt
    import generate_agents
    import skill_template_grammar as grammar
finally:
    sys.path[:] = _SAVED_PATH


__all__ = ["repo"]

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_ERROR = 2
FRONT = (
    "---\n"
    "role: support\n"
    "description: Compares ledger rows.\n"
    "argument-hint: Name the rows\n"
    "tools_vscode:\n  - read\n"
    "tools_copilot:\n  - read\n"
    "---\n"
)
BODY = "\n# Widget Agent\n\n## Checks\n\n" + "".join(
    f"- Compare ledger row number {n} with its source and name each difference.\n" for n in range(8)
)
TAG = "{{> widget-body}}\n"
SHARED = "templates/agents/widget.shared.md"
PARTIAL = "templates/agents/partials/widget-body.mustache"
POLICY = "".join(
    f"Policy sentence {n} binds every consumer of this capability in full.\n" for n in range(4)
)


def expect(observed: str | int | list[Path], expected: str | int | list[Path]) -> None:
    if observed != expected:
        pytest.fail(f"expected {expected!r}, got {observed!r}")


def expect_in(needle: str, text: str) -> None:
    if needle not in text:
        pytest.fail(f"{needle!r} is not in {text!r}")


def write(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def add_agent(root: Path, shared: str) -> Path:
    """Add the three sources of one agent whose body lives in a partial.

    Returns:
        The path of the shared source.
    """
    write(root, PARTIAL, BODY)
    write(root, "templates/agents/widget.copilot.md.tmpl", FRONT + TAG)
    write(
        root,
        "templates/agents/widget.claude.md.tmpl",
        "---\nname: widget\ndescription: Compares ledger rows.\nmetadata:\n  role: support\n"
        "argument-hint: Name the rows\ntools:\n  - Read\n---\n" + TAG,
    )
    return write(root, SHARED, shared)


@pytest.mark.parametrize(
    ("shared", "expected"),
    [
        (FRONT + TAG, FRONT + BODY),
        (FRONT + BODY, FRONT + BODY),
        (FRONT + "\ngroup: ${{ github.ref }}\n", FRONT + "\ngroup: ${{ github.ref }}\n"),
    ],
    ids=["include", "verbatim", "literal-brace"],
)
def test_reader_returns_the_text_the_agent_ships(
    tmp_path: Path, shared: str, expected: str
) -> None:
    expect(grammar.read_shared_source(add_agent(tmp_path, shared)), expected)


@pytest.mark.parametrize(
    ("shared", "error"),
    [
        (FRONT + "{{> absent}}\n", grammar.MissingPartialError),
        (FRONT + "See {{> widget-body}} here.\n", grammar.TemplateGrammarError),
        (FRONT + "{{> Bad_Slug}}\n", grammar.TemplateGrammarError),
        (FRONT + "{{ > widget-body}}\n", grammar.TemplateGrammarError),
        ("---\nrole: support\n" + TAG, grammar.TemplateGrammarError),
        ("---\n" + TAG + "role: support\n---\nBody.\n", grammar.TemplateGrammarError),
        (TAG, grammar.TemplateGrammarError),
    ],
    ids=["missing", "inline", "bad-slug", "spaced", "no-fence", "in-frontmatter", "no-frontmatter"],
)
def test_reader_refuses_a_bad_include(tmp_path: Path, shared: str, error: type[Exception]) -> None:
    with pytest.raises(error):
        grammar.read_shared_source(add_agent(tmp_path, shared))


def generator_args(root: Path, shared: str) -> list[str]:
    add_agent(root, shared)
    for rel in ("templates/platforms/vscode.yaml", "templates/toolsets.yaml"):
        write(root, rel, (REPO_ROOT / rel).read_text(encoding="utf-8"))
    return ["--templates-path", str(root / "templates"), "--output-root", str(root / "src")]


def test_vscode_output_is_the_same_for_both_layouts(tmp_path: Path) -> None:
    """``build_all.py`` passes a Copilot source that hides the shared body; this does not."""
    outputs = []
    for name, shared in (("verbatim", FRONT + BODY), ("include", FRONT + TAG)):
        root = tmp_path / name
        expect(generate_agents.main(generator_args(root, shared)), 0)
        output = root / "src/vs-code-agents/widget.agent.md"
        outputs.append(output.read_text(encoding="utf-8"))
    expect(outputs[1], outputs[0])
    expect_in("name each difference", outputs[1])


@pytest.mark.parametrize("extra", [[], ["--validate"]], ids=["write", "validate"])
def test_a_missing_partial_stops_the_generator(tmp_path: Path, extra: list[str]) -> None:
    args = generator_args(tmp_path, FRONT + "{{> absent}}\n")
    expect(generate_agents.main([*args, *extra]), CONFIG_ERROR)
    expect(list(tmp_path.glob("src/**/*.md")), [])


def test_an_undecodable_partial_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = generator_args(tmp_path, FRONT + TAG)
    (tmp_path / PARTIAL).write_bytes(b"\xff\n")
    expect(generate_agents.main(args), CONFIG_ERROR)
    expect_in("widget.shared.md", capsys.readouterr().err)
    write(tmp_path, "pyproject.toml", "[project]\nname='x'\n")
    expect(parity.main(["--repo-root", str(tmp_path)]), CONFIG_ERROR)
    expect_in("cannot read", capsys.readouterr().err)


def test_an_undecodable_partial_is_a_capability_finding(repo: Path) -> None:
    add_agent(repo, FRONT + TAG)
    (repo / PARTIAL).write_bytes(b"\xff\n")
    write(repo, "templates/rules/owner.md", "---\nname: owner\n---\nBody.\n")
    write(repo, "templates/skills/other.SKILL.md.tmpl", "---\nname: other\n---\nBody.\n")
    _nodes, defects = graph.collect_nodes(repo)
    expect_in(f"{SHARED}: partials cannot be expanded", "\n".join(defects))


def test_a_new_agent_that_includes_its_body_passes_the_debt_ceiling(repo: Path) -> None:
    add_agent(repo, FRONT + TAG)
    expect(debt.run(repo, update=False, base_ref="main"), 0)


def test_a_new_agent_that_copies_its_body_still_fails_the_debt_ceiling(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Control: the ratchet is not weaker. A verbatim copy is new debt."""
    add_agent(repo, FRONT + BODY)
    expect(debt.run(repo, update=False, base_ref="main"), 1)
    expect_in(f"duplicate block {PARTIAL}|{SHARED}", capsys.readouterr().err)


@pytest.mark.parametrize(
    ("shared", "code"),
    [
        (FRONT + TAG, parity.EXIT_OK),
        (FRONT + "{{> other}}\n", parity.EXIT_DIVERGED),
        (FRONT + "{{ > widget-body}}\n", CONFIG_ERROR),
        ("---\n" + TAG + FRONT[4:] + BODY, CONFIG_ERROR),
        (FRONT + "{{> absent}}\n", CONFIG_ERROR),
    ],
    ids=["same", "diverged", "spaced", "in-frontmatter", "missing"],
)
def test_source_parity_compares_the_expanded_body(tmp_path: Path, shared: str, code: int) -> None:
    write(tmp_path, "pyproject.toml", "[project]\nname='x'\n")
    write(tmp_path, "templates/agents/partials/other.mustache", "\n- Never check a row.\n")
    add_agent(tmp_path, shared)
    expect(parity.main(["--repo-root", str(tmp_path)]), code)


@pytest.mark.parametrize(
    ("tag", "finding"),
    [
        ("{{> pasted}}", "repeats a block of `policy`"),
        ("{{> absent}}", "partials cannot be expanded"),
    ],
)
def test_capability_gate_compares_the_expanded_body(
    repo: Path, capsys: pytest.CaptureFixture[str], tag: str, finding: str
) -> None:
    capability = "metadata:\n  capability:\n    status: active\n"
    write(
        repo,
        "templates/rules/owner.md",
        f"---\n{capability}    kind: cross-cutting-rule\n    owns: [policy]\n---\n\n{POLICY}",
    )
    write(repo, "templates/agents/partials/pasted.mustache", POLICY)
    write(repo, "templates/skills/other.SKILL.md.tmpl", "---\nname: other\n---\nBody.\n")
    write(
        repo,
        SHARED,
        f"---\n{capability}    kind: reusable-primitive\n    owns: [widget-cap]\n"
        f"    depends-on: [policy]\n---\n{tag}\n",
    )
    if graph.validate_capability_graph(repo):
        pytest.fail("the gate passed")
    expect_in(f"{SHARED}: {finding}", capsys.readouterr().err)
