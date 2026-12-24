#!/usr/bin/env python3
"""Spec, citation, and catalog gates for the pre-PR runner.

Extracted from ``scripts/validation/pre_pr.py`` (issue #2223). Groups the
checks that wrap a sibling ``scripts/validation/`` Python validator covering
spec catalogs, mirror-claim citations, the agent catalog, and the PR-vs-issue
contradiction heuristic.

Behavior-preserving move: each function is identical to its previous definition
in ``pre_pr.py``. ``pre_pr`` re-exports these names so existing imports keep
working.
"""

from __future__ import annotations

import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from checks_citations import (  # noqa: E402, F401  (re-exported: pre_pr imports these from here)
    validate_canonical_citations,
    validate_orchestrator_citations,
    validate_spec_contradiction,
)
from checks_common import (  # noqa: E402
    MissingScriptSkip,
    _resolve_branch_base_ref,
    _run_subprocess,
)


def validate_build_gates(repo_root: Path) -> bool:
    """Verify the ``build`` skill still wires the required exit gates.

    The /build command is the implementer's exit path. If a future edit
    removes the code-qualities-assessment / taste-lints / doc-accuracy
    invocations, the iteration paradox documented in PR #1887 returns.
    Lock the contract here. See ``check_build_gates.py`` for the rules.
    """
    script = repo_root / "scripts" / "validation" / "check_build_gates.py"
    if not script.exists():
        raise MissingScriptSkip("scripts/validation/check_build_gates.py not present")
    exit_code, stdout, stderr = _run_subprocess(
        [sys.executable, str(script), "--repo-root", str(repo_root)]
    )
    output = (stdout or "") + (stderr or "")
    if output.strip():
        for line in output.strip().splitlines()[:40]:
            print(line)
    return bool(exit_code == 0)


def validate_spec_id_uniqueness(repo_root: Path) -> bool:
    """Enforce unique `id:` frontmatter across spec catalog (Issue #2068).

    Duplicate REQ/DESIGN/TASK IDs break traceability and any spec-graph
    tooling that joins by ID. The README under each category already
    documents uniqueness; this gate enforces it.
    """
    script = repo_root / "scripts" / "validation" / "check_spec_id_uniqueness.py"
    if not script.exists():
        raise MissingScriptSkip("scripts/validation/check_spec_id_uniqueness.py not present")
    exit_code, stdout, stderr = _run_subprocess(
        [sys.executable, str(script), "--repo-root", str(repo_root)]
    )
    output = (stdout or "") + (stderr or "")
    if output.strip():
        for line in output.strip().splitlines()[:40]:
            print(line)
    return bool(exit_code == 0)


def validate_traceability(repo_root: Path) -> bool:
    """Enforce required REQ, DESIGN, and TASK references in the spec catalog."""
    script = repo_root / "scripts" / "validation" / "traceability.py"
    if not script.exists():
        raise MissingScriptSkip("scripts/validation/traceability.py not present")
    exit_code, stdout, stderr = _run_subprocess(
        [
            sys.executable,
            str(script),
            "--specs-path",
            str(repo_root / ".project-toolkit" / "specs"),
            "--ci",
        ]
    )
    output = (stdout or "") + (stderr or "")
    if output.strip():
        for line in output.strip().splitlines()[:80]:
            print(line)
    return bool(exit_code == 0)


def validate_vendor_portability(repo_root: Path) -> bool:
    """Fail when a new skill script hard-codes an upstream-only path (Issue #2050).

    Wraps ``scripts/validation/check_vendor_portability.py``. The script exits 0
    when there are no NEW offenders (baseline-listed debt is allowed) or no scan
    roots are present, 1 when a NEW offender is found, and 2 on a configuration
    error. Exit 1 and 2 are both hard failures here.
    """
    script = repo_root / "scripts" / "validation" / "check_vendor_portability.py"
    if not script.exists():
        raise MissingScriptSkip("scripts/validation/check_vendor_portability.py not present")
    exit_code, stdout, stderr = _run_subprocess(
        [sys.executable, str(script), "--repo-root", str(repo_root)]
    )
    output = (stdout or "") + (stderr or "")
    if output.strip():
        for line in output.strip().splitlines()[:40]:
            print(line)
    return bool(exit_code == 0)


