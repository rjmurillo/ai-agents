#!/usr/bin/env python3
"""Skill-portability gates that mirror the Validate Vendor Portability job.

The CI job ``.github/workflows/validate-vendor-portability.yml`` runs six
validators. Two of them, ``check_vendor_portability.py`` and
``check_skill_md_portability.py``, have lived in ``checks_spec.py`` since the
pre-PR runner was split up (issue #2223) and stay there: their wrappers are
imported by name from ``checks_spec`` and from ``pre_pr`` in several tests, and
moving them would be churn in files this change has no other reason to touch.

The other four had no pre-PR gate at all, which is issue #5670: ``pre_pr.py``
reported all 65 gates green on ``fix/4462-squash-merge-audit`` while
``check_skill_portability`` exited 1 for a skill script with no baseline entry.
They live here rather than in ``checks_spec.py`` because adding them there took
that file from 478 to 568 lines, past the 500-line ceiling
``scripts/ci/taste_count_ratchet.py`` enforces.

An eighth validator belongs in this file.
``tests/validation/test_pre_pr_covers_vendor_portability.py`` reads the workflow
and fails until one exists for it, wherever it is defined.
"""

from __future__ import annotations

import shlex
import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from checks_common import (  # noqa: E402
    MissingScriptSkip,
    _run_subprocess,
)


def _run_portability_validator(
    repo_root: Path, relative: str, module: str = "", *extra_args: str
) -> bool:
    """Run one portability validator and report whether it exited clean.

    The four validators below share a CLI: a single ``--repo-root`` and an exit
    code of 0 for clean, non-zero for drift or a configuration error. One runner
    for all four keeps a fifth from arriving as a fifth near-identical copy.
    ``extra_args`` appends flags after ``--repo-root`` for a wrapped script
    whose validate-only behavior needs one, e.g. ``generate_skills.py
    --validate`` for :func:`validate_skill_template_drift`.

    ``cwd`` is the repository root so the ``-m`` form resolves the
    ``scripts.validation`` package the way the CI job does. It is passed for the
    script form too: the CI job runs from the repository root, so a validator
    that ever reads a relative path reads it from the same place locally.

    Existence is checked against the file even when ``module`` is set, because a
    missing module raises inside the child, where it reads as a plain non-zero
    exit rather than as the deliberate skip ``MissingScriptSkip`` encodes.
    """
    script = repo_root / relative
    if not script.exists():
        raise MissingScriptSkip(f"{relative} not present")
    target = ["-m", module] if module else [str(script)]
    exit_code, stdout, stderr = _run_subprocess(
        [sys.executable, *target, "--repo-root", str(repo_root), *extra_args],
        cwd=repo_root,
    )
    output = (stdout or "") + (stderr or "")
    if output.strip():
        for line in output.strip().splitlines()[:40]:
            print(line)
    return bool(exit_code == 0)


def validate_skill_script_portability(repo_root: Path) -> bool:
    """Fail when a skill script's upstream-only path count exceeds its baseline.

    Wraps ``scripts.validation.check_skill_portability``, the per-script ratchet
    keyed on ``scripts/validation/skill_portability_baseline.json``. A new script
    has no baseline entry, so its allowed count is 0 and any hard-coded upstream
    path fails the gate.

    Invoked as a module, matching the CI job. The script form happens to work
    too, but the two are not interchangeable in general, and a local gate that
    runs a different command from the CI job is how a branch comes to pass
    locally and fail remotely (issue #5670).
    """
    return _run_portability_validator(
        repo_root,
        "scripts/validation/check_skill_portability.py",
        module="scripts.validation.check_skill_portability",
    )


def validate_skill_md_exec_portability(repo_root: Path) -> bool:
    """Fail when a skill .md adds a new bare-exec upstream path (issue #2838).

    Wraps ``scripts/validation/check_skill_md_exec_portability.py``. Distinct
    from ``checks_spec.validate_skill_md_portability``: this ratchet counts the
    paths a reader would execute, where a stale out-of-repo copy runs instead of
    the shipped one, rather than every path a document mentions.
    """
    return _run_portability_validator(
        repo_root, "scripts/validation/check_skill_md_exec_portability.py"
    )


def validate_host_neutral_dispatch(repo_root: Path) -> bool:
    """Fail when a shipped Codex or Muse file calls a Claude-only tool bare (issue #7226).

    Wraps ``scripts/validation/check_host_neutral_dispatch.py``. Neither host
    registers ``Task`` or ``AskUserQuestion``, so a skill line naming one with
    no other host beside it sends the model to a tool that does not exist.
    """
    return _run_portability_validator(
        repo_root, "scripts/validation/check_host_neutral_dispatch.py"
    )


