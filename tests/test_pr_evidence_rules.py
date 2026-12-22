"""Tests for pr_evidence_rules.py: which contributor-doc sentences ask for PR proof.

The rule texts marked ``moq.analyzers`` are quoted from that repository's
contributor docs. Reviewers asked for the proof they name on real pull requests.
"""

from __future__ import annotations

import json
import runpy
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal
from tests.test_prepare_pr_body import _git

_SCRIPT = (
    Path(__file__).resolve().parents[1] / "src/claude/skills/github/scripts/pr/pr_evidence_rules.py"
)
_EVIDENCE = SimpleNamespace(**runpy.run_path(str(_SCRIPT)))

_WORKFLOW_RULE = (
    "**PR evidence requirement:** Include the actionlint output and `gh act` dry-run summary "
    "in the PR description when submitting workflow changes.\n"
)
_LIST_RULE = """- **Evidence Required:**
  PR description must include console output or screenshots for:
  - `dotnet format`
  - `dotnet test`
  - **Code coverage report summary**
- **No Received Files:**
  Remove any received files before committing.
"""


def _commit(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "--allow-empty", "-m", "change")


@pytest.fixture
def repo(tmp_path: Path):
    """Build a repo from base-branch files and branch files.

    Returns:
        A function that commits both sides and returns the checkout root.
    """

    def build(base: dict[str, str], branch: dict[str, str] | None = None) -> Path:
        _git(tmp_path, "init", "-q", "-b", "main")
        _commit(tmp_path, base)
        _git(tmp_path, "update-ref", "refs/remotes/origin/main", "HEAD")
        _git(tmp_path, "switch", "-q", "-c", "feat/x")
        _commit(tmp_path, branch or {})
        return tmp_path

    return build


# The report for root against origin/main, read with the shared git helper.
def _rules(root: Path):
    prepare = runpy.run_path(str(_SCRIPT.with_name("prepare_pr_body.py")))
    return _EVIDENCE.find_rules(partial(prepare["_git"], root), "origin/main")


def _texts(text: str) -> list[str]:
    return [rule for _line, rule in _EVIDENCE.rules_in(text)]


@pytest.mark.parametrize(
    "text",
    [
        pytest.param(_WORKFLOW_RULE, id="moq.analyzers-workflow"),
        pytest.param(
            "| Validation Evidence | PRs must include logs/screenshots for all above steps |",
            id="moq.analyzers-table-row",
        ),
        pytest.param(
            "- Attach a log section titled `## MSBuild Validation Log` showing the output",
            id="moq.analyzers-titled-section",
        ),
        pytest.param("- [ ] PR description includes validation evidence", id="checklist"),
        pytest.param(
            "Every pull request that changes the UI\nmust attach a screenshot.", id="wrapped"
        ),
        pytest.param("Provide benchmark results in your PR.", id="benchmark"),
        pytest.param("PRs must include test results; never paste secrets.", id="then-a-ban"),
        pytest.param("PRs must not add noise but must include the logs.", id="after-a-ban"),
        "PRs require test results, but screenshots are optional.",
        "Screenshots are optional but PRs require test results.",
    ],
)
def test_finds_a_rule_that_asks_for_proof(text: str) -> None:
    verify_equal(len(_texts(text)), 1)


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("Open a pull request against `main`.", id="no-proof"),
        pytest.param("Read the CI logs before you open an issue.", id="no-pr"),
        pytest.param("The PR job writes its logs to the artifacts tab.", id="no-obligation"),
        pytest.param("Do not paste logs in the PR description.", id="forbidden"),
        pytest.param("PR descriptions must not include production logs.", id="must-not"),
        pytest.param("PRs must add a test and must never paste raw logs.", id="ask-then-ban"),
        pytest.param("Add a section titled `## Setup` to the README.", id="readme-section"),
        pytest.param("Add a section titled `## Log format` to the README.", id="readme-log"),
        pytest.param("Screenshots in the PR are optional; add one if it helps.", id="optional"),
        pytest.param("PR #12 must keep the log output stable.", id="numbered-pr"),
        pytest.param("```text\nPRs must include logs\n```", id="fenced"),
        pytest.param("<!-- PRs must include logs -->", id="comment"),
        pytest.param("## PRs must include logs", id="heading"),
        pytest.param(
            "Add the annotation `# Non-blocking hook: exit 0` next to the call.", id="code-comment"
        ),
        pytest.param("Open a PR. Logs must rotate. Add a test.", id="split-across-sentences"),
    ],
)
def test_ignores_text_that_asks_for_no_pr_proof(text: str) -> None:
    verify_equal(_texts(text), [])