def validate_skill_md_portability(repo_root: Path) -> bool:
    """Fail when a skill .md adds a new upstream-only path reference (Issue #2050).

    Wraps ``scripts/validation/check_skill_md_portability.py``, the Markdown
    counterpart to the script-only ``check_vendor_portability.py`` /
    ``check_skill_portability.py`` ratchets. The script exits 0 when there is no
    drift against ``skill_md_portability_baseline.json``, 1 when a .md file
    exceeds its baseline (or a previously-clean file introduces references), and
    2 on a configuration error. Exit 1 and 2 are both hard failures here.
    """
    script = repo_root / "scripts" / "validation" / "check_skill_md_portability.py"
    if not script.exists():
        raise MissingScriptSkip("scripts/validation/check_skill_md_portability.py not present")
    cmd = [sys.executable, str(script), "--repo-root", str(repo_root)]
    base_ref = _resolve_branch_base_ref(repo_root)
    if base_ref:
        cmd.extend(["--base-ref", base_ref])
    exit_code, stdout, stderr = _run_subprocess(cmd)
    output = (stdout or "") + (stderr or "")
    if output.strip():
        for line in output.strip().splitlines()[:40]:
            print(line)
    return bool(exit_code == 0)


def validate_rule_activation_coverage(repo_root: Path) -> bool:
    """Fail when a rule or skill loses activation-scenario coverage (Issue #3457).

    Wraps ``scripts/validation/check_rule_activation_coverage.py``, the static
    ratchet that enumerates every rule and skill and blocks new uncovered drift.
    The script exits 0 when the uncovered set is within its baseline, 1 when a
    rule or skill becomes uncovered without a baseline entry, and 2 on a config
    or structural error (a missing inventory, an unparseable baseline, or a
    scenario pointing at a deleted artifact). Exit 1 and 2 are both hard
    failures here; a malformed input must never read as clean.
    """
    script = repo_root / "scripts" / "validation" / "check_rule_activation_coverage.py"
    if not script.exists():
        raise MissingScriptSkip("scripts/validation/check_rule_activation_coverage.py not present")
    exit_code, stdout, stderr = _run_subprocess(
        [sys.executable, str(script), "--repo-root", str(repo_root)]
    )
    output = (stdout or "") + (stderr or "")
    if output.strip():
        for line in output.strip().splitlines()[:40]:
            print(line)
    succeeded: bool = exit_code == 0
    return succeeded


def validate_skill_shells(repo_root: Path) -> bool:
    """Fail when a skill dir has tracked content but no SKILL.md (Issue #2677).

    Wraps ``scripts/validation/validate_skill_shells.py``. A "skill shell" is a
    directory under ``.claude/skills/`` or ``src/copilot-cli/skills/`` that an
    earlier prune left with tracked files but no ``SKILL.md``: the catalog reads
    as if the skill still exists when it does not. The script keys on
    git-tracked, non-``__pycache__`` content, so a working tree with only
    untracked ``__pycache__`` cruft does not trip it. The script exits 0 when no
    shells are found, 1 when one or more shells exist, and 2 on a configuration
    error. Exit 1 and 2 are both hard failures here.
    """
    script = repo_root / "scripts" / "validation" / "validate_skill_shells.py"
    if not script.exists():
        raise MissingScriptSkip("scripts/validation/validate_skill_shells.py not present")
    exit_code, stdout, stderr = _run_subprocess(
        [sys.executable, str(script), "--repo-root", str(repo_root)]
    )
    output = (stdout or "") + (stderr or "")
    if output.strip():
        for line in output.strip().splitlines()[:40]:
            print(line)
    return bool(exit_code == 0)


