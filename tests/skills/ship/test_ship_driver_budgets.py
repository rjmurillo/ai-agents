"""ADR-127 decision 8 budget tests for the ship driver.

The byte-budget test asserts ADR-127 Amendment 2026-12-12 items 3, 4, and 5.
It imports the thresholds from ``scripts/validation/skill_size.py`` and the
tag scanner and renderer from ``build/scripts/skill_template_grammar.py``, so
it copies no number and no pattern. The call-budget test asserts that the
phase list makes no more script calls than the budget the driver states.

Different than canonical: Amendment item 6 names the grammar module's private
``_PARTIAL_TAG_RE`` and ``_is_standalone``. This test imports the public names
``PARTIAL_TAG_RE`` and ``is_standalone``, which the module binds to the same
objects (``PARTIAL_TAG_RE = _PARTIAL_TAG_RE``), so the scanner is still the
module's own and not a copy. A private import adds SLF001 or PLC2701 findings,
and ``scripts/ci/anti_slop_ratchet.py`` blocks any increase over the merge base.
"""

from __future__ import annotations

import re
import types
from collections import Counter
from importlib.machinery import SourceFileLoader
from pathlib import Path

from scripts.validation import skill_size
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

ROOT = Path(__file__).resolve().parents[3]
# Load the grammar module by file path, so the test adds nothing to sys.path
# that later tests in the same worker could import by accident.
_GRAMMAR_PATH = ROOT / "build" / "scripts" / "skill_template_grammar.py"
_grammar = types.ModuleType("_ship_budget_skill_template_grammar")
_grammar.__file__ = str(_GRAMMAR_PATH)
SourceFileLoader(_grammar.__name__, str(_GRAMMAR_PATH)).exec_module(_grammar)
PARTIAL_TAG_RE = _grammar.PARTIAL_TAG_RE
is_standalone = _grammar.is_standalone
iter_tags = _grammar.iter_tags
render = _grammar.render

TEMPLATES = ROOT / "templates" / "skills"
PARTIALS = TEMPLATES / "partials"
TEMPLATE = TEMPLATES / "ship.SKILL.md.tmpl"
RENDERED = (
    ROOT / "src" / "claude" / "skills" / "ship" / "SKILL.md",
    ROOT / "src" / "copilot-cli" / "skills" / "ship" / "SKILL.md",
)
BUDGET_LINE = re.compile(r"^Call budget: (\d+) script calls for one clean owner pass", re.MULTILINE)
CONTRIBUTOR_LINE = re.compile(r"A clean contributor pass makes (\d+): detect and preflight\.")
LOCATOR_CALL = re.compile(r"ptk_run\.py\" skills/ship/scripts/(ship_\w+\.py) ")
SCRIPTS = ROOT / "src" / "claude" / "skills" / "ship" / "scripts"


def _partial_tags(text: str) -> list[tuple[str, re.Match[str]]]:
    """Return each standalone partial tag in ``text`` as (slug, match)."""
    tags = []
    for match in iter_tags(text):
        partial = PARTIAL_TAG_RE.match(match.group(0))
        if partial and is_standalone(text, match):
            tags.append((partial.group(1), match))
    return tags


def _shared_partials() -> set[str]:
    """Return the partials that at least two skill templates include directly."""
    users: Counter[str] = Counter()
    for template in sorted(TEMPLATES.glob("*.SKILL.md.tmpl")):
        text = template.read_text(encoding="utf-8")
        users.update({slug for slug, _ in _partial_tags(text)})
    return {slug for slug, count in users.items() if count >= 2}


def _skill_owned_bytes(text: str, shared: set[str], scratch: Path) -> int:
    """Measure skill-owned bytes as Amendment 2026-12-12 item 2 defines them.

    ``iter_tags`` reports offsets in escape-protected text. The cut below uses
    them on the raw text, which is the same text only when no ``\\{{`` escape
    is present, so the function refuses a template that holds one.
    """
    verify("\\{{" not in text, "the line cut needs a template with no \\{{ escape")
    cut = []
    for slug, match in _partial_tags(text):
        if slug in shared:
            line_start = text.rfind("\n", 0, match.start()) + 1
            line_end = text.find("\n", match.end())
            cut.append((line_start, len(text) if line_end == -1 else line_end + 1))
    for start, end in reversed(cut):
        text = text[:start] + text[end:]
    owned = scratch / "ship.SKILL.md.tmpl"
    owned.write_text(text, encoding="utf-8", newline="")
    return len(render(owned, PARTIALS).encode("utf-8"))


def _stated_budget(text: str) -> int:
    budgets = BUDGET_LINE.findall(text)
    verify(len(budgets) == 1, f"the driver states {len(budgets)} call budgets")
    return int(budgets[0])


