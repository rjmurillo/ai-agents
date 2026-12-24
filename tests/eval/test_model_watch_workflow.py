"""Tests that the model-release-benchmarks workflow keeps the safety contract the README states."""

from __future__ import annotations

import fnmatch
import re
import shlex
import string
from typing import TYPE_CHECKING

import yaml

from tests.eval.model_watch_helpers import (
    REPO,
    catalog,
    mw,
    registry_dict,
    run_main,
    write_baseline,
)
from tests.eval.model_watch_recorders import RecordingRun
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path

    from model_watch_registry import JsonObject

WORKFLOW = REPO / ".github" / "workflows" / "model-release-benchmarks.yml"
DEFAULT_BRANCH_GUARD = (
    "github.ref == format('refs/heads/{0}', github.event.repository.default_branch)"
)
VARIABLE_GUARD = "vars.MODEL_WATCH_LIVE == 'true'"
MIN_ACTIONS = 3
MIN_REPORT_FILES = 3
ARTIFACT_ROOT = "${{ runner.temp }}/model-watch/"
SHA_REF = re.compile(r"^[\w./-]+@[0-9a-f]{40}$")
LOADED: JsonObject = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
STEPS: list[JsonObject] = LOADED["jobs"]["watch"]["steps"]


def step(name_part: str) -> JsonObject:
    return next(s for s in STEPS if name_part in str(s["name"]))


def test_permissions_are_read_only_plus_issues_write_on_the_job() -> None:
    expect_equal(LOADED["permissions"], {"contents": "read"})
    expect_equal(LOADED["jobs"]["watch"]["permissions"], {"contents": "read", "issues": "write"})


def test_every_action_is_pinned_to_a_full_commit_sha() -> None:
    uses = [str(s["uses"]) for s in STEPS if "uses" in s]
    expect(len(uses) >= MIN_ACTIONS, f"found the checkout, python, and upload steps: {uses}")
    for ref in uses:
        expect(SHA_REF.match(ref) is not None, f"not pinned to a 40-hex SHA: {ref}")


def test_the_live_switch_and_the_key_are_both_guarded_twice() -> None:
    env = step("Detect")["env"]
    for name in ("MODEL_WATCH_LIVE", "ANTHROPIC_API_KEY"):
        expression = str(env[name])
        expect(DEFAULT_BRANCH_GUARD in expression, f"{name} lacks the default-branch guard")
        expect(VARIABLE_GUARD in expression, f"{name} lacks the repository variable guard")


def test_no_run_script_interpolates_an_expression() -> None:
    for item in STEPS:
        if "run" in item:
            expect("${{" not in str(item["run"]), f"expression inside run: {item['run']!r}")


def test_the_run_step_argv_parses_with_the_real_parser() -> None:
    template = string.Template(str(step("Detect")["run"]))
    command = template.safe_substitute(
        GITHUB_REPOSITORY="o/r",
        RUNNER_TEMP="runner-temp",
        MODEL_WATCH_ISSUES_REF="refs/heads/main",
    )
    argv = shlex.split(command)
    expect_equal(argv[:2], ["python3", "scripts/eval/model_watch.py"])
    expect((REPO / argv[1]).is_file(), f"the script exists: {argv[1]}")
    args = mw.build_parser().parse_args(argv[2:])
    expect_equal(args.command, "check")
    expect_equal((args.file_issues, args.repo), (True, "o/r"))
    expect_equal(args.out_dir, "runner-temp/model-watch")
    expect_equal(args.file_issues_ref, "refs/heads/main")


def test_the_issues_ref_is_the_default_branch_and_comes_from_env() -> None:
    env = step("Detect")["env"]
    expect_equal(
        env["MODEL_WATCH_ISSUES_REF"],
        "refs/heads/${{ github.event.repository.default_branch }}",
    )


def test_the_artifact_paths_cover_what_a_run_writes_and_not_the_corpus_results(
    tmp_path: Path,
) -> None:
    paths = str(step("Upload")["with"]["path"]).splitlines()
    globs = [p.removeprefix(ARTIFACT_ROOT) for p in paths]
    expect(all(p.startswith(ARTIFACT_ROOT) for p in paths), f"unexpected root: {paths}")
    write_baseline(tmp_path)
    model = catalog(**{"claude-opus-5-6": "2026-12-21"})
    expect_equal(
        run_main(tmp_path, registry_dict(), model, "--live", "--file-issues", run=RecordingRun()), 0
    )
    written = sorted(p.name for p in (tmp_path / "out").iterdir())
    results = [n for n in written if "--" in n]
    reports = [n for n in written if "--" not in n]
    expect(len(results) == 1 and len(reports) >= MIN_REPORT_FILES, f"a live run wrote: {written}")
    for name in reports:
        expect(any(fnmatch.fnmatch(name, g) for g in globs), f"{name} is not uploaded")
    for name in results:
        expect(not any(fnmatch.fnmatch(name, g) for g in globs), f"{name} must not upload")
