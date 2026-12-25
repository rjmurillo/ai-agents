"""Tests for the delete-the-rule survival check (issue #8469).

Only the host process is faked. The fake model passes a case when the scratch copy of the skill
still holds the case's token, so a deletion that does not reach the scratch copy fails a test.
"""

from __future__ import annotations

import importlib
import itertools
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.lib.expectations import expect, expect_equal

REPO = Path(__file__).resolve().parents[2]
EVAL_DIR = str(REPO / "scripts" / "eval")
_ADDED = EVAL_DIR not in sys.path
if _ADDED:
    sys.path.insert(0, EVAL_DIR)
try:
    rs = importlib.import_module("rule_survival")
    core = importlib.import_module("rule_survival_core")
    runmod = importlib.import_module("difficulty_audit_run")
    passmod = importlib.import_module("rule_survival_passes")
finally:
    if _ADDED:
        sys.path.remove(EVAL_DIR)

MODEL = "claude-opus-5-6"
SKILL = """---
name: demo
---

# Demo

**Always-on rules.** Follow these.

1. **Alpha.** Say the ALPHA token in each report line you write.
2. **Beta.** Say the BETA token in each report line you write.

## Report

```text
# not a heading GAMMA
```

## Empty

### Close

Say the DELTA token when the work is closed, and only then.
"""
#: Case name to the token the fake model needs. PRIOR is no part of the skill: the model knows it.
TOKENS = {"C1": "ALPHA", "C2": "GAMMA", "C3": "PRIOR", "C4": "NEVER", "C5": "DELTA"}
Tally = core.Tally
#: The smallest of the three real skills has more rules than this.
MIN_RULES = 21


def write_grader(case: Path, name: str, body: str) -> None:
    (case / "graders").mkdir(parents=True, exist_ok=True)
    (case / "graders" / f"{name}.md").write_text(f"---\n{body}\n---\n", encoding="utf-8")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    skill = root / "src/claude/skills/demo"
    (skill / "references").mkdir(parents=True)
    (skill / "SKILL.md").write_text(SKILL, encoding="utf-8")
    copy = "Intro.\n1. **Alpha.** Say the ALPHA token in each report line you write.\n"
    (skill / "references" / "more.md").write_text(copy, encoding="utf-8")
    manifest = root / "src/claude/.claude-plugin/plugin.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text('{"name": "demo"}', encoding="utf-8")
    cases = root / "evals/skills/demo"
    for name in TOKENS:
        write_grader(cases / name, "token", 'type: "regex"\npattern: "x"')
        (cases / name / "prompt.md").write_text(
            f"---\nname: demo.{name}\n---\nGo.\n", encoding="utf-8"
        )
        (cases / name / "reason-signal.json").write_text(
            '"not copied to the scratch root"', encoding="utf-8"
        )
    write_grader(cases / "R1", "route", 'type: "tool_used"\ntool: "Skill"')
    write_grader(cases / "R1", "judge", 'type: "llm"')
    (cases / "R1" / "prompt.md").write_text("---\nname: demo.R1\n---\nGo.\n", encoding="utf-8")
    splits = {"sel": ["C1", "C2", "C3", "C4", "R1"], "train": ["C5"]}
    (cases / "split.json").write_text(json.dumps({"splits": splits}), encoding="utf-8")
    return root