def validate_skill_resolver_anchoring(repo_root: Path) -> bool:
    """Fail when a SKILL.md script-path resolver can select a stale copy.

    Wraps ``scripts/validation/check_skill_resolver_anchoring.py``. A resolver
    that walks candidate roots until one contains the scripts directory picks an
    out-of-repo checkout when the process happens to start next to one, so the
    skill silently runs code the PR did not change.
    """
    return _run_portability_validator(
        repo_root, "scripts/validation/check_skill_resolver_anchoring.py"
    )


def validate_skill_contract_tests(repo_root: Path) -> bool:
    """Fail when a SKILL.md documents an executable contract no test binds.

    Wraps ``scripts/validation/check_skill_contract_tests.py``. A SKILL.md that
    names a script, an exit code, and a meaning is a specification. With nothing
    reading it back, the script drifts away from it and every gate stays green,
    because prose does not go red.
    """
    return _run_portability_validator(repo_root, "scripts/validation/check_skill_contract_tests.py")


def validate_skill_template_drift(repo_root: Path) -> bool:
    """Fail when a template-owned SKILL.md differs from its rendered template.

    Wraps ``build/scripts/generate_skills.py --validate`` (ADR-108). That flag
    renders every ``templates/skills/<name>.SKILL.md.tmpl`` in memory and
    compares the result, byte for byte, against the committed
    ``.claude/skills/<name>/SKILL.md``; it never writes. Exit 0 covers both "no
    template exists yet" (an empty ``templates/skills/`` directory, the state
    this repository is in before the pilot templates land in TASK-026) and
    "every render matches its committed file". Exit 1 or 2 names the drifted or
    malformed file on stdout/stderr, printed by the shared runner below.

    Same shape as :func:`validate_skill_contract_tests` above: a subprocess
    wrapper around a script with its own ``--repo-root``/exit-code CLI, run
    through :func:`_run_portability_validator` so a fifth near-identical copy
    of that plumbing does not accrete here (see the module docstring). The
    ``--validate`` flag is passed as an extra arg, since this is the one
    caller in this module whose wrapped script needs one.

    Unlike the other three validators in this module, the wrapped script is
    ``build/scripts/generate_skills.py``, not a ``scripts/validation/*`` file,
    because the drift predicate DESIGN-024 specifies
    (``.project-toolkit/specs/design/DESIGN-024-skill-guidance-excerpt-sync.md``,
    "Wiring": "``scripts/validation/checks_portability.py``:
    ``validate_skill_template_drift(repo_root)`` wrapping
    ``generate_skills.py --validate``") lives in the generator that already
    owns rendering, not in a second copy of the compile logic.
    """
    return _run_portability_validator(
        repo_root, "build/scripts/generate_skills.py", "", "--validate"
    )


def validate_agent_template_drift(repo_root: Path) -> bool:
    """Fail when a rendered src/claude/agents file differs from its template.

    Wraps ``build/scripts/agent_templates.py --validate`` (ADR-109 B1), the
    agents counterpart of :func:`validate_skill_template_drift` above: it
    renders every ``templates/agents/<stem>.claude.md.tmpl`` in memory and
    compares the result, byte for byte, against the committed
    ``src/claude/agents/<stem>.md``; it never writes. Exit 0 covers "no
    template pair exists" and "every render matches". Exit 1 or 2 names the
    drifted or malformed file, printed by the shared runner.
    """
    return _run_portability_validator(
        repo_root, "build/scripts/agent_templates.py", "", "--validate"
    )


def validate_rule_template_drift(repo_root: Path) -> bool:
    """Fail when a rendered src/claude/rules file differs from its template.

    Wraps ``build/scripts/rule_templates.py --validate`` (ADR-109 B2), the
    rules counterpart of :func:`validate_agent_template_drift` above: it
    renders every ``templates/rules/<name>.md`` in memory and compares the
    result, byte for byte, against the committed ``src/claude/rules/<name>.md``;
    it never writes. Exit 0 covers "no template exists" and "every render
    matches". Exit 1 or 2 names the drifted or malformed file, printed by
    the shared runner.
    """
    return _run_portability_validator(
        repo_root, "build/scripts/rule_templates.py", "", "--validate"
    )


_RULE_FIXTURE_DIR = "tests/build_scripts/fixtures/rule_templates_b2/expected"
_RULE_LOSSLESS_TEST = "tests/build_scripts/test_rule_templates_lossless.py"


def stale_rule_fixtures(repo_root: Path) -> list[str]:
    """Return sorted rule names whose lossless fixture differs from the built rule.

    The fixture under ``tests/build_scripts/fixtures/rule_templates_b2/expected/``
    is a hand copy of ``src/claude/rules/<name>.md``, or of the real file
    ``.claude/rules/<name>.md`` for a repo-only rule (ADR-119); ``build_all.py``
    never refreshes it. A fixture with no built rule is left to the test's own
    count and name checks. Compares bytes, as the test does.
    """
    fixture_dir = repo_root / _RULE_FIXTURE_DIR
    if not fixture_dir.is_dir():
        return []
    stale: list[str] = []
    for fixture in sorted(fixture_dir.glob("*.md")):
        built = _built_rule(repo_root, fixture.name)
        if built is not None and built.read_bytes() != fixture.read_bytes():
            stale.append(fixture.stem)
    return stale


