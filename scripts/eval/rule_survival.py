#!/usr/bin/env python3
"""Delete a rule, score the corpus again, and say whether any case protects it (issue #8469).

    list    print the rules of a skill that a gate can cut
    run     score one split with nothing deleted (`baseline`), or with one rule deleted
    report  turn the finished passes into a coverage report per corpus
    check   the gate step: may a level score be cited as evidence that these rules are safe to cut?

`run` spends model calls; `--dry-run` prints the plan and spends none. The cases and graders are
copied unchanged into each pass, and `report` refuses passes whose copies differ. Run the
baseline first, then `skill` (the whole skill), then rules. A case that fails the baseline, or
that still passes without the whole skill, cannot fall for one rule, so later passes leave it out.

    uv run python scripts/eval/rule_survival.py run --skill ship --item baseline --runs 6 \
        --model claude-opus-5-6 --out ~/scratch/s1 --max-cost-usd 20
    uv run python scripts/eval/rule_survival.py report ~/scratch/s1 --out evals/rule-survival/x
    uv run python scripts/eval/rule_survival.py check <report.json> ship/5-discharge

How to read a report: `evals/rule-survival/README.md`.

Exit codes (AGENTS.md):
    0 - ok; for `check`, every named rule is protected
    1 - `run`: a pass is incomplete; `check`: a rule is not protected, or its measurement is stale
    2 - config: bad argument, or passes, a report, or a case tree that cannot be used
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, cast

from difficulty_audit_core import AuditError
from difficulty_audit_run import load_result, load_skills_runner
from model_watch_run import run_command
from rule_survival_core import (
    BASELINE,
    NOT_RUN,
    PROTECTED,
    UNKNOWN,
    UNPROTECTED,
    WHOLE_SKILL,
    Deletion,
    Tally,
    case_digest,
    delete_rule,
    item_text,
    judge,
    rule_items,
    text_digest,
    tree_digest,
)
from rule_survival_passes import (
    META,
    REPO,
    JsonDict,
    load_passes,
    passes_of,
    read_text,
    scope_for,
    skill_file,
    split_cases,
    tallies,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

EXIT_OK, EXIT_FAIL, EXIT_CONFIG = 0, 1, 2
SURVIVAL_DIR = "evals/rule-survival"
JUDGE_MODEL = "claude-sonnet-5-5"
CONCURRENCY = 8
GIT_TIMEOUT_S = 30


# --------------------------------------------------------------------------- #
# run
# --------------------------------------------------------------------------- #
class SurvivalHost(Protocol):
    """The parts of `evals/skills/run.py` this check calls."""

    EXIT_CONFIG: int

    def run_pass(
        self, argv: list[str], *, build: Callable[..., Path], ledger: Path
    ) -> tuple[int, str | None]:
        """Run one pass and log its cost."""

    def build_root(self, repo: Path, work: Path, *, only: list[str]) -> Path:
        """Copy the plugin and the named cases into `<work>/root`."""


def survival_builder(runner: SurvivalHost, meta: JsonDict) -> Callable[..., Path]:
    """Make the `build` hook `run_pass` calls: the plugin, minus one item, plus untouched cases.

    Returns:
        A function that writes `<work>/root` and `<work>/survival.json`.
    """
    skill, item = meta["skill"], meta["item"]

    def build(repo: Path, work: Path, **_: list[str] | None) -> Path:
        root = runner.build_root(repo, work, only=[f"{skill}/{c}" for c in meta["cases"]])
        target = root / "skills" / skill
        whole = {"plugin_sha256": tree_digest(root, leave_out="evals")}
        whole["skill_sha256"] = tree_digest(target)
        gone = Deletion(0, 0)
        if item == WHOLE_SKILL:
            shutil.rmtree(target)
        elif item != BASELINE:
            gone = delete_rule(target, item)
        copied = {c: case_digest(root / "evals" / skill / c) for c in meta["cases"]}
        if copied != meta["cases"]:
            msg = "the copied cases differ from the frozen cases"
            raise ValueError(msg)
        record = {**meta, **whole, "deleted_chars": gone.chars, "deleted_copies": gone.copies}
        (work / META).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        return root

    return build


def _next_pass(folder: Path) -> Path:
    number = 1
    while (folder / str(number)).exists():
        number += 1
    return folder / str(number)


def _head(root: Path) -> str:
    done = run_command(["git", "-C", str(root), "rev-parse", "HEAD"], GIT_TIMEOUT_S)
    if done.returncode != 0:
        msg = f"cannot read HEAD of {root}: {done.stderr.strip()}"
        raise AuditError(msg)
    return str(done.stdout.strip())


def _select(args: argparse.Namespace, out: Path) -> list[str]:
    """Name the cases of this pass.

    Returns:
        The cases of the split that can fall for the item, narrowed by `--case`.

    Raises:
        AuditError: The rule does not exist, or a `--case` is not in scope.
    """
    if args.item not in {BASELINE, WHOLE_SKILL}:
        item_text(read_text(skill_file(args.root, args.skill)), args.item)
    cases: list[str] = split_cases(args.root, args.skill, args.split)
    if args.item != BASELINE:
        wanted = set(scope_for(load_passes([out]), args.skill, args.split, args.item))
        cases = [c for c in cases if c in wanted]
    if args.case:
        if unknown := sorted(set(args.case) - set(cases)):
            msg = f"--case is not in scope for {args.item}: {', '.join(unknown)}"
            raise AuditError(msg)
        cases = [c for c in cases if c in args.case]
    return cases


def _host_argv(args: argparse.Namespace, work: Path) -> list[str]:
    argv = ["--out", str(work), "--max-cost-usd", f"{args.max_cost_usd:.2f}"]
    argv += ["--judge-model", args.judge_model, "--stage", "0", "--skill", args.skill]
    argv += ["--kind", "baseline" if args.item == BASELINE else "trust"]
    argv += ["--note", f"rule survival {args.split}: {args.item}"]
    argv += ["--", "--ablation", "none", "--runs", str(args.runs), "--model", args.model]
    return [*argv, "--concurrency", str(CONCURRENCY)]


def cmd_run(args: argparse.Namespace) -> int:
    """Run one pass for one item.

    Returns:
        0, or 1 when the pass has no usable, complete result.

    Raises:
        AuditError: The runner refused the pass before any call.
    """
    skill, split, item = args.skill, args.split, args.item
    out = args.out.expanduser().resolve()
    cases = _select(args, out)
    calls = len(cases) * args.runs
    print(json.dumps({"skill": skill, "split": split, "item": item, "cases": cases, "runs": calls}))
    if args.dry_run or not cases:
        return EXIT_OK
    folder = args.root / "evals" / "skills" / skill
    meta = {
        "skill": skill,
        "split": split,
        "item": item,
        "commit": _head(args.root),
        "model": args.model,
        "cases": {c: case_digest(folder / c) for c in cases},
    }
    host = cast("SurvivalHost", load_skills_runner(args.root))
    work = _next_pass(out / f"{skill}.{split}" / item)
    ledger = args.root / SURVIVAL_DIR / "ledger.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    code, timed_out = host.run_pass(
        _host_argv(args, work), build=survival_builder(host, meta), ledger=ledger
    )
    if code == host.EXIT_CONFIG:
        msg = "the runner refused the pass; its reason is above"
        raise AuditError(msg)
    # The host exits 1 when a case fails, which is what a protective case does here.
    if timed_out or load_result(work / "result.json").get("partial"):
        print(f"INCOMPLETE: {work}: {timed_out or 'partial result'}", file=sys.stderr)
        return EXIT_FAIL
    return EXIT_OK


# --------------------------------------------------------------------------- #
# report
# --------------------------------------------------------------------------- #
def _cost(one: JsonDict) -> float:
    runs = [r for c in one["result"]["cases"] for arm in c["arms"].values() for r in arm]
    return sum(float(r.get(key) or 0) for r in runs for key in ("costUsd", "judgeCostUsd"))


def _one(values: set[str | None], what: str) -> str:
    if len(values) != 1 or None in values:
        msg = f"the passes do not share one {what}: {sorted(map(str, values))}"
        raise AuditError(msg)
    return str(values.pop())


def corpus_row(root: Path, passes: Sequence[JsonDict], skill: str, split: str) -> JsonDict:
    """Score every rule of one skill on one split.

    Returns:
        The report row.

    Raises:
        AuditError: The passes do not share one skill text or one copy of a case.
    """
    mine = [p for p in passes if (p["skill"], p["split"]) == (skill, split)]
    path = skill_file(root, skill)
    text = read_text(path)
    _one({p["plugin_sha256"] for p in mine}, "plugin version")
    if _one({p["skill_sha256"] for p in mine}, "skill version") != tree_digest(path.parent):
        msg = f"the files of {skill} changed after the passes ran"
        raise AuditError(msg)
    frozen: dict[str, str] = {}
    for one in mine:
        for case, digest in one["cases"].items():
            if frozen.setdefault(case, digest) != digest:
                msg = f"{skill}/{case}: the graders or the prompt changed between passes"
                raise AuditError(msg)
    base = tallies(passes_of(mine, skill, split, BASELINE))
    needed = scope_for(mine, skill, split, "any rule")
    items = []
    for item in (WHOLE_SKILL, *rule_items(text)):
        scope = scope_for(mine, skill, split, item) if item == WHOLE_SKILL else needed
        ran = passes_of(mine, skill, split, item)
        cut = tallies(ran)
        verdict = judge(base, cut, scope, whole=item != WHOLE_SKILL)
        items.append(
            {
                "item": item,
                **verdict,
                "cases": {c: [*base[c], *cut.get(c, Tally(0, 0))] for c in scope},
                "deleted_copies": max((p["deleted_copies"] for p in ran), default=0),
                "cost_usd": round(sum(map(_cost, ran)), 4),
            }
        )
    return {
        "skill": skill,
        "split": split,
        "skill_md_sha256": text_digest(text),
        "skill_sha256": tree_digest(path.parent),
        "case_sha256": frozen,
        "baseline": {c: list(t) for c, t in base.items()},
        "cases_that_need_the_skill": needed,
        "items": items,
        "cost_usd": round(sum(map(_cost, mine)), 4),
    }


def build_report(root: Path, outs: Sequence[Path]) -> JsonDict:
    """Score every pass under the run directories.

    Returns:
        The report.

    Raises:
        AuditError: No pass is usable, or the passes used two models, judges, or hosts.
    """
    passes = load_passes(outs)
    if not passes:
        msg = "no finished pass under the run directories"
        raise AuditError(msg)
    suites = [p["result"].get("suite") or {} for p in passes]
    corpora = sorted({(p["skill"], p["split"]) for p in passes})
    return {
        "schema": 1,
        "model": _one({s.get("modelOverride") for s in suites}, "model"),
        "judge_model": _one({s.get("judgeModel") for s in suites}, "judge"),
        "claude_version": _one({p["result"].get("claudeVersion") for p in passes}, "host version"),
        "started_at": min(str(p["result"].get("startedAt")) for p in passes),
        "commits": sorted({p["commit"] for p in passes}),
        "cost_usd": round(sum(map(_cost, passes)), 4),
        "corpora": [corpus_row(root, passes, *corpus) for corpus in corpora],
    }


def _cells(row: JsonDict) -> str:
    cases = row["protective_cases"] or row["confirm_cases"]
    drop = ""
    if row["drop"] is not None:
        drop = f"{row['drop']:+.2f}"
    return f"{row['status']} | {drop} | {', '.join(cases)} | {row['reason']}"


def render(report: JsonDict) -> str:
    """Render the report as Markdown.

    Returns:
        The page text.
    """
    date = report["started_at"][:10]
    source = f"Model `{report['model']}`, judge `{report['judge_model']}`"
    host = f"host `{report['claude_version']}`"
    out = [
        "# Delete-the-rule survival report",
        "",
        f"{source}, {host}, first pass {date}, cost ${report['cost_usd']:.2f}.",
        "",
        "A gate may cite a level score as evidence that a cut is safe only for a `protected` rule.",
        "",
    ]
    for corpus in report["corpora"]:
        rules = [i for i in corpus["items"] if i["item"] != WHOLE_SKILL]
        count = Counter(i["status"] for i in rules)
        need, base = corpus["cases_that_need_the_skill"], corpus["baseline"]
        out += [
            f"## {corpus['skill']} ({corpus['split']} split)",
            "",
            f"{len(rules)} rules on {date}: "
            + ", ".join(f"{count[s]} {s}" for s in (PROTECTED, UNPROTECTED, UNKNOWN, NOT_RUN))
            + f". {len(need)} of {len(base)} scored cases need the skill. "
            f"Cost ${corpus['cost_usd']:.2f}.",
            "",
            "| Rule | Verdict | Mean drop | Cases | Reason |",
            "|---|---|---|---|---|",
            *(f"| `{i['item']}` | {_cells(i)} |" for i in corpus["items"]),
            "",
        ]
    return "\n".join(out).rstrip() + "\n"


def cmd_report(args: argparse.Namespace) -> int:
    """Write `report.json` and `report.md`.

    Returns:
        0.

    Raises:
        AuditError: A pass holds a result this check cannot read.

    """
    try:
        report = build_report(args.root, args.runs_dir)
    except (KeyError, TypeError, AttributeError) as exc:
        msg = f"a pass holds a result this check cannot read: {exc!r}"
        raise AuditError(msg) from exc
    args.out.mkdir(parents=True, exist_ok=True)
    data = json.dumps(report) + "\n"
    (args.out / "report.json").write_text(data, encoding="utf-8")
    page = render(report)
    (args.out / "report.md").write_text(page, encoding="utf-8")
    print(page)
    return EXIT_OK


# --------------------------------------------------------------------------- #
# check and list
# --------------------------------------------------------------------------- #
def _refusal(root: Path, corpora: Mapping[str, JsonDict], name: str) -> str:
    """Look for a reason not to cite a level score for one `<skill>/<rule>`.

    Returns:
        The reason, or an empty string.
    """
    skill, _, item = name.partition("/")
    corpus = corpora.get(skill)
    row = next((i for i in corpus["items"] if i["item"] == item), None) if corpus else None
    if not (corpus and row):
        return "the report does not measure it"
    folder = root / "evals" / "skills" / skill
    stale = [c for c, sha in corpus["case_sha256"].items() if case_digest(folder / c) != sha]
    if stale:
        return f"stale: these cases changed after the report: {', '.join(stale)}"
    path = skill_file(root, skill)
    if not path.is_file() or text_digest(read_text(path)) != corpus["skill_md_sha256"]:
        return "stale: SKILL.md changed after the report; check the version before the cut"
    if moved := set(row["protective_cases"]) - set(split_cases(root, skill, corpus["split"])):
        return f"stale: no longer in the {corpus['split']} split: {', '.join(sorted(moved))}"
    return "" if row["status"] == PROTECTED else f"{row['status']}: {row['reason']}"


def cmd_check(args: argparse.Namespace) -> int:
    """Refuse a level score as evidence for a rule that no case protects.

    Returns:
        0 when every named rule is protected, else 1.

    Raises:
        AuditError: The file is not a survival report.

    """
    try:
        rows = cast("JsonDict", load_result(args.report))["corpora"]
        corpora = {c["skill"]: c for c in rows if c["split"] == args.split}
        reasons = {name: _refusal(args.root, corpora, name) for name in args.rule}
    except (KeyError, TypeError) as exc:
        msg = f"{args.report} is not a survival report: {exc!r}"
        raise AuditError(msg) from exc
    for name, reason in reasons.items():
        skill = name.partition("/")[0]
        folder = skill_file(args.root, skill).parent
        if not reason and tree_digest(folder) != corpora[skill]["skill_sha256"]:
            print(f"note: {name}: another file of the skill changed after the report")
        print(f"{name}: {'FAIL: ' + reason if reason else 'protected'}")
    return EXIT_FAIL if any(reasons.values()) else EXIT_OK


def cmd_list(args: argparse.Namespace) -> int:
    """Print each rule id with its size and first line.

    Returns:
        0.
    """
    text = read_text(skill_file(args.root, args.skill))
    for item in rule_items(text):
        block = item_text(text, item)
        print(f"{item}\t{len(block)}\t{block.strip().splitlines()[0][:80]}")
    return EXIT_OK


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        msg = "must be at least 1"
        raise argparse.ArgumentTypeError(msg)
    return number


def _usd(value: str) -> float:
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        msg = "must be a positive number"
        raise argparse.ArgumentTypeError(msg)
    return number


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", maxsplit=1)[0])
    parser.add_argument("--root", type=Path, default=REPO, help="repository to read")
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("list", help="print the rules of a skill")
    one.add_argument("skill")
    one.set_defaults(func=cmd_list)
    run = sub.add_parser("run", help="run one pass; spends model calls")
    run.add_argument("--skill", required=True)
    run.add_argument("--item", required=True, help=f"{BASELINE}, {WHOLE_SKILL}, or a rule id")
    run.add_argument("--split", default="sel", help="split of split.json; sel is held out")
    run.add_argument("--case", action="append", default=[], help="only this case; repeatable")
    run.add_argument("--runs", type=_positive, default=3)
    run.add_argument("--model", required=True)
    run.add_argument("--judge-model", default=JUDGE_MODEL)
    run.add_argument("--max-cost-usd", type=_usd, required=True)
    run.add_argument("--out", type=Path, required=True, help="scratch directory, outside git")
    run.add_argument("--dry-run", action="store_true")
    run.set_defaults(func=cmd_run)
    rep = sub.add_parser("report", help="write the coverage report")
    rep.add_argument("runs_dir", type=Path, nargs="+")
    rep.add_argument("--out", type=Path, required=True)
    rep.set_defaults(func=cmd_report)
    chk = sub.add_parser("check", help="gate step: exit 1 unless every rule is protected")
    chk.add_argument("report", type=Path)
    chk.add_argument("rule", nargs="+", help="<skill>/<rule>")
    chk.add_argument("--split", default="sel")
    chk.set_defaults(func=cmd_check)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command.

    Returns:
        The exit code.
    """
    args = _parser().parse_args(argv)
    try:
        return int(args.func(args))
    except (AuditError, OSError) as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return EXIT_CONFIG


if __name__ == "__main__":
    sys.exit(main())
