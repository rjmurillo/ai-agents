"""ADR-127 decision 8 tests for the pipeline-validator driver text.

The byte thresholds come from ``scripts/validation/skill_size.py`` and the tag
scanner from ``build/scripts/skill_template_grammar.py``, so this file copies
neither.
"""

from __future__ import annotations

import re
import types
from collections import Counter
from importlib.machinery import SourceFileLoader
from pathlib import Path

import detect_pipeline_context
import push_fix
import pytest
import run_pipeline
import update_pr_description
from _pv_support import REPO_ROOT, SCRIPTS, SKILL

from scripts.validation import skill_size

_GRAMMAR = REPO_ROOT / "build" / "scripts" / "skill_template_grammar.py"
grammar = types.ModuleType("_pv_skill_template_grammar")
grammar.__file__ = str(_GRAMMAR)
SourceFileLoader(grammar.__name__, str(_GRAMMAR)).exec_module(grammar)

TEMPLATES = REPO_ROOT / "templates" / "skills"
TEMPLATE = TEMPLATES / "pipeline-validator.SKILL.md.tmpl"
TEXT = TEMPLATE.read_text(encoding="utf-8")
STOPS = (SKILL / "references" / "stops.md").read_text(encoding="utf-8")
RENDERED = sorted(
    path
    for path in (REPO_ROOT / "src").glob("**/skills/pipeline-validator/SKILL.md")
    if path.is_file()
)
MODULES = (detect_pipeline_context, run_pipeline, push_fix, update_pr_description)
DECLARED = {reason for module in MODULES for reason in module.REASONS}
CALL_RE = re.compile(r'ptk_run\.py" skills/pipeline-validator/scripts/(\w+\.py) ([^;]*); fi')
ROW_RE = re.compile(
    r"^\| (`[a-z`, -]+`) \| \[([a-z-]+)\]\(references/stops\.md#([a-z-]+)\) \|$", re.M
)


def _partials(text: str) -> list[tuple[str, re.Match[str]]]:
    tags = []
    for match in grammar.iter_tags(text):
        partial = grammar.PARTIAL_TAG_RE.match(match.group(0))
        if partial and grammar.is_standalone(text, match):
            tags.append((partial.group(1), match))
    return tags


def _rows() -> dict[str, str]:
    """Return each reason in the STOP table with its anchor."""
    table = TEXT.split("\n## STOP table\n", 1)[1].split("\n## ", 1)[0]
    rows: dict[str, str] = {}
    for reasons, label, anchor in ROW_RE.findall(table):
        assert label == anchor
        for reason in re.findall(r"`([a-z-]+)`", reasons):
            assert reason not in rows, f"{reason} has two rows"
            rows[reason] = anchor
    assert len(ROW_RE.findall(table)) == table.count("\n| `"), "a row does not parse"
    return rows


def _sections() -> dict[str, str]:
    parts = re.split(r"^## (.+)$", STOPS, flags=re.M)
    return {
        title.lower().replace(" ", "-"): body
        for title, body in zip(parts[1::2], parts[2::2], strict=True)
    }


def test_every_declared_reason_has_one_row_and_no_row_is_unused() -> None:
    assert set(_rows()) == DECLARED


def test_each_row_points_at_the_section_that_names_the_reason() -> None:
    sections = _sections()
    rows = _rows()
    assert set(rows.values()) == set(sections)
    for reason, anchor in rows.items():
        named = re.findall(r"`([a-z-]+)`", sections[anchor].strip().split("\n", 1)[0])
        assert reason in named, f"{anchor} does not name {reason}"


def test_every_reason_is_raised_by_the_script_that_declares_it() -> None:
    shared = "".join((SCRIPTS / f"{n}.py").read_text(encoding="utf-8") for n in ("_pv_ado",))
    for module in MODULES:
        source = shared + Path(str(module.__file__)).read_text(encoding="utf-8")
        for reason in module.REASONS:
            assert len(re.findall(rf'"{reason}"', source)) >= 2, f"{module.SCRIPT}: {reason}"


def test_every_next_act_is_in_the_driver() -> None:
    acts = {
        act
        for module in MODULES
        for act in re.findall(
            r'\.next\("([a-z-]+)"\)', Path(str(module.__file__)).read_text(encoding="utf-8")
        )
    }
    missing = [act for act in acts if f"NEXT: {act}" not in TEXT]
    # `NEXT: report` leads to the report phase, which follows it.
    assert missing in ([], ["report"])