def _built_rule(repo_root: Path, file_name: str) -> Path | None:
    """The built rule: the plugin tree, else a repo-only real file (ADR-119)."""
    shipped = repo_root / "src" / "claude" / "rules" / file_name
    if shipped.is_file():
        return shipped
    repo_only = repo_root / ".claude" / "rules" / file_name
    if repo_only.is_file() and not repo_only.is_symlink():
        return repo_only
    return None


def validate_rule_lossless_fixtures(repo_root: Path) -> bool:
    """Fail when ``test_rule_templates_lossless.py`` fails (issue #6440).

    Runs the test through pytest, the same file CI runs. ``build_all.py``
    leaves the hand-copied fixtures alone. Before this gate, no other gate read
    them, so a rule edit passed every local gate and failed only in CI. On failure the
    gate prints one ``cp`` per stale fixture, the repair the test cannot name.
    """
    if not (repo_root / _RULE_LOSSLESS_TEST).is_file():
        # Fail closed: deleting the test must not turn this gate into a SKIP that
        # leaves the exit code unchanged (issue #6506).
        print(
            f"[ERROR] {_RULE_LOSSLESS_TEST} absent; the rule lossless gate cannot run. "
            "Hard failure: the gate is the point of registering this validator.",
            file=sys.stderr,
        )
        return False
    exit_code, stdout, stderr = _run_subprocess(
        [sys.executable, "-m", "pytest", _RULE_LOSSLESS_TEST, "-q", "-p", "no:cacheprovider"],
        cwd=repo_root,
    )
    if exit_code == 0:
        return True
    for line in ((stdout or "") + (stderr or "")).strip().splitlines()[-40:]:
        print(line)
    for name in stale_rule_fixtures(repo_root):
        built = _built_rule(repo_root, f"{name}.md")
        source = shlex.quote(
            built.relative_to(repo_root).as_posix() if built else f"src/claude/rules/{name}.md"
        )
        target = shlex.quote(f"{_RULE_FIXTURE_DIR}/{name}.md")
        print(f"cp {source} {target}")
    return False


def validate_hook_template_drift(repo_root: Path) -> bool:
    """Fail when a rendered hooks-class file differs from its template.

    Wraps ``build/scripts/hook_templates.py --validate`` (ADR-109 B4), the
    hooks-and-settings counterpart of :func:`validate_rule_template_drift`
    above: it byte-copies every ``templates/hooks/<name>`` in memory and
    compares the result against the committed ``src/claude/hooks/<name>``
    (``hooks.json`` included), ``.claude/hooks/<name>`` for a name in the
    ``hooks`` binplace row's ``repo_only`` list (ADR-109 amendment 2026-11-11),
    or ``.claude/settings.json`` for the
    direct-rendered settings template; it never writes. Exit 0 covers "no
    template exists" and "every render matches". Exit 1 or 2 names the
    drifted or malformed file, printed by the shared runner.
    """
    return _run_portability_validator(
        repo_root, "build/scripts/hook_templates.py", "", "--validate"
    )


def validate_plugin_root_interpreter(repo_root: Path) -> bool:
    """Fail when a plugin-root skill invocation is not bare ``python3`` (issue #5949).

    Wraps ``scripts/validation/check_plugin_root_interpreter.py``, whose
    module docstring is the canonical statement of the two rules it enforces:
    the interpreter must be exactly ``python3`` (a vendored plugin install has
    no ``uv`` lock file for ``uv run python`` to resolve), and the target
    script's import closure must stay inside the standard library (that same
    install's bare ``python3`` has installed nothing project-specific).
    """
    return _run_portability_validator(
        repo_root, "scripts/validation/check_plugin_root_interpreter.py"
    )


def validate_projection_invariants(repo_root: Path) -> bool:
    """Fail when a pilot Copilot projection drops an ADR-107 invariant (issue #5687).

    Wraps ``scripts/validation/check_projection_invariants.py``, whose module
    docstring states what it asserts (invariants 6 and 8 for ``ship`` and
    ``security-scan``) and which six invariants stay advisory. Byte equality
    after regeneration proves the generator is deterministic; this proves the
    transform kept the allowed-tools set and the exit-code table.
    """
    return _run_portability_validator(
        repo_root, "scripts/validation/check_projection_invariants.py"
    )


def validate_skill_raw_gh(repo_root: Path) -> bool:
    """Fail when a shipped SKILL.md tells an agent to run raw ``gh`` (issue #7865).

    Exit 1 (a finding or a stale allowlist entry) and exit 2 (config) both fail.
    """
    return _run_portability_validator(repo_root, "scripts/validation/check_skill_raw_gh.py")
