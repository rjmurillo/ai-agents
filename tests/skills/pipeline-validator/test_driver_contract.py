#!/usr/bin/env python3
"""ADR-127 decision 8 tests for the pipeline-validator driver text.

The byte thresholds come from ``scripts/validation/skill_size.py`` and the tag
scanner from ``build/scripts/skill_template_grammar.py``, so this file copies
neither.
"""

from __future__ import annotations

import re
import shlex
import types
from collections import Counter
from importlib.machinery import SourceFileLoader
from pathlib import Path

import detect_pipeline_context
import push_fix
import pytest
import run_pipeline
import update_pr_description
from pv_support import REPO_ROOT, SCRIPTS, SKILL, expect_in, parser_of

from scripts.validation import skill_size
from tests.lib.expectations import expect, expect_equal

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
HOST_COPIES = 6  # one rendered SKILL.md for each host pack
DECLARED = {reason for module in MODULES for reason in module.REASONS}
CALL_RE = re.compile(r'ptk_run\.py" skills/pipeline-validator/scripts/(\w+\.py) ([^;]*); fi')
ROW_RE = re.compile(
    r"^\| (`[a-z`, -]+`) \| \[([a-z-]+)\]\(references/stops\.md#([a-z-]+)\) \|$", re.MULTILINE
)


def _partials(text: str) -> list[tuple[str, re.Match[str]]]:
    tags = []
    for match in grammar.iter_tags(text):
        partial = grammar.PARTIAL_TAG_RE.match(match.group(0))
        if partial and grammar.is_standalone(text, match):
            tags.append((partial.group(1), match))
    return tags


def _rows() -> dict[str, str]:
    """Read the STOP table.

    Returns:
        The anchor of each reason.
    """
    table = TEXT.split("\n## STOP table\n", 1)[1].split("\n## ", 1)[0]
    rows: dict[str, str] = {}
    for reasons, label, anchor in ROW_RE.findall(table):
        expect_equal(label, anchor)
        for reason in re.findall(r"`([a-z-]+)`", reasons):
            expect(reason not in rows, f"{reason} has two rows")
            rows[reason] = anchor
    expect_equal(len(ROW_RE.findall(table)), table.count("\n| `"))
    return rows


def _sections() -> dict[str, str]:
    parts = re.split(r"^## (.+)$", STOPS, flags=re.MULTILINE)
    return {
        title.lower().replace(" ", "-"): body
        for title, body in zip(parts[1::2], parts[2::2], strict=True)
    }


def test_every_declared_reason_has_one_row_and_no_row_is_unused() -> None:
    expect_equal(set(_rows()), DECLARED)


def test_each_row_points_at_the_section_that_names_the_reason() -> None:
    sections = _sections()
    rows = _rows()
    expect_equal(set(rows.values()), set(sections))
    for reason, anchor in rows.items():
        named = re.findall(r"`([a-z-]+)`", sections[anchor].strip().split("\n", 1)[0])
        expect(reason in named, f"{anchor} does not name {reason}")


def test_every_reason_is_raised_by_the_script_that_declares_it() -> None:
    shared = (SCRIPTS / "pv_ado.py").read_text(encoding="utf-8")
    for module in MODULES:
        source = shared + Path(str(module.__file__)).read_text(encoding="utf-8")
        for reason in module.REASONS:
            # Once in REASONS and at least once where the script raises it.
            named = source.count(f'"{reason}"')
            expect(named > 1, f"{module.SCRIPT} never raises {reason}")


def test_every_next_act_is_in_the_driver() -> None:
    acts = {
        act
        for module in MODULES
        for act in re.findall(
            r'\.next\("([a-z-]+)"\)', Path(str(module.__file__)).read_text(encoding="utf-8")
        )
    }
    # `NEXT: report` leads to the report phase, which follows it.
    missing = [act for act in acts - {"report"} if f"NEXT: {act}" not in TEXT]
    expect_equal(missing, [])


def test_each_called_script_exists_and_is_granted_by_path() -> None:
    grants = next(line for line in TEXT.splitlines() if line.startswith("allowed-tools:"))
    called = {script for script, _ in CALL_RE.findall(TEXT)}
    expect_equal(called, {module.SCRIPT for module in MODULES})
    prefix = "python3:-I */lib/ptk_run.py skills/pipeline-validator/scripts/"
    granted = sorted(re.findall(r"Bash\(([^)]*)\)", grants))
    reads = ["git diff:*", "git log:*", "git status:*"]
    expect_equal(granted, sorted([*reads, *(f"{prefix}{script}*" for script in called)]))
    for script in called:
        expect((SCRIPTS / script).is_file(), f"{script} is missing")
        expect(
            f"ptk_run.py skills/pipeline-validator/scripts/{script}*)" in grants,
            f"no grant for {script}",
        )
    expect("Bash(*" not in grants, "Bash(* must not appear")
    expect("scripts/*" not in grants, "scripts/* must not appear")
    expect("git push" not in grants, "git push must not appear")
    expect("az " not in grants, "az  must not appear")
    # The logs it reads are untrusted, so the host keeps its own rule for file edits.
    expect("Edit" not in grants, "Edit must not appear")
    expect("Write" not in grants, "Write must not appear")