class Host:
    """Stands in for `claude plugin eval`: reads the scratch root and writes `result.json`."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.partial = False
        self.error: str | None = None
        self.raw: str | None = None

    def __call__(self, cmd: list[str], out: Path, _label: str) -> tuple[SimpleNamespace, None]:
        self.calls.append(cmd)
        root = Path(cmd[3])
        files = sorted((root / "skills").rglob("*.md"))
        text = "PRIOR" + "".join(p.read_text(encoding="utf-8") for p in files)
        runs = int(cmd[cmd.index("--runs") + 1])
        cases = []
        for prompt in sorted((root / "evals").rglob("prompt.md")):
            name = prompt.parent.name
            good = TOKENS[name] in text
            run = {
                "passed": good,
                "error": self.error,
                "costUsd": 0.1,
                "graders": [{"name": "token", "passed": good, "scored": True}],
            }
            row = {"name": f"demo.{name}", "graders": [{"name": "token", "type": "regex"}]}
            cases.append({**row, "arms": {"with": [run] * runs}})
        result = {
            "startedAt": "2026-12-25T00:00:00Z",
            "claudeVersion": "2",
            "partial": self.partial,
            "suite": {"modelOverride": cmd[cmd.index("--model") + 1], "judgeModel": "j"},
            "cases": cases,
        }
        if self.raw != "":
            (out / "result.json").write_text(self.raw or json.dumps(result), encoding="utf-8")
        return SimpleNamespace(returncode=1, stdout="", stderr=""), None


@pytest.fixture
def host(repo: Path, monkeypatch: pytest.MonkeyPatch) -> Host:
    runner = runmod.load_skills_runner(REPO)
    fake = Host()
    monkeypatch.setattr(runner, "REPO", repo)
    monkeypatch.setattr(runner, "_run_host", fake)
    monkeypatch.setattr(rs, "load_skills_runner", lambda _root: runner)
    monkeypatch.setattr(rs, "_head", lambda _root: "abc123")
    return fake


def run(repo: Path, out: Path, item: str, *extra: str) -> int:
    argv = ["--root", str(repo), "run", "--skill", "demo", "--item", item, "--model", MODEL]
    return rs.main([*argv, "--out", str(out), "--max-cost-usd", "5", *extra])


def report(repo: Path, out: Path, page: Path) -> dict:
    expect_equal(rs.main(["--root", str(repo), "report", str(out), "--out", str(page)]), 0)
    return json.loads((page / "report.json").read_text(encoding="utf-8"))


def measured(repo: Path, tmp_path: Path, *items: str) -> tuple[dict[str, dict], Path]:
    out = tmp_path / "runs"
    for item in ("baseline", "skill", *items):
        expect_equal(run(repo, out, item, "--runs", "6"), 0)
    page = tmp_path / "page"
    rows = report(repo, out, page)["corpora"][0]["items"]
    return {r["item"]: r for r in rows}, page / "report.json"


# --- splitting a skill into rules ---


def test_rules_are_intro_blocks_and_headings_with_text() -> None:
    names = ["intro-1", "intro-2", "intro-3", "report", "close"]
    expect_equal(list(core.rule_items(SKILL)), names)


def test_rule_text_is_exact_and_fenced_hash_is_not_a_heading() -> None:
    expect("GAMMA" in core.item_text(SKILL, "report"), "the fence stays in its section")
    expect_equal(core.item_text(SKILL, "intro-2").count("\n"), 1)


@pytest.mark.parametrize("name", ["ship", "autoplan", "build"])
def test_every_rule_of_the_real_skills_deletes_only_itself(name: str) -> None:
    text = (REPO / "src/claude/skills" / name / "SKILL.md").read_text(encoding="utf-8")
    ranges = list(core.rule_items(text).values())
    expect(len(ranges) >= MIN_RULES, "the split found the rules")
    joined = itertools.pairwise(ranges)
    expect(all(a[1] <= b[0] for a, b in joined), "rules do not overlap")


def test_repeated_and_reserved_headings_get_their_own_name() -> None:
    text = "## Skill\n\na\n\n## Notes\n\nb\n\n## Notes\n\nc\n"
    expect_equal(list(core.rule_items(text)), ["skill-2", "notes", "notes-2"])


def test_text_without_headings_is_one_rule() -> None:
    expect_equal(list(core.rule_items("only text\n")), ["intro-1"])


def test_open_frontmatter_is_refused() -> None:
    with pytest.raises(core.AuditError, match="frontmatter"):
        core.rule_items("---\nname: x\n")


def test_delete_removes_the_rule_and_its_copies(repo: Path) -> None:
    skill = repo / "src/claude/skills/demo"
    gone = core.delete_rule(skill, "intro-2")
    expect_equal(gone.copies, 1)
    left = "".join(p.read_text(encoding="utf-8") for p in skill.rglob("*.md"))
    expect("ALPHA" not in left, "no copy of the rule is left")
    expect("BETA" in left, "the next rule stays")


def test_a_line_that_another_rule_holds_is_kept(repo: Path) -> None:
    """A neighbour's case must not make this rule read as protected."""
    skill = repo / "src/claude/skills/demo"
    shared = "Say the DELTA token when the work is closed, and only then."
    main = skill / "SKILL.md"
    main.write_text(SKILL + f"\n## Other\n\n{shared}\n", encoding="utf-8")
    expect_equal(core.delete_rule(skill, "other").copies, 0)
    expect_equal(main.read_text(encoding="utf-8").count(shared), 1)


