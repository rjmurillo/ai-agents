"""One gateway run per eval runner on the `claude-cli` cell (issue #7646).

Each case calls the runner's own entry point with a small input. Only the
`claude` process is faked, so the credential order, the child environment, and
the transport record are the real ones. Every runner must write payer `gateway`
and the gateway host next to its scores, print the same line on stderr, and
write the token nowhere.
"""

from __future__ import annotations

import contextlib
import importlib.util
import json
import shutil
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from tests.eval import test_claude_skill_harness as skill_harness
from tests.eval import test_third_party_gap_replay as gap
from tests.eval._actionability_arms_test_support import aa, make_row, write_corpus_file
from tests.eval._cli_transport_test_support import _cli_transport, claude_payload
from tests.eval._credential_test_support import reset_cache
from tests.eval._gateway_test_support import (
    GATEWAY_TOKEN,
    MODEL,
    clear_claude_env,
    export_gateway,
)
from tests.eval._runtime_parity_test_support import (
    FixedResponseRunner,
    corpus_with_instructions,
    parity,
)
from tests.eval.code_review_catch_rate_helpers import cli
from tests.eval.test_eval_e2e_delivery import _valid_fixture
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from types import ModuleType

_skill_harness: Any = skill_harness
harness = _skill_harness.harness
_stream = _skill_harness.stream

REPO_ROOT = Path(__file__).resolve().parents[2]
_EVAL_DIR = REPO_ROOT / "scripts" / "eval"
_PROXY = "http://user:proxy-secret@proxy.example:3128"

#: One answer that each runner can read: a judge verdict, a score, or a pick.
_ANSWER = json.dumps(
    {
        "verdict": "PASS",
        "correctness": 4,
        "accuracy": 4,
        "depth": 4,
        "specificity": 4,
        "score": 4,
        "reason": "ok",
        "is_actionable": True,
        "confidence": 0.9,
        "findings": [],
        "answer": "ok",
        "grade": "full",
        "edges_caught": [],
        "edges_missed": [],
        "reasoning": "ok",
    }
)

Report = Callable[[str], dict]