@pytest.mark.parametrize("module", MODULES, ids=lambda module: module.SCRIPT)
def test_the_driver_call_parses(module: types.ModuleType) -> None:
    """The arguments the driver shows are arguments the script accepts."""
    args = dict(CALL_RE.findall(TEXT))[module.SCRIPT]
    argv = shlex.split(re.sub(r"<(?:id|PR_ID|RUN_ID)>", "7", args))
    expect_equal(parser_of(module).parse_args(argv).output_format, "human")


def test_the_call_budget_matches_the_phases() -> None:
    (stated,) = re.findall(
        r"^Call budget: (\d+) script calls for one clean pass", TEXT, re.MULTILINE
    )
    calls = Counter(script for script, _ in CALL_RE.findall(TEXT))
    expect_equal(set(calls.values()), {1})
    # A clean pass runs one call for each of the three pipelines and pushes nothing.
    expect_equal(int(stated), 1 + len(detect_pipeline_context.PIPELINE_TYPES) + 1)


def test_skill_owned_bytes_and_rendered_sizes(tmp_path: Path) -> None:
    users: Counter[str] = Counter()
    for template in TEMPLATES.glob("*.SKILL.md.tmpl"):
        users.update({slug for slug, _ in _partials(template.read_text(encoding="utf-8"))})
    slugs = [slug for slug, _ in _partials(TEXT)]
    expect_equal(len(slugs), len(set(slugs)))
    expect_equal([slug for slug in slugs if users[slug] == 1], [])
    owned = TEXT
    for slug in slugs:
        partial = (TEMPLATES / "partials" / f"{slug}.mustache").read_text(encoding="utf-8")
        expect(not _partials(partial), f"{slug} nests a partial")
        owned = owned.replace("{{> " + slug + "}}\n", "")
    source = tmp_path / TEMPLATE.name
    source.write_text(owned, encoding="utf-8")
    size = len(grammar.render(source, TEMPLATES / "partials").encode("utf-8"))
    expect(size <= skill_size.SKILL_BYTE_WARNING, f"the skill owns {size} bytes")
    expect_equal(len(RENDERED), HOST_COPIES)
    for path in RENDERED:
        expect(path.stat().st_size <= skill_size.SKILL_BYTE_TARGET, f"{path} is too large")
        expect(
            not skill_size.has_size_exception(path.read_text(encoding="utf-8")),
            f"{path} claims a size exception",
        )


def test_the_catalog_holds_each_pattern_the_driver_names() -> None:
    """Commit 89a1a17aef cut six headings out of the catalog and no test failed."""
    catalog = (SKILL / "references" / "error-patterns.md").read_text(encoding="utf-8")
    parts = re.split(r"^### (\d+)\. .+$", catalog, flags=re.MULTILINE)
    sections = dict(zip(map(int, parts[1::2]), parts[2::2], strict=True))
    numbered = [int(n) for n in re.findall(r"^\| .+ \| (\d+) \| ", TEXT, re.MULTILINE)]
    expect_equal(numbered, sorted(sections))
    expect_equal(sorted(sections), list(range(1, 13)))
    for number, body in sections.items():
        expect("**Match:**" in body, f"pattern {number} has no match rule")
        expect("**Action" in body or "| Fix |" in body, f"pattern {number} has no action")
    tree = catalog.split("## Diagnosis Decision Tree", 1)[1]
    expect_equal([int(n) for n in re.findall(r"Pattern (\d+):", tree)], list(range(1, 13)))
    expect(
        not re.search(
            r"^2\. ",
            re.sub(r"^1\. (?:.*\n)+?(?=\n)", "", catalog, flags=re.MULTILINE),
            re.MULTILINE,
        ),
        "a numbered list outside the headings starts at 2",
    )


def test_a_pushed_fix_restarts_at_the_first_pipeline() -> None:
    """A pass counts only on HEAD, so the driver may not resume behind the fixed pipeline."""
    after = TEXT.split("On `NEXT: rerun-pipeline`", 1)[1].split("\n### ", 1)[0]
    expect_in("start at `PIPELINE_PR` again", after)
    expect_in("only when that pipeline failed", after)
    expect_in("`PIPELINE_PR`", _sections()["not-passed-on-head"])
    expect_in("`HEAD` moved: no earlier pass counts", _sections()["wrong-run"])


def test_a_host_without_a_plugin_root_is_told_how_to_run_the_scripts() -> None:
    (line,) = [row for row in TEXT.splitlines() if "starts with `ptk_run:`" in row]
    expect_in("python3 -I '<path of the script there>'", line)


def test_the_prose_states_the_retry_limit_of_the_script() -> None:
    retries = run_pipeline.MAX_ATTEMPTS - 1
    expect_in(
        f"{retries} retries at most, so attempt {run_pipeline.MAX_ATTEMPTS} is the last", TEXT
    )
    expect_in(f"The first run and {retries} retries", STOPS)