def validate_commands_retired(repo_root: Path) -> bool:
    """Fail when a user-invocable command comes back under a plugin root.

    Wraps ``scripts/validation/check_commands_retired.py``. ADR-064 (issue
    #5632) made skills the single user-invocable surface and deleted the
    command-to-skill bridge, so a ``.md`` file under ``<root>/commands/`` now
    loads in Claude Code and reaches no other harness: nothing mirrors it to
    Copilot, nothing evaluates it, and no skill gate scans that directory. The
    wrapped script exits 0 when no command is found, 1 when one is, and 2 on a
    configuration error. Exit 1 and 2 are both hard failures here.
    """
    script = repo_root / "scripts" / "validation" / "check_commands_retired.py"
    if not script.exists():
        raise MissingScriptSkip("scripts/validation/check_commands_retired.py not present")
    exit_code, stdout, stderr = _run_subprocess(
        [sys.executable, str(script), "--repo-root", str(repo_root)]
    )
    output = (stdout or "") + (stderr or "")
    if output.strip():
        for line in output.strip().splitlines()[:40]:
            print(line)
    return bool(exit_code == 0)


def validate_retired_ownership_claims(repo_root: Path) -> bool:
    """Fail when a doc or docstring repeats an ownership claim ADR-109 retired.

    Wraps ``scripts/validation/check_retired_ownership_claims.py``. Issue #5788:
    after ADR-109 B1 the rule text, sibling READMEs, and generator docstrings
    kept calling the agent trees hand-maintained, and no gate reads prose. The
    wrapped script exits 0 when no retired claim is found, 1 when one is, and 2
    on a configuration error. Exit 1 and 2 are both hard failures here.
    """
    script = repo_root / "scripts" / "validation" / "check_retired_ownership_claims.py"
    if not script.exists():
        raise MissingScriptSkip("scripts/validation/check_retired_ownership_claims.py not present")
    exit_code, stdout, stderr = _run_subprocess(
        [sys.executable, str(script), "--repo-root", str(repo_root)]
    )
    output = (stdout or "") + (stderr or "")
    if output.strip():
        for line in output.strip().splitlines()[:40]:
            print(line)
    return bool(exit_code == 0)


def validate_skill_skip_clauses(repo_root: Path) -> bool:
    """Fail when sibling skill families lack well-formed SKIP routes.

    Wraps ``scripts/validation/check_skill_skip_clauses.py``. The wrapped script
    exits 0 when every member of every multi-member leading-token family routes
    to at least one real sibling and each family graph is connected, 1 when a
    violation is found, and 2 on a configuration error. Exit 1 and 2 are both
    hard failures here.
    """
    script = repo_root / "scripts" / "validation" / "check_skill_skip_clauses.py"
    if not script.exists():
        raise MissingScriptSkip("scripts/validation/check_skill_skip_clauses.py not present")
    exit_code, stdout, stderr = _run_subprocess(
        [sys.executable, str(script), "--repo-root", str(repo_root)]
    )
    output = (stdout or "") + (stderr or "")
    if output.strip():
        for line in output.strip().splitlines()[:40]:
            print(line)
    return bool(exit_code == 0)


def validate_skill_memory_references(repo_root: Path) -> bool:
    """Fail when instructions command a read of a memory that cannot resolve.

    Wraps ``scripts/validation/check_skill_memory_references.py``. The wrapped
    script exits 0 when every literal ``read_memory`` or ``edit_memory`` name
    in the skill and agent instruction corpus resolves under
    ``.serena/memories/``, 1 when one does not, and 2 when the given repo root
    is not a directory. Exit 1 and 2 are both hard failures here.

    Issue #4897: pr-comment-responder's BLOCKING Phase 0 named
    ``pr-comment-responder-skills`` while the memory was tracked as
    ``pr-review/pr-comment-responder-skills``, so the blocking step failed for
    any agent that followed the instruction literally.
    """
    script = repo_root / "scripts" / "validation" / "check_skill_memory_references.py"
    if not script.exists():
        raise MissingScriptSkip("scripts/validation/check_skill_memory_references.py not present")
    exit_code, stdout, stderr = _run_subprocess(
        [sys.executable, str(script), "--repo-root", str(repo_root)]
    )
    output = (stdout or "") + (stderr or "")
    if output.strip():
        for line in output.strip().splitlines()[:40]:
            print(line)
    return bool(exit_code == 0)


