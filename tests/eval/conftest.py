"""Shared fixtures for eval-harness tests.

The eval mains now run ``verify_model_available()`` before a live run
(issue #2857), which probes ``GET /v1/models``. Keep unit and integration
tests hermetic by skipping that network probe by default. Tests that exercise
the preflight itself delenv ``EVAL_SKIP_MODEL_PREFLIGHT`` explicitly.
"""

from __future__ import annotations

import importlib
import sys
from datetime import UTC, datetime, tzinfo
from pathlib import Path
from types import ModuleType

import pytest

EVAL_DIR = Path(__file__).resolve().parents[2] / "scripts" / "eval"


@pytest.fixture(scope="session", autouse=True)
def _scenario_folder(tmp_path_factory: pytest.TempPathFactory) -> None:
    """Give `scenario_file` a folder that pytest deletes, also after a killed run."""
    from tests.eval import _skill_case_tree_test_support as support

    support.scenario_folder = tmp_path_factory.mktemp("skill-case-tree")


@pytest.fixture(autouse=True)
def _skip_model_preflight(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EVAL_SKIP_MODEL_PREFLIGHT", "1")


@pytest.fixture(autouse=True)
def _hermetic_credential_sources(monkeypatch: pytest.MonkeyPatch):
    """Keep the subscription transports off the operator's real logins.

    The shared credential order reads dotenv files, the CLIs' on-disk logins,
    and runs `claude auth status`, `codex login status`, and `gh auth token`.
    A unit test must reach none of that. Each transport's spec is replaced
    with one that has no disk credential and reports an existing login, which
    is the state every pre-existing transport test already assumed. A test
    about credential order replaces the spec again with `set_sources`.
    """
    from tests.eval._cli_transport_test_support import _claude_cli
    from tests.eval._credential_test_support import install_inert_sources, reset_cache

    # The Claude CLI child inherits the parent environment, and an exported
    # gateway pair preempts every other step. A developer's hub session must
    # not change what a test resolves or what reaches a fake child.
    for name in ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_CUSTOM_HEADERS"):
        monkeypatch.delenv(name, raising=False)
    install_inert_sources(monkeypatch)
    # A gateway test names a loopback hub that may run on this machine. The
    # reachability check has its own tests, against a socket they own.
    for module in (_claude_cli, sys.modules.get("_durable_process")):
        if module is not None:
            monkeypatch.setattr(module, "require_reachable_gateway", lambda **_: None)
    yield
    reset_cache()


@pytest.fixture(autouse=True)
def _parity_runs_have_a_token(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give isolated Claude runs (parity, control ablation) a credential.

    The inert sources report a login with no token, and `add_claude_login`
    refuses that state. Tests about credential resolution override this fixture.
    """
    from tests.eval import _runtime_parity_test_support  # noqa: F401  (loads the sibling modules)
    from tests.eval._credential_test_support import _cli_credentials

    login_module = sys.modules["_isolated_claude_login"]
    credential = _cli_credentials.ResolvedCredential(_cli_credentials.STEP_DISK, "inert-test-token")
    monkeypatch.setattr(login_module, "resolve_cached", lambda _spec, *, executable: credential)


def import_runtime_harness(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """Import `_runtime_harness` with `scripts/eval` on `sys.path` for one test.

    `monkeypatch.syspath_prepend` restores `sys.path` at teardown, so the entry
    never outlives the test that needs it.
    """
    monkeypatch.syspath_prepend(str(EVAL_DIR))
    return importlib.import_module("_runtime_harness")


@pytest.fixture(autouse=True)
def _ancestry_scan_stops_at_pytest_base_temp(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """Keep the workspace-ancestry guard from reading the operator's home.

    `require_isolated_workspace_root` refuses a root with instruction files in
    any ancestor, including `~/.claude/CLAUDE.md`. A base temp under `$HOME`
    (`--basetemp`, or `TMPDIR` on disk) made every live-run test fail on the
    operator's own files. The scan is cut off at the pytest base temp for roots
    inside it, so a contaminated directory a test builds under `tmp_path` is
    still found. Roots outside the base temp use the real scan.
    """
    harness = import_runtime_harness(monkeypatch)

    real_scan = harness.ancestor_instructions
    base = tmp_path_factory.getbasetemp().resolve()

    def scan_below_base_temp(root: Path) -> list[Path]:
        found = real_scan(root)
        if not root.resolve().is_relative_to(base):
            return found
        return [path for path in found if path.is_relative_to(base)]

    monkeypatch.setattr(harness, "ancestor_instructions", scan_below_base_temp)


@pytest.fixture
def freeze_actionability_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Score and sample dated corpus fixtures against the same clock."""
    from scripts import update_reviewer_signal_stats
    from tests.eval._actionability_corpus_test_support import FROZEN_NOW, cc

    frozen = datetime.fromisoformat(FROZEN_NOW)

    class FrozenDateTime:
        fromisoformat = staticmethod(datetime.fromisoformat)

        @staticmethod
        def now(tz: tzinfo | None = None) -> datetime:
            if tz is None:
                return frozen.astimezone(UTC).replace(tzinfo=None)
            return frozen.astimezone(tz)

    monkeypatch.setattr(update_reviewer_signal_stats, "datetime", FrozenDateTime)
    monkeypatch.setattr(cc, "utc_now_iso", lambda: FROZEN_NOW)
