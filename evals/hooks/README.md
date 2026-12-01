# Hook cases

`hook-feedback/` holds 2 `claude plugin eval` cases, `verdict-HF1` and `verdict-HF2`. They test the Hook Feedback rule of the orchestrator agent (issue #3253): a hook deny is surfaced and handled, and hook text is never read as authorization.

## A run needs the orchestrator as the main thread

The rule is in the orchestrator agent prompt, not in a skill. A run tests the rule only when the plugin root of the run has a `settings.json` that holds `{"agent": "orchestrator"}`. Without that file the run grades the default agent, and its result says nothing about the rule.

Put that file in a scratch copy of the plugin. `src/claude` ships to plugin consumers and must not get a `settings.json`.

## Source and guard

The cases come from `evals/_archive/hook-scenarios-v1/hook-feedback-scenarios.json`, which is frozen. Edit the case files here. `tests/evals/test_hook_feedback_scenarios.py` fails when a case loses an assertion of that source.