def validate_skill_raw_gh(repo_root: Path) -> bool:
    """Fail when a shipped SKILL.md tells an agent to run raw ``gh`` (issue #7865).

    Wraps ``scripts/validation/check_skill_raw_gh.py``. Exit 1 (a finding or a
    stale allowlist entry) and exit 2 (config) are both hard failures here.
    """
    script = repo_root / "scripts" / "validation" / "check_skill_raw_gh.py"
    if not script.exists():
        raise MissingScriptSkip("scripts/validation/check_skill_raw_gh.py not present")
    exit_code, stdout, stderr = _run_subprocess(
        [sys.executable, str(script), "--repo-root", str(repo_root)]
    )
    output = ((stdout or "") + (stderr or "")).strip()
    if output:
        print(output)
    return bool(exit_code == 0)


def validate_sync_registry(repo_root: Path) -> bool:
    """Enforce that every shared lib package is registered for sync (Issue #1909).

    `build/scripts/lib_mirror.py:SYNC_PAIRS` lists the shared packages copied
    into `.claude/lib/` for plugin distribution. A new lib package added
    without a SYNC_PAIRS entry silently misses the sync and crashes a shimmed
    hook at install time. This gate fails when a package under the source roots
    or under `.claude/lib/` is unregistered.
    """
    script = repo_root / "scripts" / "validation" / "validate_sync_registry.py"
    if not script.exists():
        raise MissingScriptSkip("scripts/validation/validate_sync_registry.py not present")
    exit_code, stdout, stderr = _run_subprocess(
        [sys.executable, str(script), "--repo-root", str(repo_root)]
    )
    output = (stdout or "") + (stderr or "")
    if output.strip():
        for line in output.strip().splitlines()[:40]:
            print(line)
    return bool(exit_code == 0)


def validate_agent_catalog(repo_root: Path) -> bool:
    """Detect drift between docs/agent-catalog.md and templates/agents/.

    Wraps ``scripts/validation/validate_agent_catalog.py``. The wrapped script
    regenerates the catalog to a buffer and exits 0 when the committed file
    matches, 1 on drift or a missing catalog, 2 on config error, and 3 on a bad
    template. Any non-zero exit is a hard failure: a stale catalog is the exact
    thing this gate exists to catch (Issue #1904).

    Fails closed when the validator is absent rather than raising
    MissingScriptSkip; a silent skip would defeat the gate.
    """
    script = repo_root / "scripts" / "validation" / "validate_agent_catalog.py"
    if not script.exists():
        print(
            "[ERROR] validate_agent_catalog.py absent; the agent-catalog gate "
            "cannot run. Hard failure: the gate is the point of registering "
            "this validator.",
            file=sys.stderr,
        )
        return False
    exit_code, stdout, stderr = _run_subprocess([sys.executable, str(script)])
    output = (stdout or "") + (stderr or "")
    if output.strip():
        for line in output.strip().splitlines()[:40]:
            print(line)
    return bool(exit_code == 0)


_MODEL_PIN_BACKLOG_PREFIX = "[model-pins]   backlog: "
_MODEL_PIN_BACKLOG_SAMPLE = 10


def _print_model_pin_report(output: str) -> None:
    """Print the model-pin report, sampling only the grandfathered backlog.

    ``check_model_pins.py`` prints the whole grandfathered backlog (currently
    over one hundred lines) before any new violations and the summary footer. A
    flat head truncation would bury the violation lines this warn gate exists to
    surface, so cap only the per-item backlog lines and always print every other
    line (the scan count, the backlog header, ``VIOLATION`` lines, the violation
    count, the ``OK`` line, and the warn-mode footer).
    """
    lines = output.strip().splitlines()
    if not lines:
        return
    backlog_seen = 0
    for line in lines:
        if line.startswith(_MODEL_PIN_BACKLOG_PREFIX):
            backlog_seen += 1
            if backlog_seen <= _MODEL_PIN_BACKLOG_SAMPLE:
                print(line)
            elif backlog_seen == _MODEL_PIN_BACKLOG_SAMPLE + 1:
                print(
                    f"{_MODEL_PIN_BACKLOG_PREFIX}... additional grandfathered "
                    "pins omitted; run check_model_pins.py to see all"
                )
            continue
        print(line)