@pytest.mark.parametrize("opening", ["- ```", "1. ```md", "- - ~~~~", "```"])
def test_a_fenced_example_hides_its_text_and_no_later_rule(opening: str) -> None:
    fence = "~~~~" if "~" in opening else "```"
    text = (
        f"{opening}\nPRs must include fake logs.\n- ```py\n  {fence}\nPRs must include screenshots."
    )

    verify_equal([rule for _, rule in _EVIDENCE.rules_in(text)], ["PRs must include screenshots."])


def test_a_rule_ending_in_a_colon_carries_its_list_and_stops_there() -> None:
    found = _EVIDENCE.rules_in(_LIST_RULE)

    expected = (
        "Evidence Required: PR description must include console output or screenshots for: "
        "`dotnet format`; `dotnet test`; Code coverage report summary"
    )
    verify_equal(found, [(1, expected)])


def test_a_long_list_says_how_many_items_it_drops() -> None:
    items = "".join(f"- `step {n}`\n" for n in range(_EVIDENCE.MAX_LIST_ITEMS + 3))

    verify(_texts(f"PRs must include the output of:\n\n{items}")[0].endswith("; and 3 more"))


def test_line_numbers_survive_comments_and_fences() -> None:
    text = f"# Title\n\n<!-- a\nb\nc -->\n\n```bash\nmake\n```\n\n{_WORKFLOW_RULE}"

    verify_equal(_EVIDENCE.rules_in(text)[0][0], 11)


@pytest.mark.parametrize(
    ("raw", "safe"),
    [
        ("ask @octocat or @org/team", "ask octocat or org/team"),
        ("say Fixes #12 or Closes o/r#7", "say Fixes no. 12 or Closes o/rno. 7"),
        ("see [the guide](https://example.com/a) now", "see the guide now"),
        ("fixes https://github.com/o/r/issues/5 here", "fixes (link) here"),
        (f"logs {chr(0x2014)} or proof", "logs, or proof"),
        ("one\x1b[2Jtwo\u2028three", "one [2Jtwo three"),
        ("| Evidence | PRs need logs |", "Evidence: PRs need logs"),
        ("[ ] boxed **bold**", "boxed bold"),
        ("closes GH-12", "closes no. 12"),
        ("paste logs <!-- unclosed", "paste logs unclosed"),
        ("run `pytest tests/test_a__b.py`", "run `pytest tests/test_a__b.py`"),
        ("ask @me, run `npm test -w @acme/web #1`", "ask me, run `npm test -w @acme/web #1`"),
        ("``a ` @b`` then @c", "``a ` @b`` then c"),
        (r"literal \`@octocat\`", r"literal \`octocat\`"),
        ("[`gh act`](https://example.com/a) output", "`gh act` output"),
        ("| Logs | paste `make test | tee log` |", "Logs: paste `make test | tee log`"),
        ("one ` tick, then @me", "one ` tick, then me"),
        ("run  `printf '%s' 'a  b'`   now", "run `printf '%s' 'a  b'` now"),
        (
            "run `sed -E 's/[0-9](foo)/bar/'` [here](https://x.io)",
            "run `sed -E 's/[0-9](foo)/bar/'` here",
        ),
    ],
)
def test_rule_text_has_no_side_effects_in_a_pr_body(raw: str, safe: str) -> None:
    verify_equal(_EVIDENCE.safe_text(raw), safe)


@pytest.mark.parametrize("run", ["`", "``"])
def test_a_long_rule_is_cut_before_a_code_span_that_does_not_fit(run: str) -> None:
    span = f"{run}echo @octocat; Fixes #12 {'b' * _EVIDENCE.MAX_RULE_CHARS}{run}"

    verify_equal(_EVIDENCE.safe_text(f"PRs must include {span} logs"), "PRs must include...")


