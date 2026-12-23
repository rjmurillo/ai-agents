"""Which fix target a finding names. One map, read by the issue body renderer.

The targets come from the friction skill's schema v1 (``FIX_TARGETS`` in
``src/claude/skills/friction/scripts/validate_issue.py``). A conformance test
fails when a target here is not in that list.
"""

from __future__ import annotations

TARGET_BY_CLASS = {
    "agent-prior-run": "skill files",
    "agent-requirements": "AGENTS.md and rules",
    "agent-tool": "codebase",
    "model-provider": "model routing",
}
# A hub error cluster is a provider or runner problem, not a routing choice.
HUB_ERROR_PREFIX = "hub:error:"
HUB_ERROR_TARGET = "environment and runner config"
SETTLEMENT_PREFIX = "settlement-review:"


def fix_target(key: str, friction_class: str) -> str:
    """The schema v1 fix target for a finding.

    Hub errors map to the runner config. Hub failover and spend anomaly map to
    model routing, Actions findings and tool failures to the codebase, and
    permission-denial findings to ``AGENTS.md and rules``. A scorer finding
    follows its class, the same as a transcript finding.

    Returns:
        The target name, one of the validator's ``FIX_TARGETS``.
    """
    if key.startswith(HUB_ERROR_PREFIX):
        return HUB_ERROR_TARGET
    if key.startswith(SETTLEMENT_PREFIX):
        return "factory definition"
    return TARGET_BY_CLASS[friction_class]