# --- the verdict ---


def test_one_case_that_falls_protects_the_rule_even_among_many() -> None:
    base = {f"C{i}": Tally(6, 6) for i in range(5)}
    cut = {**base, "C0": Tally(0, 6)}
    row = core.judge(base, cut, list(base))
    expect_equal((row["status"], row["protective_cases"]), ("protected", ["C0"]))


def test_level_score_is_not_protection() -> None:
    row = core.judge({"C": Tally(6, 6)}, {"C": Tally(3, 3)}, ["C"])
    expect_equal((row["status"], row["drop"]), ("unprotected", 0.0))


def test_a_rise_is_not_protection() -> None:
    row = core.judge({"C": Tally(3, 6)}, {"C": Tally(6, 6)}, ["C"])
    expect_equal((row["status"], row["drop"]), ("unprotected", -0.5))


def test_a_small_fall_needs_more_runs_then_counts_as_no_protection() -> None:
    early = core.judge({"C": Tally(6, 6)}, {"C": Tally(2, 3)}, ["C"])
    expect_equal((early["status"], early["confirm_cases"]), ("unknown", ["C"]))
    late = core.judge({"C": Tally(6, 6)}, {"C": Tally(5, 6)}, ["C"])
    expect_equal(late["status"], "unprotected")
    short = core.judge({"C": Tally(3, 3)}, {"C": Tally(2, 6)}, ["C"])
    expect_equal((short["status"], short["confirm_cases"]), ("unknown", ["C"]))


def test_an_unscored_case_is_unknown_not_a_pass_or_a_fall() -> None:
    base = {"A": Tally(6, 6), "B": Tally(6, 6)}
    row = core.judge(base, {"A": Tally(3, 3), "B": Tally(0, 0)}, ["A", "B"])
    expect_equal((row["status"], row["confirm_cases"]), ("unknown", ["B"]))


def test_a_large_fall_between_the_thresholds_stays_open() -> None:
    base = {f"C{i}": Tally(6, 6) for i in range(7)}
    row = core.judge(base, {**base, "C0": Tally(1, 6)}, list(base))
    expect_equal((row["status"], row["confirm_cases"]), ("unknown", ["C0"]))


def test_no_run_and_no_scope() -> None:
    expect_equal(core.judge({"C": Tally(6, 6)}, {}, ["C"])["status"], "not-run")
    expect_equal(core.judge({}, {}, [], whole=True)["status"], "unprotected")


def test_fall_p_matches_the_hand_count() -> None:
    expect_equal(core.fall_p(Tally(3, 3), Tally(0, 3)), 1 / 20)
    expect_equal(core.fall_p(Tally(3, 3), Tally(3, 3)), 1.0)


# --- run and report, end to end with a fake host ---


@pytest.mark.usefixtures("host")
def test_the_check_fires_on_a_known_good_rule_without_a_case(repo: Path, tmp_path: Path) -> None:
    """The acceptance control: `close` is a good rule, and only the train split has its case."""
    rows, held_out = measured(repo, tmp_path, "intro-2", "close")
    expect_equal(rows["close"]["status"], "unprotected")
    expect_equal(rows["intro-2"]["protective_cases"], ["C1"])
    argv = ["--root", str(repo), "check", str(held_out)]
    expect_equal(rs.main([*argv, "demo/close"]), 1)
    expect_equal(rs.main([*argv, "demo/intro-2"]), 0)
    expect_equal(rs.main([*argv, "demo/intro-2", "demo/close"]), 1)
    out = tmp_path / "train"
    for item in ("baseline", "skill", "close"):
        run(repo, out, item, "--runs", "6", "--split", "train")
    report(repo, out, tmp_path / "p2")
    train = ["--root", str(repo), "check", str(tmp_path / "p2/report.json"), "demo/close"]
    expect_equal(rs.main([*train, "--split", "train"]), 0)


