"""Tests for the head materialization and review findings of verify_dispatch_closure.py."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest import mock

import pytest

from scripts.ci import verify_dispatch_closure as vdc
from tests.ci.dispatch_closure_helpers import (  # noqa: F401
    CONFIG,
    GATE,
    HELPER,
    VERIFIER,
    git,
    rev,
    run,
    upstream_with_pr,
    write,
)
from tests.ci.dispatch_closure_runner import check, commit_on_base
from tests.lib.expectations import expect, expect_equal

CHECKER = "scripts/ci/_link_exemption.py"


class TestMaterializeHead:
    def test_the_head_is_written_from_the_object_store_with_no_git_directory(
        self, trees: tuple[Path, Path], tmp_path: Path
    ) -> None:
        base, _ = trees
        upstream, sha = upstream_with_pr(base, {HELPER: "X = 99\n"})
        dest = tmp_path / "out"

        vdc.materialize_head(base, 1, sha, dest, remote=str(upstream))

        assert (dest / HELPER).read_text(encoding="utf-8") == "X = 99\n"
        assert not (dest / ".git").exists()
        assert not (tmp_path / "out.index").exists()

    def test_export_ignore_in_the_heads_gitattributes_cannot_hide_a_file(
        self, trees: tuple[Path, Path], tmp_path: Path
    ) -> None:
        base, _ = trees
        upstream, sha = upstream_with_pr(
            base, {HELPER: "X = 99\n"}, attributes=f"{HELPER} export-ignore\n"
        )
        dest = tmp_path / "out"

        vdc.materialize_head(base, 1, sha, dest, remote=str(upstream))

        assert (dest / HELPER).is_file()

    def test_a_head_that_moved_since_the_event_aborts(
        self, trees: tuple[Path, Path], tmp_path: Path
    ) -> None:
        base, _ = trees
        upstream, _sha = upstream_with_pr(base, {HELPER: "X = 99\n"})

        with pytest.raises(vdc.DispatchClosureError, match="head moved"):
            vdc.materialize_head(base, 1, "a" * 40, tmp_path / "out", remote=str(upstream))

    @pytest.mark.parametrize("sha", ["", "HEAD", "abc", "A" * 40, "--upload-pack=x", "a" * 39])
    def test_a_malformed_sha_is_refused_before_any_git_call(
        self, trees: tuple[Path, Path], tmp_path: Path, sha: str
    ) -> None:
        base, _ = trees

        with pytest.raises(vdc.DispatchClosureError, match="not a full commit id"):
            vdc.materialize_head(base, 1, sha, tmp_path / "out")

    def test_a_missing_pull_request_ref_is_a_configuration_error(
        self, trees: tuple[Path, Path], tmp_path: Path
    ) -> None:
        base, _ = trees
        upstream, sha = upstream_with_pr(base, {HELPER: "X = 99\n"})

        with pytest.raises(vdc.DispatchClosureError, match="fetch failed"):
            vdc.materialize_head(base, 7, sha, tmp_path / "out", remote=str(upstream))

    def test_every_git_call_reading_the_head_carries_the_inert_configuration(
        self, trees: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        base, _ = trees
        upstream, sha = upstream_with_pr(base, {HELPER: "X = 99\n"})
        spy = mock.Mock(wraps=subprocess.run)
        monkeypatch.setattr(vdc.subprocess, "run", spy)

        vdc.materialize_head(base, 1, sha, tmp_path / "out", remote=str(upstream))

        calls = [list(c.args[0]) for c in spy.call_args_list]
        git_calls = [c for c in calls if c[0] == "git"]
        assert [c[c.index("core.fsmonitor=false") - 1] for c in git_calls] == ["-c"] * len(
            git_calls
        )
        assert all("core.hooksPath=/dev/null" in c for c in git_calls)
        assert {c[5] for c in git_calls} == {"fetch", "rev-parse", "read-tree", "checkout-index"}

    def test_main_verifies_a_head_it_fetched_itself(
        self, trees: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
    ) -> None:
        base, _ = trees
        upstream, sha = upstream_with_pr(base, {HELPER: "X = 99\n"})

        code = vdc.main(
            [
                "--tool-root",
                str(base),
                "--head-sha",
                sha,
                "--pull-number",
                "1",
                "--remote",
                str(upstream),
                "--json",
            ]
        )

        assert code == vdc.EXIT_DIFFERS
        assert json.loads(capsys.readouterr().out)["changed"] == [HELPER]

    @pytest.mark.parametrize(
        "extra",
        [[], ["--head-sha", "a" * 40], ["--pull-number", "1"]],
    )
    def test_main_needs_a_head_root_or_a_sha_and_a_number(
        self, trees: tuple[Path, Path], extra: list[str], capsys: pytest.CaptureFixture[str]
    ) -> None:
        base, _ = trees

        code = vdc.main(["--tool-root", str(base), *extra])

        assert code == vdc.EXIT_CONFIG
        assert "give --head-root" in capsys.readouterr().err


class TestSecurityReviewFindings:
    """Findings from the security review of this change, each with its fix."""

    def test_a_symlink_the_head_adds_is_reported_even_when_its_bytes_match(
        self, trees: tuple[Path, Path]
    ) -> None:
        _, head = trees
        (head / "alias.py").symlink_to(head / HELPER)

        report = run(trees)

        assert report.symlinks == ["alias.py"]
        assert not report.clean

    def test_a_symlink_the_base_already_has_is_not_reported(self, trees: tuple[Path, Path]) -> None:
        base, head = trees
        (base / "existing_link.py").symlink_to("README.md")
        git(base, "add", "-A")
        git(base, "commit", "-q", "-m", "link")
        git(head, "checkout", "--detach", "-q", "--force", rev(base))

        assert run(trees).symlinks == []

    def test_a_dispatched_file_replaced_by_a_symlink_to_identical_bytes_is_reported(
        self, trees: tuple[Path, Path]
    ) -> None:
        _, head = trees
        original = (head / HELPER).read_bytes()
        (head / HELPER).unlink()
        (head / "elsewhere.py").write_bytes(original)
        (head / HELPER).symlink_to(head / "elsewhere.py")

        assert HELPER in run(trees).symlinks

    def test_the_output_never_prints_a_control_character_raw(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        report = vdc.Report(
            examined=1, changed=["a.py\n::error::forged"], unresolved=["b\r\x1b[31m"]
        )

        vdc._print(report, as_json=False)

        out = capsys.readouterr().out
        assert "::error::forged" in out
        assert all(not line.startswith("::") for line in out.splitlines())
        assert "\x1b" not in out
        assert "\r" not in out

    @pytest.mark.parametrize(
        ("raw", "escaped"),
        [
            ("a\nb", "a\\x0ab"),
            ("tab\there", "tab\\x09here"),
            ("del\x7f", "del\\x7f"),
            ("caf\u00e9", "caf\\xe9"),
        ],
    )
    def test_plain_escapes_controls_and_non_ascii(self, raw: str, escaped: str) -> None:
        assert vdc._plain(raw) == escaped

    def test_a_head_gitattributes_eol_conversion_cannot_fake_a_change_or_hide_one(
        self, trees: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Compared by blob id, an eol attribute in the head changes neither answer."""
        base, _ = trees
        upstream, sha = upstream_with_pr(base, {}, attributes=f"{HELPER} text eol=crlf\n")

        code = vdc.main(
            [
                "--tool-root",
                str(base),
                "--head-sha",
                sha,
                "--pull-number",
                "1",
                "--remote",
                str(upstream),
                "--json",
            ]
        )

        assert code == vdc.EXIT_OK
        assert json.loads(capsys.readouterr().out)["changed"] == []

    def test_a_real_edit_is_still_reported_by_blob_id(
        self, trees: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
    ) -> None:
        base, _ = trees
        upstream, sha = upstream_with_pr(base, {HELPER: "X = 2\n"})

        vdc.main(
            [
                "--tool-root",
                str(base),
                "--head-sha",
                sha,
                "--pull-number",
                "1",
                "--remote",
                str(upstream),
                "--json",
                "--advisory",
            ]
        )

        assert json.loads(capsys.readouterr().out)["changed"] == [HELPER]

    def test_head_root_and_head_sha_together_are_refused(
        self, trees: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
    ) -> None:
        base, head = trees

        code = vdc.main(
            [
                "--tool-root",
                str(base),
                "--head-root",
                str(head),
                "--head-sha",
                "a" * 40,
                "--pull-number",
                "1",
            ]
        )

        assert code == vdc.EXIT_CONFIG
        assert "not both" in capsys.readouterr().err

    def test_the_fetch_declines_to_recurse_into_submodules(
        self, trees: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        base, _ = trees
        upstream, sha = upstream_with_pr(base, {HELPER: "X = 99\n"})
        spy = mock.Mock(wraps=subprocess.run)
        monkeypatch.setattr(vdc.subprocess, "run", spy)

        vdc.materialize_head(base, 1, sha, tmp_path / "out", remote=str(upstream))

        seen = [list(c.args[0]) for c in spy.call_args_list]
        fetch = next(c for c in seen if "fetch" in c)
        assert "--no-recurse-submodules" in fetch


class TestNoSystemGitConfig:
    def test_every_git_call_ignores_system_and_global_configuration(
        self, trees: tuple[Path, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        base, _ = trees
        upstream, sha = upstream_with_pr(base, {HELPER: "X = 99\n"})
        spy = mock.Mock(wraps=subprocess.run)
        monkeypatch.setattr(vdc.subprocess, "run", spy)

        vdc.materialize_head(base, 1, sha, tmp_path / "out", remote=str(upstream))

        envs = [c.kwargs.get("env") for c in spy.call_args_list if c.args[0][0] == "git"]
        assert envs
        assert all(e is not None and e["GIT_CONFIG_NOSYSTEM"] == "1" for e in envs)
        assert all(e is not None and e["GIT_CONFIG_GLOBAL"] == "/dev/null" for e in envs)


@pytest.fixture
def run_with_output(trees, tmp_path, monkeypatch):
    # Runs ``main`` on an edit, as the workflow does, and reads what it hands over.

    def run_main(edit: dict[str, str]):
        upstream, sha = upstream_with_pr(trees[0], edit)
        output = tmp_path / "github_output"
        monkeypatch.setenv("GITHUB_OUTPUT", str(output))
        argv = ["--tool-root", str(trees[0]), "--head-sha", sha, "--pull-number", "1"]
        code = vdc.main([*argv, "--remote", str(upstream), "--github-output"])
        [line] = output.read_text(encoding="utf-8").splitlines()
        return code, json.loads(line.removeprefix("report="))

    return run_main


def test_a_finding_is_handed_over_and_still_exits_1(run_with_output, capsys) -> None:
    code, report = run_with_output({VERIFIER: "X = 2\n"})

    expect_equal((code, report["clean"]), (vdc.EXIT_DIFFERS, False))
    expect_equal(report["found"]["changed"], [VERIFIER])
    log = capsys.readouterr().out
    expect("reported here by design" in log, log)
    expect("changes the checker itself" not in log, log)


def test_a_clean_head_is_handed_over_with_no_remedy(run_with_output, capsys) -> None:
    code, report = run_with_output({"README.md": "edited\n"})

    expect_equal((code, report["clean"]), (vdc.EXIT_OK, True))
    expect("reported here by design" not in capsys.readouterr().out, "a remedy was printed")


def test_a_gate_change_says_which_copy_ran(run_with_output, capsys) -> None:
    _, report = run_with_output({GATE: "X = 2\n"})

    expect_equal(report["found"]["checker_changed"], [GATE])
    expect("changes the checker itself" in capsys.readouterr().out, "no checker remedy")


@pytest.mark.parametrize("target", [None, "missing/dir/out"])
def test_an_unwritable_output_keeps_the_verdict(target, trees, tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    if target:
        monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / target))
    (trees[1] / VERIFIER).write_text("X = 2\n", encoding="utf-8")

    code = vdc.main(["--tool-root", str(trees[0]), "--head-root", str(trees[1]), "--github-output"])

    expect_equal(code, vdc.EXIT_DIFFERS)
    expect("the report was not written" in capsys.readouterr().err, "no note was printed")


def test_a_changed_or_deleted_checker_file_is_named_but_is_not_a_finding(trees, capsys) -> None:
    base = trees[0]
    write(base, CHECKER, "OLD = 1\n")
    commit_on_base(base, "add the checker")
    upstream, sha = upstream_with_pr(base, {CHECKER: "NEW = 1\n"})
    changed = check(base, upstream, sha, capsys)
    git(upstream, "rm", "-q", CHECKER)
    git(upstream, "commit", "-q", "-m", "delete the checker")
    git(upstream, "update-ref", "refs/pull/1/head", rev(upstream))
    deleted = check(base, upstream, rev(upstream), capsys)

    for report in (changed, deleted):
        expect_equal((report["checker_changed"], report["code"]), ([CHECKER], vdc.EXIT_OK))


@pytest.mark.parametrize("before", ["OLD = 1\n", None], ids=["base-moved", "base-added"])
def test_a_checker_file_that_only_the_base_touched_is_not_named(before, trees, capsys) -> None:
    base = trees[0]
    if before:
        write(base, CHECKER, before)
        commit_on_base(base, "add the checker")
    upstream, sha = upstream_with_pr(base, {VERIFIER: "X = 2\n"})
    write(base, CHECKER, "NEWER = 1\n")
    commit_on_base(base, "touch the checker after the branch point")

    report = check(base, upstream, sha, capsys)

    expect_equal((report["changed"], report["checker_changed"]), ([VERIFIER], []))


def test_every_file_the_verifier_loads_is_listed_as_checker_code() -> None:
    root = Path(vdc.__file__).resolve().parents[2]
    loaded = {
        str(Path(value.__file__).relative_to(root))
        for value in vars(vdc).values()
        if getattr(value, "__name__", "").startswith("vdc_")
    }

    own = {"scripts/ci/verify_dispatch_closure.py", GATE, "templates/platforms/binplace.yaml"}
    expect_equal(loaded | own, set(vdc.closure_report.CHECKER_FILES))
    missing = [path for path in vdc.closure_report.CHECKER_FILES if not (root / path).is_file()]
    expect_equal(missing, [])