def load(script: str) -> ModuleType:
    path = _EVAL_DIR / script
    if not path.exists():
        path = REPO_ROOT / "evals" / script
    sys.path.insert(0, str(_EVAL_DIR))
    try:
        name = "transport_case_" + path.stem.replace("-", "_")
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            pytest.fail(f"no loader for {path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(_EVAL_DIR))


@pytest.fixture
def hub_run(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """Export a gateway shell, and a `claude` process that answers every call.

    Returns:
        The monkeypatch, for further changes in the test.
    """
    clear_claude_env(monkeypatch)
    export_gateway(monkeypatch)
    monkeypatch.setenv("EVAL_PROVIDER", "claude-subscription")
    monkeypatch.setenv("HTTPS_PROXY", _PROXY)
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(harness, "ambient_instruction_paths", lambda _start: [])
    monkeypatch.setattr(harness.workspace, "require_version", lambda *_: None)
    process = _cli_transport.subprocess
    real_run = process.run

    def run(argv: list[str], **kwargs: str | float | dict[str, str] | None):
        if Path(argv[0]).name != "claude":
            return real_run(argv, **kwargs)
        model = argv[argv.index("--model") + 1]
        streamed = "stream-json" in argv
        out = _stream(_ANSWER, model=model) if streamed else claude_payload(model, _ANSWER)
        return process.CompletedProcess(argv, 0, out, "")

    monkeypatch.setattr(_cli_transport.subprocess, "run", run)
    return monkeypatch


def _write_json(path: Path, value: dict | list) -> str:
    path.write_text(json.dumps(value), encoding="utf-8")
    return str(path)


def e2e_fixture_file(directory: Path) -> str:
    return _write_json(directory / "f.json", [_valid_fixture()])


def _call_main(module: ModuleType, argv: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """Run `main` the way the command line does. Its exit code is not the subject."""
    monkeypatch.setattr(sys, "argv", [module.__name__, *argv])
    with contextlib.suppress(SystemExit):
        module.main()


class Case:
    """What one runner is given, and where it leaves its result."""

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.tmp = tmp_path
        self.patch = monkeypatch
        self.out = tmp_path / "out.json"

    def main(
        self, script: str, *argv: str, **attributes: Path | Callable[..., Path | str | list | tuple]
    ) -> None:
        module = load(script)
        for name, value in attributes.items():
            self.patch.setattr(module, name, value)
        _call_main(module, list(argv), self.patch)

    def result(self, *keys: str) -> dict:
        found: Any = json.loads(self.out.read_text(encoding="utf-8"))
        for key in keys:
            found = found[key]
        return found

    def rows(self) -> list[dict]:
        lines = self.out.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines]

    def under_tmp(self, path: Path) -> Path:
        """Stand-in for a runner's repo guard: new files go to the test directory."""
        return path if path.is_file() else self.tmp / path.relative_to(REPO_ROOT)


def _agents(case: Case) -> dict:
    prompt = {"prompt": "Say hello.", "expected": "A greeting."}
    prompts = _write_json(case.tmp / "p.json", {"analyst": [prompt]})
    argv = ["--agent", "analyst", "--prompts-file", prompts, "--runs", "1"]
    case.main("eval-agents.py", *argv, "--output", str(case.out))
    return case.result()


def _knowledge(case: Case) -> dict:
    prompts = _write_json(
        case.tmp / "p.json", {"github": [{"prompt": "Say hello.", "expected": "hello"}]}
    )
    argv = ["--skill", "github", "--prompts-file", prompts, "--runs", "1"]
    case.main("eval-knowledge-integration.py", *argv, "--output", str(case.out))
    return case.result()


def _e2e(case: Case) -> dict:
    fixtures = e2e_fixture_file(case.tmp)
    argv = ["--fixtures", fixtures, "--agents", "orchestrator", "--runs", "1"]
    case.main("eval-e2e-delivery.py", *argv, "--output", str(case.out))
    return case.result("report")


def _oneshot(case: Case) -> dict:
    argv = ["--hardest-n", "1", "--report", str(case.out)]
    case.main("eval-oneshot-vs-shipped.py", *argv, _resolve_repo_child=lambda raw, **_: Path(raw))
    return case.result()


def _asymmetry(case: Case) -> dict:
    case.main(
        "eval-reviewer-asymmetry.py",
        *["--trials", "1", "--output", str(case.out)],
        load_template=lambda _path, ref: f"Review it. {ref}",
    )
    return case.result()


def _overlap(case: Case) -> dict:
    prompt = [{"prompt": "Say hello.", "expected": "hello"}]
    pairs = {"pairs": [["github", "memory"]], "prompts": {"github": prompt, "memory": prompt}}
    argv = ["--pairs", _write_json(case.tmp / "pairs.json", pairs), "--run-id", "t"]
    case.main(
        "eval-skill-overlap.py",
        *argv,
        REPORTS_DIR=case.tmp,
        require_skill_dir=lambda name, _root: Path(name),
        load_skill_context=lambda path: f"Knowledge of {path}.",
    )
    case.out = case.tmp / "overlap-t" / "matrix.json"
    return case.result()


def adr_catch_rate(case: Case, *extra: str) -> dict:
    module = load("eval_adr_review_catch_rate.py")
    entry = module.core.load_corpus(REPO_ROOT / module.DEFAULT_CORPUS).entries[0]
    # A shallow clone does not have the commits of the corpus.
    text = "\n".join([entry.anchor, *(item.find for item in entry.evidence)])
    argv = ["--entries", entry.id, "--arms", "unassisted", "--output", str(case.out), *extra]
    case.main("eval_adr_review_catch_rate.py", *argv, git_show=lambda *_: text)
    return case.result("meta")


def _code_review_catch_rate(case: Case) -> dict:
    args = cli.parse_args(["--output", str(case.out)])
    corpus = cli.core.load_corpus(REPO_ROOT / args.corpus)
    job = cli.Job(corpus.entries[0].id, 0, "Review.", "diff", ("a.py",), "logic-error")
    cli.execute(args, [job], corpus, None, cli.Usage())
    expect(
        case.result("meta")["cost"].startswith("gateway at 127.0.0.1:8319"),
        'not true: case.result("meta")["cost"].startswith("gateway at 127.0.0.1:83...',
    )
    return case.result("meta")


def _skill_router(case: Case) -> dict:
    item = {
        "fixture": {"id": "R1", "candidates": ["memory", "github"], "correct": "github"},
        "prompts": {"before": "Pick one.", "after": "Pick one now."},
    }
    with case.out.open("w", encoding="utf-8") as stdout:
        case.patch.setattr(sys, "stdout", stdout)
        case.main(
            "eval_skill_router.py",
            *["--fixtures", "unused.json"],
            load_fixtures=lambda _path: [item["fixture"]],
            build_plan=lambda _fixtures, _root: [item],
            check_identical_arms=lambda _plan: [],
        )
    return case.result()


def _third_party_gap(case: Case) -> dict:
    write_corpus: Any = gap.corpus
    corpus = write_corpus.__wrapped__(case.tmp)
    gap.replay.main(gap.args(corpus, "--output", str(case.out)), None, gap.git)
    return case.result("meta")


def _bootstrap_replay(case: Case) -> dict:
    prompt = {"case_id": "C1", "condition": "baseline", "split": "train", "system": "", "user": "x"}
    prompts = _write_json(case.tmp / "p.jsonl", prompt)
    case.main("skill_bootstrap_replay.py", "run", "--prompts", prompts, "--out", str(case.out))
    return case.rows()[0]


def _actionability(case: Case) -> dict:
    corpus = write_corpus_file(case.tmp, [make_row("H0")])
    argv = ["predict", "--corpus", str(corpus), "--split", "heldout", "--model", MODEL]
    aa.main([*argv, "--output", str(case.out)])
    return case.rows()[0]


def _rule_activation(case: Case) -> dict:
    scenarios = json.loads(
        (REPO_ROOT / "tests/evals/rule-scenarios/efficiency.json").read_text(encoding="utf-8")
    )
    first = scenarios["scenarios"][0]["id"]
    path = str(REPO_ROOT / "tests/evals/rule-scenarios/efficiency.json")
    argv = ["--scenarios", path, "--scenario-id", first, "--output", str(case.out)]
    case.main("eval-rule-activation.py", *argv)
    return case.result()


def _variance(case: Case) -> dict:
    fixtures = "evals/security-spike/fixtures"
    for folder in (fixtures, "templates/agents"):
        shutil.copytree(REPO_ROOT / folder, case.tmp / folder)
    case.main("variance-control.py", "--reps", "2", "--run-id", "t", REPO_ROOT=case.tmp.resolve())
    case.out = next(case.tmp.rglob("summary.json"))
    return case.result()


def _agent_vs_baseline(case: Case) -> dict:
    argv = ["--agent", "security", "--n-runs", "1", "--run-id", "t"]
    argv += ["--fixtures", str(REPO_ROOT / "evals/security-spike/fixtures")]
    case.main("eval-agent-vs-baseline.py", *argv, _assert_under_repo_root=case.under_tmp)
    case.out = next(case.tmp.rglob("report.json"))
    expect(
        "- Transport: claude-cli via 127.0.0.1:8319"
        in next(case.tmp.rglob("REPORT.md")).read_text(encoding="utf-8"),
        '"- Transport: claude-cli via 127.0.0.1:8319" is missing from next( case.t...',
    )
    return case.result()


def _worker_retry(case: Case) -> dict:
    written: list[str] = []
    module = load("eval_worker_retry_budget.py")
    cases = module.load_cases(module.CASES)[:1]
    case.patch.setattr(module, "load_cases", lambda _path: cases)
    case.patch.setattr(module, "print", lambda text, **_: written.append(text), raising=False)
    module.main(["--runs", "1", "--output", str(case.out)])
    result: dict = json.loads(written[-1])
    row = json.loads(written[-2])
    expect_equal(row["transport"], result["transport"])
    return result


def _verification(case: Case) -> dict:
    module = load("eval_verification_discipline.py")
    first = module.load_cases(module.CASES)[0].id
    module.main(["--case", first, "--runs", "1", "--output", str(case.out)])
    return case.result()


def _route_cli(case: Case) -> dict:
    module = load("skill-description-routing/route_cli.py")
    query = {"id": "q", "skill": "review", "kind": "k", "query": "Review it."}
    arms = {"before": {"review": {"description": "Reviews.", "body": "B"}}}
    case.patch.setattr(module, "ambient_instruction_paths", lambda _start: [])
    argv = ["--arms", _write_json(case.tmp / "arms.json", arms), "--arm-names", "before"]
    argv += ["--queries", _write_json(case.tmp / "queries.json", [query]), "--models", MODEL]
    _call_main(module, [*argv, "--out", str(case.out)], case.patch)
    return case.rows()[0]


def _parity_report(case: Case, arm_answer: str) -> dict:
    corpus = corpus_with_instructions(case.tmp, default_instructions=False, semantic=True)
    report, _code = parity.run_evaluation(
        fixtures_path=corpus,
        model=MODEL,
        output=case.tmp / "run" / "report.json",
        claude_bin="claude",
        copilot_bin="copilot",
        timeout=30,
        dry_run=False,
        runner=FixedResponseRunner(arm_answer),
        harnesses="claude",
        grader_provider="claude-cli",
        grader_model=MODEL,
    )
    return dict(report)


def _runtime_parity_grader(case: Case) -> dict:
    return {"transport": _parity_report(case, "CONTINUE_PHASE_3")["grader_transport"]}


RUNNERS = [
    _agents,
    _knowledge,
    _e2e,
    _oneshot,
    _asymmetry,
    _overlap,
    adr_catch_rate,
    _code_review_catch_rate,
    _skill_router,
    _third_party_gap,
    _bootstrap_replay,
    _actionability,
    _rule_activation,
    _variance,
    _agent_vs_baseline,
    _worker_retry,
    _verification,
    _route_cli,
    _runtime_parity_grader,
]


@pytest.mark.parametrize("run", RUNNERS, ids=lambda run: run.__name__.strip("_"))
def test_a_gateway_run_names_its_payer_and_host(
    run: Callable[[Case], dict],
    hub_run: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    transport = run(Case(tmp_path, hub_run))["transport"]

    expect_equal(transport["provider"], "claude-cli")
    expect_equal(transport["payer"], "gateway")
    expect_equal(transport["credential_steps"], ["gateway"])
    expect_equal(transport["endpoint_host"], "127.0.0.1:8319")
    expect(transport["inherited_settings"] is not None, 'transport["inherited_settings"] is None')
    written = capsys.readouterr()
    expect(
        "Transport: claude-cli via 127.0.0.1:8319 (credential: gateway)" in written.err,
        '"Transport: claude-cli via 127.0.0.1:8319 (credential: gateway)" is missi...',
    )
    everything = written.out + written.err + json.dumps(transport)
    everything += "".join(p.read_text("utf-8") for p in tmp_path.rglob("*") if p.is_file())
    expect(GATEWAY_TOKEN not in everything, "GATEWAY_TOKEN is in everything")
    expect("proxy-secret" not in everything, '"proxy-secret" is in everything')


def _agent_run(case: Case, *extra: str) -> dict:
    argv = ["--agent", "security", "--n-runs", "1", "--fixtures", str(case.tmp / "fixtures")]
    case.main("eval-agent-vs-baseline.py", *argv, *extra, _assert_under_repo_root=case.under_tmp)
    case.out = next(case.tmp.rglob("report.json"))
    return case.result()


def _copy_fixtures(case: Case, count: int) -> None:
    source = sorted((REPO_ROOT / "evals/security-spike/fixtures").glob("*.json"))[:count]
    (case.tmp / "fixtures").mkdir(exist_ok=True)
    for path in source:
        shutil.copy(path, case.tmp / "fixtures" / path.name)


def test_a_full_resume_names_no_payer(hub_run: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The shell that resumes made no call, so its credential paid for nothing."""
    case = Case(tmp_path, hub_run)
    _copy_fixtures(case, 2)
    first = _agent_run(case, "--run-id", "t")
    expect_equal(first["transport"]["payer"], "gateway")
    expect_equal(first["transport"]["resumed_records"], 0)
    reset_cache()
    for name in ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN"):
        hub_run.delenv(name)
    hub_run.setenv("CLAUDE_CODE_OAUTH_TOKEN", "oauth-other-payer")

    expect(
        _agent_run(case, "--resume", "t")["transport"] is None,
        '_agent_run(case, "--resume", "t")["transport"] is not None',
    )


def test_a_partial_resume_counts_the_old_rows(hub_run: pytest.MonkeyPatch, tmp_path: Path) -> None:
    case = Case(tmp_path, hub_run)
    _copy_fixtures(case, 2)
    _agent_run(case, "--run-id", "t")
    rows_file = next(tmp_path.rglob("runs.jsonl"))
    rows = rows_file.read_text(encoding="utf-8").splitlines(keepends=True)
    rows_file.write_text("".join(rows[:-1]), encoding="utf-8")

    transport = _agent_run(case, "--resume", "t")["transport"]

    expect_equal(transport["payer"], "gateway")
    expect_equal(transport["resumed_records"], len(rows) - 1)


def test_a_judge_record_leaves_out_the_login_of_the_arms(
    hub_run: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    creds = sys.modules["_cli_credentials"]
    creds.remember_resolution(
        "claude-cli-isolated", creds.ResolvedCredential(creds.STEP_DISK, "arm-login")
    )

    report = _parity_report(Case(tmp_path, hub_run), "CONTINUE_PHASE_3")

    expect_equal(report["grader_transport"]["credential_steps"], ["gateway"])


def test_a_judge_that_was_never_asked_names_no_payer(
    hub_run: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    report = _parity_report(Case(tmp_path, hub_run), "")

    expect_equal(report["verdict"], "ERROR")
    expect(report["grader_transport"] is None, 'report["grader_transport"] is not None')


def test_a_run_that_skips_every_agent_names_no_payer(
    hub_run: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    case = Case(tmp_path, hub_run)
    prompts = _write_json(
        tmp_path / "p.json", {"no-such-agent": [{"prompt": "a", "expected": "b"}]}
    )
    case.main("eval-agents.py", "--prompts-file", prompts, "--runs", "1", "--output", str(case.out))

    expect_equal(case.result()["transport"], None)
