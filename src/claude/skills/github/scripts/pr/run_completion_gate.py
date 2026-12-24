#!/usr/bin/env python3
# taste-lint: ignore complexity -- pre-existing debt, unlinted before the ADR-119 source classification
# taste-lint: ignore file-size -- pre-existing debt, unlinted before the ADR-119 source classification
"""Run the /pr-review completion gate against a pull request.

Reads completion_criteria from a config YAML, dispatches each criterion's
verification command, parses the resulting JSON, and evaluates the
``pass_when`` expression. Prints a per-criterion result table. Exits 0 if
every criterion passes, 1 if any criterion fails, and 3 with verdict
``unknown`` when a refused session left criteria unverified and none failed.

This replaces the prior narrative completion gate where the agent claimed
verdicts like "0 unresolved threads". Each verdict is now produced by an
external command whose JSON output IS the source of truth. The script
dispatches; it does not narrate.

The ``pass_when`` mini-DSL supports:

  * dotted path access:        ``stdout-json.unresolved_count``
  * literals:                  integers, ``true``, ``false``, ``null``,
                               and double-quoted strings
  * comparison operators:      ``==``, ``!=``
  * boolean composition:       ``AND``, ``OR`` (left-to-right; no parens)

The ``stdout-json`` prefix denotes the parsed JSON object on the
command's stdout. Any other dotted prefix is treated as a literal lookup
into the same object (so ``stdout-json.x`` and ``x`` are equivalent).

Each criterion may set ``fail_open: true`` to treat dispatch errors
(non-zero exit, non-JSON stdout) as a pass. Default is ``fail_open:
false``: if the command misbehaves, the criterion fails closed. This
matches the retrospective's "Reporting-Without-Acting Anti-Pattern"
guidance: a verifier that cannot verify must not be silently treated as
having verified.

If the DSL is insufficient, a criterion may instead specify
``pass_when_python: "lambda d: <expr>"``. The expression receives the
parsed stdout-json dict and must return a truthy/falsy value. The
lambda is parsed with ``ast`` and evaluated through a safe subset
(boolean composition, comparisons, constants, and ``d.get(...)``
lookups); arbitrary Python does NOT run. Prefer ``pass_when`` where
possible.

Trust model
-----------

This dispatcher executes ``command`` strings read from the YAML config,
so the config must come from an origin the checked-out PR cannot write.
There are exactly TWO such origins, and conflating them is what earlier
revisions of this paragraph did:

  * A **repository** config, the default. ``--config`` is canonicalised
    and rejected unless it lives under the repository root via
    ``scripts.utils.path_validation.validate_safe_path``, and its bytes
    are then verified against the trusted ref, because the repository
    root is exactly the tree the PR CAN write.
  * An **install-trusted** config (issue #5112, Option 1). It lives in a
    host-declared plugin root whose tree is DISJOINT from both the
    consumer's git work tree and ``_PROJECT_ROOT``, checked in both
    containment directions. Byte verification is skipped because there
    is nothing in the consumer repository to compare against; the origin
    carries the trust. See :func:`_install_trusted_root` for the four
    conditions and for what this does not close. The trust ANCHOR is
    still validated on this path, including the ``refs/remotes/*``
    requirement.

"Disjoint" is not "outside": a root of ``$HOME`` with the repository at
``$HOME/repo`` is outside the repository while containing every file the
PR wrote, and a one-way test admitted exactly that (CWE-829). The
``pass_when_python`` evaluator no longer calls ``eval``: it parses the
lambda with ``ast`` and walks a whitelisted node set, so a config
expression cannot reach Python's class hierarchy or any builtin. This
closes the arbitrary-code-execution surface the prior ``eval``-based
evaluator carried on PR-branch configs (see below).

PR-branch trust boundary (CWE-829)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

When the dispatcher is invoked by ``/pr-review`` after checking out a
PR branch (via ``gh pr checkout``), the config it reads is the PR
branch's copy of ``pr-review-config.yaml`` -- NOT the trusted version
on the base branch. A malicious PR could edit
``completion_criteria.command`` and the dispatcher would execute it on
the reviewer's machine (CWE-829: inclusion of functionality from
untrusted control sphere). ``validate_safe_path`` keeps the file
inside the repo; it does NOT make the file trusted.

The dispatcher therefore verifies the CONFIG FILE itself, before any
criterion is dispatched: :func:`_verify_config_trust` compares the
working-tree config byte for byte against the copy at ``--trusted-ref``
(default ``origin/main``; must resolve to a remote-tracking ref under
``refs/remotes/*``, because ``HEAD`` or a local branch can be moved by
the checked-out PR and cannot anchor trust). The single buffer that is
verified is the same buffer that is parsed and dispatched (no CWE-367
window). The outcomes:

  * **trusted** -- bytes identical to the trusted blob after checkout
    filters (``git cat-file --filters`` reproduces the checkout
    conversion the local checkout applies to that path, so
    ``core.autocrlf`` consumers do not false-halt on line endings);
    dispatch proceeds.
  * **diverged** -- bytes differ (whitespace included; byte identity is
    the contract). The gate halts with exit 2 before executing any
    command and prints a unified diff to stderr.
  * **missing-base** -- the config does not exist at the trusted ref, so
    tampering is indistinguishable from a new file. Halt, exit 2.
  * **git-error** -- verification itself is impossible (not a git work
    tree, trusted ref absent or not remote-tracking, git missing or
    timing out). Halt, exit 3.
  * **install-trusted** -- the config lives inside a host-declared
    plugin root (``COPILOT_PLUGIN_ROOT`` / ``CLAUDE_PLUGIN_ROOT``) that
    is outside the consumer's work tree, so no comparison is attempted
    and dispatch proceeds (issue #5112, Option 1). This is an ORIGIN
    claim, not a verification outcome: the operator installed the
    directory and PR content cannot write it, which is the same
    reasoning ``_ARGV_EXTERNAL`` already applies to an installed-plugin
    script named in a criterion's argv. The in-repo ``.claude/``
    fallback is excluded by construction, because it is inside the work
    tree and therefore PR-controlled. See
    :func:`_install_trusted_root` for the four conditions and for the
    residual this does not close.

Before issue #5112 there was no such status and the bundled config was
unreachable rather than untrusted: containment refused any ``--config``
outside the project root, so an installed ``/pr-review`` halted before
the trust check ran at all. Widening only the origin, and leaving the
command boundary below untouched, is what keeps that fix from becoming
a general relaxation.

A human who has inspected the surfaced diff can approve execution
explicitly by re-running with ``--approve-untrusted-config``, which
proceeds through **diverged** and **missing-base** with a loud stderr
warning and records the trust status in the JSON payload. **git-error**
is never overridable: with verification impossible there is no
trustworthy diff a human could have inspected, so approval would turn
an unverifiable state into an execution path. Config evolution through
normal PRs needs no flag: once the change merges to the base branch,
working tree and trusted ref agree again.

Two properties of the anchor and the surfaced text:

  * Surfaced diffs and config excerpts are PR-controlled text shown to
    the human whose inspection authorizes approval. C0/C1 control
    characters and Unicode bidi controls in them are escaped to a
    visible ``\\uXXXX`` form before printing, so a terminal cannot
    render a different command than the one approval would execute
    (Trojan Source, CVE-2021-42574).
  * The trusted ref is a locally cached remote-tracking ref, so trust
    is anchored to the operator's last fetch of the base branch. A
    stale ref anchors to an OLDER base-branch state, which PR content
    still cannot move; the residual is a rollback to previously merged
    config. Fetch the base branch before running when freshness
    matters.

Dispatched-file trust boundary (CWE-829 / CWE-494)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

A trusted config still NAMES files, and those files live in the same
checked-out PR tree. So once the config passes, and before any
criterion runs, :func:`_verify_command_trust` renders every criterion's
command with the same :func:`_format_command` the dispatcher uses and
byte-compares each argv element that resolves to a git-tracked file
inside the work tree against its copy at ``--trusted-ref``. The
outcomes mirror the config check: **trusted** proceeds, **untrusted**
(bytes differ, or the file is absent at the trusted ref) halts with
exit 2 and lists the files, and **git-error** halts with exit 3 and is
never overridable. ``--approve-untrusted-config`` covers the untrusted
case as well; there is one approval model, not two.

What is classified, and why:

  * Option flags (leading ``-``), the substituted PR number, bare
    interpreter names that are not paths (``python3`` resolves under
    the cwd but no such file exists), and directories are skipped:
    there is nothing to compare. Classification is by token shape and
    by what is on disk, never by argv position. There is no
    option-position tracking, so an option VALUE that names an existing
    file is classified exactly like any other path token. That is how
    a tracked ``--dispositions-file`` value comes to be compared.
  * Files OUTSIDE the git work tree are recorded in
    ``command_trust.skipped_external_files`` and not compared. An
    absolute interpreter path or an installed-plugin script cannot be
    rewritten by a PR to the consumer repository, and it has no
    trusted-ref copy to compare against.
  * UNTRACKED work-tree files are recorded in
    ``command_trust.skipped_untracked_files`` and not compared. PR
    content arrives through a checkout, so it is always tracked; an
    untracked file is the operator's own state, such as a local scratch
    fixture a reviewer writes during the review. Comparing those would
    halt every real run against a trusted-ref copy that cannot exist.

    ``--dispositions-file`` used to be the example here and is no longer
    a safe one. Classification follows the git state of the workspace
    this runs in, nothing else, and that answer differs by workspace.
    In the upstream repository, PR #5481 committed
    ``.project-toolkit/pr-checks/dispositions.json``, the path the shipped config
    passes, so there it is tracked and compared, and a PR that edits it
    halts the gate until the change is approved. That is the posture to
    want for a file whose contents can wave a red check through. In an
    installed-plugin consumer it is not the same file. Each marketplace
    maps ``project-toolkit`` to one root and only one, ``./src/claude`` in
    ``.claude-plugin/marketplace.json`` and ``./src/copilot-cli`` in
    ``.github/plugin/marketplace.json``, and neither root contains the
    upstream ``.agents`` tree, so a consumer workspace has no such path
    until someone writes one, and a file written there is untracked and
    skipped exactly as before.
  * A repo-local path whose resolution leaves the work tree (a
    PR-committed symlink) or cannot be resolved fails closed as
    untrusted: the link is PR content and its target has no trusted-ref
    copy (CWE-59).

Static imports are inside the boundary too. Every argv-named ``.py``
file is parsed with ``ast`` and each module it imports is resolved
against the roots that script can actually import from: its own
directory, any ``lib`` directory in an ancestor at or below the work
tree, and the work tree root. Resolution recurses, so the whole
work-tree import closure is verified. This is not hypothetical
tidiness: all five verifiers the shipped ``pr-review-config.yaml``
names put ``<repo>/.claude/lib`` on ``sys.path`` and import
``github_core.api`` before doing any work, so leaving imports outside
the boundary left the CVSS 8.8 path open with every named script
byte-identical to the trusted ref (PR #5146 security review, F-1).

Dynamic loads are inside the boundary too (ADR-101 Application B, issue
#5245). A load through ``importlib.import_module``, ``__import__``,
``importlib.util.spec_from_file_location``, ``SourceFileLoader`` or ``runpy``
whose target is a string literal, or a path built only from ``__file__`` and
string literals, is resolved: the target joins the closure and is
byte-verified like any imported module. A recognised load that cannot be
resolved that way, and an ``exec`` or ``eval`` of anything but inert constant
code, fails closed: the gate halts as untrusted (exit 2), naming
``file:line``, and a human who inspected the listing can approve it.
Recognition is a denylist of call names, sound because a PR-rewritten
verifier already halts on the byte comparison; the comment above
``_MODULE_LOADS`` lists what it does not recognise. ``new_pr.py`` loading
``pr_validations.py`` through a computed path is the case this was decided
against. It falls on the fail-closed side and is not reachable from any
verifier the shipped config names (14 named scripts, 34 files, zero dynamic
loads, measured 2026-09-29). The reasoning, and the constructs it does not
recognise, sit in the comment above ``_MODULE_LOADS``.

The closure was chosen over verifying the containing directory
because a directory rule halts on any sibling change, including files
no criterion loads, and that is what trains an operator to pass
``--approve-untrusted-config`` by reflex. The closure covers what
actually executes and nothing else.

Scope of the guarantee
~~~~~~~~~~~~~~~~~~~~~~

``config_trust: trusted`` plus ``command_trust: trusted`` asserts that
the config, every tracked work-tree file its commands name, and that
closure's statically-resolvable work-tree imports are the trusted ref's
copies. What remains outside, and is covered by neither field:

  * **A ``sys.path`` entry built at runtime** from a value this module does
    not model, or a C extension loaded by path. Every shipped verifier edits
    ``sys.path`` for ``.claude/lib``, which the closure models, so flagging
    the call would halt them all. Dynamic loads by a recognised call are no
    longer in this list: they resolve or halt. Unrecognised routes (aliases,
    ``getattr``, ``pickle``, ``ctypes`` and the rest listed above
    ``_MODULE_LOADS``) remain outside it.
  * **Untracked work-tree files.** Recorded, not compared. PR content
    arrives through a checkout and is therefore tracked, so this is a
    scoping decision rather than a gap in coverage of PR content. A
    path that is untracked because it sits in a submodule or nested
    repository is NOT skipped; it fails closed.
  * **This dispatcher.** ``run_completion_gate.py`` lives in the same
    PR tree; a PR that rewrites it to skip the check executes attacker
    code while printing a trusted verdict. Nothing a script asserts
    about itself can close that.
  * **The window between verification and dispatch.** Unlike the config
    check, which verifies the exact buffer it then parses, the command
    check verifies files on disk and ``_evaluate_criterion`` re-opens
    them when it executes (CWE-367). Anything able to write to the work
    tree between the two can swap a verified file. That is a local
    attacker, not the PR under review, whose content is fixed at
    checkout; do not read the config check's no-TOCTOU property as
    extending here.

Each residual is the same exposure as running any test or lint on a PR
branch. Do not read these fields as covering them.

Substitution
------------

Only ``{pr}`` is substituted into ``command`` templates, and the
substituted value is the integer ``--pull-request`` argument validated
by argparse (``type=int``) plus a positivity check. Other ``{...}``
slots present in the surrounding ``pr-review-config.yaml`` (for
example ``{thread_id}`` or ``{body}`` in the thread-resolution scripts)
belong to other consumers and are not handled here. Future maintainers
extending this dispatcher must re-validate every new slot they add.

Exit codes follow ADR-035:
    0 - All criteria passed
    1 - At least one criterion failed (or had an evaluation error)
    2 - Config/usage error (config missing, malformed, no criteria, or
        untrusted: diverged from / absent at the trusted ref)
    3 - External error. With no payload: trust verification impossible, git
        failed, and no criterion ran. With ``verdict: unknown``: criteria ran
        and a refused session left some unverified, and none failed.
"""

from __future__ import annotations

import argparse
import ast
import contextlib
import difflib
import functools
import json
import os
import re
import shlex
import subprocess
import sys
import unicodedata
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, NamedTuple, TypeVar


# Resolve the project root by walking up to find the ``scripts/``
# package. A fixed ``parents[N]`` index works for the canonical
# ``.claude/skills/.../pr/`` location but breaks for the
# ``src/copilot-cli/skills/.../pr/`` mirror (one extra ``src/`` level)
# and for an installed plugin (the script lives under
# ``~/.copilot/installed-plugins/`` with no ``scripts/`` tree above it).
# The walk resolves the right root regardless of where the script lives.
def _resolve_project_root() -> Path:
    here = Path(__file__).resolve().parent
    for ancestor in (here, *here.parents):
        if (ancestor / "scripts" / "utils" / "path_validation.py").is_file():
            return ancestor
    # Installed-plugin context (issue #2572): the script is bundled without the
    # repo's scripts/ tree. The plugin runs with cwd = the user's repo, so
    # resolve the project root from the working directory by walking up for a
    # repo marker. This makes the default config path and path containment base
    # point at the user's repo, not the installed-plugins directory.
    cwd = Path.cwd().resolve()
    for ancestor in (cwd, *cwd.parents):
        if (ancestor / ".claude").is_dir() or (ancestor / ".git").exists():
            return ancestor
    return cwd


_PROJECT_ROOT = _resolve_project_root()
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

try:
    from scripts.utils.path_validation import validate_safe_path
except ModuleNotFoundError:
    # Installed-plugin fallback (issue #2572): the repo's top-level scripts/
    # package is not bundled with the skill, so the canonical import is
    # unavailable when the user's repo is not ai-agents itself.
    # Canonical source:
    # scripts/utils/path_validation.py::validate_safe_path. Contract quote:
    # "Resolve path safely within base directory."
    # Divergence: this fallback is local to installed-plugin execution and
    # implements only the containment contract needed by this script.
    def validate_safe_path(path: str | Path, base_dir: str | Path) -> Path:
        """Resolve ``path`` under ``base_dir`` and reject any escape."""
        resolved_base = Path(base_dir).resolve()
        if not resolved_base.exists():
            raise FileNotFoundError(f"Base directory does not exist: {base_dir}")
        if not resolved_base.is_dir():
            raise ValueError(f"Base path is not a directory: {base_dir}")
        resolved_path = (resolved_base / path).resolve()
        try:
            resolved_path.relative_to(resolved_base)
        except ValueError:
            raise ValueError(f"Path {path} is outside base directory {base_dir}") from None
        return resolved_path


# PyYAML is a hard dependency for this script. The rest of the codebase
# already requires PyYAML; matching that is simpler than maintaining a
# stdlib-only loader and avoids the schema-drift risk of a partial parser.
try:
    import yaml as _yaml_module

    yaml: Any = _yaml_module
    _HAVE_YAML = True
except ImportError:  # pragma: no cover - exercised when PyYAML missing
    yaml = None
    _HAVE_YAML = False


# ---------------------------------------------------------------------------
# Config loading
# ---------------------------------------------------------------------------


# The last-resort config location when no ``--config`` is passed. The
# ``.claude`` segment is the CONSUMER's own directory, not a plugin root:
# _PROJECT_ROOT resolves to the user's repository (see _resolve_project_root
# above), so this reads a file the installing repository owns. That is the
# consumer-workspace case in .claude/rules/plugin-self-containment.md, not an
# upstream-only dependency, and the resolver in the pr skill reaches
# every plugin root before falling back here.
#
# check_skill_portability.py counts it as an upstream reference anyway: its
# pattern set matches ``.claude/skills`` and cannot tell the two cases apart,
# which that rule states outright. The reference is not new. It moved here from
# ``.claude/commands/pr-review-config.yaml`` under ADR-064, a directory the
# pattern set does not cover, so the count rose without the dependency changing.
_DEFAULT_CONFIG_PATH = _PROJECT_ROOT / ".claude" / "skills" / "pr" / "pr-review-config.yaml"


class ConfigError(Exception):
    """Schema or load error in the completion-gate config.

    Raised by :func:`_read_config_bytes`, :func:`_load_config_bytes`,
    and :func:`_evaluate_criterion` to
    distinguish a config bug (which the dispatcher exits 2 for, per
    ADR-035) from a criterion that legitimately failed (exit 1).
    """


class WorkTreeUnavailableError(Exception):
    """The consumer's git work tree could not be established.

    Raised by :func:`_consumer_work_tree` and handled in
    :func:`_resolve_and_read_config`, which exits **3**, not 2. Per
    ADR-035 and this repo's exit-code table (0 ok, 1 logic, 2 config,
    3 external, 4 auth), a git probe that cannot run, times out, or
    reports no work tree is an EXTERNAL failure. The config path is not
    what is wrong, so reporting it as one sends the reader to the wrong
    place. This is the same reasoning that already makes
    :data:`TRUST_GIT_ERROR` exit 3 and non-overridable: with the extent
    of PR-controlled content unknown, no approval could be informed.

    It is raised only after a plugin-root variable has been declared and
    named an existing directory. A run with neither variable set never
    probes git and is unaffected.
    """


def _read_config_bytes(path: Path) -> bytes:
    """Read the config exactly once. Raises ConfigError on any failure mode.

    The returned buffer is what gets trust-verified AND parsed, so there
    is no window for the file to change between the two (CWE-367).
    """
    if not path.is_file():
        raise ConfigError(f"Config file not found: {path}")
    try:
        return path.read_bytes()
    except OSError as exc:
        raise ConfigError(f"Cannot read config {path}: {exc}") from exc


def _load_config_bytes(raw: bytes, path: Path) -> dict[str, Any]:
    """Parse config bytes as YAML. Raises ConfigError on any failure mode.

    ``RecursionError`` is caught alongside ``yaml.YAMLError`` because it
    is not a YAMLError subclass: deeply nested untrusted input would
    otherwise escape as a traceback and exit 1, which this script's
    ADR-035 contract reserves for "a criterion failed", not "the config
    could not be parsed".
    """
    if not _HAVE_YAML:
        # Name the interpreter rather than a bare `pip install`. The shipped
        # skill invokes this through `uv run python`, which resolves to the
        # consumer project's environment, while a bare `pip` targets whatever
        # is first on PATH. Those can differ, so the old text could send an
        # operator to install PyYAML somewhere the next run never looks.
        raise ConfigError(
            "PyYAML is required to parse the completion-gate config; install "
            f"it for the interpreter running this script ({sys.executable}). "
            "Under uv that is `uv run --with pyyaml python ...`; a bare "
            "`pip install pyyaml` may target a different environment.",
        )
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ConfigError(f"Config {path} is not valid UTF-8: {exc}") from exc
    try:
        data = yaml.safe_load(text)
    except (yaml.YAMLError, RecursionError) as exc:
        raise ConfigError(f"Cannot parse config {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(
            f"Config root must be a mapping, got {type(data).__name__}",
        )
    return data


# ---------------------------------------------------------------------------
# Config trust verification (CWE-829)
# ---------------------------------------------------------------------------


# Trust statuses returned by _verify_config_trust.
TRUST_TRUSTED = "trusted"
TRUST_DIVERGED = "diverged"
TRUST_MISSING_BASE = "missing-base"
TRUST_GIT_ERROR = "git-error"
# Usage-error status used by _enforce_config_trust before verification
# runs: a syntactically malformed --trusted-ref is a CLI usage error
# (exit 2), not a verification outcome, so it does not reuse
# TRUST_GIT_ERROR (whose contract is exit 3).
TRUST_MALFORMED_REF = "malformed-ref"
# Trust status for a config that lives inside a host-declared plugin root
# outside the consumer's work tree (issue #5112, Option 1). It is NOT a
# verification outcome: nothing is compared against the trusted ref,
# because there is nothing in the consumer repository to compare against.
# The origin itself carries the trust, exactly as _ARGV_EXTERNAL already
# treats an installed-plugin script the argv names.
TRUST_INSTALL_TRUSTED = "install-trusted"

# Host-declared plugin roots, in the order resolve_pr_review_config() in
# .claude/skills/pr/references/pr-review.md consults them. Quoted verbatim from that
# function per .claude/rules/canonical-source-mirror.md, first two list
# entries only (the rest are the in-repo and installed-plugin fallbacks,
# which this constant deliberately does not cover):
#
#     for root in \
#       "${COPILOT_PLUGIN_ROOT:-}" \
#       "${CLAUDE_PLUGIN_ROOT:-}" \
#       ...
#       if [ -n "$root" ] && [ -f "$root/skills/pr/pr-review-config.yaml" ]; then
#
# The loop CONTINUES when a root is set but does not hold the config, so
# COPILOT_PLUGIN_ROOT being set does not by itself exclude
# CLAUDE_PLUGIN_ROOT. _host_declared_roots below matches that: it yields
# both in order and the caller falls through to the second when the
# first does not contain the config.
#
# An earlier revision cited ${COPILOT_PLUGIN_ROOT:-${CLAUDE_PLUGIN_ROOT:-.claude}}
# as the canonical form. That expression lives elsewhere and means
# something DIFFERENT: it selects COPILOT_PLUGIN_ROOT whenever that is
# set, with no fall-through on a missing config. Copying its semantics
# here would have broken the second-root case. Found by Copilot review
# on PR #5329.
_PLUGIN_ROOT_ENV_VARS = ("COPILOT_PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT")