def test_later_passes_leave_out_cases_that_cannot_fall(
    repo: Path, tmp_path: Path, host: Host
) -> None:
    rows, _ = measured(repo, tmp_path, "intro-2")
    expect_equal(sorted(rows["skill"]["cases"]), ["C1", "C2", "C3"])
    expect_equal(sorted(rows["intro-2"]["cases"]), ["C1", "C2"])
    expect_equal(rows["report"]["status"], "not-run")
    expect(all("--no-publish" in c for c in host.calls), "nothing is published")


@pytest.mark.usefixtures("host")
def test_order_is_enforced(repo: Path, tmp_path: Path) -> None:
    expect_equal(run(repo, tmp_path / "o", "skill"), 2)
    run(repo, tmp_path / "o", "baseline")
    expect_equal(run(repo, tmp_path / "o", "intro-2"), 2)


def test_dry_run_and_bad_names_spend_nothing(repo: Path, tmp_path: Path, host: Host) -> None:
    out = tmp_path / "o"
    expect_equal(run(repo, out, "baseline", "--dry-run"), 0)
    expect_equal(run(repo, out, "no-such-rule"), 2)
    expect_equal(run(repo, out, "baseline", "--case", "R1"), 2)
    expect_equal(run(repo, out, "baseline", "--split", "nope"), 2)
    expect_equal(host.calls, [])


def test_a_partial_pass_is_incomplete_and_never_scored(
    repo: Path, tmp_path: Path, host: Host
) -> None:
    out = tmp_path / "o"
    for item in ("baseline", "skill"):
        run(repo, out, item, "--runs", "6")
    host.partial = True
    expect_equal(run(repo, out, "intro-2", "--runs", "6"), 1)
    rows = {r["item"]: r for r in report(repo, out, tmp_path / "p")["corpora"][0]["items"]}
    expect_equal(rows["intro-2"]["status"], "not-run")


@pytest.mark.parametrize("raw", ["", "{", '{"cases": null}', '{"cases": []}'])
def test_a_host_that_dies_is_incomplete_and_not_a_config_error(
    repo: Path, tmp_path: Path, host: Host, raw: str
) -> None:
    host.raw = raw
    expect_equal(run(repo, tmp_path / "o", "baseline"), 1)


@pytest.mark.usefixtures("host")
def test_cases_the_baseline_left_out_are_unscored(repo: Path, tmp_path: Path) -> None:
    out = tmp_path / "o"
    for item in ("baseline", "skill", "intro-2", "intro-3"):
        run(repo, out, item, "--case", "C1")
    row = report(repo, out, tmp_path / "p")["corpora"][0]
    status = {i["item"]: i["status"] for i in row["items"]}
    expect_equal((status["intro-2"], status["intro-3"]), ("unknown", "unknown"))
    expect_equal(row["unscored_cases"], ["C2", "C3", "C4"])
    page = (tmp_path / "p/report.md").read_text(encoding="utf-8")
    expect("1 of 1 scored cases need the skill. No baseline score for 3: C2, C3, C4." in page, page)


@pytest.mark.usefixtures("host")
def test_a_corpus_with_no_passing_case_still_gets_a_report(repo: Path, tmp_path: Path) -> None:
    split = repo / "evals/skills/demo/split.json"
    split.write_text(json.dumps({"splits": {"sel": ["C4"]}}), encoding="utf-8")
    out = tmp_path / "o"
    for item in ("baseline", "skill"):
        expect_equal(run(repo, out, item), 0)
    rows = report(repo, out, tmp_path / "p")["corpora"][0]["items"]
    expect_equal({(r["status"], r["reason"]) for r in rows}, {("unprotected", "no case can fall")})


@pytest.mark.usefixtures("host")
def test_the_page_shows_each_verdict(repo: Path, tmp_path: Path) -> None:
    out = tmp_path / "o"
    for item in ("baseline", "skill"):
        run(repo, out, item, "--runs", "6")
    run(repo, out, "intro-2", "--runs", "6")
    run(repo, out, "report", "--runs", "1")
    run(repo, out, "close", "--runs", "1")
    report(repo, out, tmp_path / "p")
    page = (tmp_path / "p/report.md").read_text(encoding="utf-8").splitlines()
    for line in (
        "## demo (sel split)",
        "5 rules on 2026-12-25: 1 protected, 1 unprotected, 1 unknown, 2 not-run. "
        "2 of 4 scored cases need the skill. Cost $5.80.",
        "| Rule | Verdict | Mean drop | Cases | Reason |",
        "| `intro-2` | protected | +0.50 | C1 | 1 case(s) fall |",
        "| `report` | unknown | +0.50 | C2 | needs more runs |",
        "| `close` | unprotected | +0.00 |  | no case clearly falls |",
        "| `intro-1` | not-run |  |  | the rule was not deleted on this corpus |",
    ):
        expect(line in page, f"{line} not in {page}")