def validate_model_pins(repo_root: Path) -> bool:
    """Surface model-pin drift in warn mode (ADR-080; Issue #3073).

    Wraps ``scripts/validation/check_model_pins.py --mode warn``. Warn mode
    reports unpinned or mismatched model references and exits 0 even when
    violations exist, so this gate never blocks the pre-PR cycle; enforcement
    stays in CI. The wrapped script exits 2 only when the baseline or manifest
    is present but unreadable or malformed (a real configuration defect), which
    is surfaced as a failure here. An absent baseline or manifest is treated as
    empty by the check, so it does not exit 2 and does not fail this gate.
    """
    script = repo_root / "scripts" / "validation" / "check_model_pins.py"
    if not script.exists():
        raise MissingScriptSkip("scripts/validation/check_model_pins.py not present")
    exit_code, stdout, stderr = _run_subprocess([sys.executable, str(script), "--mode", "warn"])
    _print_model_pin_report((stdout or "") + (stderr or ""))
    return bool(exit_code == 0)


_SAME_PR_SCRIPT = Path("src/claude/skills/test/scripts/doc_accuracy.py")
_SAME_PR_CODE_SUFFIXES = (
    ".py",
    ".cs",
    ".ts",
    ".tsx",
    ".js",
    ".ps1",
    ".sh",
    ".md",
    ".tmpl",
    ".json",
    ".yaml",
    ".yml",
)


def _branch_changes_code(repo_root: Path, base_ref: str) -> bool | None:
    """True when the branch diff touches a scannable file.

    None when git diff fails. False when no scannable file changed.
    Docs-only and structured-data changes can contradict their own counts.
    Source files can carry docstrings and comments.
    """
    exit_code, stdout, stderr = _run_subprocess(
        ["git", "-C", str(repo_root), "diff", "--name-only", f"{base_ref}...HEAD"]
    )
    if exit_code != 0:
        print((stderr or stdout or "git diff failed").strip()[-600:])
        return None
    return any(
        line.strip().endswith(_SAME_PR_CODE_SUFFIXES) for line in (stdout or "").splitlines()
    )


def validate_doc_accuracy_same_pr(repo_root: Path) -> bool:
    """Advisory same-PR doc accuracy scan (never blocks on findings).

    Runs ``doc_accuracy.py --same-pr`` against the branch base when the branch
    diff changes a code file, and prints the findings and checklist counts.
    Exit 10 (findings at or above the threshold) is reported and still passes,
    like ``validate_model_pins`` warn mode. Any other nonzero exit is a
    configuration or crash defect and fails the gate.
    """
    script = repo_root / _SAME_PR_SCRIPT
    if not script.exists():
        raise MissingScriptSkip(f"{_SAME_PR_SCRIPT} not present")
    base_ref = _resolve_branch_base_ref(repo_root)
    if base_ref is None:
        raise MissingScriptSkip("no branch base ref resolved")
    changed = _branch_changes_code(repo_root, base_ref)
    if changed is None:
        return False
    if not changed:
        print("  same-pr: 0 scannable files changed against the base")
        return True
    import tempfile

    with tempfile.TemporaryDirectory(prefix="same-pr-") as out_dir:
        exit_code, stdout, stderr = _run_subprocess(
            [
                sys.executable,
                str(script),
                "--target",
                str(repo_root),
                "--output-dir",
                out_dir,
                "--diff-base",
                base_ref,
                "--same-pr",
                "--phases",
                "1",
                "--format",
                "summary",
            ]
        )
        if exit_code not in (0, 10):
            print((stderr or stdout or "").strip()[-600:])
            return False
        for line in (stdout or "").splitlines():
            if line.startswith("Same-PR"):
                print(f"  {line}")
        _print_same_pr_findings(Path(out_dir) / "same-pr-findings.json")
    return True


def _print_same_pr_findings(path: Path) -> None:
    import json

    try:
        findings = json.loads(path.read_text(encoding="utf-8"))["findings"]
    except (OSError, ValueError, KeyError):
        return
    for item in findings:
        prose, code = item["prose"], item["code"]
        print(
            f"  [{item['rule']}] {prose['file']}:{prose['line']} vs "
            f"{code['file']}:{code['line']}: {item['message']}"
        )