# This dispatcher's own location, used to bind install trust to the plugin
# that SHIPS this file. Module-level so tests can rebind it; the value is
# never read from the environment.
#
# Being a directory the host named is not evidence the root belongs to us.
# This repository already documents that it may not: _resolve_lib_dir in
# pr/scripts/cluster_threads.py says COPILOT_PLUGIN_ROOT is
# "set by the Copilot CLI host, may point to whichever plugin triggered the
# context-mode hook, not this one", and resolve_pr_conflicts.py records the
# same for CLAUDE_PLUGIN_ROOT under issue #4961. Both defend by validating
# each candidate before use; this function did not.
#
# Reproduced before the fix (Copilot review, PR #5329): a co-installed plugin
# root exported as COPILOT_PLUGIN_ROOT, holding its own config at the
# then-current commands/pr-review-config.yaml, was install-trusted, and its
# criterion
# `sh -c '...'` EXECUTED, printing its marker to stderr. Command trust caught
# nothing because a bare `sh`, an option `-c`, and an option VALUE are all
# skipped, so no argv token resolved to a work-tree file (CWE-829).
_DISPATCHER_PATH = Path(__file__).resolve()

# A trusted ref must look like a git revision and must not start with
# ``-`` so it can never be parsed as a git option (argument injection).
_TRUSTED_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/@^~{}-]*$")

_GIT_TIMEOUT_SECONDS = 30


def _one_line(text: str) -> str:
    """Escape the line breaks a file name could use to forge extra listing lines."""
    return (
        text.replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _escape_terminal_controls(text: str) -> str:
    """Render PR-controlled text safely for the approving human's terminal.

    PR-controlled text (diffs, config excerpts) is shown to the human
    whose inspection authorizes --approve-untrusted-config. Unicode
    format characters (category Cf, which includes the bidi controls
    such as U+202E) can make a terminal display a different command
    than the one that would execute (Trojan Source, CVE-2021-42574),
    and C0/C1 controls (category Cc, e.g. CR, ESC) can overwrite or
    restyle previously printed lines. Every Cc/Cf character except
    newline and tab is therefore rendered as a visible ``\\uXXXX``
    escape.
    """
    return "".join(
        ch
        if ch in ("\n", "\t") or unicodedata.category(ch) not in ("Cc", "Cf")
        else f"\\u{ord(ch):04x}"
        for ch in text
    )


class TrustCheck(NamedTuple):
    """Outcome of comparing the on-disk config against the trusted ref.

    ``status`` is one of the TRUST_* constants. ``detail`` carries the
    unified diff for :data:`TRUST_DIVERGED` and the error description
    for the other non-trusted statuses; it is empty when trusted.
    """

    status: str
    detail: str


def _run_git(args: list[str], cwd: Path) -> subprocess.CompletedProcess[bytes]:
    """Run a git command, capturing raw bytes.

    Byte capture matters because ``git cat-file --filters`` output is
    compared byte for byte against the working-tree config; decoding
    would corrupt the comparison on non-UTF-8 content.
    """
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        timeout=_GIT_TIMEOUT_SECONDS,
        check=False,
    )


def _require_remote_tracking_ref(
    trust_anchor_ref: str,
    cwd: Path,
) -> TrustCheck | None:
    """``None`` when the ref anchors trust; a git-error TrustCheck otherwise.

    The ref must resolve to ``refs/remotes/*``. ``HEAD``, a local branch, a
    tag, and a bare SHA are all refused, because the checked-out PR can move
    or create them, which would make trust self-referential: the PR's own
    content would become the thing its content is compared against.

    Extracted so the install-trusted path and :func:`_verify_config_trust`
    cannot diverge. They did: this check lived only in the latter, which
    install trust skips, and `--trusted-ref HEAD` then let command trust
    compare PR-modified verifiers against the PR's own commit and execute
    them (Copilot review, PR #5329). One implementation, two callers, is
    what keeps the two paths honest about the same requirement.
    """
    # Guarded HERE, not at the call sites. _verify_config_trust happens to
    # call this inside its own try, but the install-trusted caller invokes it
    # directly, so a git timeout or a missing binary escaped as a traceback
    # and exit 1 instead of the documented non-overridable exit 3. Putting
    # the catch in the shared helper is what stops the two callers from
    # disagreeing about it, which is the same failure that produced this
    # helper in the first place (Copilot review, PR #5329).
    try:
        proc = _run_git(
            ["rev-parse", "--symbolic-full-name", trust_anchor_ref],
            cwd,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return TrustCheck(
            TRUST_GIT_ERROR,
            f"could not resolve trusted ref {trust_anchor_ref!r}: {exc}",
        )
    full_name = proc.stdout.decode(errors="replace").strip()
    if proc.returncode == 0 and full_name.startswith("refs/remotes/"):
        return None
    return TrustCheck(
        TRUST_GIT_ERROR,
        f"trusted ref {trust_anchor_ref!r} must resolve to a "
        f"remote-tracking ref (refs/remotes/*), got "
        f"{full_name or 'a local, detached, or unknown revision'}; "
        f"HEAD and local branches can be moved by the checked-out "
        f"PR and cannot anchor trust",
    )


def _verify_config_trust(
    config_path: Path,
    trust_anchor_ref: str,
    tree_bytes: bytes,
) -> TrustCheck:
    """Compare ``tree_bytes`` byte for byte against the trusted-ref copy.

    ``tree_bytes`` is the single read of the config the caller will also
    parse and dispatch from, so the bytes verified ARE the bytes executed
    (no TOCTOU window between verification and parse; CWE-367).

    Byte identity is deliberate: a whitespace-only or comment-only edit
    still halts, because "close enough" comparison is exactly where a
    tampered ``completion_criteria.command`` would hide. The trusted side
    is read with ``git cat-file --filters``, which applies the same
    checkout conversion (EOL, working-tree-encoding) the working tree
    received, so a consumer repo with ``core.autocrlf`` does not
    false-halt on line endings alone. The claim is deliberately modest:
    custom smudge/process filter drivers can rewrite content
    arbitrarily, so a match proves the working tree carries the LOCAL
    CHECKOUT CONVERSION of the trusted content. Those drivers live in
    git config, which PR content cannot modify; a PR-controlled
    ``.gitattributes`` can only select among locally configured
    conversions, not define new filter commands.

    The trusted ref must resolve to a remote-tracking ref
    (``refs/remotes/*``). ``HEAD``, a local branch, a tag, or a bare SHA
    is refused: after ``gh pr checkout`` those can point at or be moved
    by the PR's own history, so "trusted" would be self-referential.

    The caller decides what each status means for the exit code; this
    function never raises.
    """
    try:
        proc = _run_git(["rev-parse", "--show-toplevel"], config_path.parent)
        if proc.returncode != 0:
            return TrustCheck(
                TRUST_GIT_ERROR,
                f"{config_path} is not inside a git work tree: "
                f"{proc.stderr.decode(errors='replace').strip()}",
            )
        toplevel = Path(proc.stdout.decode(errors="replace").strip())

        # The config's work tree must BE the project root's work tree.
        # rev-parse from config_path.parent resolves the NEAREST git
        # repository, so a config placed inside a PR-vendored nested
        # repository or initialized submodule would otherwise be
        # verified against that nested repository's origin/main, whose
        # remote the PR author can own, making an attacker-committed
        # config byte-identical to an attacker-controlled trusted ref.
        proc = _run_git(["rev-parse", "--show-toplevel"], _PROJECT_ROOT)
        if proc.returncode != 0:
            return TrustCheck(
                TRUST_GIT_ERROR,
                f"project root {_PROJECT_ROOT} is not inside a git work "
                f"tree: {proc.stderr.decode(errors='replace').strip()}",
            )
        project_toplevel = Path(proc.stdout.decode(errors="replace").strip())
        if toplevel.resolve() != project_toplevel.resolve():
            return TrustCheck(
                TRUST_GIT_ERROR,
                f"config {config_path} resides in a different git work "
                f"tree ({toplevel}) than the project root "
                f"({project_toplevel}); a nested repository or submodule "
                f"cannot anchor trust",
            )

        try:
            rel = config_path.resolve().relative_to(toplevel.resolve())
        except ValueError:
            return TrustCheck(
                TRUST_GIT_ERROR,
                f"config {config_path} resolves outside git work tree {toplevel}",
            )

        anchor_error = _require_remote_tracking_ref(trust_anchor_ref, toplevel)
        if anchor_error is not None:
            return anchor_error

        proc = _run_git(
            ["rev-parse", "--verify", "--quiet", f"{trust_anchor_ref}^{{commit}}"],
            toplevel,
        )
        if proc.returncode != 0:
            return TrustCheck(
                TRUST_GIT_ERROR,
                f"trusted ref {trust_anchor_ref!r} not found; fetch it or pass --trusted-ref",
            )

        spec = f"{trust_anchor_ref}:{rel.as_posix()}"
        # Existence check via ls-tree, not ``cat-file -e``: cat-file -e
        # exits 128 for BOTH an absent path and a real object-store
        # error (probed on git 2.54), which would let a verification
        # failure masquerade as the approvable missing-base status.
        # ls-tree separates them structurally: a nonzero exit is an
        # error (never approvable, exit 3); an empty stdout on exit 0
        # is a genuinely absent path.
        proc = _run_git(
            ["ls-tree", trust_anchor_ref, "--", rel.as_posix()],
            toplevel,
        )
        if proc.returncode != 0:
            return TrustCheck(
                TRUST_GIT_ERROR,
                f"git ls-tree {trust_anchor_ref} -- {rel.as_posix()} failed: "
                f"{proc.stderr.decode(errors='replace').strip()}",
            )
        if not proc.stdout.strip():
            # missing-base is approvable, so the human must be shown the
            # exact content approval would execute. With no trusted copy
            # to diff against, surface the whole working-tree config as
            # a full-file addition diff.
            addition_diff = "".join(
                difflib.unified_diff(
                    [],
                    tree_bytes.decode(errors="replace").splitlines(
                        keepends=True,
                    ),
                    fromfile=f"{spec} (absent)",
                    tofile=f"{rel.as_posix()} (working tree)",
                )
            )
            return TrustCheck(
                TRUST_MISSING_BASE,
                f"{rel.as_posix()} does not exist at {trust_anchor_ref}; a config "
                f"absent from the trusted ref cannot be distinguished from a "
                f"tampered one. The working-tree config that approval would "
                f"dispatch:\n{addition_diff}",
            )

        proc = _run_git(["cat-file", "--filters", spec], toplevel)
        if proc.returncode != 0:
            return TrustCheck(
                TRUST_GIT_ERROR,
                f"git cat-file --filters {spec} failed: "
                f"{proc.stderr.decode(errors='replace').strip()}",
            )
        anchor_bytes = proc.stdout
    except (OSError, subprocess.TimeoutExpired) as exc:
        return TrustCheck(TRUST_GIT_ERROR, f"trust verification failed: {exc}")

    if anchor_bytes == tree_bytes:
        return TrustCheck(TRUST_TRUSTED, "")

    diff = difflib.unified_diff(
        anchor_bytes.decode(errors="replace").splitlines(keepends=True),
        tree_bytes.decode(errors="replace").splitlines(keepends=True),
        fromfile=spec,
        tofile=f"{rel.as_posix()} (working tree)",
    )
    return TrustCheck(TRUST_DIVERGED, "".join(diff))


def _enforce_config_trust(
    config_path: Path,
    trust_anchor_ref: str,
    approved: bool,
    tree_bytes: bytes,
    install: InstallTrust | None = None,
) -> tuple[TrustCheck, int | None]:
    """Gate dispatch on config trust; returns ``(trust, exit_code_or_None)``.

    ``None`` means dispatch may proceed. A non-``None`` exit code means the
    gate halted before executing any criterion command: 2 for a malformed
    ref or an untrusted config (diverged / missing-base), 3 when trust
    verification itself is impossible (git-error), per ADR-035.

    ``approved`` covers diverged and missing-base only: those surface an
    inspectable diff or file for the human to have reviewed. git-error is
    never overridable, because approving with nothing to inspect would
    turn an unverifiable state into an execution path.

    ``install``, when not ``None``, carries the host-declared plugin root
    that install-trusts this config (issue #5112, Option 1). Verification
    is skipped rather than attempted: the config is outside the
    consumer's work tree, so the trusted ref has no copy of it to compare
    against and :func:`_verify_config_trust` would return git-error, which
    is not overridable and would halt at exit 3. That is precisely the
    dead end the issue reports. Skipping is sound only because the origin
    carries the trust, which is what :func:`_install_trusted_root`
    establishes; do not extend this branch to any config the consumer
    repository can write.
    """
    # Ref validation runs BEFORE the install-trusted short-circuit, not
    # after. Both guards on --trusted-ref used to sit on the path install
    # trust skips: this regex, and the refs/remotes/* requirement inside
    # _verify_config_trust. _enforce_command_trust repeats neither, so an
    # install-trusted config left the ref wholly unvalidated while command
    # trust still consumed it.
    #
    # Reproduced before this fix (Copilot review, PR #5329, High):
    # --trusted-ref HEAD under install trust made command trust compare
    # every work-tree verifier against the PR's OWN commit, so a
    # PR-modified verify.sh was declared trusted and EXECUTED (its stderr
    # marker reached the output). An option-shaped ref likewise reached a
    # git invocation. Widening the config origin must not widen the
    # command boundary, and skipping these checks did exactly that.
    if not _TRUSTED_REF_RE.match(trust_anchor_ref):
        print(
            f"Refusing malformed --trusted-ref {trust_anchor_ref!r}",
            file=sys.stderr,
        )
        return TrustCheck(TRUST_MALFORMED_REF, "malformed trusted ref"), 2

    if install is not None:
        # The regex admits HEAD, so it alone does not close the reproduction
        # above. The refs/remotes/* requirement is the one that does, and
        # _verify_config_trust (its usual home) is skipped here, so enforce
        # it directly, in the work tree the install decision was made
        # against rather than in some other repository.
        anchor_error = _require_remote_tracking_ref(
            trust_anchor_ref,
            install.work_tree,
        )
        if anchor_error is not None:
            print(anchor_error.detail, file=sys.stderr)
            return anchor_error, 3
        return (
            TrustCheck(
                TRUST_INSTALL_TRUSTED,
                f"config {config_path} is install-trusted: it resides in "
                f"host-declared plugin root {install.root}, outside the "
                f"consumer work tree, which PR content cannot write",
            ),
            None,
        )

    trust = _verify_config_trust(config_path, trust_anchor_ref, tree_bytes)
    if trust.status == TRUST_TRUSTED:
        return trust, None

    if trust.status == TRUST_GIT_ERROR:
        # Approval requires an inspectable artifact. On git-error there is
        # no trustworthy diff a human could have reviewed, so approving
        # would turn an unverifiable state into an execution path
        # (PR #5089 agent-safety finding). Never overridable.
        print(
            f"HALT: completion-gate config {config_path} cannot be "
            f"verified ({trust.status}) against {trust_anchor_ref}; no "
            f"criterion command was executed.",
            file=sys.stderr,
        )
        if trust.detail:
            print(_escape_terminal_controls(trust.detail), file=sys.stderr)
        print(
            "--approve-untrusted-config does not apply when verification "
            "is impossible: there is no trustworthy diff to inspect. Fix "
            "the environment or fetch the trusted ref.",
            file=sys.stderr,
        )
        return trust, 3

    if not approved:
        print(
            f"HALT: completion-gate config {config_path} is not trusted "
            f"({trust.status}) against {trust_anchor_ref}; no criterion "
            f"command was executed.",
            file=sys.stderr,
        )
        if trust.detail:
            print(_escape_terminal_controls(trust.detail), file=sys.stderr)
        print(
            "If a human has inspected the diff above and approves "
            "executing this config, re-run with --approve-untrusted-config.",
            file=sys.stderr,
        )
        return trust, 2

    print(
        f"WARNING: executing completion-gate config {config_path} "
        f"despite trust status {trust.status!r} against {trust_anchor_ref} "
        f"(--approve-untrusted-config given).",
        file=sys.stderr,
    )
    if trust.detail:
        print(_escape_terminal_controls(trust.detail), file=sys.stderr)
    return trust, None


# ---------------------------------------------------------------------------
# pass_when DSL
# ---------------------------------------------------------------------------


def _resolve_path(data: dict, path: str) -> Any:
    """Resolve a dotted path against a parsed-stdout dict.

    The leading segment may be ``stdout-json`` (or absent); both refer to
    the dict itself. Returns ``None`` if any segment is missing, so the
    caller can compare against ``null`` literals.
    """
    segments = path.split(".")
    if segments and segments[0] == "stdout-json":
        segments = segments[1:]

    cur: Any = data
    for seg in segments:
        if isinstance(cur, dict) and seg in cur:
            cur = cur[seg]
        else:
            return None
    return cur


def _parse_literal(token: str) -> Any:
    """Parse a single DSL literal: int, bool, null, or quoted string."""
    if token == "true":
        return True
    if token == "false":
        return False
    if token == "null":
        return None
    if len(token) >= 2 and token[0] == '"' and token[-1] == '"':
        return token[1:-1]
    try:
        return int(token)
    except ValueError as exc:
        raise ValueError(f"Unrecognized literal in pass_when: {token!r}") from exc


def _eval_atom(data: dict, atom: list[str]) -> bool:
    """Evaluate a 3-token atom: ``<path> <op> <literal>``."""
    if len(atom) != 3:
        raise ValueError(f"pass_when atom must have 3 tokens, got {atom!r}")
    path, op, literal_tok = atom
    actual = _resolve_path(data, path)
    expected = _parse_literal(literal_tok)
    if op == "==":
        return actual == expected
    if op == "!=":
        return actual != expected
    raise ValueError(f"Unsupported pass_when operator: {op!r}")


def _eval_pass_when(data: dict, expr: str) -> bool:
    """Evaluate a pass_when expression against parsed stdout-json data.

    Tokens are split with ``shlex.split(posix=False)`` so double-quoted
    string literals stay intact (``"PR merged"`` remains one token, not
    two). Atoms are joined left-to-right with ``AND`` / ``OR``
    connectives; AND and OR have equal precedence and evaluate strictly
    in order (no parentheses). Atoms are pure dict lookups, so the
    evaluation order does not affect correctness.
    """
    try:
        tokens = shlex.split(expr, posix=False)
    except ValueError as exc:
        raise ValueError(f"pass_when tokenization failed: {exc}") from exc
    if not tokens:
        raise ValueError("pass_when expression is empty")

    result: bool | None = None
    pending_op: str | None = None
    i = 0
    while i < len(tokens):
        atom = tokens[i : i + 3]
        i += 3
        atom_value = _eval_atom(data, atom)

        if result is None:
            result = atom_value
        elif pending_op == "AND":
            result = result and atom_value
        elif pending_op == "OR":
            result = result or atom_value
        else:
            raise ValueError(f"Missing AND/OR connective before atom {atom!r}")

        if i >= len(tokens):
            break

        pending_op = tokens[i]
        if pending_op not in ("AND", "OR"):
            raise ValueError(f"Expected AND/OR, got {pending_op!r}")
        i += 1
        # Per Copilot review: a trailing connective with no atom after
        # it (e.g. ``x == 1 AND``) silently passed before because the
        # outer loop checked ``i < len(tokens)`` only at the top. Catch
        # it explicitly: an AND/OR must be followed by another atom.
        if i >= len(tokens):
            raise ValueError(
                f"pass_when ends with dangling connective {pending_op!r}",
            )

    return bool(result)


# Comparison-operator AST node -> Python operation. Only these
# comparison forms are permitted in a pass_when_python lambda.
_COMPARE_OPS: dict[type[ast.cmpop], Any] = {
    ast.Eq: lambda a, b: a == b,
    ast.NotEq: lambda a, b: a != b,
    ast.Is: lambda a, b: a is b,
    ast.IsNot: lambda a, b: a is not b,
    ast.Lt: lambda a, b: a < b,
    ast.LtE: lambda a, b: a <= b,
    ast.Gt: lambda a, b: a > b,
    ast.GtE: lambda a, b: a >= b,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
}


class _UnsafeExpressionError(ValueError):
    """A pass_when_python lambda used a construct outside the safe subset."""


def _parse_pass_when_python(expr: str) -> ast.Lambda:
    """Parse and structurally validate a pass_when_python lambda.

    Returns the ``ast.Lambda`` node for a single ``lambda <param>: <body>``
    form. Raises ``ValueError`` on any malformed or non-lambda input so the
    caller fails closed.
    """
    if not isinstance(expr, str):
        raise ValueError("pass_when_python must be a string")
    expr = expr.strip()
    if not expr.startswith("lambda"):
        raise ValueError("pass_when_python must be a lambda expression")
    if "\n" in expr or "\r" in expr:
        raise ValueError("pass_when_python must be a single line")
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"pass_when_python is not valid Python: {exc}") from exc
    node = tree.body
    if not isinstance(node, ast.Lambda):
        raise ValueError("pass_when_python must be a lambda expression")
    args = node.args
    if (
        len(args.args) != 1
        or args.vararg is not None
        or args.kwarg is not None
        or args.kwonlyargs
        or args.posonlyargs
        or args.defaults
    ):
        raise ValueError(
            "pass_when_python lambda must take exactly one positional argument",
        )
    return node


def _eval_node(node: ast.AST, param_name: str, data: dict) -> Any:
    """Evaluate one whitelisted AST node against the bound ``data`` dict.

    Supports the closed set a completion criterion needs: boolean
    composition (``and``/``or``), ``not``, comparisons (including ``is`` and
    ``in``), constants, tuple/list membership operands, the single lambda
    parameter (which resolves to ``data``), and ``<param>.get(key[, default])``
    lookups. Any other node raises ``_UnsafeExpressionError`` so an unexpected
    construct fails closed instead of executing.
    """
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            result: Any = True
            for value in node.values:
                result = _eval_node(value, param_name, data)
                if not result:
                    return result
            return result
        if isinstance(node.op, ast.Or):
            result: Any = False
            for value in node.values:
                result = _eval_node(value, param_name, data)
                if result:
                    return result
            return result
        raise _UnsafeExpressionError(f"unsupported boolean op: {type(node.op).__name__}")
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return not _eval_node(node.operand, param_name, data)
    if isinstance(node, ast.Compare):
        return _eval_compare(node, param_name, data)
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id != param_name:
            raise _UnsafeExpressionError(f"unknown name: {node.id}")
        return data
    if isinstance(node, (ast.Tuple, ast.List)):
        return [_eval_node(elt, param_name, data) for elt in node.elts]
    if isinstance(node, ast.Call):
        return _eval_call(node, param_name, data)
    raise _UnsafeExpressionError(f"unsupported expression node: {type(node).__name__}")


def _eval_compare(node: ast.Compare, param_name: str, data: dict) -> bool:
    """Evaluate a (possibly chained) comparison against the safe op table."""
    left = _eval_node(node.left, param_name, data)
    result = True
    for op, comparator in zip(node.ops, node.comparators, strict=True):
        op_fn = _COMPARE_OPS.get(type(op))
        if op_fn is None:
            raise _UnsafeExpressionError(
                f"unsupported comparison op: {type(op).__name__}",
            )
        right = _eval_node(comparator, param_name, data)
        if not op_fn(left, right):
            return False
        left = right
    return result


def _eval_call(node: ast.Call, param_name: str, data: dict) -> Any:
    """Evaluate the only permitted call form: ``<param>.get(key[, default])``."""
    func = node.func
    if not (
        isinstance(func, ast.Attribute)
        and func.attr == "get"
        and isinstance(func.value, ast.Name)
        and func.value.id == param_name
    ):
        raise _UnsafeExpressionError(
            "only <param>.get(...) calls are allowed in pass_when_python",
        )
    if node.keywords or not 1 <= len(node.args) <= 2:
        raise _UnsafeExpressionError(
            "<param>.get(...) takes one or two positional arguments",
        )
    key = _eval_node(node.args[0], param_name, data)
    default = _eval_node(node.args[1], param_name, data) if len(node.args) == 2 else None
    if not isinstance(data, dict):
        return default
    return data.get(key, default)