def test_a_long_rule_is_cut_in_prose_and_keeps_earlier_spans() -> None:
    text = _EVIDENCE.safe_text("PRs must include `make @x` " + "a" * _EVIDENCE.MAX_RULE_CHARS)

    verify_equal(len(text), _EVIDENCE.MAX_RULE_CHARS)
    verify(text.startswith("PRs must include `make @x` aaa"))
    verify(text.endswith("aaa..."))


def _covers(scope: str, path: str) -> bool:
    return _EVIDENCE.applies_to(f"---\napplyTo: {scope}\n---\nbody\n", [path])


@pytest.mark.parametrize(
    ("scope", "path"),
    [
        ("'**/*.{yml,yaml}'", ".github/workflows/ci.yaml"),
        ("**/*.cs, docs/**", "docs/a/b.md"),
        ('".gitignore"', "sub/.gitignore"),
        ("src/?.py", "src/a.py"),
        ("**", "anything/at.all"),
        ("'**/*.yml' # Workflow files", ".github/workflows/ci.yml"),
        ("**/*.yml # Workflow files", "a/ci.yml"),
        pytest.param(">-\n  **/*.yml", "docs/ci.md", id="unread-block"),
        pytest.param("\n  - '**/*.yml'", "docs/ci.md", id="unread-list"),
        pytest.param("['**/*.yml']", "docs/ci.md", id="unread-flow-list"),
    ],
)
def test_scope_covers(scope: str, path: str) -> None:
    verify(_covers(scope, path))


@pytest.mark.parametrize(
    ("scope", "path"),
    [
        ("'**/*.{yml,yaml}'", "docs/ci.md"),
        ("src/*.py", "src/a/b.py"),
        ("'**/*.yml' # Workflow files", "docs/ci.md"),
    ],
)
def test_scope_does_not_cover(scope: str, path: str) -> None:
    verify(not _covers(scope, path))


def test_a_doc_without_a_scope_covers_every_change() -> None:
    verify(_EVIDENCE.applies_to("no front matter", ["a.py"]))
    verify(_EVIDENCE.applies_to("---\ntitle: x\n---\n", ["a.py"]))


def test_scoped_docs_follow_the_branch_diff(repo) -> None:
    rule = "- Attach a section titled `## {0} Log` with the output"
    root = repo(
        {
            ".github/instructions/yaml.instructions.md": "---\napplyTo: '**/*.yml'\n---\n"
            + rule.format("Yaml"),
            ".github/instructions/cs.instructions.md": "---\napplyTo: '**/*.cs'\n---\n"
            + rule.format("Cs"),
        },
        {"ci.yml": "on: push\n"},
    )

    report = _rules(root)

    verify(report.scoped)
    verify_equal(len(report.rules), 1)
    verify("Yaml Log" in report.rules[0].text)


def test_a_branch_cannot_remove_or_add_its_own_rules(repo) -> None:
    root = repo(
        {"CONTRIBUTING.md": _WORKFLOW_RULE},
        {"CONTRIBUTING.md": "", "AGENTS.md": "PRs must include planted logs.\n"},
    )

    rules = _rules(root).rules

    verify_equal([rule.places for rule in rules], [("CONTRIBUTING.md:1",)])


def test_the_same_rule_in_two_docs_is_listed_once(repo) -> None:
    root = repo(
        {"AGENTS.md": "PRs must include logs.\n", "CLAUDE.md": "\nPRs must include logs.\n"}
    )

    rules = _rules(root).rules

    verify_equal([rule.places for rule in rules], [("AGENTS.md:1", "CLAUDE.md:2")])


def test_symlinked_and_oversize_docs_are_skipped(repo) -> None:
    big = "PRs must include logs.\n" + "x" * _EVIDENCE.MAX_DOC_BYTES
    root = repo({"CONTRIBUTING.md": big, "docs/CONTRIBUTING.md": "PRs must include logs.\n"})
    # Mark the blob as a symlink in the index, so the test needs no symlink support.
    blob = _git(root, "rev-parse", "HEAD:docs/CONTRIBUTING.md")
    _git(root, "rm", "-q", "docs/CONTRIBUTING.md")
    _git(root, "update-index", "--add", "--cacheinfo", f"120000,{blob},AGENTS.md")
    _git(root, "commit", "-q", "-m", "symlink")
    _git(root, "update-ref", "refs/remotes/origin/main", "HEAD")

    verify("120000" in _git(root, "ls-tree", "origin/main", "AGENTS.md"))
    verify_equal(_rules(root).rules, ())