def test_the_scoring_import_leaves_no_trace() -> None:
    passmod.scoring.cache_clear()
    before = list(sys.path), {n for n in sys.modules if n.startswith("_skillopt")}
    passmod.scoring()
    after = list(sys.path), {n for n in sys.modules if n.startswith("_skillopt")}
    expect_equal(after, before)


def test_a_missing_run_directory_is_refused(repo: Path, tmp_path: Path) -> None:
    argv = ["--root", str(repo), "report", str(tmp_path / "typo"), "--out", str(tmp_path / "p")]
    expect_equal(rs.main(argv), 2)


def test_an_errored_baseline_case_makes_each_rule_unknown(
    repo: Path, tmp_path: Path, host: Host
) -> None:
    out = tmp_path / "o"
    host.error = "boom"
    run(repo, out, "baseline", "--case", "C1")
    host.error = None
    run(repo, out, "baseline", "--case", "C2", "--case", "C3", "--case", "C4")
    run(repo, out, "skill")
    run(repo, out, "intro-3")
    rows = {r["item"]: r for r in report(repo, out, tmp_path / "p")["corpora"][0]["items"]}
    expect_equal((rows["intro-3"]["status"], rows["intro-3"]["confirm_cases"]), ("unknown", ["C1"]))


@pytest.mark.usefixtures("host")
def test_screening_and_confirming_passes_are_pooled(repo: Path, tmp_path: Path) -> None:
    out = tmp_path / "o"
    for item in ("baseline", "skill"):
        run(repo, out, item, "--runs", "6")
    run(repo, out, "intro-2", "--runs", "1")
    run(repo, out, "intro-2", "--runs", "5", "--case", "C1")
    rows = {r["item"]: r for r in report(repo, out, tmp_path / "p")["corpora"][0]["items"]}
    expect_equal(rows["intro-2"]["cases"]["C1"], [6, 6, 0, 6])
    expect_equal(rows["intro-2"]["status"], "protected")


def test_errored_runs_do_not_protect(repo: Path, tmp_path: Path, host: Host) -> None:
    out = tmp_path / "o"
    for item in ("baseline", "skill"):
        run(repo, out, item, "--runs", "6")
    host.error = "boom"
    expect_equal(run(repo, out, "intro-2"), 1)
    rows = {r["item"]: r for r in report(repo, out, tmp_path / "p")["corpora"][0]["items"]}
    expect_equal(rows["intro-2"]["status"], "unknown")


@pytest.mark.usefixtures("host")
def test_changed_grader_between_passes_is_refused(repo: Path, tmp_path: Path) -> None:
    out = tmp_path / "o"
    run(repo, out, "baseline")
    write_grader(repo / "evals/skills/demo/C1", "token", 'type: "regex"\npattern: "easier"')
    run(repo, out, "skill")
    argv = ["--root", str(repo), "report", str(out), "--out", str(tmp_path / "p")]
    expect_equal(rs.main(argv), 2)


@pytest.mark.usefixtures("host")
def test_two_models_are_refused(repo: Path, tmp_path: Path) -> None:
    out = tmp_path / "o"
    out.mkdir()
    argv = ["--root", str(repo), "report", str(out), "--out", str(tmp_path / "p")]
    expect_equal(rs.main(argv), 2)
    run(repo, out, "baseline")
    run(repo, out, "skill", "--model", "other")
    expect_equal(rs.main(argv), 2)


@pytest.mark.usefixtures("host")
def test_a_skill_that_changed_after_the_passes_is_refused(repo: Path, tmp_path: Path) -> None:
    measured(repo, tmp_path)
    argv = ["--root", str(repo), "report", str(tmp_path / "runs"), "--out", str(tmp_path / "p")]
    skill = repo / "src/claude/skills/demo/SKILL.md"
    skill.write_text(SKILL + "\nmore\n", encoding="utf-8")
    expect_equal(rs.main(argv), 2)


