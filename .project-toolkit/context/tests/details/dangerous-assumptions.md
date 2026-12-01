## Dangerous assumptions

- `check_nested_tests.py` does not scan every test file, and not by depth: helpers not named `test_*.py` (`tests/hook_test_helpers.py`, `tests/ci/ratchet_test_helpers.py`) are never opened.
- `checks_coverage.py` is not a coverage gate; it wraps the advisory `/review`-marker check. Real 100% pins: `coverage report --fail-under=100` steps in `pytest.yml`.
- "My push ran the suite" is false: pre-push runs no full pytest suite (ADR-104, 2026-11-26). Run `uv run pytest <paths>`; CI runs all.
- `tests/evals/*-scenarios.json` are pytest input, not just `scripts/eval/` corpora. `tests/eval/test_eval_prompt_change.py::TestShippedScenariosValid` requires 2+ `verdict_options` each. The agent verdict corpus moved to the case tree `evals/agents/<agent>/verdict-<id>/` (JSON archived in `evals/_archive/agent-scenarios-v1/`); the critic, qa, orchestrator, implementer and code-reviewer contract tests read it through `tests/agent_cases.py`, and `TestShippedScenariosValid` checks it there too.