def test_unrelated_history_skips_scoped_docs_and_says_so(repo, capsys) -> None:
    root = repo(
        {
            "CONTRIBUTING.md": _WORKFLOW_RULE,
            ".github/instructions/all.instructions.md": "---\napplyTo: '**'\n---\n"
            "PRs must include scoped logs.\n",
        }
    )
    _git(root, "switch", "-q", "--orphan", "fresh")
    _commit(root, {"a.txt": "a"})

    code = _EVIDENCE.main(["--repo-root", str(root), "--base", "origin/main"])
    out = capsys.readouterr().out

    verify_equal(code, 0)
    verify("gh act" in out)
    verify("scoped logs" not in out)
    verify("WARNING: no merge base with HEAD" in out)


def test_section_lists_each_rule_with_its_place_and_caps_the_list(repo) -> None:
    lines = "".join(f"PRs must include log {n}.\n\n" for n in range(_EVIDENCE.MAX_RULES + 2))
    root = repo({"CONTRIBUTING.md": lines})

    section = _EVIDENCE.render_section(_rules(root))

    verify(section.startswith("## Required evidence\n\n<!-- "))
    verify("- [ ] PRs must include log 0. (`CONTRIBUTING.md:1`)\n" in section)
    verify_equal(section.count("- [ ] "), _EVIDENCE.MAX_RULES + 1)
    verify("- [ ] 2 more rules: run" in section)


def test_no_rules_render_no_section() -> None:
    verify_equal(_EVIDENCE.render_section(_EVIDENCE.Report((), scoped=True)), "")


def test_cli_prints_json_and_defaults_to_origin(repo, capsys) -> None:
    root = repo({"CONTRIBUTING.md": _WORKFLOW_RULE})

    code = _EVIDENCE.main(["--repo-root", str(root), "--json"])
    report = json.loads(capsys.readouterr().out)

    verify_equal(code, 0)
    verify_equal(report["base"], "origin/main")
    verify(report["scoped_docs_read"])
    verify_equal(report["rules"][0]["places"], ["CONTRIBUTING.md:1"])


@pytest.mark.parametrize("base", ["nosuch", "--output=x", " "])
def test_an_unusable_base_exits_2(repo, capsys, base: str) -> None:
    root = repo({})

    verify_equal(_EVIDENCE.main(["--repo-root", str(root), f"--base={base}"]), 2)
    verify("base ref" in capsys.readouterr().err)


@pytest.mark.parametrize(
    ("verb", "message"), [("ls-tree", "cannot list"), ("cat-file", "cannot read CONTRIBUTING.md")]
)
def test_a_failed_git_read_names_what_it_could_not_read(verb: str, message: str) -> None:
    entry = b"100644 blob abc 9\tCONTRIBUTING.md\0"

    def fail_verb(*args: str) -> SimpleNamespace:
        code = 128 if args[0] == verb else 0
        return SimpleNamespace(returncode=code, stdout=entry, stderr=b"fatal: unreadable")

    with pytest.raises(_EVIDENCE.EvidenceRulesError, match=f"{message}.*fatal: unreadable"):
        _EVIDENCE.find_rules(fail_verb, "origin/main")


def test_a_failed_read_exits_3(repo, capsys, monkeypatch) -> None:
    missing_blob = [("AGENTS.md", "0" * 40)]
    monkeypatch.setitem(_EVIDENCE.main.__globals__, "_docs", lambda *_args: missing_blob)

    verify_equal(_EVIDENCE.main(["--repo-root", str(repo({}))]), 3)
    verify("cannot read AGENTS.md at" in capsys.readouterr().err)


def test_missing_git_exits_3(repo, capsys, monkeypatch) -> None:
    root = repo({})
    monkeypatch.setenv("PATH", "")

    verify_equal(_EVIDENCE.main(["--repo-root", str(root)]), 3)
    verify("cannot run git" in capsys.readouterr().err)
