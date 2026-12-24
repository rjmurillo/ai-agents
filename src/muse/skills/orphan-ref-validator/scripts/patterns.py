#!/usr/bin/env python3
"""Reference patterns + line-level extractors for orphan-ref-validator.

Owns the regex constants and the line-by-line extractors. Each extractor
honors the line-scope `<!-- orphan-ref-ignore -->` directive.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

SKILL_REF_RE = re.compile(r"`([a-z][a-z0-9]*(?:-[a-z0-9]+)+)`")
# Single-token (no-hyphen) backticked skill names. SKILL_REF_RE requires at
# least one ``-<group>``, so backticked single-word skills (``incoherence``,
# ``workflow``, ``memory``, ``reflect``, ``analyze``, ``session``) never match
# it, and deleting such a skill yields zero orphan-ref findings even when prose
# still references it (issue #2679; observed retiring `incoherence`, #2662).
# This regex casts the wide net of every backticked lowercase word; the scanner
# narrows that to genuine skill references by intersecting against the live
# ``.claude/skills/`` catalog and the curated ``KNOWN_SINGLE_WORD_SKILLS`` set
# (see ``_check_skill_refs`` in scan.py). The regex alone MUST NOT be treated as
# a skill-reference oracle: most single backticked words are prose, not skills.
SINGLE_WORD_SKILL_REF_RE = re.compile(r"`([a-z][a-z0-9]*)`")
# Backticked repo-relative script references under the standard prefixes.
# PR2 (issue #1994) broadens the suffix from ``.py`` only to ``.py`` or
# ``.ps1``: PowerShell helpers under these prefixes are referenced in specs
# (e.g. backticked `scripts/Validate-SessionEnd.ps1`) and went undetected.
# Issue #3456 adds ``tests/`` so deleted test helpers referenced from specs
# fail the same script_path check instead of passing invisibly.
SCRIPT_REF_RE = re.compile(
    r"`(?<![\w/])((?:build/scripts|scripts/validation|scripts|tests)/[a-zA-Z0-9_/-]+\.(?:py|ps1))(?!\w)`",
    re.IGNORECASE,
)
# Skill-script references under .claude/skills/ or the copilot mirror, in
# either backticked or bare `python3 .../foo.py` command form. The bare form is
# intentional: issue #1987's failure was an unbackticked invocation of
# .claude/skills/github/scripts/pr/get_unresolved_threads.py (the real script is
# get_unresolved_review_threads.py). SCRIPT_REF_RE requires backticks and only
# the build/scripts|scripts/validation|scripts prefixes, so it misses this
# class. Existence is checked against the working tree; valid refs never flag.
SKILL_SCRIPT_REF_RE = re.compile(
    r"(?<![\w/])(?:\.claude|src/copilot-cli)/skills/[a-zA-Z0-9_-]+"
    r"/(?:scripts|tests)/[a-zA-Z0-9_/-]+\.py(?!\w)",
    re.IGNORECASE,
)
# Repo-local rule and instruction mirror paths can appear as Markdown links,
# backticked refs, JSON/YAML/frontmatter values, bare fenced-code paths, or
# Python string literals. Split into two Kinds (rule_path, instruction_path)
# so a finding names which canonical generated-rule surface is stale
# (issue #3556).
RULE_REF_RE = re.compile(
    r"(?<![\w/])(\.claude/rules/[a-zA-Z0-9_.-]+\.md)(?!\w)",
    re.IGNORECASE,
)
INSTRUCTION_REF_RE = re.compile(
    r"(?<![\w/])((?:\.github|src/copilot-cli)/instructions/"
    r"[a-zA-Z0-9_.-]+\.instructions\.md)(?!\w)",
    re.IGNORECASE,
)
MARKDOWN_LINK_TARGET_RE = re.compile(r"\[[^\]]+\]\(([^)\s]+)\)")
# Citations of a surface ADR-064 retired (the slash-command directory). A
# command file can no longer exist there, and ``check_commands_retired.py``
# only checks the disk, so prose that still cites a path under it went
# unseen (issue #5947). The prefix is assembled from two literals so this
# module does not cite the retired surface in its own source. Matches the
# directory itself and any path under it; the lookbehind skips longer paths
# such as ``src/x/...``.
RETIRED_SURFACE_RE = re.compile(
    r"(?<![\w/])(\.claude" + r"/commands(?:/[A-Za-z0-9_.*<>{}/-]*)?)",
    re.IGNORECASE,
)
# Repo-relative roots of live guidance, where a retired-surface citation is
# stale: skills, rules, and instruction mirrors under any plugin or host tree.
# Dated records (specs, ADRs, tests) are outside it by design.
LIVE_GUIDANCE_RE = re.compile(
    r"^(?:\.claude|\.github|src/claude|src/copilot-cli)/(?:skills|rules|instructions)/"
)
# A line that records the retirement is history, not a live citation: the
# ``Migrated from <old path> under ADR-064`` note carried by the converted
# lifecycle skills, and any prose that names ADR-064 as the reason the path is
# gone. Such a line is the only place the old path may still appear.
RETIREMENT_HISTORY_RE = re.compile(r"\bMigrated from\b|\bADR-064\b", re.IGNORECASE)

IGNORE_DIRECTIVE_RE = re.compile(r"<!--\s*orphan-ref-ignore\s*-->")
# Prose that explicitly types a token as a skill ("the `foo` skill", "skill
# `foo`", ``skill=`foo` ``). Such a reference asserts the token lives at
# .claude/skills/, so it must resolve against the skill catalog alone: an
# agent or memory of the same name does not make the claim true. REQ-009 AC-2
# requires the finding in that case. Bare mentions carry no type claim and may
# legally name a sibling artifact (see counts.py).
#
# The "skill `x`" arm stops short of a following field noun. In "the rule or
# skill `description` field", `description` is a noun adjunct naming a part of
# a skill, not the skill's name; the sentence is about every skill's
# description, not about a skill called description. Reading it as a type
# claim produced findings whose only offered remedies (rename, restore,
# delete) all damage correct prose (issue #3727).
#
# Singular "skill" only. The plural reads as ordinary proficiency prose
# ("improve your `bash` skills") far more often than as a catalog reference,
# and a false positive here turns the /build gate red on a sentence that names
# no artifact at all. Bare-token resolution still covers plural list prose
# ("the `a`, `b`, and `c` skills") because each token is checked on its own.
SKILL_TYPED_REF_RE = re.compile(
    r"`(?P<after>[a-z][a-z0-9-]*)`\s+(?:is\s+(?:a|an|the)\s+)?skill\b"
    r"|\bskill\s+`(?P<before>[a-z][a-z0-9-]*)`(?!\s+(?:field|fields|mechanism|key|keys|value|values|section|property|attribute|column|header|entry|label|block|name|names|file|files|directory|directories)\b)"
    r"|\bskill\s*[=:]\s*[\"'`](?P<kv>[a-z][a-z0-9-]*)",
    re.IGNORECASE,
)
FILE_IGNORE_DIRECTIVE_RE = re.compile(r"<!--\s*orphan-ref-ignore-file\s*-->")
EXAMPLE_PLACEHOLDER_RE = re.compile(
    r"(^\s*(?:[-*]\s*)?(?:example:|e\.g\.|for example\b))"
    r"|((?:for example\b).*(?:was not created|does not exist|not present))",
    re.IGNORECASE,
)

# A prose line that labels the fenced block after it as citations. The rule
# templates carry "Treat them as citations, not local paths or commands to
# run:" above a list of historical evidence. Those entries name files that
# were deleted on purpose, so reading them as live path claims produces a
# finding whose only remedies (restore the file, drop the evidence) both
# damage the record (issue #5872). The label must sit on the last non-blank
# line before the opening fence, so an unrelated fence never qualifies.
CITATION_LABEL_RE = re.compile(
    r"\bcitations?\b[^.\n]*,\s*not\s+(?:local\s+)?paths?\b", re.IGNORECASE
)
BLOCKQUOTE_RE = re.compile(r"^\s*(?:>\s*)+")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")


def citation_block_lines(text: str) -> frozenset[int]:
    """Return line numbers inside fenced blocks labeled as citations."""
    marked: set[int] = set()
    previous = ""
    fence = ""
    in_citation = False
    for lineno, line in enumerate(text.splitlines(), start=1):
        match = FENCE_RE.match(line)
        if fence:
            if match and match.group(1)[0] == fence[0] and len(match.group(1)) >= len(fence):
                fence = ""
                in_citation = False
            elif in_citation:
                marked.add(lineno)
            continue
        if match:
            fence = match.group(1)
            in_citation = bool(CITATION_LABEL_RE.search(previous))
            previous = ""
            continue
        if line.strip():
            previous = line
    return frozenset(marked)


def _scannable_lines(text: str) -> Iterable[tuple[int, str]]:
    """Yield ``(lineno, line)`` except lines inside a labeled citation block."""
    skipped = citation_block_lines(text)
    for lineno, line in enumerate(text.splitlines(), start=1):
        if lineno not in skipped:
            yield lineno, line


def extract_citation_block_refs(text: str) -> Iterable[tuple[int, str]]:
    """Yield references hidden because a citation label covers their block."""
    skipped = citation_block_lines(text)
    for lineno, line in enumerate(text.splitlines(), start=1):
        if lineno in skipped:
            yield from extract_line_reference_candidates(lineno, line)


def line_has_ignore_directive(line: str) -> bool:
    """True when the line carries an `<!-- orphan-ref-ignore -->` directive."""
    return bool(IGNORE_DIRECTIVE_RE.search(line))


def line_has_example_placeholder(line: str) -> bool:
    """True when a line is an example placeholder, not a real reference."""
    return bool(EXAMPLE_PLACEHOLDER_RE.search(line))


def extract_skill_refs(text: str) -> Iterable[tuple[int, str]]:
    for lineno, line in _scannable_lines(text):
        if line_has_ignore_directive(line):
            continue
        for match in SKILL_REF_RE.finditer(line):
            yield lineno, match.group(1)


def extract_single_word_skill_refs(text: str) -> Iterable[tuple[int, str]]:
    """Yield ``(lineno, token)`` for backticked single-word lowercase tokens.

    Casts a wide net (every ``\\`word\\``` matches); the scanner narrows this to
    genuine skill references in ``_check_skill_refs``. Tokens that contain a
    hyphen are handled by ``extract_skill_refs`` and are not re-emitted here:
    ``SINGLE_WORD_SKILL_REF_RE`` has no hyphen group, so a hyphenated backtick
    span never matches as a whole token.
    """
    for lineno, line in _scannable_lines(text):
        if line_has_ignore_directive(line):
            continue
        for match in SINGLE_WORD_SKILL_REF_RE.finditer(line):
            yield lineno, match.group(1)


def extract_script_refs(text: str) -> Iterable[tuple[int, str]]:
    for lineno, line in _scannable_lines(text):
        if line_has_ignore_directive(line) or line_has_example_placeholder(line):
            continue
        for match in SCRIPT_REF_RE.finditer(line):
            yield lineno, match.group(1)


def extract_skill_script_refs(text: str) -> Iterable[tuple[int, str]]:
    """Yield ``(lineno, path)`` for skill-script references (.claude/skills or
    the copilot mirror), backticked or bare. De-duplicated per line so a path
    that appears backticked and inline is reported once."""
    for lineno, line in _scannable_lines(text):
        if line_has_ignore_directive(line) or line_has_example_placeholder(line):
            continue
        seen: set[str] = set()
        for match in SKILL_SCRIPT_REF_RE.finditer(line):
            path = match.group(0)
            if path in seen:
                continue
            seen.add(path)
            yield lineno, path


def _iter_line_path_matches(line: str, pattern: re.Pattern[str]) -> Iterable[str]:
    for match in pattern.finditer(line):
        yield match.group(1) if match.lastindex else match.group(0)
    for match in MARKDOWN_LINK_TARGET_RE.finditer(line):
        target = match.group(1).split("#", 1)[0]
        if target and pattern.fullmatch(target):
            yield target


def extract_rule_refs(text: str) -> Iterable[tuple[int, str]]:
    """Yield ``(lineno, path)`` for rule file references."""
    for lineno, line in _scannable_lines(text):
        if line_has_ignore_directive(line) or line_has_example_placeholder(line):
            continue
        seen: set[str] = set()
        for path in _iter_line_path_matches(line, RULE_REF_RE):
            if path in seen:
                continue
            seen.add(path)
            yield lineno, path


def extract_instruction_refs(text: str) -> Iterable[tuple[int, str]]:
    """Yield ``(lineno, path)`` for generated instruction mirror references."""
    for lineno, line in _scannable_lines(text):
        if line_has_ignore_directive(line) or line_has_example_placeholder(line):
            continue
        seen: set[str] = set()
        for path in _iter_line_path_matches(line, INSTRUCTION_REF_RE):
            if path in seen:
                continue
            seen.add(path)
            yield lineno, path


def retired_surface_applies(rel: str) -> bool:
    """True when ``rel`` is live guidance the retired-surface check covers.

    Specs, ADRs, and tests are dated records: a spec written before ADR-064
    rightly cites the old path, and rewriting it would falsify the record. The
    check covers only documents an agent loads as current guidance. A code
    comment that explains where a path moved from is history, not guidance, so
    source files are outside it.
    """
    return LIVE_GUIDANCE_RE.match(rel) is not None and not rel.endswith(".py")


def line_records_retirement(line: str) -> bool:
    """True when a line is a retirement-history note (see RETIREMENT_HISTORY_RE)."""
    return bool(RETIREMENT_HISTORY_RE.search(line))


def extract_retired_surface_refs(text: str) -> Iterable[tuple[int, str]]:
    """Yield ``(lineno, path)`` for citations of a retired surface.

    Skips example placeholders, labeled citation blocks, line-scope ignore
    directives, and retirement-history notes (``line_records_retirement``).
    """
    for lineno, line in _scannable_lines(text):
        if line_has_ignore_directive(line) or line_has_example_placeholder(line):
            continue
        if line_records_retirement(line):
            continue
        seen: set[str] = set()
        for match in RETIRED_SURFACE_RE.finditer(line):
            path = match.group(1).rstrip(".")
            if path in seen:
                continue
            seen.add(path)
            yield lineno, path


def extract_directive_suppressed_refs(text: str) -> Iterable[tuple[int, str]]:
    """Yield references hidden by a line-scope ignore directive."""
    for lineno, line in enumerate(text.splitlines(), start=1):
        if not line_has_ignore_directive(line):
            continue
        yield from extract_line_reference_candidates(lineno, line)


def extract_all_reference_candidates(text: str) -> Iterable[tuple[int, str]]:
    """Yield every syntactic reference candidate the scanner knows how to read."""
    for lineno, line in enumerate(text.splitlines(), start=1):
        if line_has_example_placeholder(line):
            continue
        yield from extract_line_reference_candidates(lineno, line)


def extract_line_reference_candidates(lineno: int, line: str) -> Iterable[tuple[int, str]]:
    """Yield reference candidates from one line without de-duplicating repeats."""
    for pattern in (
        SCRIPT_REF_RE,
        SKILL_SCRIPT_REF_RE,
        RULE_REF_RE,
        INSTRUCTION_REF_RE,
        RETIRED_SURFACE_RE,
        SKILL_REF_RE,
        SINGLE_WORD_SKILL_REF_RE,
    ):
        for ref in _iter_line_path_matches(line, pattern):
            yield lineno, ref


def extract_typed_skill_refs(text: str) -> set[tuple[int, str]]:
    """Return ``(lineno, token)`` pairs the prose explicitly calls a skill.

    Used to decide resolution strictness, never to decide whether a token is
    a reference at all. A typed reference resolves against the skill catalog
    only; an untyped one may also resolve to a sibling artifact.
    """
    typed: set[tuple[int, str]] = set()
    for lineno, line in _scannable_lines(text):
        if line_has_ignore_directive(line):
            continue
        for match in SKILL_TYPED_REF_RE.finditer(line):
            name = next((g for g in match.groupdict().values() if g), None)
            if name:
                typed.add((lineno, name))
    return typed


def owner_skills_for_script(line: str, script_ref: str) -> list[str]:
    """Return skills the line names as the owner of ``script_ref``.

    Two phrasings bind a script to one skill: "``ref`` in the ``owner``
    skill" and "the ``owner`` skill's ``ref``". "project-toolkit's" may stand
    in place of "the" (issue #8069). A skill named elsewhere on the
    line is not an owner of this reference (issue #5872).
    """
    ref = re.escape(script_ref)
    article = r"(?:the|project-toolkit['\u2019]s)"
    patterns = (
        rf"`{ref}`\s+(?:in|of|from)\s+{article}\s+`([a-z][a-z0-9-]*)`\s+skill\b",
        rf"\b{article}\s+`([a-z][a-z0-9-]*)`\s+skill's\s+`{ref}`",
    )
    return [
        match.group(1)
        for pattern in patterns
        for match in re.finditer(pattern, line, re.IGNORECASE)
    ]


def is_plugin_attributed(lines: list[str], lineno: int, token: str) -> bool:
    """True when the prose credits ``token`` to the project-toolkit plugin.

    Matches "project-toolkit's `token`", "the project-toolkit plugin `token`",
    "the project-toolkit skill `token`", and "`token` from project-toolkit". A
    bare plugin name before the token is not a credit: a heading that ends in
    "project-toolkit" says nothing about the next line. Prose wraps, so the
    owner may sit on the line before or after the token (issue #8069). The
    token itself must be on ``lineno``: a credited mention next door says
    nothing about this one.

    Returns:
        Whether a credit binds the plugin to this mention of ``token``.
    """
    padded = ["", *lines, ""]
    previous, line, following = (
        BLOCKQUOTE_RE.sub("", text) for text in padded[lineno - 1 : lineno + 2]
    )
    # A heading is not part of the sentence below it.
    before = "\n" if previous.startswith("#") else previous + "\n"
    after = "\n" + following
    name = rf"`(?P<token>{re.escape(token)})`"
    owner = r"(?<![\w-])`?project-toolkit(?:-[a-z]+)*`?(?![\w-])"
    patterns = (
        rf"{owner}(?:['\u2019]s|\s+plugin(?:['\u2019]s)?|\s+skill)\s+{name}",
        rf"{name}\s+(?:skill\s+)?(?:in|of|from|by)\s+(?:the\s+)?{owner}",
    )
    return any(
        len(before) <= match.start("token") < len(before) + len(line)
        for pattern in patterns
        for match in re.finditer(pattern, before + line + after, re.IGNORECASE)
    )


def is_explicit_skill_route(line: str, token: str) -> bool:
    """True when the line points at one skill: "the/use/invoke `token` skill"."""
    pattern = rf"\b(?:the|use|invoke|run|call)\s+`{re.escape(token)}`\s+skill\b"
    return re.search(pattern, line, re.IGNORECASE) is not None