def _phase_calls(text: str) -> int:
    """Count every script call in the driver, not only those under Process."""
    return len(LOCATOR_CALL.findall(text))


def test_skill_owned_bytes_are_within_the_warning_cap(tmp_path):
    text = TEMPLATE.read_text(encoding="utf-8")
    owned = _skill_owned_bytes(text, _shared_partials(), tmp_path)
    verify(owned <= skill_size.SKILL_BYTE_WARNING, f"{owned} > {skill_size.SKILL_BYTE_WARNING}")


def test_shared_partials_do_not_count_but_single_use_partials_do(tmp_path):
    text = TEMPLATE.read_text(encoding="utf-8")
    shared = _shared_partials()
    included = sorted(slug for slug, _ in _partial_tags(text) if slug in shared)
    verify(included, "ship includes no shared partial")
    with_partials = _skill_owned_bytes(text, set(), tmp_path)
    without = _skill_owned_bytes(text, shared, tmp_path)
    verify_equal(with_partials, len(RENDERED[0].read_bytes()))
    verify(without < with_partials, f"{without} >= {with_partials}")
    # Treat one included partial as single-use: it must expand and count again.
    single_use = _skill_owned_bytes(text, shared - {included[0]}, tmp_path)
    verify(without < single_use < with_partials, f"{without}, {single_use}, {with_partials}")


def test_rendered_host_files_are_within_the_target_ceiling():
    for path in RENDERED:
        size = len(path.read_bytes())
        verify(
            size <= skill_size.SKILL_BYTE_TARGET, f"{path}: {size} > {skill_size.SKILL_BYTE_TARGET}"
        )


def test_no_size_exception_no_duplicate_and_no_nested_partial():
    text = TEMPLATE.read_text(encoding="utf-8")
    for path in (TEMPLATE, *RENDERED):
        content = path.read_text(encoding="utf-8")
        verify(not skill_size.has_size_exception(content), str(path))
        frontmatter = content.split("\n---\n", 1)[0]
        verify("size-exception" not in frontmatter, f"{path} declares a size-exception key")
    slugs = [slug for slug, _ in _partial_tags(text)]
    verify(len(slugs) == len(set(slugs)), f"a partial is named twice: {slugs}")
    for slug in slugs:
        partial = (PARTIALS / f"{slug}.mustache").read_text(encoding="utf-8")
        verify(not _partial_tags(partial), f"{slug} includes another partial")


def test_phase_list_stays_within_the_stated_call_budget():
    text = TEMPLATE.read_text(encoding="utf-8")
    calls = _phase_calls(text)
    verify(calls > 0, "no locator call found in the driver")
    verify_equal(calls, _stated_budget(text))


def test_contributor_budget_matches_the_detect_and_preflight_phases():
    text = TEMPLATE.read_text(encoding="utf-8")
    stated = CONTRIBUTOR_LINE.findall(text)
    verify(len(stated) == 1, f"the driver states {len(stated)} contributor budgets")
    first_two = text.split("\n### 1. Detect\n", 1)[1].split("\n### 3. ", 1)[0]
    verify_equal(len(LOCATOR_CALL.findall(first_two)), int(stated[0]))


def test_every_called_script_exists_and_is_granted():
    text = TEMPLATE.read_text(encoding="utf-8")
    grants = next(line for line in text.splitlines() if line.startswith("allowed-tools:"))
    called = set(LOCATOR_CALL.findall(text))
    verify(called, "no script call found")
    for script in called:
        verify((SCRIPTS / script).is_file(), f"{script} does not exist")
        verify(f"skills/ship/scripts/{script}*" in grants, f"{script} has no grant")


def test_substituted_values_are_single_quoted():
    text = TEMPLATE.read_text(encoding="utf-8")
    titles = re.findall(r"--title (.)", text)
    verify(titles, "no --title in the driver")
    verify(set(titles) == {"'"}, f"a --title value opens with {set(titles)}, not a single quote")
    for value in re.findall(r"--body-file (\S+)", text):
        verify(value.startswith("'"), f"--body-file {value} is not single-quoted")
    verify("`'\\''` in bash" in text, "the driver states no bash rule for a quote in a value")


def test_call_budget_check_fails_when_a_phase_adds_a_call():
    text = TEMPLATE.read_text(encoding="utf-8")
    block = re.search(r"```bash\n\( for d in .*?\n```\n", text, re.DOTALL)
    verify(block is not None, "no locator block in the template")
    extra = text.replace("### 6. Report", block.group(0) + "\n### 6. Report", 1)
    verify(_phase_calls(extra) > _stated_budget(extra), "an extra call must exceed the budget")