def test_each_called_script_exists_and_is_granted_by_path() -> None:
    grants = next(line for line in TEXT.splitlines() if line.startswith("allowed-tools:"))
    called = {script for script, _ in CALL_RE.findall(TEXT)}
    assert called == {module.SCRIPT for module in MODULES}
    for script in called:
        assert (SCRIPTS / script).is_file()
        assert f"ptk_run.py skills/pipeline-validator/scripts/{script}*)" in grants
    assert "Bash(*" not in grants and "scripts/*" not in grants
    assert "git push" not in grants and "az " not in grants


@pytest.mark.parametrize("module", MODULES, ids=lambda module: module.SCRIPT)
def test_the_driver_call_parses(module: types.ModuleType) -> None:
    """The arguments the driver shows are arguments the script accepts."""
    import shlex

    import _pv_ado as ado

    (args,) = [a for script, a in CALL_RE.findall(TEXT) if module.SCRIPT == script]
    argv = shlex.split(re.sub(r"<(?:id|PR_ID|RUN_ID)>", "7", args))
    parser = module.build_parser() if hasattr(module, "build_parser") else ado.Parser("x")
    assert parser.parse_args(argv).output_format == "human"


def test_the_call_budget_matches_the_phases() -> None:
    (stated,) = re.findall(r"^Call budget: (\d+) script calls for one clean pass", TEXT, re.M)
    calls = Counter(script for script, _ in CALL_RE.findall(TEXT))
    assert set(calls.values()) == {1}
    # A clean pass runs one call for each of the three pipelines and pushes nothing.
    assert int(stated) == 1 + len(detect_pipeline_context.PIPELINE_TYPES) + 1


def test_skill_owned_bytes_and_rendered_sizes(tmp_path: Path) -> None:
    users: Counter[str] = Counter()
    for template in TEMPLATES.glob("*.SKILL.md.tmpl"):
        users.update({slug for slug, _ in _partials(template.read_text(encoding="utf-8"))})
    slugs = [slug for slug, _ in _partials(TEXT)]
    assert len(slugs) == len(set(slugs)) and all(users[slug] >= 2 for slug in slugs)
    owned = TEXT
    for slug in slugs:
        partial = (TEMPLATES / "partials" / f"{slug}.mustache").read_text(encoding="utf-8")
        assert not _partials(partial)
        owned = owned.replace("{{> " + slug + "}}\n", "")
    source = tmp_path / TEMPLATE.name
    source.write_text(owned, encoding="utf-8")
    size = len(grammar.render(source, TEMPLATES / "partials").encode("utf-8"))
    assert size <= skill_size.SKILL_BYTE_WARNING
    assert len(RENDERED) >= 6
    for path in RENDERED:
        assert path.stat().st_size <= skill_size.SKILL_BYTE_TARGET, path
        assert not skill_size.has_size_exception(path.read_text(encoding="utf-8"))


def test_the_catalog_holds_each_pattern_the_driver_names() -> None:
    """Commit 89a1a17aef cut six headings out of the catalog and no test failed."""
    catalog = (SKILL / "references" / "error-patterns.md").read_text(encoding="utf-8")
    parts = re.split(r"^### (\d+)\. .+$", catalog, flags=re.M)
    sections = dict(zip(map(int, parts[1::2]), parts[2::2], strict=True))
    numbered = [int(n) for n in re.findall(r"^\| .+ \| (\d+) \| ", TEXT, re.M)]
    assert numbered == sorted(sections) == list(range(1, 13))
    for number, body in sections.items():
        assert "**Match:**" in body, f"pattern {number} has no match rule"
        assert "**Action" in body or "| Fix |" in body, f"pattern {number} has no action"
    tree = catalog.split("## Diagnosis Decision Tree", 1)[1]
    assert [int(n) for n in re.findall(r"Pattern (\d+):", tree)] == list(range(1, 13))
    assert not re.search(r"^2\. ", re.sub(r"^1\. (?:.*\n)+?(?=\n)", "", catalog, flags=re.M), re.M)


def test_a_pushed_fix_restarts_at_the_first_pipeline() -> None:
    """A pass counts only on HEAD, so the driver may not resume behind the fixed pipeline."""
    after = TEXT.split("On `NEXT: rerun-pipeline`", 1)[1].split("\n### ", 1)[0]
    assert "start at `PIPELINE_PR` again" in after
    assert "only when that pipeline failed" in after
    assert "`PIPELINE_PR`" in _sections()["not-passed-on-head"]
