#!/usr/bin/env python3
"""Parity checks between hook registrations and dispatch_groups.json (#3075).

The dispatch manifest is the source of truth for group membership. These
tests keep the three surfaces honest: repo settings (.claude/settings.json),
the project-toolkit plugin manifest (.claude/hooks/hooks.json), and the
files on disk. A registration that names a missing group, a group whose
event or matcher disagrees with its registration, or a shim file that does
not exist would otherwise fail at hook time (fail-closed) for every tool
call in the group.
"""

from __future__ import annotations

import json
import re
import shlex
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HOOKS_DIR = REPO_ROOT / ".claude" / "hooks"
MANIFEST = json.loads((HOOKS_DIR / "dispatch_groups.json").read_text(encoding="utf-8"))
SETTINGS = json.loads((REPO_ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
PLUGIN_HOOKS = json.loads((HOOKS_DIR / "hooks.json").read_text(encoding="utf-8"))

_GROUP_RE = re.compile(r"dispatch_claude\.py\"?\s+--group\s+([A-Za-z0-9_-]+)")
_DEFAULT_SHIM_TIMEOUT = 30
_DISPATCHER_HEADROOM = 5


def _dispatch_registrations(hooks_map: dict) -> list[tuple[str, str | None, str]]:
    """Yield (event, matcher, group_id) for every dispatcher registration."""
    found = []
    for event, groups in hooks_map.items():
        for group in groups:
            for hook in group.get("hooks", []):
                match = _GROUP_RE.search(hook.get("command", "") or "")
                if match:
                    found.append((event, group.get("matcher"), match.group(1)))
    return found


SETTINGS_REGS = _dispatch_registrations(SETTINGS["hooks"])
PLUGIN_REGS = _dispatch_registrations(PLUGIN_HOOKS["hooks"])


def test_every_manifest_shim_exists_on_disk():
    missing = [
        f"{group_id}: {shim['file']}"
        for group_id, spec in MANIFEST["groups"].items()
        for shim in spec["shims"]
        if not (HOOKS_DIR / shim["file"]).is_file()
    ]
    assert missing == []


@pytest.mark.parametrize(("event", "matcher", "group_id"), SETTINGS_REGS)
def test_settings_registrations_match_manifest(event, matcher, group_id):
    spec = MANIFEST["groups"].get(group_id)
    assert spec is not None, f"settings.json references unknown group {group_id}"
    assert spec["event"] == event
    assert spec.get("matcher") == matcher
    assert spec.get("surface") != "plugin", (
        f"settings.json must not register plugin-surface group {group_id}"
    )


def test_settings_dispatcher_timeouts_cover_serial_members_and_headroom():
    timeout_by_group = {
        match.group(1): hook["timeout"]
        for groups in SETTINGS["hooks"].values()
        for group in groups
        for hook in group.get("hooks", [])
        if (match := _GROUP_RE.search(hook.get("command", "") or ""))
    }
    for group_id, timeout in timeout_by_group.items():
        shims = MANIFEST["groups"][group_id]["shims"]
        required = (
            sum(shim.get("timeout", _DEFAULT_SHIM_TIMEOUT) for shim in shims) + _DISPATCHER_HEADROOM
        )
        assert timeout >= required, (
            f"{group_id}: dispatcher timeout {timeout}s is below the {required}s serial budget"
        )


@pytest.mark.parametrize(("event", "matcher", "group_id"), PLUGIN_REGS)
def test_plugin_registrations_match_manifest(event, matcher, group_id):
    spec = MANIFEST["groups"].get(group_id)
    assert spec is not None, f"hooks.json references unknown group {group_id}"
    assert spec["event"] == event
    assert spec.get("matcher") == matcher
    assert spec.get("surface") == "plugin", (
        f"plugin hooks.json must register plugin-surface groups, got {group_id}"
    )


def test_settings_uses_every_project_group():
    project_groups = {
        gid for gid, spec in MANIFEST["groups"].items() if spec.get("surface") != "plugin"
    }
    registered = {gid for _, _, gid in SETTINGS_REGS}
    assert registered == project_groups


def test_plugin_uses_every_plugin_group():
    plugin_groups = {
        gid for gid, spec in MANIFEST["groups"].items() if spec.get("surface") == "plugin"
    }
    registered = {gid for _, _, gid in PLUGIN_REGS}
    assert registered == plugin_groups


def test_modes_are_valid_and_event_appropriate():
    for group_id, spec in MANIFEST["groups"].items():
        assert spec["mode"] in {"gate", "gate_all", "observe"}, group_id
        if spec["event"] == "PreToolUse":
            assert spec["mode"] == "gate", (
                f"{group_id}: PreToolUse groups must fail closed (gate mode)"
            )


def _group_shim_basenames(surface_is_plugin: bool) -> set[str]:
    return {
        shim["file"].split("/")[-1]
        for spec in MANIFEST["groups"].values()
        if (spec.get("surface") == "plugin") == surface_is_plugin
        for shim in spec["shims"]
    }


def _settings_direct_basenames() -> set[str]:
    basenames = {
        Path(token).name
        for groups in SETTINGS["hooks"].values()
        for group in groups
        for hook in group.get("hooks", [])
        if "invoke_dispatch_claude.py" not in (hook.get("command") or "")
        for token in shlex.split(hook.get("command") or "")
        if token.endswith((".py", ".sh"))
    }
    return basenames


def test_repo_settings_cover_plugin_shims_minus_documented_prunes():
    # The self-host bail (invoke_dispatch_claude.py exiting 0 for plugin
    # invocations inside this repo) is only safe when repo settings run
    # every hook the plugin would have run, minus the prunes this repo
    # deliberately made. A plugin shim missing here would silently never
    # run during this repo's own sessions (the 19-day dead-hook class).
    # ADR-097 retired every plugin-surface tool-call hook, so there is nothing
    # left for repo settings to cover or to prune. The three former entries
    # (require_subagent_model, serena_worktree_scope_guard,
    # serena_memory_scope_guard) went with their hooks; leaving them here would
    # trip the stale-prune-entry half of the assertion below.
    #
    # invoke_skill_route_hint.py (issue #7914) is a deliberate prune. It exists
    # to start skills on plain tasks in a consumer install, where no AGENTS.md
    # routing is loaded. This checkout loads AGENTS.md and the rules, so the
    # hint would add per-prompt tokens here for no activation gain.
    pruned: set[str] = {"invoke_skill_route_hint.py"}
    uncovered = (
        _group_shim_basenames(surface_is_plugin=True)
        - _group_shim_basenames(surface_is_plugin=False)
        - _settings_direct_basenames()
    )
    assert uncovered == pruned, (
        f"plugin shims not covered by repo settings (and not documented prunes): "
        f"{sorted(uncovered - pruned)}; stale prune entries: {sorted(pruned - uncovered)}"
    )


def test_plugin_registrations_are_dispatcher_only():
    # Every plugin hook command must route through the dispatcher so the
    # self-host bail applies to the whole plugin surface (no double-fire
    # inside the publishing repo).
    direct = [
        hook.get("command")
        for groups in PLUGIN_HOOKS["hooks"].values()
        for group in groups
        for hook in group.get("hooks", [])
        if "invoke_dispatch_claude.py" not in (hook.get("command") or "")
    ]
    assert direct == []


# Every hook authorized to run, with the decision that authorized it. This is
# the ledger #3197 kept only in issue prose, which is how two retired hooks
# (invoke_auto_retrospective.py, invoke_context_loader.py) stayed registered
# and firing for weeks with 103 tests over this manifest reporting green.
#
# The gate deliberately asserts identity, not naming. A group-name coherence
# assertion was tried first and falsified: replayed over the last 14 revisions
# of dispatch_groups.json it flagged healthy descriptive groups such as
# `pretooluse-write-edit` in 12 of them. ADR-082 specifies a group's event,
# mode, membership, merge rules, and timeout ownership; it says nothing about
# ids, so a name carries no contract to check against. That silence is tracked
# in #3374. Names are not a gate.
#
# The authorized set is small and shrinking while the running set is what
# drifts, so this stays cheap and gets stronger as the ROI program completes.
AUTHORIZED_HOOKS = {
    "invoke_compact_checkpoint.py": "#3217 KEEP, trimmed by #3273",
    "invoke_context_loader.py": "#3349 KEEP: read-only, fail-open, automates the "
    "session start gate for this repo's own sessions",
    "session-start.sh": "#3244 deterministic .githooks activation",
    "invoke_memory_recall.py": "#4011 KEEP: fail-open recall, dogfood-only, "
    "stdout on exit 0 so it can never erase a prompt",
    "invoke_memory_reflection.py": "#4011 KEEP: the only live caller that "
    "persists memory confidence scores, dogfood-only",
    "invoke_checkout_freshness_check.py": "#4689: state how many commits HEAD "
    "is behind origin/main before triage begins, fail-open, dogfood-only",
    "invoke_plugin_hook_drift_check.py": "#5085 KEEP: name installed plugin "
    "copies that register hooks this checkout does not, read-only, fail-open, "
    "dogfood-only",
    "invoke_skill_route_hint.py": "#7914 KEEP: fixed one-line skill route hint, "
    "stdlib only, never blocks, fail-open, plugin-only via group "
    "plugin-userpromptsubmit-1-memory_recall (owner decision 2026-12-01: the "
    "hook carries activation only, skills carry the rules, ADR-130)",
    "invoke_reflect_nudge.py": "#5817 KEEP: deterministic transcript scan, "
    "advisory systemMessage only, never blocks, fail-open. Dogfood via "
    ".claude/settings.json and vendored via group plugin-stop-1-reflect_nudge "
    "(ADR-084 rule 2a, REQ-048 TASK-006, owner decisions D20 and D24): "
    "Claude Code only, so copilotExclude is true",
}


def _every_running_basename() -> set[str]:
    return (
        _group_shim_basenames(surface_is_plugin=True)
        | _group_shim_basenames(surface_is_plugin=False)
        | _settings_direct_basenames()
    )


def test_every_dispatched_hook_is_authorized():
    unauthorized = _every_running_basename() - set(AUTHORIZED_HOOKS)
    assert unauthorized == set(), (
        f"hooks run with no recorded authorization: {sorted(unauthorized)}. "
        f"Either delete them or add an entry to AUTHORIZED_HOOKS naming the "
        f"ADR or issue that authorized the keep."
    )


def test_no_authorization_outlives_the_hook_it_authorizes():
    # The converse. Without it the ledger only grows: an entry whose hook was
    # deleted keeps claiming a decision that no longer applies to anything,
    # and the next reader has to diff it against the tree by hand.
    stale = set(AUTHORIZED_HOOKS) - _every_running_basename()
    assert stale == set(), (
        f"authorized but not running: {sorted(stale)}. Delete these entries; "
        f"the ledger records what runs, not what once did."
    )


def _plugin_surface_shim_paths() -> list[Path]:
    """Resolve every shim belonging to a plugin-surface group.

    "Vendored" is a property of the registration, not of the directory a file
    sits in. `.claude/hooks/` also holds this repository's own dogfood hooks,
    which ADR-084 rule 5 never covered, so scoping by directory would demand a
    consumer-value line from hooks that have no consumer.
    """
    return [
        HOOKS_DIR / shim["file"]
        for spec in MANIFEST["groups"].values()
        if spec.get("surface") == "plugin"
        for shim in spec["shims"]
    ]


def test_every_vendored_hook_states_its_customer_value():
    """ADR-084 rule 5: a vendored hook must state what it does for a consumer.

    Restored by REQ-048 TASK-006. The first copy was added in `2c85d2547` and
    deleted in `f79e70c01` when the vendored surface emptied. This is a
    presence assertion, not a judgement: whether the stated value is REAL is a
    human review question at ADR and PR time. It catches the cheaper failure,
    a hook reaching the vendored surface with nobody having written down who
    it helps.
    """
    missing = [
        path.relative_to(REPO_ROOT)
        for path in _plugin_surface_shim_paths()
        if "Customer value:" not in path.read_text(encoding="utf-8")
    ]
    assert not missing, (
        "ADR-084 rule 5: every vendored hook needs a one-line "
        "'Customer value:' statement in its module docstring, naming what it "
        f"delivers in a CONSUMER's repo. Missing from: {sorted(map(str, missing))}. "
        "'Enforces our protocol' is disqualifying under rule 1: a consumer does "
        "not run this project's protocol. If the hook has no consumer value, it "
        "belongs in lefthook or CI per rule 2, not in the vendored surface."
    )


def test_the_customer_value_check_examines_a_nonempty_surface():
    """Guard the guard: a zero-file corpus would pass the check vacuously.

    If a future change drops the last plugin-surface registration, the
    assertion above starts passing because it examines nothing. This fails
    instead. If the vendored surface was deliberately emptied, delete both
    tests in the same PR and say so in ADR-084, as `f79e70c01` did.
    """
    paths = _plugin_surface_shim_paths()
    assert paths, (
        "no plugin-surface groups in dispatch_groups.json, so the rule 5 check "
        "above examines nothing and passes vacuously."
    )
    for path in paths:
        assert path.is_file(), f"plugin-surface shim missing on disk: {path}"