def _eval_pass_when_python(data: dict, expr: str) -> bool:
    """Evaluate a pass_when_python expression via a safe AST walk.

    The expression must be a single ``lambda d: ...`` form. The lambda
    receives the parsed stdout-json dict and is evaluated through
    ``_eval_node``, which accepts only a whitelisted node set (boolean
    composition, comparisons, constants, membership operands, the single
    parameter, and ``<param>.get(...)`` lookups). ``eval`` is never called,
    so a config expression cannot reach builtins or the class hierarchy.
    Any out-of-subset construct raises and the caller fails closed.
    """
    node = _parse_pass_when_python(expr)
    param_name = node.args.args[0].arg
    return bool(_eval_node(node.body, param_name, data))


# ---------------------------------------------------------------------------
# Criterion dispatch
# ---------------------------------------------------------------------------


def _format_command(template: str, pr_number: int) -> list[str]:
    """Render a command template into the argv that is verified and run.

    Substitutes ``{pr}``, splits with shlex, and expands the documented
    plugin-root form in each token (:func:`_expand_plugin_root`, probing
    for the root that holds the file). Trust
    verification and dispatch both call this, so the file verified is the
    file executed.

    ``pr_number`` MUST be an int. The CLI is the only validated entry
    point: argparse coerces ``--pull-request`` to int and ``main``
    rejects non-positive values before this function is reached. This
    assertion documents that contract for any future caller and
    forecloses CWE-78 via stringly-typed PR identifiers.
    """
    if not isinstance(pr_number, int) or isinstance(pr_number, bool):
        raise TypeError(f"pr_number must be int, got {type(pr_number).__name__}")
    rendered = template.replace("{pr}", str(pr_number))
    return [_expand_plugin_root(token, probe=True) for token in shlex.split(rendered)]


def _parse_stdout_json(stdout: str) -> dict | None:
    """Return parsed JSON dict from stdout or None if unparseable."""
    text = stdout.strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    if isinstance(parsed, dict):
        return parsed
    return None


def _validate_criterion_schema(criterion: dict) -> tuple[str, str, str | None, str | None]:
    """Schema-check one criterion. Raises ConfigError on any violation.

    Returns ``(name, command, pass_when, pass_when_python)``.

    Schema rules (mirror scripts/validate_pr_review_config.py):
      * ``verification`` must be ``"command"`` (only kind supported).
      * ``command`` must be a non-empty string. Bot review feedback:
        if YAML parses ``command`` as a list (e.g. due to indentation),
        ``_format_command`` would crash later; catch the type error here.
      * ``fail_open``, when present, must be a real bool. Truthy
        non-bools (``"yes"``, ``1``) silently change gate behavior;
        reject them at schema time.
      * Exactly one of ``pass_when`` / ``pass_when_python`` must be set.
    """
    if not isinstance(criterion, dict):
        raise ConfigError(f"criterion is not a mapping: {criterion!r}")

    # Per Copilot review: presence-with-default lets a missing or
    # wrong-typed ``name``/``verification`` slip through. Require them
    # explicitly and type-check ``name`` so the validator and the
    # dispatcher reject the same configs.
    if "name" not in criterion:
        raise ConfigError("criterion missing required field: name")
    name = criterion["name"]
    if not isinstance(name, str) or not name.strip():
        raise ConfigError(
            f"criterion: name must be a non-empty string (got {type(name).__name__})",
        )
    if "verification" not in criterion:
        raise ConfigError(
            f"criterion {name!r}: missing required field: verification",
        )
    verification = criterion["verification"]
    if verification != "command":
        raise ConfigError(
            f"criterion {name!r}: unsupported verification kind "
            f"{verification!r} (expected 'command')",
        )
    cmd_template = criterion.get("command", "")
    if not isinstance(cmd_template, str) or not cmd_template:
        raise ConfigError(
            f"criterion {name!r}: command must be a non-empty string "
            f"(got {type(cmd_template).__name__})",
        )
    if "fail_open" in criterion and not isinstance(criterion["fail_open"], bool):
        raise ConfigError(
            f"criterion {name!r}: fail_open must be a boolean "
            f"(got {type(criterion['fail_open']).__name__})",
        )

    pass_when = criterion.get("pass_when")
    pass_when_python = criterion.get("pass_when_python")
    # Type-check both expression fields when present. The validator
    # already does this; mirror it here so a config that bypasses
    # the standalone validator (direct dispatcher invocation) cannot
    # smuggle a non-string into the eval/DSL paths.
    for field, value in (
        ("pass_when", pass_when),
        ("pass_when_python", pass_when_python),
    ):
        if field in criterion and (not isinstance(value, str) or not value.strip()):
            raise ConfigError(
                f"criterion {name!r}: {field} must be a non-empty string "
                f"(got {type(value).__name__})",
            )
    if pass_when and pass_when_python:
        raise ConfigError(
            f"criterion {name!r}: pass_when and pass_when_python are "
            f"mutually exclusive; specify exactly one",
        )
    if not pass_when and not pass_when_python:
        raise ConfigError(
            f"criterion {name!r}: missing pass_when or pass_when_python",
        )
    return name, cmd_template, pass_when, pass_when_python


# ---------------------------------------------------------------------------
# Dispatched-command trust verification (CWE-829 / CWE-494)
# ---------------------------------------------------------------------------


# Statuses returned by _verify_command_trust. Kept distinct from the
# TRUST_* config constants: the config check has a missing-base outcome
# that this check folds into "untrusted" (a verifier file absent from the
# trusted ref is PR-supplied code, and there is no separate approvable
# state for it).
COMMAND_TRUST_TRUSTED = "trusted"
COMMAND_TRUST_UNTRUSTED = "untrusted"
COMMAND_TRUST_GIT_ERROR = "git-error"

# Classification of a single argv element by _classify_argv_token.
_ARGV_SKIP = "skip"
_ARGV_VERIFY = "verify"
_ARGV_EXTERNAL = "external"
_ARGV_ESCAPES = "escapes"


def _split_long_option_value(token: str) -> str | None:
    """Return the value half of a ``--flag=value`` long option, or ``None``.

    argparse accepts ``--flag=value`` as equivalent to ``--flag value``.
    ``_classify_argv_token`` skips any token starting with ``-`` outright, so
    a value packed into the same token as its flag would escape verification
    entirely: the embedded path is never compared against the trusted ref,
    which lets a PR-controlled command waive its own failing check (CWE-284).
    The two-token space-separated form already works, because the value is
    its own argv element there. Scoped to ``--`` (long options only):
    argparse has no ``-f=value`` short form, so a short option is never
    split, and a token with no ``=`` returns ``None`` unchanged.
    """
    if not token.startswith("--") or "=" not in token:
        return None
    _, _, value = token.partition("=")
    return value


class CommandTrustCheck(NamedTuple):
    """Outcome of verifying the files a config's commands name.

    ``checked_files`` and ``untrusted_files`` hold work-tree-relative
    POSIX paths (``untrusted_files`` also carries the raw token of any
    repo-local path that escapes the work tree). Files in another work
    tree of this repository (D10) appear in both, and in
    ``skipped_untracked_files``, as absolute paths. ``skipped_external_files``
    holds absolute install paths outside every such work tree and
    ``skipped_untracked_files`` work-tree paths git does not track;
    both are recorded but never compared. ``detail`` carries the error
    description when ``status`` is :data:`COMMAND_TRUST_GIT_ERROR`.
    """

    status: str
    checked_files: list[str]
    untrusted_files: list[str]
    skipped_external_files: list[str]
    skipped_untracked_files: list[str]
    detail: str


def _is_within(path: Path, root: Path) -> bool:
    """True when ``path`` is ``root`` or lies under it."""
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _are_disjoint(first: Path, second: Path) -> bool:
    """True when neither path is at or under the other.

    Containment in EITHER direction is the thing callers care about, and
    testing only one of them is a live defect shape rather than a style
    point: :func:`_install_trusted_root` shipped a one-way test and a
    declared plugin root that was an ANCESTOR of the project passed it
    while every PR-controlled file sat inside that root (CWE-829, found
    by Copilot review on PR #5329). Naming the symmetric question once
    keeps the two directions from drifting apart again.
    """
    return not (_is_within(first, second) or _is_within(second, first))


# Tracked symlinks the trusted ref vouches for, keyed by repo-relative POSIX
# path, valued by link text (ADR-119). :func:`main` names the ref and work tree
# in _PINNED_LINK_SOURCE before any path is classified; the table loads on the
# first link component the gate meets, so a run that meets none costs no git
# call. An empty table means every in-tree symlink is refused, which is the
# behavior with no source and when the table cannot be read.
_PINNED_LINK_SOURCE: tuple[str, Path] | None = None
_PINNED_LINKS: tuple[Path, dict[str, str]] | None = None

# Resolved roots of other work trees of THIS repository (D10, #6506) that the
# command trust check is verifying right now. The pinned-link table is keyed
# by repo-relative path, so a link in such a tree is looked up relative to that
# tree's own root. Roots enter only through :func:`_keyed_to_tree`, and only
# after :func:`_same_repository_root` proved them this repository.
_SAME_REPOSITORY_TREES: set[Path] = set()


@contextlib.contextmanager
def _keyed_to_tree(root: Path) -> Iterator[None]:
    """Key pinned-link lookups under ``root`` to ``root`` while the block runs (D10).

    Re-entrant: a nested use on the same root leaves the outer entry in
    place, so the inner exit cannot clear it.
    """
    if root in _SAME_REPOSITORY_TREES:
        yield
        return
    _SAME_REPOSITORY_TREES.add(root)
    try:
        yield
    finally:
        _SAME_REPOSITORY_TREES.discard(root)


# A pinned link may point at another pinned link. Bounded so a cycle of pinned
# links halts instead of spinning.
_MAX_PINNED_LINK_HOPS = 8

_GIT_SYMLINK_MODE = "120000"


