#!/usr/bin/env python3
"""Corpus-wide skill-description budget instrument (issue #2794).

`validate-skill.py` gates each skill's `description` individually (<=1024 chars,
ADR-040), but nothing measures the aggregate. Every skill `description` is
resident in context on every invocation, before any task work begins, so the sum
is a standing token cost the per-skill validator cannot see by construction.

This script sums the `description` frontmatter across `.claude/skills/*/SKILL.md`,
reports the total chars and an estimated token count, lists the top offenders,
and (optionally) fails when the corpus exceeds a budget so the standing cost gets
a signal when it grows. It is the skill-description sibling of
`memory/scripts/count_memory_tokens.py`.

Token estimate: chars / 4, the heuristic the issue itself used to report
"17,109 chars (~4,277 est. tokens)". No tiktoken dependency: the instrument must
run in bare CI with no extra install, and a 4-chars-per-token estimate is good
enough to trend the aggregate and gate growth.

Budget file mode (issue #5762): `--budget-file scripts/skill_description_budget.json`
measures every shipped skill root named in the file (`.claude/skills`,
`src/claude/skills`, `src/copilot-cli/skills`) against that root's
`max_total_chars`, so a description added only to one tree cannot bypass the
gate. When establishing or replenishing a local description or listing ceiling,
allow 200 characters above the measured value (issue #7832). Raising a ceiling
needs a reviewed reason in the same PR. Model host limits have separate checks.

Listing chars (PR #7871): the budget file run also measures ListingChars per
root, the sum over skills with a parseable description of
`93 + len(name) + len(description)`. 93 is the Copilot CLI per-entry markup cost
for `<location>project</location>` entries (PR #7871 evidence note, receipt C).
It is the Copilot entry cost only. A root may set `max_listing_chars`, a ceiling
that fails the run (exit 1) when exceeded. The measure code is in
`skill_description_budget_measure.py`; the result of each root is in
`skill_description_budget_roots.py`.

Description cap (`skill_description_budget_cap.py`): the budget file's
`description_cap` caps each description; over-cap ones are grandfathered by
fingerprint, under a per-root count ceiling. `--tighten` shrinks both after cuts.
Claude Code listing (`skill_description_budget_claude.py`): `claude_code_listing`
is the measured Claude Code budget for one root; `enforce` false reports only.

Host budgets (PR #7871): the optional top-level `host_budgets` list records
published or observed host listing budgets, each with `host`, `chars`, `state`,
`source`, and `date`. For each root and each host budget the run reports how many
skills keep a full entry under a name-order model: sort by name, add entries in
order, stop at the first entry that does not fit. That is a model. Copilot fill
order is not determined, so the count is INFERRED. An entry that names
`gate_roots` also gates those roots (`skill_description_budget_host.py`): the
run fails (exit 1) when ListingChars is over `chars`, a skill loses its full
entry, or a skill has no parseable description, and a `max_listing_chars` above
`chars` is a config error (exit 2).

Exit codes (AGENTS.md): 0 ok (and within budget if one is set), 1 over budget,
2 config (bad root / no skills found / bad budget file).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts import skill_description_budget_cap as cap_check
from scripts import skill_description_budget_host as host_listing
from scripts.skill_description_budget_config import (
    BudgetConfig,
    BudgetFileError,
    RootBudget,
    load_budget_config,
    load_root_budgets,
)
from scripts.skill_description_budget_measure import (
    BudgetReport,
    SkillDescription,
    estimate_tokens,
    extract_frontmatter,
    measure_corpus,
    measure_skill,
    to_human,
    to_json,
)
from scripts.skill_description_budget_roots import (
    RootResult,
    measure_roots,
    root_to_human,
    root_to_json,
)

_REPO_ROOT = Path(__file__).resolve().parent.parent

__all__ = [
    "BudgetFileError",
    "BudgetReport",
    "RootBudget",
    "SkillDescription",
    "estimate_tokens",
    "extract_frontmatter",
    "load_root_budgets",
    "measure_corpus",
    "measure_skill",
    "to_human",
    "to_json",
]

EXIT_OK = 0
EXIT_OVER_BUDGET = 1
EXIT_CONFIG = 2

FIT_MODEL = host_listing.FIT_MODEL


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Measure the aggregate skill-description footprint and optionally "
            "gate it against a budget (issue #2794)."
        )
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(".claude/skills"),
        help="Directory of skill subdirs each holding SKILL.md (default: .claude/skills).",
    )
    parser.add_argument(
        "--top", type=int, default=10, help="How many offenders to list (default: 10)."
    )
    parser.add_argument(
        "--max-total-chars",
        type=int,
        default=None,
        help="Fail (exit 1) when the corpus exceeds this many description chars.",
    )
    parser.add_argument(
        "--max-total-tokens",
        type=int,
        default=None,
        help="Fail (exit 1) when the estimated corpus tokens exceed this.",
    )
    parser.add_argument(
        "--budget-file",
        type=Path,
        default=None,
        help=(
            "JSON file mapping each shipped skill root to its max_total_chars. "
            "Measures every root and fails when any exceeds its budget. "
            "Replaces --root and the --max-total-* flags."
        ),
    )
    parser.add_argument(
        "--tighten",
        action="store_true",
        help="With --budget-file: drop spent grandfather entries, lower over-cap ceilings.",
    )
    parser.add_argument(
        "--output-format",
        choices=("human", "json"),
        default="human",
        help="Render as a table (human) or JSON (default: human).",
    )
    return parser.parse_args(argv)


def _over_budget(report: BudgetReport, args: argparse.Namespace) -> str | None:
    """Return a human reason when a budget is set and exceeded, else None."""
    if args.max_total_chars is not None and report.total_chars > args.max_total_chars:
        return f"corpus is {report.total_chars} chars, over the {args.max_total_chars}-char budget"
    if args.max_total_tokens is not None and report.total_tokens > args.max_total_tokens:
        return (
            f"corpus is ~{report.total_tokens} est. tokens, over the "
            f"{args.max_total_tokens}-token budget"
        )
    return None


def _tighten(path: Path, config: BudgetConfig, results: list[RootResult]) -> int:
    """Shrink the cap ratchet in the budget file. Refuses a tree that fails any check."""
    if config.description_cap is None:
        print("error: --tighten needs a 'description_cap' in the budget file", file=sys.stderr)
        return EXIT_CONFIG
    if plain := cap_check.unlinked_skills(_REPO_ROOT / r.label for r in results):
        print(f"error: --tighten needs skill links checked out: {plain[:3]}", file=sys.stderr)
        return EXIT_CONFIG
    if not all(r.passed for r in results):
        print("error: --tighten needs every root to pass; run without it first", file=sys.stderr)
        return EXIT_OVER_BUDGET
    caps = {r.label: r.cap for r in results if r.cap is not None}
    removed = cap_check.tighten_file(path, config.description_cap, caps)
    print(f"tightened {path}: removed {removed} grandfather entr(ies)")
    return EXIT_OK


def run_budget_file(
    path: Path, *, top: int, output_format: str = "human", tighten: bool = False
) -> int:
    """Gate every root in a budget file. Relative roots resolve against the repo root."""
    try:
        config = load_budget_config(path)
        results = measure_roots(config, _REPO_ROOT)
    except BudgetFileError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    if tighten:
        return _tighten(path, config, results)
    failed = any(not r.passed for r in results)
    if output_format == "json":
        print(json.dumps([root_to_json(r, top=top) for r in results], indent=2, sort_keys=True))
    else:
        for r in results:
            print(root_to_human(r, top=top), file=sys.stdout if r.passed else sys.stderr)
        caps = [r.cap for r in results if r.cap is not None]
        if note := cap_check.stale_note(config.description_cap, caps):
            print(note)
    return EXIT_OVER_BUDGET if failed else EXIT_OK


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv if argv is not None else sys.argv[1:])
    if args.top < 0:
        print(f"error: --top must be non-negative, got {args.top}", file=sys.stderr)
        return EXIT_CONFIG
    if args.budget_file is not None:
        return run_budget_file(
            args.budget_file,
            top=args.top,
            output_format=args.output_format,
            tighten=args.tighten,
        )
    if args.tighten:
        print("error: --tighten needs --budget-file", file=sys.stderr)
        return EXIT_CONFIG
    if not args.root.is_dir():
        print(f"error: --root {args.root} is not a directory", file=sys.stderr)
        return EXIT_CONFIG

    report = measure_corpus(args.root)
    if report.count == 0:
        print(f"error: no skills with a description under {args.root}", file=sys.stderr)
        return EXIT_CONFIG

    if args.output_format == "json":
        print(json.dumps(to_json(report, top=args.top), indent=2, sort_keys=True))
    else:
        print(to_human(report, top=args.top))

    reason = _over_budget(report, args)
    if reason is not None:
        print(f"OVER BUDGET: {reason}", file=sys.stderr)
        return EXIT_OVER_BUDGET
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
