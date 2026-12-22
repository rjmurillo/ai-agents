"""Tests for pr_evidence_rules.py: which contributor-doc sentences ask for PR proof.

The rule texts marked ``moq.analyzers`` are quoted from that repository's
contributor docs. Reviewers asked for the proof they name on real pull requests.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

_PR_SCRIPTS = Path(__file__).resolve().parents[1] / "src/claude/skills/github/scripts/pr"
_SPEC = importlib.util.spec_from_file_location(
    "pr_evidence_rules", _PR_SCRIPTS / "pr_evidence_rules.py"
)
if _SPEC is None or _SPEC.loader is None:
    raise ImportError(_PR_SCRIPTS)
_EVIDENCE = importlib.util.module_from_spec(_SPEC)
sys.modules["pr_evidence_rules"] = _EVIDENCE
_SPEC.loader.exec_module(_EVIDENCE)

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


def _git(root: Path, *args: str) -> str:
    identity = ("-c", "user.name=t", "-c", "user.email=t@example.invalid")
    completed = subprocess.run(
        ["git", *identity, "-c", "commit.gpgsign=false", "-C", str(root), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return completed.stdout.strip()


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


def test_a_ban_that_also_demands_proof_is_a_rule() -> None:
    verify_equal(len(_texts("PRs must include test results; never paste secrets.")), 1)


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
    ],
)
def test_rule_text_has_no_side_effects_in_a_pr_body(raw: str, safe: str) -> None:
    verify_equal(_EVIDENCE.safe_text(raw), safe)


def test_long_rule_text_is_cut_without_an_open_code_span() -> None:
    text = _EVIDENCE.safe_text("a" * (_EVIDENCE.MAX_RULE_CHARS - 10) + " `" + "b" * 50 + "`")

    verify(text.endswith("`..."))
    verify_equal(text.count("`"), 2)


@pytest.mark.parametrize(
    ("scope", "path", "covered"),
    [
        ("'**/*.{yml,yaml}'", ".github/workflows/ci.yaml", True),
        ("'**/*.{yml,yaml}'", "docs/ci.md", False),
        ("**/*.cs, docs/**", "docs/a/b.md", True),
        ('".gitignore"', "sub/.gitignore", True),
        ("src/*.py", "src/a/b.py", False),
        ("src/?.py", "src/a.py", True),
        ("**", "anything/at.all", True),
    ],
)
def test_apply_to_scope(scope: str, path: str, covered: bool) -> None:
    text = f"---\napplyTo: {scope}\n---\nbody\n"

    verify_equal(_EVIDENCE.applies_to(text, [path]), covered)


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

    report = _EVIDENCE.find_rules(root, "origin/main")

    verify(report.scoped)
    verify_equal(len(report.rules), 1)
    verify("Yaml Log" in report.rules[0].text)


def test_a_branch_cannot_remove_or_add_its_own_rules(repo) -> None:
    root = repo(
        {"CONTRIBUTING.md": _WORKFLOW_RULE},
        {"CONTRIBUTING.md": "", "AGENTS.md": "PRs must include planted logs.\n"},
    )

    rules = _EVIDENCE.find_rules(root, "origin/main").rules

    verify_equal([rule.places for rule in rules], [("CONTRIBUTING.md:1",)])


def test_the_same_rule_in_two_docs_is_listed_once(repo) -> None:
    root = repo(
        {"AGENTS.md": "PRs must include logs.\n", "CLAUDE.md": "\nPRs must include logs.\n"}
    )

    rules = _EVIDENCE.find_rules(root, "origin/main").rules

    verify_equal([rule.places for rule in rules], [("AGENTS.md:1", "CLAUDE.md:2")])


def test_symlinked_and_oversize_docs_are_skipped(repo) -> None:
    big = "PRs must include logs.\n" + "x" * _EVIDENCE._MAX_DOC_BYTES
    root = repo({"CONTRIBUTING.md": big, "docs/CONTRIBUTING.md": "PRs must include logs.\n"})
    # Mark the blob as a symlink in the index, so the test needs no symlink support.
    blob = _git(root, "rev-parse", "HEAD:docs/CONTRIBUTING.md")
    _git(root, "rm", "-q", "docs/CONTRIBUTING.md")
    _git(root, "update-index", "--add", "--cacheinfo", f"120000,{blob},AGENTS.md")
    _git(root, "commit", "-q", "-m", "symlink")
    _git(root, "update-ref", "refs/remotes/origin/main", "HEAD")

    verify("120000" in _git(root, "ls-tree", "origin/main", "AGENTS.md"))
    verify_equal(_EVIDENCE.find_rules(root, "origin/main").rules, ())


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

    section = _EVIDENCE.render_section(_EVIDENCE.find_rules(root, "origin/main"))

    verify(section.startswith("## Required evidence\n\n<!-- "))
    verify("- [ ] PRs must include log 0. (`CONTRIBUTING.md:1`)\n" in section)
    verify_equal(section.count("- [ ] "), _EVIDENCE.MAX_RULES + 1)
    verify("- [ ] 2 more rules: run" in section)


def test_no_rules_render_no_section() -> None:
    verify_equal(_EVIDENCE.render_section(_EVIDENCE.Report((), True)), "")


def test_cli_prints_json_and_defaults_to_origin(repo, capsys) -> None:
    root = repo({"CONTRIBUTING.md": _WORKFLOW_RULE})

    code = _EVIDENCE.main(["--repo-root", str(root), "--json"])
    report = json.loads(capsys.readouterr().out)

    verify_equal(code, 0)
    verify_equal(report["base"], "origin/main")
    verify_equal(report["scoped_docs_read"], True)
    verify_equal(report["rules"][0]["places"], ["CONTRIBUTING.md:1"])


@pytest.mark.parametrize("base", ["nosuch", "--output=x", " "])
def test_an_unusable_base_exits_2(repo, capsys, base: str) -> None:
    root = repo({})

    verify_equal(_EVIDENCE.main(["--repo-root", str(root), f"--base={base}"]), 2)
    verify("is not a commit in this clone" in capsys.readouterr().err)


@pytest.mark.parametrize(
    ("verb", "message"), [("ls-tree", "cannot list"), ("cat-file", "cannot read CONTRIBUTING.md")]
)
def test_a_failed_git_read_exits_3(repo, capsys, monkeypatch, verb: str, message: str) -> None:
    root = repo({"CONTRIBUTING.md": _WORKFLOW_RULE})
    real_git = _EVIDENCE._git

    def fail_verb(cwd: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
        if verb in args:
            return subprocess.CompletedProcess(args, 128, b"", b"fatal: unreadable")
        return real_git(cwd, *args)

    monkeypatch.setattr(_EVIDENCE, "_git", fail_verb)

    verify_equal(_EVIDENCE.main(["--repo-root", str(root)]), 3)
    verify(message in capsys.readouterr().err)


def test_missing_git_exits_3(repo, capsys, monkeypatch) -> None:
    root = repo({})
    monkeypatch.setenv("PATH", "")

    verify_equal(_EVIDENCE.main(["--repo-root", str(root)]), 3)
    verify("cannot run git" in capsys.readouterr().err)