@pytest.mark.usefixtures("host")
def test_check_refuses_stale_and_unmeasured_rules(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, path = measured(repo, tmp_path, "intro-2")
    argv = ["--root", str(repo), "check", str(path)]
    expect_equal(rs.main([*argv, "demo/nope"]), 1)
    expect_equal(rs.main([*argv, "other/intro-2"]), 1)
    expect_equal(rs.main([*argv, "demo/report"]), 1)
    skill = repo / "src/claude/skills/demo/SKILL.md"
    skill.write_text(SKILL.replace("Say the ALPHA", "Write the ALPHA"), encoding="utf-8")
    expect_equal(rs.main([*argv, "demo/intro-2"]), 1)
    expect("stale" in capsys.readouterr().out, "the reason is printed")
    skill.write_text(SKILL, encoding="utf-8")
    write_grader(repo / "evals/skills/demo/C1", "token", 'type: "regex"\npattern: "new"')
    expect_equal(rs.main([*argv, "demo/intro-2"]), 1)


@pytest.mark.usefixtures("host")
def test_check_refuses_a_moved_case_and_a_changed_or_missing_skill(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, path = measured(repo, tmp_path, "intro-2")
    argv = ["--root", str(repo), "check", str(path), "demo/intro-2"]
    expect_equal(rs.main(argv), 0)
    split = repo / "evals/skills/demo/split.json"
    before = split.read_text(encoding="utf-8")
    split.write_text(json.dumps({"splits": {"sel": ["C2"], "train": ["C1"]}}), encoding="utf-8")
    expect_equal(rs.main(argv), 1)
    split.write_text(json.dumps({"splits": {"sel": ["R1"]}}), encoding="utf-8")
    expect_equal(rs.main(argv), 1)
    split.write_text(before, encoding="utf-8")
    other = repo / "src/claude/skills/demo/references/more.md"
    other.write_text("changed", encoding="utf-8")
    capsys.readouterr()
    expect_equal(rs.main(argv), 0)
    expect("another file of the skill changed" in capsys.readouterr().out, "the note is printed")
    skill = repo / "src/claude/skills/demo/SKILL.md"
    skill.write_text(SKILL + "\nmore\n", encoding="utf-8")
    expect_equal(rs.main(argv), 1)
    (repo / "src/claude/skills/demo").rename(tmp_path / "gone")
    expect_equal(rs.main(argv), 1)


@pytest.mark.usefixtures("host")
def test_a_plugin_change_between_passes_and_broken_files_are_refused(
    repo: Path, tmp_path: Path
) -> None:
    out = tmp_path / "o"
    run(repo, out, "baseline")
    argv = ["--root", str(repo), "report", str(out), "--out"]
    (tmp_path / "file").write_text("x", encoding="utf-8")
    (repo / "src/claude/hook.py").write_text("new", encoding="utf-8")
    run(repo, out, "skill")
    expect_equal(rs.main([*argv, str(tmp_path / "p")]), 2)
    meta = out / "demo.sel/skill/1/survival.json"
    for broken in ("{", "{}"):
        meta.write_text(broken, encoding="utf-8")
        expect_equal(rs.main([*argv, str(tmp_path / "p")]), 2)


def test_check_refuses_a_file_that_is_not_a_report(repo: Path, tmp_path: Path) -> None:
    path = tmp_path / "x.json"
    row = {"skill": "demo", "split": "sel", "items": [{"item": "intro-2"}], "case_sha256": []}
    for bad in ({}, {"corpora": [row]}):
        path.write_text(json.dumps(bad), encoding="utf-8")
        expect_equal(rs.main(["--root", str(repo), "check", str(path), "demo/intro-2"]), 2)


def test_list_prints_each_rule(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    expect_equal(rs.main(["--root", str(repo), "list", "demo"]), 0)
    expect_equal(len(capsys.readouterr().out.splitlines()), 5)


@pytest.mark.parametrize("bad", [["--runs", "0"], ["--max-cost-usd", "nan"]])
def test_bad_numbers_are_refused(repo: Path, tmp_path: Path, bad: list[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        run(repo, tmp_path, "baseline", *bad)
    expect_equal(stop.value.code, 2)