def _load_pinned_links(trust_anchor_ref: str, cwd: Path) -> tuple[Path, dict[str, str]] | None:
    """The work-tree root and every symlink at ``trust_anchor_ref`` under it.

    Returns ``(toplevel, {toplevel-relative path: link text})``. Paths come
    from ``ls-tree --full-tree``, so they are relative to the git toplevel
    whatever ``cwd`` is, and :func:`_pinned_link_text` resolves each link
    against that same toplevel. Keying on ``cwd`` instead let a link at
    ``a/link`` match the pinned ``sub/a/link`` when the project root was a
    subdirectory.

    Returns ``None`` (refuse every link) when the ref is malformed, is not a
    remote-tracking ref, or git cannot list it. Only a ref the PR cannot move
    may vouch for a link: a link the checked-out PR adds or retargets is
    absent from this table or differs from it, and still halts.
    """
    if not _TRUSTED_REF_RE.match(trust_anchor_ref):
        return None
    if _require_remote_tracking_ref(trust_anchor_ref, cwd) is not None:
        return None
    try:
        top = _run_git(["rev-parse", "--show-toplevel"], cwd)
        if top.returncode != 0:
            return None
        toplevel = Path(_git_text(top.stdout).strip())
        listing = _run_git(["ls-tree", "-r", "-z", "--full-tree", trust_anchor_ref], cwd)
        if listing.returncode != 0:
            return None
        blobs: dict[str, str] = {}
        for entry in _git_text(listing.stdout).split("\0"):
            meta, _, path = entry.partition("\t")
            fields = meta.split()
            if len(fields) == 3 and fields[0] == _GIT_SYMLINK_MODE:
                blobs[path] = fields[2]
        links: dict[str, str] = {}
        for path, sha in blobs.items():
            blob = _run_git(["cat-file", "blob", sha], cwd)
            if blob.returncode != 0:
                return None
            links[path] = _git_text(blob.stdout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return toplevel, links


def _git_text(output: bytes | str) -> str:
    """Decode captured git output; callers and test doubles pass bytes or text."""
    return output.decode(errors="replace") if isinstance(output, bytes) else output


def _pinned_links() -> tuple[Path, dict[str, str]] | None:
    """The pinned-link table for this run, loaded on first use; ``None`` pins nothing."""
    global _PINNED_LINKS
    if _PINNED_LINKS is None and _PINNED_LINK_SOURCE is not None:
        _PINNED_LINKS = _load_pinned_links(*_PINNED_LINK_SOURCE)
    return _PINNED_LINKS


def _pinned_link_text(link: Path, root: Path) -> str | None:
    """The link's text when the trusted ref holds the identical link, else ``None``.

    ``root`` bounds which links the caller inspects; the lookup key is the
    link's path under the git toplevel the table was read from.
    """
    pinned = _pinned_links()
    if pinned is None or not _is_within(link, root):
        return None
    toplevel, table = pinned
    # A link in another work tree of this repository is keyed against that
    # tree's root, which is ``root`` there. Any other root keeps the table's.
    base = root.resolve() if root.resolve() in _SAME_REPOSITORY_TREES else toplevel.resolve()
    try:
        # The parents were scanned as real directories, so resolving them
        # only normalizes spelling (a symlinked /tmp, say); the link stays.
        rel = (link.parent.resolve() / link.name).relative_to(base).as_posix()
        text = os.readlink(link)
    except (ValueError, OSError):
        return None
    if table.get(rel) != text or Path(text).is_absolute():
        return None
    return text


def _first_link_component(candidate: Path, root: Path) -> Path | None:
    """First symlinked component of ``candidate`` at or below ``root``, pinned or not."""
    probe = Path(candidate.parts[0])
    for part in candidate.parts[1:]:
        probe = probe / part
        if not _is_within(probe, root):
            continue
        try:
            if probe.is_symlink():
                return probe
        except OSError:
            return probe
    return None


def _first_symlinked_component(candidate: Path, root: Path) -> Path | None:
    """First symlinked component of ``candidate`` at or below ``root``.

    Shared by the config check (:func:`_symlinked_config_component`) and
    argv classification, because both face the same hazard: resolving a
    path follows its symlinks, so what gets verified is the TARGET while
    the LINK is what the PR actually controls and what the config
    actually named (CWE-59 link following).

    Only components at or below ``root`` are inspected. Those are the
    ones PR content can create; a symlink above the root, such as a
    symlinked home directory, is the operator's own environment and must
    not false-halt the gate.

    A link the trusted ref already holds, with identical link text
    (:data:`_PINNED_LINKS`, ADR-119), is not PR-controlled: the base branch
    vouches for the link blob, and the target file is still byte-compared
    at the trusted ref. Such a link is followed, and the scan continues
    over its target, so every component on the way to the file is either a
    real directory or a pinned link. A pinned link whose target leaves
    ``root``, or a chain longer than :data:`_MAX_PINNED_LINK_HOPS`, is
    returned as the offending component.
    """
    current = candidate
    for _ in range(_MAX_PINNED_LINK_HOPS):
        link = _first_link_component(current, root)
        if link is None:
            return None
        text = _pinned_link_text(link, root)
        if text is None:
            return link
        rest = current.parts[len(link.parts) :]
        current = Path(os.path.normpath(link.parent / text), *rest)
        if not _is_within(current, root):
            return link
    return candidate


# The plugin-root form every shipped invocation uses. Expanding it is not
# general shell emulation: it is the one documented, deterministic
# indirection in this repo's command strings. A scripts-map command reaches
# a shell that resolves it. A completion criterion runs without a shell, so
# _format_command expands it for verification and dispatch alike. Leaving
# it literal made the token resolve to no file on disk, so the preflight
# script the scripts map actually runs was classified as nothing-to-verify
# and the verdict read "trusted" without ever comparing it (issue #5520).
# Each form maps to the variables it reads, in the order the shell reads
# them, so the expansion picks the same root a shell would for every form.
_PLUGIN_ROOT_FORMS: dict[str, tuple[str, ...]] = {
    "${COPILOT_PLUGIN_ROOT:-${CLAUDE_PLUGIN_ROOT:-.claude}}": (
        "COPILOT_PLUGIN_ROOT",
        "CLAUDE_PLUGIN_ROOT",
    ),
    "${CLAUDE_PLUGIN_ROOT:-${COPILOT_PLUGIN_ROOT:-.claude}}": (
        "CLAUDE_PLUGIN_ROOT",
        "COPILOT_PLUGIN_ROOT",
    ),
    "${COPILOT_PLUGIN_ROOT:-.claude}": ("COPILOT_PLUGIN_ROOT",),
    "${CLAUDE_PLUGIN_ROOT:-.claude}": ("CLAUDE_PLUGIN_ROOT",),
}


def _expand_plugin_root(token: str, *, probe: bool = False) -> str:
    """Resolve the documented plugin-root indirection, or return as-is.

    Mirrors the shell's ``${VAR:-default}``: the first variable the form
    names that is set and non-empty wins, otherwise the literal default.
    Only the exact forms in :data:`_PLUGIN_ROOT_FORMS` are expanded.
    Anything else keeps its ``$`` and is reported by
    :func:`_unverifiable_argv` instead of being quietly resolved to the
    wrong thing.
    With ``probe=True`` and a token that starts with the form, a root that
    does not hold the named file is skipped and the next candidate is tried,
    ending with the literal default. A form inside a larger token keeps
    first-set semantics. Another
    plugin can export its own root (context-mode does inside ``ctx_execute``,
    issue #7281), and the shell form would resolve into that plugin. Probing
    is a resolution aid, not trust: a foreign root that does hold the file
    still wins here, and install trust (``_install_trusted_root``) is the
    gate on what that file may be. When no candidate holds the file, the
    first-set result is kept so the failure names the path it tried.
    """
    for form, variables in _PLUGIN_ROOT_FORMS.items():
        if form not in token:
            continue
        values = [value for value in (os.environ.get(name) for name in variables) if value]
        first_set = values[0] if values else ".claude"
        if probe and token.startswith(form):
            for candidate in (*values, ".claude"):
                if _plugin_root_holds(candidate, token[len(form) :]):
                    return token.replace(form, candidate)
        return token.replace(form, first_set)
    return token


def _plugin_root_holds(root: str, remainder: str) -> bool:
    """True when ``root`` contains the file ``remainder`` names, inside ``root``.

    ``remainder`` is the token text after the plugin-root form. It must start
    with ``/``, so ``${...}evil/x.py`` (no separator) is never probed as
    ``<root>/evil/x.py``.
    """
    if not remainder.startswith("/"):
        return False
    relative = remainder[1:]
    if not relative or Path(relative).is_absolute() or ".." in Path(relative).parts:
        return False
    return (Path(root) / relative).is_file()


def _unverifiable_argv(argv: list[str]) -> list[str]:
    """Tokens naming a script that static classification cannot resolve.

    A token still carrying ``$`` or ``$env:`` after plugin-root
    expansion reaches its target through shell or PowerShell evaluation
    this function does not perform, so no byte comparison is possible.
    Such a token is REPORTED rather than skipped: skipping it is what let
    a command read as verified while its target was never examined.
    Reporting keeps the verdict's scope honest without inventing a
    blocker, because the command string itself is covered by the config
    byte comparison that runs before this.
    """
    found: list[str] = []
    for token in argv:
        if "$" not in token:
            continue
        if not any(ext in token for ext in (".py", ".ps1", ".sh")):
            continue
        if token not in found:
            found.append(token)
    return found


# The Copilot launcher (issue #5521), ported from
# build/scripts/copilot_launcher.py because build/ does not ship with this
# skill. tests/build_scripts/test_copilot_launcher.py pins the port equal to
# that module for every scripts.copilot entry, so the two cannot drift.
_LAUNCHER_PREFIX = "pwsh -NoProfile -CommandWithArgs "
# The argv words the prefix splits into. The payload is the next element.
_LAUNCHER_PREFIX_ARGV: tuple[str, ...] = tuple(shlex.split(_LAUNCHER_PREFIX))
_LAUNCHER_ROOT_ENV_VARS: tuple[str, str] = ("COPILOT_PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT")
_LAUNCHER_FALLBACK_ROOT = ".claude"
# The plain plugin-root form that names the same root the payload resolves:
# COPILOT_PLUGIN_ROOT, then CLAUDE_PLUGIN_ROOT, then .claude.
_LAUNCHER_ROOT_FORM = "${COPILOT_PLUGIN_ROOT:-${CLAUDE_PLUGIN_ROOT:-.claude}}"
_LAUNCHER_SCRIPT_REL_RE = re.compile(r"skills/[A-Za-z0-9_.\-/]+\.py")
_LAUNCHER_PAYLOAD_RE = re.compile(
    r"'[^']*?\(Join-Path \$root \"(?P<rel>[^\"]+)\"\) @args; exit \(\$LASTEXITCODE \?\? 1\)'"
    r"(?: (?P<tail>.*))?$"
)
# The words after the payload may hold only these characters. A shell
# operator, quote, `$`, or newline there would run outside the payload, so a
# tail with any of them leaves the launcher unrecognized (fail closed). Each
# shipped tail is flags and {placeholder} words only.
_LAUNCHER_TAIL_RE = re.compile(r"[A-Za-z0-9_.\-{}= ]*")


def _render_launcher_payload(script_rel: str) -> str:
    """Return the payload ``copilot_launcher.render_payload`` builds."""
    first, second = _LAUNCHER_ROOT_ENV_VARS
    root = (
        f"$root = if ($env:{first}) {{ $env:{first} }} "
        f"elseif ($env:{second}) {{ $env:{second} }} "
        f'else {{ "{_LAUNCHER_FALLBACK_ROOT}" }}'
    )
    interpreter = (
        "$exe, $pre = if (Get-Command python3 -EA SilentlyContinue) "
        '{ "python3", @() } '
        "elseif (Get-Command py -EA SilentlyContinue) "
        '{ "py", @("-3") } '
        'else { "python", @() }'
    )
    return (
        f"{root}; {interpreter}; "
        f'& $exe @pre (Join-Path $root "{script_rel}") @args; exit ($LASTEXITCODE ?? 1)'
    )


def _render_launcher(script_rel: str) -> str:
    """Return the launcher command, without arguments, for ``script_rel``."""
    return f"{_LAUNCHER_PREFIX}'{_render_launcher_payload(script_rel)}'"


def _launcher_script(command: str) -> str | None:
    """The plugin-root-relative script a canonical launcher runs, else ``None``.

    Strict on purpose. The command must start with the launcher prefix,
    the payload pattern must name a plugin-root script path, and
    re-rendering the launcher for that path must reproduce the command's
    launcher portion byte for byte. The words after it must be plain
    flags and placeholders. Any other command, including a launcher with
    an extra statement, another root chain, or a shell operator in its
    arguments, returns ``None`` and its tokens stay unverifiable.
    """
    if not command.startswith(_LAUNCHER_PREFIX):
        return None
    match = _LAUNCHER_PAYLOAD_RE.search(command[len(_LAUNCHER_PREFIX) :])
    if match is None:
        return None
    script_rel = match.group("rel")
    if not _LAUNCHER_SCRIPT_REL_RE.fullmatch(script_rel) or ".." in script_rel.split("/"):
        return None
    launcher = _render_launcher(script_rel)
    if command == launcher:
        return script_rel
    if not command.startswith(f"{launcher} "):
        return None
    if not _LAUNCHER_TAIL_RE.fullmatch(command[len(launcher) + 1 :]):
        return None
    return script_rel


def _launcher_script_token(command: str) -> str | None:
    """The expanded plain token naming the script a launcher runs, else ``None``.

    The token is the one a POSIX command for the same script would carry,
    so it is classified and compared exactly as that command's is.
    It does not probe for the root that holds the file. The PowerShell
    payload picks the first set variable with no existence check, so probing
    here would classify one file while the launcher ran another.
    """
    script_rel = _launcher_script(command)
    if script_rel is None:
        return None
    return _expand_plugin_root(f"{_LAUNCHER_ROOT_FORM}/{script_rel}")


def _absolute_argv_path(token: str) -> Path:
    """``token`` as an absolute path against the dispatch cwd, ".." kept.

    This is the path the kernel opens: it follows each link before the
    ".." after it. Resolve this one, never :func:`_literal_argv_path`.
    """
    candidate = Path(token)
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    return candidate


def _literal_argv_path(token: str) -> Path:
    """The lexical path ``token`` names, with ".." collapsed by normpath.

    Use it only for containment checks and the in-tree link scan.
    Path.relative_to is purely lexical, so without normpath it would
    accept "<toplevel>/../etc/passwd" as living inside the work tree.
    It is never the executed file: normpath drops "link/.." without
    following the link, so the two can differ (CWE-59).
    """
    return Path(os.path.normpath(_absolute_argv_path(token)))


def _classify_argv_token(token: str, toplevel: Path) -> tuple[str, str]:
    """Classify one argv element for trust verification.

    Returns ``(kind, value)`` where kind is one of the ``_ARGV_*``
    constants:

      * ``_ARGV_SKIP`` -- nothing to verify: an option flag, a PR
        number, a bare interpreter name that is not a path (``python3``
        resolves under the cwd but no such file exists), or a
        directory. Only the leading-hyphen test is by shape; every
        other token is classified by what is on disk. An option value
        is not skipped for being one, so a value naming an existing
        file falls through to the cases below like any other path.
      * ``_ARGV_VERIFY`` -- an existing file inside the work tree; the
        value is its work-tree-relative POSIX path. Whether git tracks
        it is decided later, in one batched probe
        (:func:`_tracked_subset`), because this function runs no
        subprocess.
      * ``_ARGV_EXTERNAL`` -- an existing file outside the work tree (an
        absolute interpreter path, an installed-plugin script). The
        value is its absolute path. :func:`_partition_external_files`
        then compares one that sits in another work tree of this
        repository (D10) and records the rest, uncompared, as installs.
      * ``_ARGV_ESCAPES`` -- a repo-local path that reaches its target
        through a symlink, or that cannot be resolved at all. Fail
        closed. ANY symlinked component at or below the work tree is
        refused, not only one whose target leaves the tree: resolution
        follows the link, so a link pointing at a different in-tree file
        would have the TARGET byte-compared while the LINK, which is the
        path the config actually named and the blob the PR actually
        controls, went unverified (CWE-59). The config path is refused
        on the same rule by :func:`_symlinked_config_component`.

    Relative tokens resolve against the current working directory
    because that is what ``subprocess.run`` in :func:`_evaluate_criterion`
    inherits, so the path classified here is the path executed.
    :func:`_verify_command_trust` refuses to run at all when the cwd is
    outside the work tree, so that equivalence always holds.
    """
    if not token or token.startswith("-"):
        return _ARGV_SKIP, ""

    # Lexical (``literal``) and resolved paths answer different questions:
    # the first finds a link on the way, the second names the executed file.
    # Resolve the token as written, never its normpath: normpath drops
    # "link/.." lexically, while the kernel follows the link first, so the
    # normalized path can name a different file than the one that runs
    # (CWE-59).
    literal = _literal_argv_path(token)
    candidate = _absolute_argv_path(token)

    if _first_symlinked_component(literal, toplevel) is not None:
        return _ARGV_ESCAPES, token

    try:
        resolved = candidate.resolve()
        resolved_is_file = resolved.is_file()
    except OSError:
        return (
            (_ARGV_ESCAPES, token)
            if _is_within(literal, toplevel)
            else (
                _ARGV_SKIP,
                "",
            )
        )

    if not _is_within(resolved, toplevel):
        # Defense in depth. The symlink pre-check above already refuses
        # every repo-local link, so reaching here means resolution left
        # the tree by some route that check did not see, such as a link
        # created between the two calls. Fail closed either way.
        if _is_within(literal, toplevel):
            return _ARGV_ESCAPES, token
        return (
            (_ARGV_EXTERNAL, str(resolved))
            if resolved_is_file
            else (
                _ARGV_SKIP,
                "",
            )
        )

    if not resolved_is_file:
        return _ARGV_SKIP, ""
    return _ARGV_VERIFY, resolved.relative_to(toplevel).as_posix()


def _collect_command_paths(
    criteria: list[Any],
    pr_number: int,
    toplevel: Path,
) -> tuple[list[str], list[str], list[str]]:
    """Resolve every criterion command into the paths trust must cover.

    Returns ``(to_verify, external, escaping)``, each de-duplicated and
    in first-seen order. Commands are rendered with the same
    :func:`_format_command` the dispatcher uses, so the argv classified
    here is the argv executed.

    Raises :class:`ConfigError` on a schema violation or an unparseable
    command line; the caller exits 2 per ADR-035.
    """
    to_verify, external, escaping, _ = _collect_command_spellings(criteria, pr_number, toplevel)
    return to_verify, external, escaping


def _collect_command_spellings(
    criteria: list[Any],
    pr_number: int,
    toplevel: Path,
) -> tuple[list[str], list[str], list[str], dict[str, list[Path]]]:
    """:func:`_collect_command_paths` plus each external file's unresolved spellings.

    An external value is a resolved path, so the links on the way to it
    are gone. The fourth item maps each external value to the paths the
    commands spelled it with, so :func:`_partition_external_files` can
    refuse a link in another work tree of this repository the way the
    in-tree check refuses one (D10, CWE-59). A spelling keeps its ".."
    components: normpath would drop the link before each one.
    """
    spellings: dict[str, list[Path]] = {}
    to_verify: list[str] = []
    external: list[str] = []
    escaping: list[str] = []
    buckets = {
        _ARGV_VERIFY: to_verify,
        _ARGV_EXTERNAL: external,
        _ARGV_ESCAPES: escaping,
    }

    for criterion in criteria:
        _, cmd_template, _, _ = _validate_criterion_schema(criterion)
        try:
            argv = _format_command(cmd_template, pr_number)
        except ValueError as exc:
            raise ConfigError(
                f"command is not a parseable command line: {exc}",
            ) from exc
        # A Copilot launcher names its script inside a PowerShell payload.
        # Classify that script as the plain token it would be in a POSIX
        # command, so it is compared against the trusted ref like one.
        launched = _launcher_script_token(cmd_template)
        if launched is not None:
            argv = [*argv, launched]
        for token in argv:
            embedded = _split_long_option_value(token)
            candidates = (token, embedded) if embedded is not None else (token,)
            for candidate in candidates:
                kind, value = _classify_argv_token(candidate, toplevel)
                bucket = buckets.get(kind)
                if bucket is not None and value not in bucket:
                    bucket.append(value)
                if kind == _ARGV_EXTERNAL:
                    spelled = _absolute_argv_path(candidate)
                    known = spellings.setdefault(value, [])
                    if spelled not in known:
                        known.append(spelled)

    return to_verify, external, escaping, spellings


def _import_roots(script: Path, toplevel: Path) -> list[Path]:
    """Directories a work-tree script can import from, most specific first.

    Reproduces where the shipped verifiers actually look. Each one puts a
    plugin ``lib`` directory on ``sys.path`` before importing from it,
    for example
    ``.claude/skills/github/scripts/pr/get_unresolved_review_threads.py``
    resolves ``github_core.api`` to ``.claude/lib/github_core/api.py``.
    So the roots are the script's own directory (sibling modules), every
    ``lib`` directory in an ancestor at or below the work tree, and the
    work tree itself (top-level packages such as ``scripts.utils``).
    """
    roots = [script.parent]
    # ADR-119: a script reached through a pinned link runs with ``__file__``
    # spelled through the link, and the verifiers put
    # ``abspath(dirname(__file__)/../../../../lib)`` first on ``sys.path``.
    # ``abspath`` does not resolve links, so that is the ``lib`` beside the
    # link (``.claude/lib``), a separate file from the one beside the target.
    # Those roots come first, as they do at run time.
    for alias in _pinned_aliases(script, toplevel):
        roots.extend(_ancestor_libs(alias, toplevel))
    roots.extend(lib for lib in _ancestor_libs(script, toplevel) if lib not in roots)
    # The lib roots a verifier reaches through the environment rather than
    # through its own location: ``$GITHUB_WORKSPACE/.claude/lib`` and each
    # ``<plugin root>/lib``. They count only inside the work tree, where a PR
    # can write them. Modeled directly, so the closure does not depend on the
    # pinned-link table loading.
    roots.extend(lib for lib in _environment_libs(toplevel) if lib not in roots)
    roots.append(toplevel)
    return roots


def _environment_libs(toplevel: Path) -> list[Path]:
    """Existing ``lib`` directories the environment names, inside ``toplevel``."""
    bases: list[Path] = []
    workspace = os.environ.get("GITHUB_WORKSPACE", "").strip()
    if workspace:
        resolved = _resolve_or_none(Path(workspace))
        if resolved is not None:
            bases.append(resolved / ".claude")
    bases.extend(_host_declared_roots())
    libs: list[Path] = []
    for base in bases:
        lib = base / "lib"
        if lib.is_dir() and _is_within(lib, toplevel) and lib not in libs:
            libs.append(lib)
    return libs


def _ancestor_libs(script: Path, toplevel: Path) -> list[Path]:
    """Every ``lib`` directory in an ancestor of ``script`` at or below ``toplevel``."""
    libs: list[Path] = []
    for ancestor in script.parents:
        if not _is_within(ancestor, toplevel):
            continue
        lib = ancestor / "lib"
        if lib.is_dir():
            libs.append(lib)
    return libs


def _pinned_aliases(script: Path, toplevel: Path) -> list[Path]:
    """The paths that spell ``script`` through a pinned link, lexically.

    For each link the trusted ref pins and the work tree still holds, a
    script under the link's resolved target is also reachable as
    ``<link>/<rest>``. Returns those spellings without resolving them.
    """
    pinned = _pinned_links()
    if pinned is None:
        return []
    git_top, table = pinned
    resolved_script = script.resolve()
    aliases: list[Path] = []
    for rel in table:
        link = git_top / rel
        if not _is_within(link, toplevel) or _pinned_link_text(link, toplevel) is None:
            continue
        target = Path(os.path.normpath(link.parent / table[rel])).resolve()
        if resolved_script != target and not resolved_script.is_relative_to(target):
            continue
        alias = link / resolved_script.relative_to(target) if resolved_script != target else link
        aliases.append(Path(os.path.normpath(alias)))
    return aliases


def _imported_module_names(source: bytes) -> list[tuple[int, str]]:
    """``(level, dotted)`` for every import in ``source``; [] if unparseable.

    ``level`` is 0 for an absolute import and the number of leading dots
    for a relative one. Relative imports must be carried through rather
    than dropped: the shipped ``github_core.api`` reaches its siblings
    with ``from .log_safety import ...``, so ignoring them would leave
    most of the library outside the closure while looking complete.

    Both the module and each imported name are emitted, because
    ``from pkg import mod`` cannot be told from ``from pkg import func``
    without importing; the resolver simply finds nothing for a function.
    """
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        # A file the parser gave up on still reaches the dynamic-load scan, which
        # reports it as one unresolvable site, so the gate halts instead of crashing.
        return []
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend((0, alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if base:
                found.append((node.level, base))
            for alias in node.names:
                found.append(
                    (node.level, f"{base}.{alias.name}" if base else alias.name),
                )
    return found


def _relative_import_root(script: Path, level: int, toplevel: Path) -> list[Path]:
    """Package directory a ``level``-dotted relative import resolves from.

    ``from .x import y`` in ``pkg/mod.py`` reads ``pkg/x``; each extra
    dot climbs one more directory. Returns an empty list when climbing
    would leave the work tree, so a crafted ``from ..... import x``
    cannot reach outside it.
    """
    base = script.parent
    for _ in range(level - 1):
        base = base.parent
    return [base] if _is_within(base, toplevel) else []


def _module_candidates(root: Path, parts: list[str]) -> list[Path]:
    """Files that can satisfy ``import parts`` in ``root``, in Python's order.

    ``FileFinder`` prefers a package directory (``name/__init__.py``) over a
    module file (``name.py``), so the package comes first. Both the resolver
    and the symlink scan walk this one list, so they cannot disagree on which
    paths an import can reach.
    """
    return [
        root.joinpath(*parts, "__init__.py"),
        root.joinpath(*parts[:-1], f"{parts[-1]}.py"),
    ]


def _ancestor_initializers(root: Path, parts: list[str]) -> list[Path]:
    """``__init__.py`` of every ancestor package of ``parts``; each runs before the leaf."""
    return [root.joinpath(*parts[:depth], "__init__.py") for depth in range(1, len(parts))]


def _resolve_module_root(
    dotted: str,
    roots: list[Path],
    toplevel: Path,
) -> tuple[Path, str] | None:
    """``(root, work-tree-relative path)`` of ``dotted``, or None when not in the tree.

    A name that resolves nowhere in the work tree is standard library or
    an installed dependency: not PR content, so not this boundary's
    concern. Resolution stops at the first root that has the module,
    matching ``sys.path`` order.
    """
    parts = [part for part in dotted.split(".") if part]
    if not parts:
        return None
    for root in roots:
        for candidate in _module_candidates(root, parts):
            if not candidate.is_file() or not _is_within(candidate, toplevel):
                continue
            if _first_symlinked_component(candidate, toplevel) is not None:
                continue
            return root, candidate.relative_to(toplevel).as_posix()
    return None


def _resolve_module_file(dotted: str, roots: list[Path], toplevel: Path) -> str | None:
    """Work-tree-relative path of ``dotted``, or None when not in the tree."""
    resolved = _resolve_module_root(dotted, roots, toplevel)
    return None if resolved is None else resolved[1]


def _module_files(dotted: str, roots: list[Path], toplevel: Path) -> list[str]:
    """The files executing ``import dotted`` runs: its ancestor initializers, then the module.

    Importing ``a.b.c`` runs ``a/__init__.py`` and ``a/b/__init__.py`` before
    ``a/b/c.py``, so a pull request that rewrites an initializer runs code under a
    trusted verdict unless the initializer is in the closure too. An ancestor with
    no ``__init__.py`` is a namespace package and contributes nothing. An ancestor
    initializer reached through a symlink is not followed, like any other symlink.

    Every root that holds the module contributes its copy, not only the first.
    Which copy runs depends on how the verifier's own path was spelled and on
    plugin-root environment variables (ADR-119: ``.claude/lib`` beside a link,
    ``src/claude/lib`` beside its target), so each candidate is compared.
    """
    files: list[str] = []
    for root in roots:
        for found in _module_files_in_root(dotted, root, toplevel):
            if found not in files:
                files.append(found)
    return files


def _module_files_in_root(dotted: str, root: Path, toplevel: Path) -> list[str]:
    """:func:`_module_files` for one root: its initializers, then the module.

    An ancestor initializer runs even when the leaf module is missing (the
    import fails after it), so it joins the closure either way.
    """
    resolved = _resolve_module_root(dotted, [root], toplevel)
    module = None if resolved is None else resolved[1]
    parts = [part for part in dotted.split(".") if part]
    files: list[str] = []
    for initializer in _ancestor_initializers(root, parts):
        if not initializer.is_file() or not _is_within(initializer, toplevel):
            continue
        if _first_symlinked_component(initializer, toplevel) is not None:
            continue
        files.append(initializer.relative_to(toplevel).as_posix())
    if module is not None and module not in files:
        files.append(module)
    return files


# Dynamic-load constructs the static import pass cannot see (ADR-101
# Application B, issue #5245). The decision, taken against the one concrete
# case the ADR names, ``new_pr.py`` loading ``pr_validations.py`` through
# ``importlib.util.spec_from_file_location`` to keep ``python3 -I`` isolation:
#
#   * A load whose target is a literal, or a path built only from ``__file__``
#     and string literals, is RESOLVED. The target joins the closure, so it is
#     byte-verified and its own imports are followed. The isolation idiom
#     survives: ``spec_from_file_location("x", Path(__file__).resolve().parent
#     / "x.py")`` costs the file nothing and gains verification.
#   * A load this scanner recognises and cannot resolve is UNRESOLVABLE and
#     fails closed. The gate halts with the same untrusted outcome as a
#     diverged file (exit 2, approvable by a human who inspected the listing),
#     naming file and line.
#
# What "recognises" means, stated plainly because an earlier draft of this
# comment overclaimed. Detection is a DENYLIST of call names over each file's
# own text: ``import_module``, ``__import__``, ``run_module``, ``run_path``,
# ``spec_from_file_location``, ``SourceFileLoader``, and ``exec``/``eval`` of
# anything but inert constant code. It is not a proof that no load exists, and
# it does not need to be, because of one premise: a PR cannot edit a verifier
# without diverging from the trusted ref, and the byte comparison halts on
# that. So this scanner's job is the UNMODIFIED, trusted verifier that loads a
# file the PR did edit. Trusted code is written in the open. Code the PR
# rewrote to hide a load behind an alias is already caught as a divergence.
#
# Not recognised, named so nobody reads the list as complete: an alias
# (``m = importlib.import_module; m(x)``), ``getattr(importlib, name)(x)``, a
# function reference passed uncalled (``map(__import__, ...)``),
# ``builtins.exec``, ``ExtensionFileLoader``, ``SourcelessFileLoader``,
# ``spec_from_loader``, ``zipimport``, ``pkgutil``, ``pickle``, ``marshal``,
# ``ctypes``, a subprocess that launches a file (``[sys.executable, "-I",
# script]``, the shape ``pr_validations.py``, ``wait_for_unresolved_zero.py``
# and ``get_pr_check_logs.py`` use) or runs ``python -c``, ``sys.modules``
# injection, and a wrong-case literal on a case-insensitive filesystem. Each is
# a way for trusted, honestly written code to run a PR file. The measurement
# below covers the RECOGNISED call names only. A ratchet covers this list:
# tests/skills/github/test_run_completion_gate_dynamic_load_ratchet.py walks
# the verifier closure of the shipped config, computed by the functions in this
# file, and fails with file:line on any of these routes that is not reviewed
# there (issue 6032). The scanner itself stays a denylist; replacing it with an
# allowlist that halts on any unclassifiable call is a separate decision.
#
# Matching is by the LAST name of the call and ignores the receiver, so an
# unrelated object's ``.run_path()`` or ``.import_module()`` halts too. That
# fails closed, and narrowing it to the ``runpy`` and ``importlib`` receivers
# would widen the alias blind spot above, so it is left as it is.
#
# ``run_module`` is recognised but never resolved: it runs a package's
# ``__main__.py``, which the module-file resolver does not return, so it always
# halts.
#
# ``new_pr.py`` itself falls on the unresolvable side: its ``_load_sibling``
# builds the path from a parameter (``with_name(f"{name}.py")``), which needs
# call-site constant propagation to resolve, and that would be a second,
# unverified trust computation. It is not reachable from any verifier the
# shipped ``pr-review-config.yaml`` names (measured 2026-09-29: 14 named
# scripts, 34 files in the closure, zero dynamic-load sites), so nothing halts
# today. If a dispatched verifier ever reaches such a load, the gate halts
# and the owner chooses between a literal path and an explicit approval.
#
# Left as a named residual, not decided here: ``sys.path`` entries built at
# runtime. Every shipped verifier edits ``sys.path`` for ``.claude/lib``,
# which ``_import_roots`` models, so flagging the call would halt them all.
_MODULE_LOADS = frozenset({"__import__", "import_module"})
_FILE_LOADS: dict[str, tuple[int, str]] = {
    "spec_from_file_location": (1, "location"),
    "SourceFileLoader": (1, "path"),
    "run_path": (0, "path_name"),
}
_PATH_CONSTRUCTORS = frozenset({"Path", "PurePath", "abspath", "realpath", "normpath"})


class _DynamicLoad(NamedTuple):
    """One dynamic-load site: where it is and what it resolves to, if anything."""

    line: int
    kind: str
    module: str | None  # dotted name when the load names a module literally
    path: Path | None  # absolute file when the load names a file derivably


def _call_name(node: ast.Call) -> str:
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return ""


def _string_constant(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _call_argument(node: ast.Call, position: int, keyword: str) -> ast.AST | None:
    if len(node.args) > position:
        return node.args[position]
    for kw in node.keywords:
        if kw.arg == keyword:
            return kw.value
    return None


_COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_SCOPE_NODES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, *_COMPREHENSIONS)
_Lookup = Callable[[str], "ast.AST | None"]


def _iter_scope(nodes: list[ast.AST]) -> Iterator[ast.AST]:
    """Every node of one scope's own statements, without entering a nested scope."""
    stack = list(nodes)
    while stack:
        node = stack.pop()
        yield node
        if isinstance(node, (*_SCOPE_NODES, ast.ClassDef)):
            continue
        stack.extend(ast.iter_child_nodes(node))


def _bind(table: dict[str, ast.AST | None], name: str, value: ast.AST | None) -> None:
    """Record a binding. A second binding, or one with no simple value, is ambiguous."""
    table[name] = value if name not in table else None


def _bind_targets(table: dict[str, ast.AST | None], target: ast.AST) -> None:
    for node in ast.walk(target):
        if isinstance(node, ast.Name):
            table[node.id] = None


def _bind_statement(table: dict[str, ast.AST | None], node: ast.AST) -> None:
    """Record the names one statement-level node binds."""
    if isinstance(node, ast.Assign):
        for target in node.targets:
            if isinstance(target, ast.Name):
                _bind(table, target.id, node.value)
            else:
                _bind_targets(table, target)
    elif isinstance(node, ast.AnnAssign):
        if isinstance(node.target, ast.Name) and node.value is not None:
            _bind(table, node.target.id, node.value)
    elif isinstance(node, ast.AugAssign | ast.NamedExpr | ast.For | ast.AsyncFor):
        _bind_targets(table, node.target)
    elif isinstance(node, ast.withitem) and node.optional_vars is not None:
        _bind_targets(table, node.optional_vars)
    else:
        _bind_named(table, node)


def _bind_named(table: dict[str, ast.AST | None], node: ast.AST) -> None:
    """Record handler names, imports and definitions: names with no simple value."""
    if isinstance(node, ast.ExceptHandler) and node.name:
        table[node.name] = None
    elif isinstance(node, ast.Import | ast.ImportFrom):
        for alias in node.names:
            table[(alias.asname or alias.name).split(".")[0]] = None
    elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        table[node.name] = None


def _bind_parameters(table: dict[str, ast.AST | None], args: ast.arguments) -> None:
    for arg in (*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg):
        if arg is not None:
            table[arg.arg] = None


def _scope_table(scope: ast.AST) -> dict[str, ast.AST | None]:
    """Names bound in ``scope``, each mapped to its single simple value or None.

    None means the name is bound in a way this cannot follow: assigned more than
    once, augmented, unpacked, a parameter, a loop or ``with`` target, a walrus,
    an except-handler name, an import, or a definition. A load that reads such a
    name stays unresolvable.
    """
    table: dict[str, ast.AST | None] = {}
    if isinstance(scope, _COMPREHENSIONS):
        for generator in scope.generators:
            _bind_targets(table, generator.target)
        return table
    if isinstance(scope, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
        _bind_parameters(table, scope.args)
    body: list[ast.AST] = (
        [scope.body] if isinstance(scope, ast.Lambda) else list(getattr(scope, "body", []))
    )
    for node in _iter_scope(body):
        _bind_statement(table, node)
    return table


def _names_bound_outside_a_scope_table(tree: ast.AST) -> set[str]:
    """Names bound in ways a per-scope table cannot place, gathered file-wide.

    ``global`` and ``nonlocal`` rebind a name from inside a function, a walrus
    inside a comprehension binds the enclosing function's scope, and match
    captures bind through patterns. Each is rare in a verifier, so the name is
    simply ambiguous everywhere instead of modelled.
    """
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Global | ast.Nonlocal):
            found.update(node.names)
        elif isinstance(node, ast.NamedExpr) and isinstance(node.target, ast.Name):
            found.add(node.target.id)
        elif isinstance(node, ast.MatchAs | ast.MatchStar) and node.name:
            found.add(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            found.add(node.rest)
    return found


class _Scopes:
    """Resolves a name the way Python does: the nearest enclosing scope that binds it."""

    def __init__(self, tree: ast.Module) -> None:
        self._tree = tree
        self._parents: dict[ast.AST, ast.AST] = {}
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                self._parents[child] = parent
        self._tables: dict[ast.AST, dict[str, ast.AST | None]] = {}
        self._ambiguous = _names_bound_outside_a_scope_table(tree)

    def _enclosing(self, node: ast.AST) -> ast.AST:
        current = self._parents.get(node)
        while current is not None and not isinstance(current, (*_SCOPE_NODES, ast.Module)):
            current = self._parents.get(current)
        return current if current is not None else self._tree

    def _evaluated_in_another_scope(self, node: ast.AST) -> bool:
        """True when ``node`` sits where Python evaluates it outside its nearest scope.

        A class body has its own bindings this table ignores. A decorator, a
        default, an annotation or a return annotation of a function is evaluated
        in the scope around the function, not inside it. Names read there are
        not resolved: the load stays unresolvable.
        """
        child = node
        parent = self._parents.get(child)
        while parent is not None and not isinstance(parent, ast.Module):
            if isinstance(parent, ast.ClassDef) and child in parent.body:
                return True
            if (
                isinstance(parent, ast.FunctionDef | ast.AsyncFunctionDef)
                and child not in parent.body
            ):
                return True
            if isinstance(parent, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
                return False
            child, parent = parent, self._parents.get(parent)
        return False

    def lookup_at(self, node: ast.AST) -> _Lookup:
        """A lookup function for names read at ``node``."""
        elsewhere = self._evaluated_in_another_scope(node)

        def lookup(name: str) -> ast.AST | None:
            if elsewhere or name in self._ambiguous:
                return None
            scope = self._enclosing(node)
            while True:
                table = self._tables.setdefault(scope, _scope_table(scope))
                if name in table:
                    return table[name]
                if scope is self._tree:
                    return None
                scope = self._enclosing(scope)

        return lookup


def _derive_file_path(
    node: ast.AST,
    script: Path,
    lookup: _Lookup | None,
    depth: int = 0,
) -> Path | None:
    """Evaluate ``node`` when it is built only from ``__file__`` and literals.

    Returns None for anything else: a parameter, an f-string, an attribute
    read, a call this function does not model. A partial answer is never
    returned, so one unmodelled step makes the whole load unresolvable.
    ``lookup`` resolves a name at the load site and is None when the file
    rebinds ``Path``, ``os`` or ``__file__``, which refuses every derivation in it.
    """
    if depth > 12 or lookup is None:
        return None
    if isinstance(node, ast.Name):
        if node.id == "__file__":
            return script
        value = lookup(node.id)
        return None if value is None else _derive_file_path(value, script, lookup, depth + 1)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        left = _derive_file_path(node.left, script, lookup, depth + 1)
        right = _string_constant(node.right)
        if left is None or right is None or _has_dotdot(right):
            return None
        return left / right
    if isinstance(node, ast.Attribute) and node.attr == "parent":
        base = _derive_file_path(node.value, script, lookup, depth + 1)
        return None if base is None else base.parent
    if isinstance(node, ast.Subscript):
        return _derive_from_parents(node, script, lookup, depth)
    if isinstance(node, ast.Call):
        return _derive_from_call(node, script, lookup, depth)
    return None


def _derive_from_parents(
    node: ast.Subscript,
    script: Path,
    lookup: _Lookup | None,
    depth: int,
) -> Path | None:
    """``X.parents[N]`` with a literal non-negative ``N``."""
    target = node.value
    index = node.slice
    if not (isinstance(target, ast.Attribute) and target.attr == "parents"):
        return None
    if not (isinstance(index, ast.Constant) and isinstance(index.value, int)):
        return None
    base = _derive_file_path(target.value, script, lookup, depth + 1)
    if base is None or index.value < 0:
        return None
    try:
        return base.parents[index.value]
    except IndexError:
        return None


def _derive_from_call(
    node: ast.Call,
    script: Path,
    lookup: _Lookup | None,
    depth: int,
) -> Path | None:
    func = node.func
    name = _call_name(node)
    if name in _PATH_CONSTRUCTORS or name == "dirname":
        if len(node.args) != 1:
            return None
        base = _derive_file_path(node.args[0], script, lookup, depth + 1)
        if base is None:
            return None
        return base.parent if name == "dirname" else base
    if isinstance(func, ast.Attribute) and name in {"resolve", "absolute"} and not node.args:
        return _derive_file_path(func.value, script, lookup, depth + 1)
    if isinstance(func, ast.Attribute) and name in {"with_name", "with_suffix", "joinpath"}:
        base = _derive_file_path(func.value, script, lookup, depth + 1)
        return None if base is None else _apply_path_method(base, name, node.args)
    if name == "join" and node.args:
        base = _derive_file_path(node.args[0], script, lookup, depth + 1)
        return None if base is None else _apply_path_method(base, "joinpath", node.args[1:])
    return None


def _has_dotdot(literal: str) -> bool:
    """True when a path literal climbs with a ``..`` segment.

    Rejected at every step rather than on the final path: ``resolve`` is modelled
    as identity, so ``(base / "..").resolve().parent`` would otherwise evaluate
    to a different directory than the one Python loads from.
    """
    return ".." in literal.replace("\\", "/").split("/")


def _apply_path_method(base: Path, name: str, args: list[ast.expr]) -> Path | None:
    parts = [_string_constant(arg) for arg in args]
    if not parts or any(part is None for part in parts):
        return None
    literals = [part for part in parts if part is not None]
    if any(_has_dotdot(part) for part in literals):
        return None
    try:
        if name == "with_name" and len(literals) == 1:
            return base.with_name(literals[0])
        if name == "with_suffix" and len(literals) == 1:
            return base.with_suffix(literals[0])
    except ValueError:
        return None
    return base.joinpath(*literals) if name == "joinpath" else None


def _load_from_call(
    node: ast.Call,
    script: Path,
    lookup: _Lookup | None,
) -> _DynamicLoad | None:
    """Classify one call as a dynamic load, or None when it is not one."""
    name = _call_name(node)
    if name == "run_module":
        return _DynamicLoad(node.lineno, name, None, None)
    if name in _MODULE_LOADS:
        module = _string_constant(_call_argument(node, 0, "name"))
        if module is not None and not module.startswith("."):
            return _DynamicLoad(node.lineno, name, module, None)
        return _DynamicLoad(node.lineno, name, None, None)
    if name in _FILE_LOADS:
        position, keyword = _FILE_LOADS[name]
        target = _call_argument(node, position, keyword)
        path = None if target is None else _derive_file_path(target, script, lookup)
        return _DynamicLoad(node.lineno, name, None, path)
    if name in {"exec", "eval"} and isinstance(node.func, ast.Name):
        if node.args and _is_inert_code(_string_constant(node.args[0])):
            return None
        return _DynamicLoad(node.lineno, name, None, None)
    return None


def _is_inert_code(code: str | None) -> bool:
    """True for constant source that imports nothing and loads nothing.

    A string constant handed to ``exec`` is code the closure never parses, so
    ``exec("import sibling")`` loads a file with no edge. Constant code is
    therefore inert only when it parses and its own tree holds no import and no
    call this scanner treats as a load.
    """
    if code is None:
        return False
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError):
        return False
    if _shadows_a_path_name(tree):
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import | ast.ImportFrom):
            return False
        if isinstance(node, ast.Call) and (
            _call_name(node) in _MODULE_LOADS | set(_FILE_LOADS) | {"exec", "eval", "run_module"}
        ):
            return False
    return True


_TRUSTED_BINDINGS = {
    "Path": {"pathlib"},
    "PurePath": {"pathlib"},
    "os": {"os"},
    "pathlib": {"pathlib"},
}


_GUARDED_NAMES = frozenset(_TRUSTED_BINDINGS) | {"__file__"}


def _binds_guarded_name(node: ast.AST) -> bool:
    """True when ``node`` binds a guarded name by definition, store or parameter."""
    if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
        return node.name in _GUARDED_NAMES
    if isinstance(node, ast.Name):
        return isinstance(node.ctx, ast.Store) and node.id in _GUARDED_NAMES
    if isinstance(node, ast.arg):
        return node.arg in _GUARDED_NAMES
    if isinstance(node, ast.ExceptHandler | ast.MatchAs | ast.MatchStar):
        return (node.name or "") in _GUARDED_NAMES
    if isinstance(node, ast.MatchMapping):
        return (node.rest or "") in _GUARDED_NAMES
    return False


def _imports_guarded_name_from_elsewhere(node: ast.AST) -> bool:
    """True when an import binds a guarded name from a module other than its own."""
    if isinstance(node, ast.ImportFrom):
        module = node.module or ""
        return any(
            (alias.asname or alias.name) in _GUARDED_NAMES
            and module not in _TRUSTED_BINDINGS.get(alias.asname or alias.name, ())
            for alias in node.names
        )
    if isinstance(node, ast.Import):
        return any(
            (alias.asname or alias.name.split(".")[0]) in _GUARDED_NAMES
            and alias.name.split(".")[0]
            not in _TRUSTED_BINDINGS.get(alias.asname or alias.name.split(".")[0], ())
            for alias in node.names
        )
    return False


def _shadows_a_path_name(tree: ast.AST) -> bool:
    """True when the file rebinds ``Path``, ``os`` or ``__file__`` to something else.

    The evaluator trusts those names to mean ``pathlib.Path``, ``os`` and the
    file's own path. A file that defines its own ``Path`` class, assigns
    ``__file__``, or imports one of them from another module could make the
    computed target differ from the runtime target, so the derivation is
    refused for the whole file.
    """
    return any(
        _binds_guarded_name(node) or _imports_guarded_name_from_elsewhere(node)
        for node in ast.walk(tree)
    )


def _dynamic_loads(source: bytes, script: Path) -> list[_DynamicLoad]:
    """Every dynamic-load site in ``source``, in line order.

    A file that does not parse yields none: it cannot execute, so it loads
    nothing. A file too deeply nested for the parser is different, because the
    parser gave up on a file the interpreter may still run, so it is reported
    as one unresolvable load rather than as clean.
    """
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return []
    except (RecursionError, MemoryError):
        return [_DynamicLoad(1, "unparseable", None, None)]
    scopes = None if _shadows_a_path_name(tree) else _Scopes(tree)
    found: list[_DynamicLoad] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            lookup = None if scopes is None else scopes.lookup_at(node)
            load = _load_from_call(node, script, lookup)
            if load is not None:
                found.append(load)
    return sorted(found, key=lambda load: load.line)


# One caller-owned memo for _dynamic_loads, keyed on the exact script path and
# its source bytes. The caller creates it for one run and drops it after.
_DynamicLoadCache = dict[tuple[Path, bytes], tuple[_DynamicLoad, ...]]


def _memoized_dynamic_loads(
    source: bytes,
    script: Path,
    cache: _DynamicLoadCache | None,
) -> list[_DynamicLoad]:
    """:func:`_dynamic_loads`, served from ``cache`` when the same input was seen.

    ``_dynamic_loads`` reads no file and no global state, so its result is a
    pure function of ``(source, script)``. The key is both values, unchanged.
    ``script`` is not resolved: a load built from ``__file__`` derives its path
    from it, so two link spellings of one file can yield different loads. The
    source bytes are in the key, so a file rewritten mid-run misses the cache.
    With no cache this is a plain call.
    """
    if cache is None:
        return _dynamic_loads(source, script)
    key = (script, source)
    loads = cache.get(key)
    if loads is None:
        loads = tuple(_dynamic_loads(source, script))
        cache[key] = loads
    return list(loads)


def _resolve_dynamic_target(
    load: _DynamicLoad,
    roots: list[Path],
    toplevel: Path,
) -> list[str]:
    """Work-tree-relative files a resolvable load runs, or [] when it names none."""
    if load.module is not None:
        return _module_files(load.module, roots, toplevel)
    if load.path is None:
        return []
    if load.path.suffix != ".py":
        # A non-Python target is not scanned for its own imports or loads. A
        # `..` segment never reaches here: `_has_dotdot` refuses it at every
        # step of the derivation.
        return []
    candidate = load.path
    if not candidate.is_file() or not _is_within(candidate, toplevel):
        return []
    if _first_symlinked_component(candidate, toplevel) is not None:
        return []
    return [candidate.relative_to(toplevel).as_posix()]


def _unresolvable_dynamic_sites(
    rel_paths: list[str],
    toplevel: Path,
    *,
    load_cache: _DynamicLoadCache | None = None,
) -> list[str]:
    """``path:line: message`` for every dynamic load in ``rel_paths`` that fails closed.

    A file load is unresolvable when its path is computed, names a file that
    is absent or outside the work tree, or reaches a symlink. A module load by
    a computed or relative name is unresolvable. A module named literally that
    resolves nowhere in the tree is standard library or an installed package,
    which is not PR content, so it is not reported.

    ``load_cache`` is the memo :func:`_expand_import_closure` filled in the
    same run, so each file is parsed for loads once (see
    :func:`_memoized_dynamic_loads`).
    """
    sites: list[str] = []
    for rel in rel_paths:
        if not rel.endswith(".py"):
            continue
        script = toplevel / rel
        try:
            source = script.read_bytes()
        except OSError:
            continue
        roots = _import_roots(script, toplevel)
        for load in _memoized_dynamic_loads(source, script, load_cache):
            if load.module is not None:
                continue
            if load.path is not None and _resolve_dynamic_target(load, roots, toplevel):
                continue
            sites.append(f"{rel}:{load.line}: unresolvable dynamic load ({load.kind})")
    return sites


def _script_imports(rel: str, toplevel: Path) -> list[tuple[str, list[Path]]]:
    """``(dotted, roots)`` for every import in ``rel``, with the roots it searches.

    Absolute imports search every import root; a relative import searches its
    package directory. A literal dynamic load (``importlib.import_module("x")``)
    imports too. Returns [] when the file cannot be read.
    """
    script = toplevel / rel
    try:
        source = script.read_bytes()
    except OSError:
        return []
    absolute_roots = _import_roots(script, toplevel)
    imports = list(_imported_module_names(source))
    imports.extend((0, load.module) for load in _dynamic_loads(source, script) if load.module)
    return [
        (
            dotted,
            absolute_roots if level == 0 else _relative_import_root(script, level, toplevel),
        )
        for level, dotted in imports
    ]


def _symlinked_import_sites(rel_paths: list[str], toplevel: Path) -> list[str]:
    """``path: message`` for every import in ``rel_paths`` that reaches a link it cannot follow.

    :func:`_resolve_module_root` declines a candidate behind a symlink, so it
    never joins the closure and is never byte-compared. The verifier still
    imports it: ``sys.path`` follows the link. A pull request could replace a
    package directory with a link to its own code and run it under a trusted
    verdict (CWE-59, CWE-829). ADR-119 makes links routine, so such an import
    fails closed here instead. A link the trusted ref pins is followed by
    :func:`_first_symlinked_component` and is not reported, unless its target
    leaves the work tree or the hop cap runs out; the message covers all
    three cases.

    Every root is scanned, so a link that an earlier root shadows still halts
    the gate, on purpose: which root wins depends on ``sys.path`` order the
    gate does not control.
    """
    sites: list[str] = []
    for rel in rel_paths:
        if not rel.endswith(".py"):
            continue
        for dotted, roots in _script_imports(rel, toplevel):
            parts = [part for part in dotted.split(".") if part]
            if not parts:
                continue
            for root in roots:
                # An ancestor package's __init__.py runs even when the leaf
                # is missing.
                candidates = [
                    *_ancestor_initializers(root, parts),
                    *_module_candidates(root, parts),
                ]
                for candidate in candidates:
                    if not _is_within(candidate, toplevel) or not candidate.is_file():
                        continue
                    link = _first_symlinked_component(candidate, toplevel)
                    if link is None:
                        continue
                    site = (
                        f"{rel}: import {dotted} reaches symlink "
                        f"{link.relative_to(toplevel).as_posix()} that the trusted ref "
                        f"does not pin or that cannot be followed within the work tree"
                    )
                    if site not in sites:
                        sites.append(site)
    return sites


# Names a compiled or sourceless module can take next to ``name``: extension
# modules (``name.cpython-312-x86_64-linux-gnu.so``, ``name.abi3.so``,
# ``name.so``, ``name.pyd``), a sourceless ``name.pyc``, and a cached
# ``__pycache__/name.cpython-312.pyc``. The match is deliberately broad (any
# ``name.<anything>`` with one of these suffixes) so an odd spelling halts
# instead of slipping through.
_SHADOW_SUFFIXES = (".so", ".pyd", ".pyc")


def _is_shadow_file(path: Path, name: str) -> bool:
    """True when ``path`` is a compiled or sourceless module file for ``name``."""
    base = path.name
    if not base.startswith(f"{name}.") or not base.endswith(_SHADOW_SUFFIXES):
        return False
    return path.is_symlink() or not path.is_dir()


def _shadow_files_in(directory: Path, name: str) -> list[Path]:
    """Compiled or sourceless files for ``name`` directly inside ``directory``."""
    if not directory.is_dir():
        return []
    # An unreadable directory raises; _verify_command_trust turns that into a
    # git-error halt (exit 3) instead of reading it as "no shadows".
    entries = sorted(directory.iterdir())
    return [entry for entry in entries if _is_shadow_file(entry, name)]


def _shadowing_import_files(rel_paths: list[str], toplevel: Path) -> list[str]:
    """Work-tree-relative extension or sourceless module files an import can load.

    Python's ``FileFinder`` tries extension modules before ``name.py`` and
    sourceless ``.pyc`` files beside it, so a PR can plant ``name.so`` or
    ``name.pyc`` next to a trusted ``name.py`` and have it run while every
    ``.py`` in the closure stays byte-identical. The closure only follows
    source files, so each such file in an import root that matches an
    imported name (or an ancestor package's ``__init__``) is returned for
    the trust check. The caller compares only the tracked ones: an untracked
    file, such as a ``__pycache__`` entry a prior step wrote, is the
    operator's own state and PR content always arrives tracked (see the
    module docstring's scope section). Zip archives, ``.pth`` files, and
    ``PYTHONPATH`` entries are the unmodeled ``sys.path`` residual named there.
    """
    found: list[str] = []
    for rel in rel_paths:
        if not rel.endswith(".py"):
            continue
        for dotted, roots in _script_imports(rel, toplevel):
            parts = [part for part in dotted.split(".") if part]
            for root in roots:
                for depth in range(1, len(parts) + 1):
                    directory = root.joinpath(*parts[: depth - 1])
                    name = parts[depth - 1]
                    for shadow in (
                        *_shadow_files_in(directory, name),
                        *_shadow_files_in(directory / name, "__init__"),
                        # PEP 552: an unchecked-hash pyc in __pycache__ runs in
                        # place of a byte-identical name.py.
                        *_shadow_files_in(directory / "__pycache__", name),
                        *_shadow_files_in(directory / name / "__pycache__", "__init__"),
                    ):
                        if not _is_within(shadow, toplevel):
                            continue
                        shadow_rel = shadow.relative_to(toplevel).as_posix()
                        if shadow_rel not in found:
                            found.append(shadow_rel)
    return found


def _expand_import_closure(
    rel_paths: list[str],
    toplevel: Path,
    *,
    load_cache: _DynamicLoadCache | None = None,
) -> list[str]:
    """``rel_paths`` plus every work-tree module they transitively import.

    Closes the transitive-import half of CWE-829. Verifying only the
    argv-named script leaves the modules that script imports at load time
    PR-controlled, and in this repository that is not hypothetical: all
    five shipped verifiers import ``github_core.api`` from the work
    tree's plugin ``lib`` directory before doing any work, so a PR that
    rewrote that module got code execution with every named script
    byte-identical to the trusted ref.

    Deliberately the import CLOSURE rather than the containing
    directory: a directory rule would halt on any sibling change, which
    is what trains operators to pass the approval flag by reflex. The
    closure covers what actually executes and nothing else, so a PR that
    edits an unrelated script in the same directory still runs clean.

    Importing ``a.b.c`` runs ``a/__init__.py`` and ``a/b/__init__.py`` first, so
    every ancestor initializer joins the closure with the module (see
    :func:`_module_files`). Literal dynamic loads join it too (see ``_dynamic_loads``). Loads
    this function cannot resolve are reported by
    :func:`_unresolvable_dynamic_sites`, not silently dropped here.
    ``sys.path`` entries this function does not model are not covered; see
    the module docstring's scope section.

    Pass the same ``load_cache`` dict to :func:`_unresolvable_dynamic_sites`
    to skip its second parse of each file. None keeps both uncached.
    """
    seen = list(rel_paths)
    queue = [path for path in rel_paths if path.endswith(".py")]
    while queue:
        current = queue.pop()
        script = toplevel / current
        try:
            source = script.read_bytes()
        except OSError:
            continue
        absolute_roots = _import_roots(script, toplevel)
        for level, dotted in _imported_module_names(source):
            roots = absolute_roots if level == 0 else _relative_import_root(script, level, toplevel)
            for found in _module_files(dotted, roots, toplevel):
                if found not in seen:
                    seen.append(found)
                    queue.append(found)
        for load in _memoized_dynamic_loads(source, script, load_cache):
            for found in _resolve_dynamic_target(load, absolute_roots, toplevel):
                if found not in seen:
                    seen.append(found)
                    queue.append(found)
    return seen


def _tracked_subset(rel_paths: list[str], toplevel: Path) -> tuple[set[str], str]:
    """Which of ``rel_paths`` git tracks; ``(tracked, error)``.

    Trust is scoped to tracked files because the threat is PR content,
    and PR content arrives through a checkout, so it is always tracked.
    An untracked work-tree file is the operator's own state (a local
    scratch fixture, a reviewer's private copy of a config); comparing
    it would halt every real run against a trusted-ref copy that cannot
    exist, which trains operators to pass the approval flag by reflex.
    ``--dispositions-file`` used to be the example here, and it is a
    poor one now because the answer depends on the workspace: upstream,
    PR #5481 committed the path the shipped config passes, so there it
    is tracked and compared; in an installed-plugin consumer, which
    receives no ``.agents`` tree, any file written at that path is
    untracked and skipped. This probe reports the workspace it is given
    and takes no position beyond it. A non-empty ``error`` means the
    probe itself failed and the caller must halt.

    ``-z`` because paths are not newline-safe and ``core.quotePath``
    would otherwise escape non-ASCII names out of alignment with the
    paths passed in.

    Every path is passed as an explicit ``:(literal)`` pathspec. Git
    reads pathspec magic from a leading ``:`` even after ``--``, so a
    tracked file literally named ``:(glob)evil.py`` would otherwise
    never match its own path, come back absent, and be classified
    untracked, which SKIPS verification and hands the PR arbitrary code
    execution. ``:(literal)`` disables that parsing. The results are
    still plain paths, so the caller's membership test is unaffected.
    """
    if not rel_paths:
        return set(), ""
    pathspecs = [f":(literal){path}" for path in rel_paths]
    proc = _run_git(["ls-files", "-z", "--", *pathspecs], toplevel)
    if proc.returncode != 0:
        return set(), (f"git ls-files failed: {proc.stderr.decode(errors='replace').strip()}")
    listed = proc.stdout.decode(errors="replace").split("\0")
    return {path for path in listed if path}, ""


def _verify_worktree_file_trust(
    rel_path: str,
    toplevel: Path,
    trust_anchor_ref: str,
    *,
    source_root: Path | None = None,
) -> tuple[bool, str]:
    """Compare one work-tree file byte for byte against the trusted ref.

    Returns ``(is_trusted, error)``. A non-empty ``error`` means
    verification itself was impossible and ``is_trusted`` carries no
    meaning; the caller halts with exit 3.

    ``source_root`` is the work tree the file is read from when it is not
    ``toplevel``: another work tree of this repository (D10, #6506). The
    trusted bytes still come from ``toplevel``'s git, so the ref is the one
    this gate run names, not whatever that tree's own ref points at.

    Mirrors :func:`_verify_config_trust`: existence is probed with
    ``git ls-tree`` (whose nonzero exit is structurally an error, unlike
    ``cat-file -e``), and the trusted bytes come from
    ``git cat-file --filters`` so checkout conversion (EOL,
    working-tree-encoding) is applied to the trusted side too. Divergence
    from that function: a path absent at the trusted ref is untrusted
    rather than a separate missing-base status, because a verifier script
    the base branch does not have is PR-supplied code with nothing to
    compare against.
    """
    spec = f"{trust_anchor_ref}:{rel_path}"
    # ":(literal)" for the same reason as in _tracked_subset: a leading
    # ":" in a filename is pathspec magic even after "--". Here an
    # unmatched path fails closed (absent at the trusted ref reads as
    # untrusted), so this is defense in depth rather than a live hole.
    proc = _run_git(
        ["ls-tree", trust_anchor_ref, "--", f":(literal){rel_path}"],
        toplevel,
    )
    if proc.returncode != 0:
        return False, (
            f"git ls-tree {trust_anchor_ref} -- {rel_path} failed: "
            f"{proc.stderr.decode(errors='replace').strip()}"
        )
    if not proc.stdout.strip():
        return False, ""

    proc = _run_git(["cat-file", "--filters", spec], toplevel)
    if proc.returncode != 0:
        return False, (
            f"git cat-file --filters {spec} failed: {proc.stderr.decode(errors='replace').strip()}"
        )
    anchor_bytes = proc.stdout

    work_tree = toplevel if source_root is None else source_root
    try:
        current_bytes = (work_tree / rel_path).read_bytes()
    except OSError as exc:
        return False, f"cannot read work-tree file {work_tree / rel_path}: {exc}"

    return anchor_bytes == current_bytes, ""


def _is_in_nested_repository(rel_path: str, toplevel: Path) -> bool:
    """True when ``rel_path`` lives in a submodule or nested repository.

    ``git ls-files`` does not descend into a gitlink, so every file
    inside a submodule reads as untracked in the superproject. Untracked
    paths are skipped rather than compared, so a PR that converts a
    config-named path into a submodule would otherwise turn verification
    off for that path while the file still executes.

    Mirrors the nested-repository defense :func:`_verify_config_trust`
    already applies to the config file: resolve the work tree from the
    file's own directory and require it to BE the superproject's work
    tree. A nested repository's ``origin/main`` can be owned by the PR
    author, so it cannot anchor trust. Fails closed on any git error.
    """
    parent = (toplevel / rel_path).parent
    if not parent.is_dir():
        return False
    proc = _run_git(["rev-parse", "--show-toplevel"], parent)
    if proc.returncode != 0:
        return True
    nested = Path(proc.stdout.decode(errors="replace").strip())
    try:
        return nested.resolve() != toplevel
    except OSError:
        return True


class _RepositoryIdentity(NamedTuple):
    """Where a work tree lives and which repository it belongs to.

    ``common_dir`` is the resolved ``git rev-parse --git-common-dir``,
    shared by every linked worktree of one clone. ``origin`` is the
    normalized ``remote.origin.url`` (:func:`_normalized_remote`), or the
    empty string when the work tree has no origin.
    """

    toplevel: Path
    common_dir: Path
    origin: str


def _normalized_remote(url: str) -> str:
    """Comparable form of a remote URL: ``host/path``, lowercased.

    Drops the scheme, any user info, a trailing slash, and a trailing
    ``.git``, and turns the scp form ``git@host:owner/repo`` into
    ``host/owner/repo``. So the HTTPS and SSH spellings of one GitHub
    repository compare equal. Over-matching is the safe direction here: a
    false match makes a file verified rather than install-trusted.
    """
    text = url.strip().lower()
    _, separator, rest = text.partition("://")
    if separator:
        text = rest
    elif ":" in text.split("/", 1)[0]:
        text = text.replace(":", "/", 1)
    head, slash, tail = text.partition("/")
    text = head.rpartition("@")[2] + slash + tail
    text = text.rstrip("/")
    return text.removesuffix(".git").rstrip("/")


def _repository_identity(work_tree: Path) -> tuple[_RepositoryIdentity | None, str]:
    """Identify the git work tree containing ``work_tree``; ``(identity, error)``.

    A non-empty ``error`` means git could not answer, and the caller
    fails closed. ``git config --get`` exits 1 when the key is unset,
    which is a work tree with no origin, not an error.
    """
    proc = _run_git(
        ["rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir"],
        work_tree,
    )
    if proc.returncode != 0:
        return None, (f"git rev-parse in {work_tree} failed: {_git_text(proc.stderr).strip()}")
    lines = _git_text(proc.stdout).splitlines()
    if len(lines) != 2:
        return None, f"git rev-parse in {work_tree} returned {len(lines)} lines, expected 2"
    origin = _run_git(["config", "--get", "remote.origin.url"], work_tree)
    if origin.returncode not in (0, 1):
        return None, (
            f"git config --get remote.origin.url in {work_tree} failed: "
            f"{_git_text(origin.stderr).strip()}"
        )
    url = _normalized_remote(_git_text(origin.stdout)) if origin.returncode == 0 else ""
    return _RepositoryIdentity(Path(lines[0]).resolve(), Path(lines[1]).resolve(), url), ""


def _inside_git_work_tree(path: Path) -> tuple[bool, str]:
    """True when an ancestor of ``path`` holds a ``.git`` entry; ``(found, error)``.

    Mirrors git's own discovery walk, so a path with no such ancestor is
    not a work tree and needs no git call at all. A ``.git`` that cannot
    be probed is an error, not an absence.
    """
    for ancestor in path.parents:
        try:
            os.lstat(ancestor / ".git")
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError as exc:
            return False, f"cannot probe {ancestor / '.git'}: {exc}"
        return True, ""
    return False, ""


def _same_repository_root(
    path: Path,
    ours: _RepositoryIdentity,
) -> tuple[Path | None, str]:
    """The root of the work tree of THIS repository holding ``path``, or ``None``.

    D10 (#6506): a file outside this work tree that sits in another work
    tree of the same repository is PR-reachable. A PR branch can be
    checked out there, so install trust (#5112, D6) does not cover it.
    "Same repository" means the same git common dir (a linked worktree of
    this clone) or the same normalized origin URL (a separate clone).

    Every ancestor holding a ``.git`` entry is asked, innermost first, so
    a nested repository or submodule inside a work tree of this
    repository does not hide that tree. The file then sits under this
    repository's root, untracked there, and blocks as it would in-tree.
    ``(None, "")`` means no enclosing work tree is this repository, which
    keeps install trust. ``(None, error)`` means git could not decide,
    and the caller fails closed.
    """
    for ancestor in (path, *path.parents):
        try:
            os.lstat(ancestor / ".git")
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError as exc:
            return None, f"cannot probe {ancestor / '.git'}: {exc}"
        theirs, error = _repository_identity(ancestor)
        if theirs is None:
            return None, error
        if theirs.common_dir == ours.common_dir or (ours.origin and theirs.origin == ours.origin):
            return theirs.toplevel, ""
    return None, ""


def _resolved_parents(literal: Path) -> Iterator[tuple[Path, Path]]:
    """Each ancestor of ``literal``, innermost first, with its resolved path.

    Raises :exc:`OSError` naming the ancestor when one cannot be resolved,
    so every caller fails closed the same way (exit 3).
    """
    for ancestor in literal.parents:
        try:
            yield ancestor, ancestor.resolve()
        except (OSError, RuntimeError) as exc:
            raise OSError(f"cannot resolve {ancestor}: {exc}") from exc


def _unpinned_link_in(literal: Path, root: Path) -> Path | None:
    """First link under ``root`` on ``literal``'s way that the trusted ref does not pin.

    ``root`` is a resolved work tree of this repository (D10). The in-tree
    check refuses such a link (:func:`_classify_argv_token`) because the
    LINK is the blob a PR controls, while resolving it compares only the
    target (CWE-59). External values are already resolved, so this
    re-reads the spelling the command used. Pinned links (ADR-119) are
    looked up against ``root``. A spelling with no ancestor that resolves
    to ``root`` cannot be scanned and is returned as is (fail closed). An
    ancestor that cannot be resolved raises :exc:`OSError`, which the
    command trust check reports as exit 3.
    """
    lexical = next(
        (ancestor for ancestor, resolved in _resolved_parents(literal) if resolved == root),
        None,
    )
    if lexical is None:
        return literal
    with _keyed_to_tree(root):
        return _first_symlinked_component(literal, lexical)


def _aliased_same_repository_root(
    literal: Path,
    ours: _RepositoryIdentity,
) -> tuple[Path | None, str]:
    """Root of a work tree of this repository that ``literal`` enters only through a link.

    The lexical walk in :func:`_same_repository_root` misses a spelling
    such as ``<alias>/skills/x.py`` when ``<alias>`` is a host link to a
    sibling work tree's ``.claude``: no lexical ancestor holds the
    sibling's ``.git``. Each ancestor is resolved, innermost first, and a
    resolved ancestor in a work tree of this repository names that root.
    The caller then scans the spelling with :func:`_unpinned_link_in`,
    which refuses it: the alias is a link no trusted ref pins (D10,
    CWE-59). This costs availability, not safety. ``(None, error)`` means
    an ancestor could not be resolved or probed, and the caller fails
    closed.
    """
    seen: set[Path] = set()
    try:
        for ancestor, resolved in _resolved_parents(literal):
            if resolved == ancestor or resolved in seen:
                continue
            seen.add(resolved)
            root, error = _same_repository_root(resolved, ours)
            if error or root is not None:
                return root, error
    except OSError as exc:
        return None, str(exc)
    return None, ""


class _TreeTrustCheck(NamedTuple):
    """Outcome of the command trust pipeline over one work tree's files.

    :func:`_verify_tree_files` returns paths relative to the tree it
    checked, which serves this work tree. :func:`_verify_same_repository_files`
    returns absolute paths for another work tree of this repository (D10),
    so they cannot be mistaken for this work tree's relative paths in the
    report. ``untracked`` holds the import-closure files skipped as the
    operator's own. A non-empty ``error`` halts with exit 3.
    """

    checked: list[str]
    untrusted: list[str]
    untracked: list[str]
    error: str


def _verify_tree_files(
    rels: list[str],
    root: Path,
    toplevel: Path,
    trust_anchor_ref: str,
    *,
    named_must_be_tracked: bool,
) -> _TreeTrustCheck:
    """The command trust pipeline over ``rels``, relative to work tree ``root``.

    One pipeline for this work tree (``root == toplevel``) and for another
    work tree of this repository (D10), so a check added here covers both:
    import closure, tracked probe, unresolvable and symlinked import sites,
    compiled shadows, then a byte compare against ``trust_anchor_ref`` read
    from ``toplevel``'s git. A candidate inside a nested repository is
    untrusted. Any other untracked candidate is the operator's own file and
    is skipped, except that ``named_must_be_tracked`` makes an untracked
    file in ``rels`` itself untrusted: D10 admits a same-repository file
    only when it is tracked and compared. Paths in the result are relative
    to ``root``. A non-empty ``error`` means verification was impossible.
    """
    candidates = _expand_import_closure(rels, root)
    tracked, probe_error = _tracked_subset(candidates, root)
    if probe_error:
        return _TreeTrustCheck([], [], [], probe_error)
    checked = [path for path in candidates if path in tracked]
    absent = [path for path in candidates if path not in tracked]
    untrusted = [
        path
        for path in absent
        if (named_must_be_tracked and path in rels) or _is_in_nested_repository(path, root)
    ]
    untracked = [path for path in absent if path not in untrusted]
    untrusted.extend(_unresolvable_dynamic_sites(checked, root))
    untrusted.extend(_symlinked_import_sites(checked, root))
    # A compiled or sourceless module in an import root can shadow a trusted
    # .py. It joins no closure, so compare it here; one the trusted ref does
    # not hold byte for byte fails closed.
    found_shadows = [path for path in _shadowing_import_files(checked, root) if path not in checked]
    tracked_shadows, shadow_error = _tracked_subset(found_shadows, root)
    if shadow_error:
        return _TreeTrustCheck([], [], [], shadow_error)
    shadows = [path for path in found_shadows if path in tracked_shadows]
    untrusted.extend(
        path
        for path in found_shadows
        if path not in tracked_shadows and _is_in_nested_repository(path, root)
    )
    errors: list[str] = []
    source_root = None if root == toplevel else root
    for rel_path in [*checked, *shadows]:
        is_trusted, error = _verify_worktree_file_trust(
            rel_path,
            toplevel,
            trust_anchor_ref,
            source_root=source_root,
        )
        if error:
            errors.append(error)
        elif not is_trusted:
            untrusted.append(rel_path)
    return _TreeTrustCheck([*checked, *shadows], untrusted, untracked, "\n".join(errors))


def _verify_same_repository_files(
    paths: list[Path],
    root: Path,
    toplevel: Path,
    trust_anchor_ref: str,
) -> _TreeTrustCheck:
    """Verify files under ``root``, another work tree of this repository, like in-tree ones.

    :func:`_verify_tree_files` with ``named_must_be_tracked`` set (D10): an
    untracked plain token in this work tree is skipped, but a named file in
    another work tree must be tracked and compared, or it blocks. Untracked
    closure files are skipped as in-tree: a module spelled through a pinned
    link (``.claude/lib/github_core``) is untracked under that spelling, and
    its target is compared under its own. Paths in the result are absolute.
    """
    resolved_root = root.resolve()
    rels = [path.relative_to(root).as_posix() for path in paths]
    with _keyed_to_tree(resolved_root):
        result = _verify_tree_files(
            rels,
            root,
            toplevel,
            trust_anchor_ref,
            named_must_be_tracked=True,
        )
    if result.error:
        return _TreeTrustCheck([], [], [], result.error)
    # Spelled as _classify_argv_token spells an external file, so the
    # launcher check's membership test matches on every platform.
    return _TreeTrustCheck(
        [str(resolved_root / path) for path in result.checked],
        [str(resolved_root / entry) for entry in result.untrusted],
        [str(resolved_root / path) for path in result.untracked],
        "",
    )


_ProbeT = TypeVar("_ProbeT")


class _SameRepositoryProbeError(Exception):
    """Git or the filesystem could not decide sameness; the caller fails closed."""


def _probed(result: tuple[_ProbeT, str]) -> _ProbeT:
    """The value of a ``(value, error)`` probe; a non-empty error raises."""
    value, error = result
    if error:
        raise _SameRepositoryProbeError(error)
    return value


def _required_identity(toplevel: Path) -> _RepositoryIdentity:
    """This repository's identity, or :exc:`_SameRepositoryProbeError`."""
    ours, error = _repository_identity(toplevel)
    if ours is None:
        raise _SameRepositoryProbeError(error)
    return ours


def _spelling_root(
    spelling: Path,
    aliased: bool,
    identity: Callable[[], _RepositoryIdentity],
) -> Path | None:
    """Root of the work tree of this repository ``spelling`` enters, or ``None``.

    A spelling with no ``.git`` ancestor is a true install unless it is an
    alias, which is resolved ancestor by ancestor instead.
    """
    found = _probed(_inside_git_work_tree(spelling))
    if not found and not aliased:
        return None
    ours = identity()
    root = _probed(_same_repository_root(spelling, ours)) if found else None
    if root is None and aliased:
        root = _probed(_aliased_same_repository_root(spelling, ours))
    return root


def _classify_external(
    value: str,
    spellings: list[Path],
    identity: Callable[[], _RepositoryIdentity],
) -> tuple[Path | None, str | None]:
    """``(owner, refused)`` for one external file.

    ``refused`` is an unresolved spelling that enters a work tree of this
    repository through a link the trusted ref does not pin, or that holds
    a ".." component there (CWE-59). The kernel follows a link before the
    ".." after it, so a lexical scan cannot prove which file such a
    spelling opens; it fails closed. Otherwise ``owner`` is the root of
    the work tree of this repository holding the file, or ``None`` for a
    true install.
    """
    path = Path(value)
    owner: Path | None = None
    for spelling in [*spellings, path]:
        aliased = spelling != path
        root = _spelling_root(spelling, aliased, identity)
        if root is None:
            continue
        if aliased and (".." in spelling.parts or _unpinned_link_in(spelling, root) is not None):
            return None, str(spelling)
        if owner is None and _is_within(path, root):
            owner = root
    return owner, None


def _partition_external_files(
    external: list[str],
    toplevel: Path,
    trust_anchor_ref: str,
    spellings: dict[str, list[Path]] | None = None,
) -> tuple[list[str], _TreeTrustCheck]:
    """Split external files into true installs and same-repository files.

    Returns ``(installed, same_repository)``. ``installed`` keeps the
    #5112 install trust: recorded, not compared. Every file in another
    work tree of this repository is verified by
    :func:`_verify_same_repository_files` instead. Each unresolved
    spelling in ``spellings`` is checked too: one in such a tree that
    crosses a link the trusted ref does not pin is untrusted, as in-tree.
    Any git failure while deciding is returned as the check's ``error``
    (fail closed).
    """
    installed: list[str] = []
    groups: dict[Path, list[Path]] = {}
    untrusted: list[str] = []
    identity = functools.cache(lambda: _required_identity(toplevel))
    try:
        for value in external:
            owner, refused = _classify_external(value, (spellings or {}).get(value, []), identity)
            if refused is not None:
                untrusted.append(refused)
            elif owner is None:
                installed.append(value)
            else:
                groups.setdefault(owner, []).append(Path(value))
    except _SameRepositoryProbeError as exc:
        return installed, _TreeTrustCheck([], [], [], str(exc))
    checked: list[str] = []
    untracked: list[str] = []
    errors: list[str] = []
    for root, paths in groups.items():
        result = _verify_same_repository_files(paths, root, toplevel, trust_anchor_ref)
        checked.extend(path for path in result.checked if path not in checked)
        untrusted.extend(entry for entry in result.untrusted if entry not in untrusted)
        untracked.extend(path for path in result.untracked if path not in untracked)
        if result.error:
            errors.append(result.error)
    return installed, _TreeTrustCheck(checked, untrusted, untracked, "\n".join(errors))


def _verify_command_trust(
    criteria: list[Any],
    pr_number: int,
    trust_anchor_ref: str,
) -> CommandTrustCheck:
    """Verify every work-tree file the criterion commands name.

    Runs after the config passes its own trust check and before any
    criterion is dispatched, so a PR that leaves the config untouched
    while rewriting a verifier script cannot reach execution.

    Never raises except :class:`ConfigError` (schema violation in a
    criterion); git failures become :data:`COMMAND_TRUST_GIT_ERROR`.
    """
    try:
        proc = _run_git(["rev-parse", "--show-toplevel"], _PROJECT_ROOT)
        if proc.returncode != 0:
            return CommandTrustCheck(
                COMMAND_TRUST_GIT_ERROR,
                [],
                [],
                [],
                [],
                f"project root {_PROJECT_ROOT} is not inside a git work "
                f"tree: {proc.stderr.decode(errors='replace').strip()}",
            )
        toplevel = Path(proc.stdout.decode(errors="replace").strip()).resolve()

        # Relative argv elements resolve against the cwd, and so does the
        # dispatch in _evaluate_criterion. If the cwd is outside the work
        # tree being verified, those two agree with each other but not
        # with this check's containment test, so a work-tree script would
        # be classified external and skipped. Refuse to reason about it.
        if not _is_within(Path.cwd().resolve(), toplevel):
            return CommandTrustCheck(
                COMMAND_TRUST_GIT_ERROR,
                [],
                [],
                [],
                [],
                f"cwd {Path.cwd()} is outside the git work tree {toplevel}; "
                f"relative command paths cannot be classified",
            )

        named, external, escaping, spellings = _collect_command_spellings(
            criteria,
            pr_number,
            toplevel,
        )
        # D10 (#6506): an external file in another work tree of this
        # repository is verified like an in-tree one; only a true install
        # keeps the #5112 install trust.
        external, same_repository = _partition_external_files(
            external,
            toplevel,
            trust_anchor_ref,
            spellings,
        )
        if same_repository.error:
            return CommandTrustCheck(
                COMMAND_TRUST_GIT_ERROR,
                same_repository.checked,
                same_repository.untrusted,
                external,
                same_repository.untracked,
                same_repository.error,
            )
        tree = _verify_tree_files(
            named,
            toplevel,
            toplevel,
            trust_anchor_ref,
            named_must_be_tracked=False,
        )
        # A probe failure leaves nothing checked; a compare failure keeps
        # the files it compared, so the report still lists them.
        if tree.error and not tree.checked:
            return CommandTrustCheck(COMMAND_TRUST_GIT_ERROR, [], [], external, [], tree.error)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return CommandTrustCheck(
            COMMAND_TRUST_GIT_ERROR,
            [],
            [],
            [],
            [],
            f"command trust verification failed: {exc}",
        )

    checked = [*tree.checked, *same_repository.checked]
    untrusted = [*escaping, *same_repository.untrusted, *tree.untrusted]
    untracked = [*tree.untracked, *same_repository.untracked]
    if tree.error:
        return CommandTrustCheck(
            COMMAND_TRUST_GIT_ERROR, checked, untrusted, external, untracked, tree.error
        )
    if untrusted:
        return CommandTrustCheck(
            COMMAND_TRUST_UNTRUSTED, checked, untrusted, external, untracked, ""
        )
    # The report lists every file compared, shadow binaries included.
    return CommandTrustCheck(COMMAND_TRUST_TRUSTED, checked, [], external, untracked, "")


def _enforce_command_trust(
    criteria: list[Any],
    pr_number: int,
    trust_anchor_ref: str,
    approved: bool,
) -> tuple[CommandTrustCheck, int | None]:
    """Gate dispatch on verifier-file trust; ``(check, exit_code_or_None)``.

    ``None`` means dispatch may proceed. Exit codes match
    :func:`_enforce_config_trust`: 2 for untrusted files, 3 when
    verification itself is impossible. ``approved`` is the same
    ``--approve-untrusted-config`` flag the config check honors (one
    approval model, not two) and, as there, it does not cover git-error.
    """
    trust = _verify_command_trust(criteria, pr_number, trust_anchor_ref)
    if trust.status == COMMAND_TRUST_TRUSTED:
        return trust, None

    if trust.status == COMMAND_TRUST_GIT_ERROR:
        print(
            f"HALT: completion-gate verifier files cannot be verified "
            f"against {trust_anchor_ref}; no criterion command was executed.",
            file=sys.stderr,
        )
        # Every COMMAND_TRUST_GIT_ERROR constructed above carries a
        # detail, so this needs no emptiness guard.
        print(_escape_terminal_controls(trust.detail), file=sys.stderr)
        print(
            "--approve-untrusted-config does not apply when verification "
            "is impossible: there is no trustworthy file listing to "
            "inspect. Fix the environment or fetch the trusted ref.",
            file=sys.stderr,
        )
        return trust, 3

    # Paths come from the PR-controlled config, so escape them before
    # printing (Trojan Source, CVE-2021-42574), same as the config diff.
    listing = "\n".join(
        f"  {_escape_terminal_controls(_one_line(path))}" for path in trust.untrusted_files
    )
    if not approved:
        print(
            f"HALT: completion-gate verifier files differ from "
            f"{trust_anchor_ref} or are absent there, or a verifier loads code "
            f"by a route the closure cannot resolve (an entry of the form "
            f"path:line: unresolvable dynamic load); no criterion command was "
            f"executed. Untrusted entries:\n{listing}",
            file=sys.stderr,
        )
        print(
            "If a human has inspected these files and approves executing "
            "them, re-run with --approve-untrusted-config.",
            file=sys.stderr,
        )
        return trust, 2

    print(
        f"WARNING: executing completion-gate verifier files that are not "
        f"trusted against {trust_anchor_ref} (--approve-untrusted-config "
        f"given). Untrusted entries:\n{listing}",
        file=sys.stderr,
    )
    return trust, None


def _evaluate_criterion(criterion: dict, pr_number: int) -> dict:
    """Run one criterion's command and evaluate its pass_when expression.

    Returns a dict with: name, passed (bool), reason (str), command (str),
    exit_code (int|None), parsed (bool), stdout (str), stderr (str).

    Raises :class:`ConfigError` on any schema violation; the caller
    (``main``) translates that to exit 2 per ADR-035. Once the schema
    check passes, the function never raises: command failures, malformed
    output, and broken pass_when expressions are all reported as a
    failed criterion (with ``fail_open`` honored where applicable).

    Failure semantics:
      * Command not found / timeout / non-zero exit -> dispatch error;
        ``passed = fail_open``.
      * Stdout is not a JSON object -> dispatch error;
        ``passed = fail_open``.
      * pass_when raises (DSL syntax error, bad literal, broken lambda)
        -> evaluator failure; ``passed = False`` regardless of
        ``fail_open``. A verifier that ran successfully but whose
        contract cannot be evaluated is a config bug, not a verifier
        outage; masking it with ``fail_open`` would let a typo silently
        green the gate.
    """
    name, cmd_template, pass_when, pass_when_python = _validate_criterion_schema(criterion)
    # Schema check above already proved this is a real bool (or absent);
    # no permissive truthiness coercion here.
    fail_open = criterion.get("fail_open", False)

    result: dict = {
        "name": name,
        "passed": False,
        "reason": "",
        "command": "",
        "exit_code": None,
        "parsed": False,
        "stdout_json": None,
        "stdout": "",
        "stderr": "",
    }

    argv = _format_command(cmd_template, pr_number)
    result["command"] = " ".join(argv)

    try:
        proc = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        result["reason"] = f"command failed to run: {exc}"
        result["passed"] = fail_open
        return result

    result["exit_code"] = proc.returncode
    result["stdout"] = proc.stdout
    result["stderr"] = proc.stderr

    if proc.returncode != 0:
        result["reason"] = (
            f"command exited non-zero ({proc.returncode}); "
            f"fail_open={fail_open}; stderr={proc.stderr.strip()[:200]!r}"
        )
        result["passed"] = fail_open
        return result

    parsed = _parse_stdout_json(proc.stdout)
    if parsed is None:
        result["reason"] = f"command stdout is not a JSON object; fail_open={fail_open}"
        result["passed"] = fail_open
        return result

    result["parsed"] = True
    result["stdout_json"] = parsed

    try:
        if pass_when_python:
            verdict = _eval_pass_when_python(parsed, pass_when_python)
        else:
            verdict = _eval_pass_when(parsed, pass_when)
    except Exception as exc:
        # A broken pass_when expression is a config bug, not a verifier
        # outage. fail_open does NOT apply: masking a typo with a
        # green gate would defeat the dispatcher's purpose.
        #
        # Catching ``Exception`` (broad) is intentional: a
        # ``pass_when_python`` lambda body can raise anything
        # (``ZeroDivisionError``, ``IndexError``, custom domain
        # exceptions). Per CodeRabbit review, the prior tight-list
        # catch (ValueError, KeyError, ...) let those leak through.
        # ``KeyboardInterrupt`` and ``SystemExit`` are NOT caught
        # because they inherit from ``BaseException``.
        result["reason"] = f"pass_when error (fails closed): {exc}"
        result["passed"] = False
        return result

    result["passed"] = verdict
    if not verdict:
        result["reason"] = f"pass_when evaluated false; stdout-json keys: {sorted(parsed.keys())}"
    return result


# ---------------------------------------------------------------------------
# Session refusal
# ---------------------------------------------------------------------------


# A session that refuses gh leaves gh-backed verifiers unable to answer, and that
# says nothing about the PR (issue #5232). The refusal is measured here rather
# than read from verifier output, because that output can carry text a PR
# author controls. These calls run the gh binary on PATH with fixed argv, so no
# PR value reaches them. gh fills the placeholders from the git remote.
#
# The two bodies carry different evidence (ADR-100, "Two different 403s"; the
# same split is in github_core/api.py, which this file cannot import without
# widening its trust closure). The REST body refuses the session, so it explains
# any verifier that could not answer. The GraphQL body refuses one query shape,
# so it explains only exit 2, the code assert_gh_authenticated uses for a
# refusal. An exit 3 beside it can still be a quota or a 5xx worth retrying.
# The GraphQL query text matches check_gh_auth so both see the same answer.
class _SessionProbe(NamedTuple):
    argv: tuple[str, ...]
    refusal: re.Pattern[str]
    explained_exits: frozenset[int]


_SESSION_REFUSAL_PROBES = (
    _SessionProbe(
        ("gh", "api", "repos/{owner}/{repo}"),
        re.compile(r"github access is not enabled for this session", re.IGNORECASE),
        frozenset({2, 3, 4}),
    ),
    _SessionProbe(
        ("gh", "api", "graphql", "-f", "query=query { viewer { login } }"),
        re.compile(r"graphql query is not enabled for this session", re.IGNORECASE),
        frozenset({2}),
    ),
)
_SESSION_REFUSAL_TIMEOUT_SECONDS = 10
# get_unresolved_review_threads.py reports an API failure at exit 0, so its
# api_error field stands in for an external error. fetched_pages_complete cannot
# do this job, because a PR can set it false with no API failure: a thread with
# over 100 comments in check_review_thread_resolution_shas.py, or the page cap in
# get_unresolved_review_threads.py. A real failure could then read unknown (ADR-120).
_API_ERROR_EXIT = 3
_VERDICT_EXIT_CODES = {"pass": 0, "fail": 1, "unknown": 3}
_UNKNOWN_VERDICT_NOTE = (
    "UNKNOWN: this session refuses GitHub, so the gate could not verify the "
    "criteria marked unknown. Retrying cannot help. Check each one by hand "
    "through the GitHub MCP operations, per the github skill's "
    "transport-routing.md."
)


def _refusal_explained_exits() -> frozenset[int]:
    """Return the verifier exit codes a measured refusal explains.

    Empty when no probe observed a refusal. A probe that cannot run, or that
    fails for any other reason, is no evidence, so the caller keeps the failed
    verdict.
    """
    for probe in _SESSION_REFUSAL_PROBES:
        try:
            proc = subprocess.run(
                list(probe.argv),
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=_SESSION_REFUSAL_TIMEOUT_SECONDS,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            print(f"Session refusal probe inconclusive: {exc}", file=sys.stderr)
            continue
        if proc.returncode != 0 and probe.refusal.search(f"{proc.stdout}\n{proc.stderr}"):
            return probe.explained_exits
    return frozenset()


def _unanswered_exit(row: dict[str, Any]) -> int:
    """Return the exit code that says a failed row got no answer, or 0 if it did."""
    exit_code = row["exit_code"] or 0
    if exit_code > 1:
        return exit_code
    payload = row["stdout_json"]
    if exit_code == 0 and payload and payload.get("api_error") is True:
        return _API_ERROR_EXIT
    return 0


def _settle_verdict(rows: list[dict[str, Any]]) -> str:
    """Set each row's ``status`` and return ``pass``, ``fail``, or ``unknown``.

    Only a row whose verifier ran and got no answer can become unknown: an exit
    above 1, or ``api_error``. Exit 1 is an answer under ADR-035
    (``test_pr_merge_ready.py`` uses it for a PR that is not ready), so it stays
    failed, as does any other row that failed ``pass_when``.
    An unknown row keeps ``passed`` false: it is never a pass, and a definite
    failure elsewhere outranks it.
    """
    for row in rows:
        row["status"] = "passed" if row["passed"] else "failed"
    unanswered = [row for row in rows if not row["passed"] and _unanswered_exit(row)]
    explained = _refusal_explained_exits() if unanswered else frozenset()
    for row in unanswered:
        if _unanswered_exit(row) in explained:
            row["status"] = "unknown"
            row["reason"] = f"session refuses GitHub, criterion not verified; {row['reason']}"
    statuses = {row["status"] for row in rows}
    if "failed" in statuses:
        return "fail"
    return "unknown" if "unknown" in statuses else "pass"


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


def _print_table(rows: list[dict]) -> None:
    """Print a per-criterion result table to stdout.

    For failing rows, also prints the verifier's command and a short
    excerpt of stdout/stderr so the operator can triage without re-running
    the verifier separately. Per CodeRabbit review feedback: an operator
    reading the table should see the same evidence the JSON consumer sees.
    """
    print()
    print("Completion Gate Results")
    print("=" * 60)
    print(f"{'PASS':<6} {'CRITERION':<48}")
    print("-" * 60)
    for row in rows:
        marker = "PASS" if row["passed"] else "FAIL"
        if row["status"] == "unknown":
            marker = "UNKN"
        print(f"{marker:<6} {row['name']:<48}")
        if not row["passed"]:
            if row.get("reason"):
                print(f"       reason: {row['reason']}")
            if row.get("command"):
                print(f"       command: {row['command']}")
            stdout_excerpt = (row.get("stdout") or "").strip()
            if stdout_excerpt:
                excerpt = stdout_excerpt.splitlines()[0][:200]
                print(f"       stdout: {excerpt}")
            stderr_excerpt = (row.get("stderr") or "").strip()
            if stderr_excerpt:
                excerpt = stderr_excerpt.splitlines()[0][:200]
                print(f"       stderr: {excerpt}")
    print("-" * 60)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the /pr-review completion gate.",
    )
    parser.add_argument(
        "--config",
        default=str(_DEFAULT_CONFIG_PATH),
        help="Path to pr-review-config.yaml",
    )
    parser.add_argument(
        "--pull-request",
        type=int,
        required=True,
        help="Pull request number",
    )
    parser.add_argument(
        "--output-format",
        choices=["json", "human", "auto"],
        default="auto",
        help=(
            "Output format. 'json' emits a single JSON object. 'human' and 'auto' "
            "print the human table (default: auto)"
        ),
    )
    parser.add_argument(
        "--json",
        dest="output_format",
        action="store_const",
        const="json",
        default="auto",
        help="Same as --output-format json",
    )
    parser.add_argument(
        "--evidence-path",
        default="",
        help="Write the completion gate JSON evidence to this repo-local path",
    )
    parser.add_argument(
        "--trusted-ref",
        # The flag and the JSON evidence key stay "trusted-ref"; only the
        # Python attribute is spelled differently. CodeQL's
        # py/clear-text-logging-sensitive-data treats any identifier
        # matching /trusted/ as a secret (its maybeSecret() heuristic
        # reads "trusted data" as a credential), so args.trusted_ref
        # flowing into the halt messages raised HIGH cleartext-logging
        # alerts on a value that is a git revision name, validated
        # against _TRUSTED_REF_RE and required to resolve to a
        # remote-tracking ref. "trust anchor" is also the accurate term
        # for what this ref is.
        dest="trust_anchor_ref",
        default="origin/main",
        help=(
            "Git ref holding the trusted copies; the working-tree config and "
            "every work-tree file its commands name must be byte-identical "
            "to it before any criterion runs"
        ),
    )
    parser.add_argument(
        "--verify-config-only",
        action="store_true",
        help=(
            "Verify the config and the files its scripts-map commands name "
            "against the trusted ref, then exit without running any "
            "criterion. This is what a workflow calls BEFORE dispatching its "
            "first command-map entry, so a PR-rewritten command never reaches "
            "execution. Exit 0 trusted, 2 untrusted, 3 verification "
            "impossible"
        ),
    )
    parser.add_argument(
        "--harness",
        default="",
        help=(
            "Requires --verify-config-only (exit 2 otherwise): the "
            "scripts-map key of the harness that is running (claude_code or "
            "copilot). Unverifiable tokens "
            "from that map are listed in blocking_unverifiable_command_tokens; "
            "tokens from other maps are reported but do not block. Omitted, "
            "every unverifiable token blocks. A name with no scripts map "
            "exits 2"
        ),
    )
    parser.add_argument(
        "--approve-untrusted-config",
        action="store_true",
        help=(
            "Proceed although the config, or a verifier file its commands "
            "name, diverges from or is absent at the trusted ref. Pass ONLY "
            "after a human has inspected the surfaced diff and file list and "
            "explicitly approved them. Does NOT apply when "
            "verification itself is impossible (git-error exits 3 "
            "regardless): with nothing to inspect there is nothing a human "
            "could have approved"
        ),
    )
    return parser


def _assert_cwd_inside_project_root() -> None:
    cwd = Path.cwd().resolve()
    try:
        cwd.relative_to(_PROJECT_ROOT)
    except ValueError as exc:
        raise ConfigError(
            f"cwd {cwd} is outside resolved project root {_PROJECT_ROOT}",
        ) from exc


def _write_evidence(path_arg: str, payload: dict[str, Any]) -> None:
    _assert_cwd_inside_project_root()
    path = validate_safe_path(path_arg, _PROJECT_ROOT)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _try_write_evidence(path_arg: str, payload: dict[str, Any]) -> bool:
    if not path_arg:
        return True
    try:
        _write_evidence(path_arg, payload)
    except (ConfigError, FileNotFoundError, ValueError, OSError) as exc:
        print(f"Failed to write completion gate evidence: {exc}", file=sys.stderr)
        return False
    return True


def _symlinked_config_component(config_arg: str) -> Path | None:
    """First symlinked component of the config path under the project
    root, or ``None`` when the path has no PR-controlled symlink.

    ``validate_safe_path`` RESOLVES symlinks before its containment
    check, so a PR-committed symlink at ``pr-review-config.yaml`` (or a
    symlinked parent directory) passes containment while redirecting
    every later read to its target. The trust check then verifies the
    TARGET's path, and a local-only target such as an untracked
    ``.env`` or ``.git/config`` is absent from the trusted ref, so the
    missing-base halt would print the target file in full as the
    approval diff (CWE-59 link following; CWE-200 exposure). Only
    components at or below the project root are checked: those are the
    ones PR content can create, while a symlink above the root (for
    example a symlinked home directory) is the operator's own
    environment and must not false-halt the gate.
    """
    candidate = Path(config_arg)
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    return _first_symlinked_component(candidate, _PROJECT_ROOT)


def _resolve_or_none(path: Path) -> Path | None:
    """``path.resolve()``, or ``None`` when it cannot be resolved.

    Exists to normalize ONE portability trap into a single place.
    ``Path.resolve()`` does not raise a single exception family across the
    versions this ships to: on a symlink loop, CPython 3.10, 3.11 and 3.12
    raise ``RuntimeError("Symlink loop from ...")`` from ``pathlib``, while
    3.14 returns the unresolved path without raising. ``RuntimeError`` is
    not an ``OSError``, so an ``except OSError`` guard lets the loop escape
    as an unhandled traceback on exactly the interpreters the repo's
    hook-portability floor targets (the ``build`` skill's
    ``references/rule-python.md``: skill scripts run under the host's
    ambient interpreter, floor 3.10).

    Measured rather than assumed: grep of ``pathlib.py`` in the 3.10, 3.11
    and 3.12 stdlibs shows the raise; 3.14 returned the path for the same
    two-link loop. Found by Copilot review on PR #5329, which is a
    reminder that "it did not raise locally" says nothing about the
    versions a plugin is installed onto.

    Callers decide what ``None`` means. None of them may treat it as
    success: an unresolvable path cannot be shown to lie inside or outside
    any boundary.
    """
    try:
        return path.resolve()
    except (OSError, RuntimeError):
        return None


def _consumer_work_tree() -> Path:
    """The consumer's git work-tree root, or :exc:`WorkTreeUnavailableError`.

    This, and NOT ``_PROJECT_ROOT``, is the boundary install trust must be
    disjoint from. ``_resolve_project_root`` exists to locate the repo's
    ``scripts/`` package and falls back to the nearest ancestor of the cwd
    holding ``.claude`` OR ``.git``. That heuristic is fine for finding
    imports and is unsafe as a trust boundary, because **PR content can
    create a `.claude` directory** and thereby move it.

    The attack it enables (Copilot review, PR #5329): the host starts in
    ``repo/subdir``; the PR adds ``repo/subdir/.claude``; ``_PROJECT_ROOT``
    becomes ``repo/subdir``; a declared root of ``repo/.claude`` is then
    neither above nor below it, so a disjointness test anchored on
    ``_PROJECT_ROOT`` passes and a wholly PR-controlled config becomes
    install-trusted, skipping byte-identity verification (CWE-829).
    Reproduced end to end before this fix.

    ``git rev-parse --show-toplevel`` cannot be moved this way: it reports
    the real work tree, which is exactly the set of files the checked-out
    PR controls.

    Raises :exc:`WorkTreeUnavailableError` rather than returning a sentinel when
    git is absent, times out, errors, or reports no work tree for the cwd.
    That is an exit-3 ``git-error`` condition under this module's contract,
    not an exit-2 config problem: the failure is external, the config path
    may be perfectly well-formed, and it is the same "verification is
    impossible" state that :data:`TRUST_GIT_ERROR` already covers and
    deliberately makes non-overridable.

    An earlier revision returned ``None`` here and let the caller fall
    through to work-tree containment. It still failed closed, but it exited
    2 printing "Refusing to load config from unsafe path", which names the
    wrong cause: the path was not the problem, the unestablishable work tree
    was. Found by Copilot review on PR #5329.

    ``subprocess.TimeoutExpired`` is caught explicitly because it is NOT an
    ``OSError`` (its MRO is TimeoutExpired -> SubprocessError -> Exception),
    so an ``except OSError`` alone lets a 30-second git hang escape as an
    unhandled traceback. The two other guarded ``_run_git`` callers in this
    module already catch the pair; this one did not, which was the defect.
    """
    try:
        proc = _run_git(["rev-parse", "--show-toplevel"], Path.cwd())
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise WorkTreeUnavailableError(f"could not run git: {exc}") from exc
    if proc.returncode != 0:
        raise WorkTreeUnavailableError(
            f"git reported no work tree for {Path.cwd()}: "
            f"{proc.stderr.decode(errors='replace').strip()}",
        )
    toplevel = proc.stdout.decode(errors="replace").strip()
    if not toplevel:
        raise WorkTreeUnavailableError(
            f"git reported an empty work-tree root for {Path.cwd()}",
        )
    resolved = _resolve_or_none(Path(toplevel))
    if resolved is None:
        raise WorkTreeUnavailableError(
            f"work-tree root {toplevel!r} does not resolve",
        )
    return resolved


def _absolute_config_candidate(config_arg: str) -> Path:
    """``--config`` as an absolute path, resolved against the cwd once.

    One helper so every consumer of ``--config`` agrees on which file the
    argument names. ``validate_safe_path`` builds its result as
    ``(resolved_base / path).resolve()``, so a RELATIVE ``--config``
    resolves against whatever base it is handed. Passing a different base
    would therefore silently name a different file than the one an
    earlier check approved, which is the authorized-path-is-not-the-read-
    path shape this gate exists to prevent (see ``_verify_config_trust``
    on verifying the bytes that are executed).

    The cwd is the right anchor because it is what ``_symlinked_config_
    component`` already uses and what ``subprocess.run`` in
    :func:`_evaluate_criterion` inherits.
    """
    candidate = Path(config_arg)
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    return candidate


class InstallTrust(NamedTuple):
    """A config admitted by its ORIGIN, with everything that decision used.

    Three fields, each carried rather than recomputed, because recomputing
    any of them reopens a hole:

    ``config_path`` is the resolved path :func:`_install_trusted_root`
    actually approved. Resolving ``--config`` a second time to read it is a
    TOCTOU window (CWE-367): a repo-controlled symlink swapped between the
    two calls resolves inside the root for the decision and outside it for
    the read, while ``root`` stays non-null and byte verification stays
    skipped. Found by Copilot review on PR #5329.

    ``work_tree`` is the boundary the decision was made against. It is also
    the repository the trust anchor must be validated in, and validating it
    somewhere else would answer a different question.
    """

    root: Path
    config_path: Path
    work_tree: Path


def _host_declared_roots() -> Iterator[Path]:
    """Existing directories named by the host's plugin-root variables.

    Named to avoid the substring ``_plugin_root``. That is not cosmetic:
    ``TestBootstrapSourceCode`` in ``tests/skills/github/test_bootstrap_fallback.py``
    selects "bootstrap scripts" with ``"_plugin_root" in f.read_text()`` and then
    requires each one to carry the literal
    ``os.path.isdir(os.path.join(_plugin_root, "lib", "github_core"))``.
    This module reads those variables to decide config TRUST and never puts a
    plugin root on ``sys.path`` (the only ``sys.path`` insert here is
    ``_PROJECT_ROOT``), so it has no ``_plugin_root`` variable and that literal
    would be dead code. An earlier name matched the fragment by accident and
    failed the guard. Do not reintroduce the fragment.

    Yields in ``_PLUGIN_ROOT_ENV_VARS`` order, so a host that exports both
    resolves through the Copilot variable first, and skips a variable that
    is unset, empty, whitespace, unresolvable, or not a directory. Declaring
    a root is necessary for install trust and nowhere near sufficient:
    :func:`_install_trusted_root` applies the boundary conditions.
    """
    for env_var in _PLUGIN_ROOT_ENV_VARS:
        raw = os.environ.get(env_var, "").strip()
        if not raw:
            continue
        root = _resolve_or_none(Path(raw))
        if root is not None and root.is_dir():
            yield root


def _in_same_repository_tree(root: Path, work_tree: Path) -> bool:
    """True when ``root`` lies in a work tree of the repository ``work_tree`` holds.

    Raises :exc:`WorkTreeUnavailableError` when git cannot decide, so the
    caller exits 3 rather than granting trust. A root with no ``.git``
    entry at or above it is a true install and costs no git call.
    """
    # The parents of root/.git start at root itself.
    found, error = _inside_git_work_tree(root / ".git")
    if error:
        raise WorkTreeUnavailableError(error)
    if not found:
        return False
    # A git that cannot start or hangs is "cannot decide": exit 3, never
    # a traceback at exit 1 and never trust.
    try:
        ours, error = _repository_identity(work_tree)
        if ours is None:
            raise WorkTreeUnavailableError(error)
        same, error = _same_repository_root(root, ours)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise WorkTreeUnavailableError(f"git probe for {root} failed: {exc}") from exc
    if error:
        raise WorkTreeUnavailableError(error)
    return same is not None


def _install_trusted_root(config_arg: str) -> InstallTrust | None:
    """The host-declared plugin root that install-trusts ``config_arg``.

    Returns the resolved root when every condition below holds, else
    ``None`` (the caller then applies the normal work-tree containment
    and trusted-ref verification unchanged).

    Issue #5112: ``resolve_pr_review_config()`` in
    ``.claude/skills/pr/references/pr-review.md`` offers plugin roots as config
    sources, but containment refused any ``--config`` outside
    ``_PROJECT_ROOT``, so an installed ``/pr-review`` whose config
    resolved to the bundled copy could not dispatch at all. Option 1 of
    that issue admits the bundled copy as a second trusted ORIGIN.

    Why an origin can carry trust here: the operator installed the
    plugin, and PR content cannot write into the install directory
    through the consumer repository. That is the same reasoning
    :func:`_classify_argv_token` already applies under ``_ARGV_EXTERNAL``
    to an installed-plugin script an argv names, so this widens the
    config boundary to match a boundary the gate already draws, rather
    than inventing a new trust class.

    Conditions, each load-bearing:

    1. ``COPILOT_PLUGIN_ROOT`` or ``CLAUDE_PLUGIN_ROOT`` is set and
       non-empty. An unset environment changes nothing.
       (Applied by :func:`_host_declared_roots`.)
    2. The root resolves to an existing directory.
       (Applied by :func:`_host_declared_roots`.)
    3. The resolved root is **disjoint** from BOTH the consumer's git
       work tree (:func:`_consumer_work_tree`) and ``_PROJECT_ROOT``,
       where disjoint means neither path is at or under the other
       (:func:`_are_disjoint`). All four containments are load-bearing
       and each direction failed once:

       * root under either boundary: withholds install trust from the
         in-repo fallback the same command offers, which the checked-out
         PR writes and which must keep the full byte-identity check.
       * either boundary under root: a declared root of ``$HOME`` with
         the project at ``$HOME/repo`` is not *below* the project, so a
         one-way test admitted it while it contained every PR-controlled
         file in the repo (CWE-829).

       The work tree is checked FIRST and is the authoritative boundary,
       because ``_PROJECT_ROOT`` is attacker-influenceable:
       :func:`_resolve_project_root` stops at the nearest ancestor
       holding a plugin directory, so a PR that adds one in a
       subdirectory relocates it and makes a wholly PR-controlled root
       look disjoint. ``git rev-parse --show-toplevel`` cannot be moved
       that way. ``_PROJECT_ROOT`` is still checked as well, because in
       the installed case it can resolve somewhere the work tree does
       not cover.

       Both bypasses were found by Copilot review on PR #5329, in
       consecutive rounds, the second defeating the fix for the first.
    4. The **resolved** config is inside the resolved root. Resolution
       happens before containment, so a symlink planted in the install
       directory that points back into the checked-out PR tree lands
       outside the root and is refused (CWE-59). Only a link whose
       target is also install-controlled survives.

    Not widened by this function: the command boundary.
    :func:`_enforce_command_trust` still verifies every work-tree file
    the criteria name, so an install-trusted config cannot execute a
    PR-rewritten verifier script.

    Residual, recorded rather than claimed closed: an actor who can
    already edit the workflow that invokes this gate can both set these
    variables and write the directory they name. That actor can run
    arbitrary commands in the same workflow, so this is a strictly
    smaller capability than they already hold, and it is not a boundary
    this gate can close.
    """
    project_root = _resolve_or_none(_PROJECT_ROOT)
    if project_root is None:
        # Fail closed. Condition 3 compares against this tree, and a
        # boundary that cannot be resolved cannot be compared against.
        return None
    candidate = _absolute_config_candidate(config_arg)
    # Resolved lazily, on first use, and at most once. Only a DECLARED root
    # can install-trust anything, so a run with neither variable set (the
    # overwhelmingly common case, and every caller that predates issue
    # #5112) must not pay a subprocess call or perturb a test's git mocks.
    # A failed probe raises WorkTreeUnavailableError out of this function rather
    # than degrading to "no install trust"; see that class for why exit 3.
    # Since the probe now returns a Path or raises, "still None" means
    # "not yet resolved", so no separate resolved-flag is needed and the
    # type narrows without an assert.
    work_tree: Path | None = None

    for root in _host_declared_roots():
        # Condition 3a: the root must be the plugin that ships THIS file.
        # A host variable names a plugin root; it does not promise the root
        # is ours. See _DISPATCHER_PATH for the reproduction and for this
        # repository's own record that the variable can name a foreign
        # context-mode plugin.
        if not _is_within(_DISPATCHER_PATH, root):
            continue
        # Condition 3b: the declared root and the project tree must be
        # DISJOINT, checked in BOTH directions.
        #
        # Testing only "root is not below the project" leaves the
        # ancestor direction open, and that direction is the whole
        # bypass: with the project at $HOME/repo and
        # CLAUDE_PLUGIN_ROOT=$HOME, the root is not below the project
        # (so a one-way test passes it) while every PR-controlled file
        # in the repo IS inside the root, so condition 4 passes too. A
        # config the checked-out PR wrote would then be install-trusted
        # and skip byte-identity verification entirely (CWE-829).
        # Reproduced on this branch before the fix: declared root
        # /home/user install-trusted
        # the repository's own config, then at
        # .claude/commands/pr-review-config.yaml.
        # Found by Copilot review on PR #5329.
        if work_tree is None:
            work_tree = _consumer_work_tree()
        # Disjoint from the real work tree FIRST: that is the authoritative
        # extent of PR-controlled content and the only one PR content
        # cannot relocate. _PROJECT_ROOT is then checked as well, because
        # in the installed case it may resolve somewhere the work-tree
        # check does not cover, and a root overlapping either is refused.
        if not _are_disjoint(root, work_tree):
            continue
        if not _are_disjoint(root, project_root):
            continue
        # D10 (#6506): a root inside another work tree of THIS repository
        # is not an install. A PR branch can be checked out there, so its
        # config gets no install trust and falls to the containment check,
        # which refuses it. A git failure here is exit 3, not trust.
        if _in_same_repository_tree(root, work_tree):
            print(
                f"NOTE: plugin root {_escape_terminal_controls(str(root))} is a work "
                "tree of this repository (D10); its config gets no install trust.",
                file=sys.stderr,
            )
            continue
        resolved_config = _resolve_or_none(candidate)
        if resolved_config is None:
            return None
        # Condition 4: resolution already followed any symlink, so a
        # link out of the install directory fails this containment.
        # resolved_config is RETURNED, not recomputed by the caller: it is
        # the exact path this containment approved (CWE-367).
        if _is_within(resolved_config, root):
            return InstallTrust(root, resolved_config, work_tree)
    return None


class ResolvedConfig(NamedTuple):
    """Outcome of resolving ``--config``.

    ``exit_code`` is set if and only if resolution FAILED, and it carries
    the code the process must exit with. Callers branch on it rather than
    on ``path is None``, because the two failure kinds exit differently:
    2 for a config problem (containment, symlink, unreadable) and 3 for an
    external one (:exc:`WorkTreeUnavailableError`). The earlier 3-tuple form
    could express only one of those, which is how a git-probe failure came
    to be reported as an unsafe path (Copilot review, PR #5329).
    """

    path: Path | None
    raw: bytes | None
    install: InstallTrust | None
    exit_code: int | None


def _resolve_and_read_config(config_arg: str) -> ResolvedConfig:
    """Validate the config path and read it exactly once.

    On success returns the path, the single read of its bytes, and the
    install-trusted root or ``None``, with ``exit_code`` unset. That one
    read is what gets trust-verified AND parsed, so there is no window for
    the file to change between the two (CWE-367).

    On failure prints to stderr and sets ``exit_code``: **2** when the path
    is unsafe (CWE-22 containment), reaches through a repo-local symlink
    (CWE-59), or is unreadable; **3** when the consumer's git work tree
    could not be established, which is external rather than a config fault.

    ``install_root`` is resolved HERE, once, and threaded to
    :func:`_enforce_config_trust` rather than recomputed there, so the root
    that decided containment is provably the root that decides trust.
    Recomputing invites the two to disagree if the environment changes
    between the calls.
    """
    try:
        install = _install_trusted_root(config_arg)
    except WorkTreeUnavailableError as exc:
        # Exit 3, never 2: see WorkTreeUnavailableError. Not overridable by
        # --approve-untrusted-config, matching TRUST_GIT_ERROR, because
        # there is no inspectable artifact for an approval to be based on.
        print(
            f"Refusing to evaluate install trust: {exc}. A plugin root is "
            f"declared, so the consumer work tree must be known to decide "
            f"whether that root lies outside it.",
            file=sys.stderr,
        )
        return ResolvedConfig(None, None, None, 3)

    if install is not None:
        # Do NOT route this through validate_safe_path with the install root
        # as the base. That helper builds its result as
        # (resolved_base / path).resolve(), which would make the
        # environment-declared root a component of the path READ rather
        # than only the boundary it is CHECKED against, and for a
        # relative --config would name a different file than the one
        # _install_trusted_root just approved. Containment against the
        # root is already established, on this exact resolved path, by
        # that function's condition 4, so reuse it.
        #
        # Keeping the root deny-only is also what stops an environment
        # variable from participating in constructing a path whose
        # contents become a criterion's argv.
        #
        # The symlink probe is skipped here rather than run: it is
        # bounded to the project root by _first_symlinked_component
        # ("if not _is_within(probe, root): continue"), so for an
        # out-of-tree config it inspects nothing and returns None. The
        # CWE-59 hazard it guards is a PR-CREATED link, and condition 4
        # already refuses any link that escapes the install root.
        #
        # Reused, never re-resolved. Calling .resolve() again here would
        # be a second resolution of the same argument, and a repo-controlled
        # symlink swapped between the two lands inside the root for the
        # DECISION and outside it for the READ, with verification still
        # skipped (CWE-367, Copilot review on PR #5329).
        config_path = install.config_path
    else:
        symlink = _symlinked_config_component(config_arg)
        if symlink is not None:
            print(
                f"Refusing config path with symlinked component {symlink}: "
                f"a repo-local symlink would redirect trust verification to "
                f"its target and surface that file in the approval diff.",
                file=sys.stderr,
            )
            return ResolvedConfig(None, None, None, 2)
        try:
            config_path = validate_safe_path(config_arg, _PROJECT_ROOT)
        except (FileNotFoundError, ValueError, RuntimeError) as exc:
            # RuntimeError joins the pair because validate_safe_path calls
            # (resolved_base / path).resolve() unguarded, and resolve()
            # raises RuntimeError on a symlink loop under CPython 3.10 to
            # 3.12 (see _resolve_or_none). Caught HERE rather than in that
            # shared helper, which many other scripts call and which is out
            # of scope for this change; that broader fix is flagged on the
            # PR instead. Exit 2: a loop in --config is a bad config path,
            # the same class as the containment failures beside it.
            print(
                f"Refusing to load config from unsafe path {config_arg!r}: {exc}",
                file=sys.stderr,
            )
            return ResolvedConfig(None, None, None, 2)
    try:
        return ResolvedConfig(
            config_path,
            _read_config_bytes(config_path),
            install,
            None,
        )
    except ConfigError as exc:
        print(f"Failed to load config {config_path}: {exc}", file=sys.stderr)
        return ResolvedConfig(None, None, None, 2)


def _scripts_map_criteria(config: dict[str, Any]) -> list[Any]:
    """Render every ``scripts.<harness>`` entry as a synthetic criterion.

    Step 0 dispatches from the ``scripts`` map, not from
    ``completion_criteria``, so the #5072 and #5099 machinery covered the
    wrong half of the config for the first command a workflow runs
    (issue #5520). Rather than write a second verifier, this reshapes the
    map into the criterion dicts :func:`_verify_command_trust` already
    understands, so both halves are checked by one implementation and a
    fix to that implementation reaches both.

    Every harness map is included, not just the caller's. Which map a
    consumer selects is decided in prose the gate cannot read, and a
    verdict that depended on guessing it would be trusted for the wrong
    set. Verifying the union costs a few extra path comparisons.

    A non-mapping ``scripts``, or a non-mapping harness entry, yields
    nothing rather than raising: those are config-shape problems the
    schema validator owns, and failing closed here would refuse to
    verify a config whose only fault is an unrelated typo.
    """
    return [criterion for _, criterion in _scripts_map_entries(config)]


def _scripts_map_entries(config: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Pair each synthetic scripts-map criterion with its harness key.

    :func:`_scripts_map_criteria` drops the pairing for the trust check,
    which verifies the union. The unverifiable-token report keeps it, so
    a token can be attributed to the harness map that names it.
    """
    scripts = config.get("scripts")
    if not isinstance(scripts, dict):
        return []
    entries: list[tuple[str, dict[str, Any]]] = []
    for harness, commands in sorted(scripts.items()):
        if not isinstance(commands, dict):
            continue
        for key, command in sorted(commands.items()):
            if not isinstance(command, str) or not command.strip():
                continue
            entries.append(
                (
                    str(harness),
                    {
                        "name": f"scripts.{harness}.{key}",
                        "verification": "command",
                        "command": command,
                        "pass_when": "true",
                    },
                ),
            )
    return entries


def _launcher_target_verified(
    token: str,
    command_trust: CommandTrustCheck,
    toplevel: Path,
) -> bool:
    """True when the trust check compared ``token``'s file and it matched.

    The file must be a tracked work-tree file the check compared and did
    not flag, or an external file. An external file in another work tree
    of this repository (D10) must likewise be compared and unflagged; one
    under a true install must be recorded as skipped, which is how a
    plain token naming it is treated (#5112). A missing, untracked, or
    escaping path is not verified, so the launcher that names it stays
    unverifiable.
    """
    kind, value = _classify_argv_token(token, toplevel)
    if kind == _ARGV_EXTERNAL and value in command_trust.skipped_external_files:
        return True
    if kind in (_ARGV_VERIFY, _ARGV_EXTERNAL):
        return value in command_trust.checked_files and value not in command_trust.untrusted_files
    return False


def _launcher_verifier(command_trust: CommandTrustCheck) -> Callable[[str], bool] | None:
    """Bind :func:`_launcher_target_verified` to this work tree, or ``None``.

    ``None`` when the work tree cannot be located, so every launcher
    stays unverifiable rather than being judged against a guessed root.
    A NOTE on stderr names the cause, so an operator can tell this apart
    from a launcher that is not canonical or a target that is untracked.
    """
    try:
        proc = _run_git(["rev-parse", "--show-toplevel"], _PROJECT_ROOT)
    except (OSError, subprocess.TimeoutExpired) as exc:
        _note_launcher_verification_unavailable(str(exc))
        return None
    if proc.returncode != 0:
        _note_launcher_verification_unavailable(
            f"git rev-parse --show-toplevel exited {proc.returncode}",
        )
        return None
    toplevel = Path(proc.stdout.decode(errors="replace").strip()).resolve()
    return lambda token: _launcher_target_verified(token, command_trust, toplevel)


def _note_launcher_verification_unavailable(cause: str) -> None:
    """Tell the operator why every Copilot launcher payload stays blocking."""
    print(
        "NOTE: launcher verification unavailable: "
        f"{_escape_terminal_controls(cause)}; every Copilot payload stays blocking.",
        file=sys.stderr,
    )


def _unverifiable_by_harness(
    config: dict[str, Any],
    pr_number: int,
    verified: Callable[[str], bool] | None = None,
) -> list[tuple[str, str]]:
    """Return ``(harness, token)`` for every token no file comparison covers.

    A token named by two harness maps appears once per map, so the
    active harness sees it as blocking even when another map names it
    first. A command line that cannot be split is a config-shape fault
    the schema validator owns; it executes nothing here, so its
    criterion name is recorded as unverifiable rather than halting.

    ``verified`` answers whether the trust check compared the file a
    canonical Copilot launcher names (:func:`_launcher_target_verified`).
    Only then is that launcher's payload token dropped. With no
    ``verified`` callable every payload stays unverifiable (fail closed).
    """
    found: list[tuple[str, str]] = []
    for harness, criterion in _scripts_map_entries(config):
        try:
            argv = _format_command(criterion["command"], pr_number)
        except ValueError:
            pair = (harness, criterion["name"])
            if pair not in found:
                found.append(pair)
            continue
        launched = _launcher_script_token(criterion["command"])
        words = len(_LAUNCHER_PREFIX_ARGV)
        if (
            launched is not None
            and verified is not None
            and tuple(argv[:words]) == _LAUNCHER_PREFIX_ARGV
            and verified(launched)
        ):
            # The payload is the element right after the prefix words. The
            # tail was checked free of `$`, so nothing else is dropped. A
            # prefix that splits differently keeps the payload (fail closed).
            argv = [*argv[:words], *argv[words + 1 :]]
        # _format_command already expanded the plugin-root form, so a
        # token it resolved is not reported as unresolvable.
        for token in _unverifiable_argv(argv):
            pair = (harness, token)
            if pair not in found:
                found.append(pair)
    return found


def _blocking_tokens(
    found: list[tuple[str, str]],
    harness: str,
) -> list[str]:
    """Select the unverifiable tokens that stop the active harness.

    Only the running harness dispatches its own map, so only its tokens
    reach shell evaluation in this run. With no harness named, the
    caller could be running any map, so every token blocks (fail
    closed). An unknown harness name is rejected before this is called.
    """
    blocking: list[str] = []
    for owner, token in found:
        if harness and owner != harness:
            continue
        if token not in blocking:
            blocking.append(token)
    return blocking


def _report_verify_only(
    trust_status: str,
    command_trust: CommandTrustCheck,
    trust_anchor_ref: str,
    as_json: bool,
    unverifiable: list[str],
    harness: str,
    blocking: list[str],
) -> None:
    """Print the verify-only verdict. Called only on the trusted path.

    ``blocking`` is the subset of ``unverifiable`` that stops the active
    harness (:func:`_blocking_tokens`). With no harness named it is every
    unverifiable token, which is the fail closed reading.

    ``unverifiable`` is stated, never omitted. The config comparison
    already covers every command STRING, so a token whose target cannot
    be resolved statically is a gap in the file-level defense in depth
    rather than in the boundary itself. Saying so is the difference
    between a verdict a reader can size and one that implies coverage it
    does not have.
    """
    if as_json:
        print(
            json.dumps(
                {
                    "verified": True,
                    "config_trust": trust_status,
                    "command_trust": command_trust.status,
                    "trusted_ref": trust_anchor_ref,
                    "checked_files": command_trust.checked_files,
                    "active_harness": harness or None,
                    "unverifiable_command_tokens": unverifiable,
                    "blocking_unverifiable_command_tokens": blocking,
                    "skipped_external_files": (command_trust.skipped_external_files),
                    "skipped_untracked_files": (command_trust.skipped_untracked_files),
                },
                indent=2,
            ),
        )
    else:
        print(
            f"Config and scripts-map commands verified against "
            f"{trust_anchor_ref}: config {trust_status}, commands "
            f"{command_trust.status}, {len(command_trust.checked_files)} "
            f"file(s) compared.",
        )
    if unverifiable:
        listing = _escape_terminal_controls(
            "\n".join(f"  {token}" for token in unverifiable),
        )
        print(
            f"NOTE: {len(unverifiable)} command token(s) reach their target "
            f"through shell or PowerShell evaluation, so no file comparison "
            f"was possible for them. Their command strings are covered by "
            f"the config comparison above; the files they name are "
            f"not:\n{listing}",
            file=sys.stderr,
        )
        scope = f"harness {harness!r}" if harness else "any harness (none named)"
        print(
            f"NOTE: {len(blocking)} of them block {_escape_terminal_controls(scope)}.",
            file=sys.stderr,
        )


def _extract_criteria(config: dict[str, Any]) -> list[Any] | None:
    """Return the completion_criteria list, or None (with stderr) if invalid.

    Rejects anything other than a non-empty list. The previous inline
    ``if not criteria`` accepted a dict that is non-empty, which would
    silently iterate the dict's keys (CodeRabbit review feedback).
    """
    criteria = config.get("completion_criteria")
    if not isinstance(criteria, list):
        print(
            f"completion_criteria must be a list, got {type(criteria).__name__}",
            file=sys.stderr,
        )
        return None
    if not criteria:
        print("No completion_criteria in config", file=sys.stderr)
        return None
    return criteria


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.pull_request <= 0:
        print("Pull request number must be positive.", file=sys.stderr)
        return 2

    if args.harness.strip() and not args.verify_config_only:
        # --harness scopes only the verify-only stop list. Accepting it
        # elsewhere would let a caller believe it narrowed a full run.
        print("--harness requires --verify-config-only.", file=sys.stderr)
        return 2

    # Before any path is classified: the config path itself may cross a
    # link the trusted ref vouches for (ADR-119).
    global _PINNED_LINK_SOURCE, _PINNED_LINKS
    _PINNED_LINK_SOURCE = (args.trust_anchor_ref, _PROJECT_ROOT)
    _PINNED_LINKS = None

    resolved = _resolve_and_read_config(args.config)
    if resolved.path is None or resolved.raw is None:
        # One branch, not two: testing path/raw narrows the types AND
        # detects failure, since exit_code is set on exactly the paths
        # that leave them None. The conditional expression is the
        # unreachable-default; `or 2` would be the falsy-override bug
        # python.md rejects, even though 0 never occurs here.
        return 2 if resolved.exit_code is None else resolved.exit_code
    config_path, raw_config = resolved.path, resolved.raw
    install = resolved.install

    # CWE-829 trust boundary: no criterion command runs unless the
    # working-tree config is byte-identical to the trusted-ref copy, a
    # human has explicitly approved the divergence, or the config came
    # from an install-trusted origin the consumer repository cannot
    # write (issue #5112). The command boundary below is NOT widened by
    # the third case: an install-trusted config still cannot execute a
    # PR-rewritten verifier script.
    trust, halt_code = _enforce_config_trust(
        config_path,
        args.trust_anchor_ref,
        args.approve_untrusted_config,
        raw_config,
        install,
    )
    if halt_code is not None:
        return halt_code

    try:
        config = _load_config_bytes(raw_config, config_path)
    except ConfigError as exc:
        print(f"Failed to load config {config_path}: {exc}", file=sys.stderr)
        return 2

    if args.verify_config_only:
        # The config passed its own trust check above. Now verify the
        # files the scripts-map commands name, which is what Step 0 is
        # about to dispatch, and stop. Nothing is executed on this path:
        # the point is to answer "is it safe to run a command from this
        # config" before anything runs (issue #5520).
        try:
            command_trust, halt_code = _enforce_command_trust(
                _scripts_map_criteria(config),
                args.pull_request,
                args.trust_anchor_ref,
                args.approve_untrusted_config,
            )
        except ConfigError as exc:
            print(f"Config error in scripts map: {exc}", file=sys.stderr)
            return 2
        if halt_code is not None:
            return halt_code
        harness = args.harness.strip()
        harnesses = {owner for owner, _ in _scripts_map_entries(config)}
        if harness and harness not in harnesses:
            # Fail closed: a harness with no command map cannot dispatch
            # Step 1, and guessing a map would vouch for the wrong set.
            print(
                f"Harness {_escape_terminal_controls(harness)!r} has no "
                f"scripts map in the config; known: {sorted(harnesses)}.",
                file=sys.stderr,
            )
            return 2
        found = _unverifiable_by_harness(
            config,
            args.pull_request,
            _launcher_verifier(command_trust),
        )
        unverifiable: list[str] = []
        for _, token in found:
            if token not in unverifiable:
                unverifiable.append(token)
        _report_verify_only(
            trust.status,
            command_trust,
            args.trust_anchor_ref,
            args.output_format == "json",
            unverifiable,
            harness,
            _blocking_tokens(found, harness),
        )
        return 0

    criteria = _extract_criteria(config)
    if criteria is None:
        return 2

    # CWE-829/CWE-494 second boundary: the config is trusted, but the
    # FILES its commands name live in the same checked-out PR tree.
    # Verify each work-tree file the argv resolves to before any command
    # runs, so a PR that leaves the config untouched and rewrites a
    # verifier script cannot reach execution.
    try:
        command_trust, halt_code = _enforce_command_trust(
            criteria,
            args.pull_request,
            args.trust_anchor_ref,
            args.approve_untrusted_config,
        )
    except ConfigError as exc:
        print(f"Config error in completion_criteria: {exc}", file=sys.stderr)
        return 2
    if halt_code is not None:
        return halt_code

    rows: list[dict[str, Any]] = []
    try:
        for criterion in criteria:
            rows.append(_evaluate_criterion(criterion, args.pull_request))
    except ConfigError as exc:
        # Schema bug in a criterion: exit 2 per ADR-035, do not pretend
        # the gate ran. Distinguishes a malformed config from a verifier
        # legitimately reporting failure.
        print(f"Config error in completion_criteria: {exc}", file=sys.stderr)
        return 2

    verdict = _settle_verdict(rows)
    payload = {
        "pull_request": args.pull_request,
        "all_passed": all(r["passed"] for r in rows),
        "verdict": verdict,
        "unknown_criteria": [r["name"] for r in rows if r["status"] == "unknown"],
        "config_trust": {
            "status": trust.status,
            "trusted_ref": args.trust_anchor_ref,
            "approved": args.approve_untrusted_config,
        },
        "command_trust": {
            "status": command_trust.status,
            "trusted_ref": args.trust_anchor_ref,
            "approved": args.approve_untrusted_config,
            "checked_files": command_trust.checked_files,
            "untrusted_files": command_trust.untrusted_files,
            "skipped_external_files": command_trust.skipped_external_files,
            "skipped_untracked_files": command_trust.skipped_untracked_files,
        },
        "criteria": rows,
    }

    if not _try_write_evidence(args.evidence_path, payload):
        return 2

    if args.output_format == "json":
        print(json.dumps(payload, indent=2))
    else:
        _print_table(rows)

    if verdict == "unknown":
        print(_UNKNOWN_VERDICT_NOTE, file=sys.stderr)
    return _VERDICT_EXIT_CODES[verdict]


if __name__ == "__main__":
    raise SystemExit(main())
