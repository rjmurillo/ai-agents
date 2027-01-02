#!/usr/bin/env python3
"""Scan a change for secrets with the pinned gitleaks release.

``--staged`` scans the staged lines and serves the pre-commit hook. ``--base`` scans
every commit in ``base..head`` and serves CI, because a secret that one commit adds
and the next removes is still in the pushed history.

Findings are redacted. The report names the rule, the file, the line, and the commit.

A workstation without gitleaks gets a notice and a pass, because CI scans the same
change again. With ``CI`` set, a missing gitleaks is an error.

EXIT CODES (ADR-035):
  0  - Success: no secret found, or gitleaks is absent on a workstation
  1  - Error: a secret was found
  2  - Error: usage/configuration (a revision does not resolve, or a
       merge in the range has more than two parents)
  3  - Error: gitleaks is absent in CI, failed, or timed out
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.validation.portability_git import run_git

EXIT_SUCCESS = 0
EXIT_FOUND = 1
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3

# gitleaks exits 1 both for a finding and for its own failure. A separate code for
# a finding keeps a broken scan from being reported as a leak.
LEAK_STATUS = 9
SCAN_TIMEOUT_SECONDS = 300
INSTALL_COMMAND = "python3 scripts/ci/install_pinned_tools.py gitleaks"

STAGED_REMEDY = (
    "Remove the secret from the staged change. If the value is a harmless fixture, put a\n"
    "`gitleaks:allow` comment on that line, so a reviewer sees the exception."
)
RANGE_REMEDY = (
    "Revoke and replace the secret first. It is in the pushed history, so a commit that\n"
    "removes it does not clear this check. Then add the printed Fingerprint to\n"
    ".gitleaksignore with a comment that says the secret is revoked."
)


def _git_output(root: Path, *argv: str) -> str | None:
    """Run one git command.

    Returns:
        What git prints, or None when git fails.
    """
    result = run_git(root, *argv)
    if result is None or result.returncode != 0:
        return None
    return result.stdout.decode("utf-8", errors="replace").strip()


def _resolve(root: Path, revision: str) -> str | None:
    """Resolve ``revision`` to a commit.

    Returns:
        The commit SHA, or None when git does not resolve it.
    """
    return _git_output(
        root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{revision}^{{commit}}"
    )


def _scan(root: Path, binary: str, scope: list[str], remedy: str) -> int:
    """Run gitleaks over ``scope``, and print ``remedy`` when it finds a secret.

    Returns:
        An ADR-035 exit code.
    """
    command = [binary, "git", *scope, "--verbose", "--redact", "--no-banner", "--no-color"]
    sys.stdout.flush()
    status = subprocess.run(
        [*command, "--log-level", "warn", "--exit-code", str(LEAK_STATUS), "."],
        cwd=root,
        timeout=SCAN_TIMEOUT_SECONDS,
        check=False,
    ).returncode
    if status == 0:
        return EXIT_SUCCESS
    found = status == LEAK_STATUS
    incomplete = f"failed with exit {status}. The scan is incomplete."
    detail = f"found a secret.\n{remedy}" if found else incomplete
    print(f"ERROR: gitleaks {detail}", file=sys.stderr)
    return EXIT_FOUND if found else EXIT_EXTERNAL


def scan(root: Path, base: str | None, head: str) -> int:
    """Scan the staged lines, or ``base..head`` when ``base`` is given.

    Returns:
        An ADR-035 exit code.
    """
    binary = shutil.which("gitleaks")
    if binary is None:
        in_ci = bool(os.environ.get("CI"))
        label = "ERROR" if in_ci else "NOTICE"
        print(
            f"{label}: gitleaks is not installed, so no secret scan ran. "
            f"Install it: {INSTALL_COMMAND}",
            file=sys.stderr,
        )
        return EXIT_EXTERNAL if in_ci else EXIT_SUCCESS
    if base is None:
        return _scan(root, binary, ["--staged"], STAGED_REMEDY)
    commits = [_resolve(root, revision) for revision in (base, head)]
    if None in commits:
        print(f"ERROR: cannot resolve the range {base}..{head}", file=sys.stderr)
        return EXIT_CONFIG
    # git prints no patch for a merge commit by default, so a secret typed into a conflict
    # resolution would pass. `remerge` prints what the merge commit itself changed.
    # It prints nothing for a merge of three or more parents, so the scan refuses those.
    octopus = _git_output(root, "rev-list", "--min-parents=3", f"{commits[0]}..{commits[1]}")
    if octopus is None:
        print(f"ERROR: cannot list the merges in {base}..{head}", file=sys.stderr)
        return EXIT_EXTERNAL
    if octopus:
        print(
            "ERROR: these merge commits have more than two parents, and the scan cannot read "
            f"them. Merge one branch at a time.\n{octopus}",
            file=sys.stderr,
        )
        return EXIT_CONFIG
    # The other options stop a change from hiding its own text: a `-diff` or `diff=<driver>`
    # line in .gitattributes makes git print no patch, or the output of a program.
    log_options = (
        f"--text --no-textconv --no-ext-diff --diff-merges=remerge {commits[0]}..{commits[1]}"
    )
    return _scan(root, binary, ["--log-opts", log_options], RANGE_REMEDY)


def main(argv: list[str] | None = None) -> int:
    """Parse the arguments and scan.

    Returns:
        An ADR-035 exit code.
    """
    parser = argparse.ArgumentParser(description="Scan a change for secrets.")
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--staged", action="store_true", help="Scan the staged lines.")
    scope.add_argument("--base", help="Scan every commit after this revision.")
    parser.add_argument("--head", default="HEAD", help="Last commit to scan with --base.")
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    try:
        return scan(args.repo_root.resolve(), args.base, args.head)
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return EXIT_EXTERNAL


if __name__ == "__main__":
    sys.exit(main())
