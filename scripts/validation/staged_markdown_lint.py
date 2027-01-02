"""The Markdown lint of the pre-commit hook, without the gate imports of ``pre_pr``.

``pre_pr.py --markdown-lint-only`` checks the staged Markdown files. The runner
imports every gate, which cost more time than the lint of one file, so it hands
that one mode to this module before those imports.
"""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Callable, Sequence
from functools import partial
from pathlib import Path

from check_md_links import validate_staged_md_links
from checks_tooling import (
    MARKDOWNLINT_CLI2_PACKAGE,
    MARKDOWNLINT_RUNNER,
    validate_markdown_lint,
)

Check = Callable[[Path, list[str]], bool]

_HOOK_CALL = ["--markdown-lint-only", "--"]
_CACHE_VARIABLE = "npm_config_cache"


def staged_files(argv: Sequence[str]) -> list[str] | None:
    """Find the files of a hook call.

    Returns:
        The files, or None when the full parser must read ``argv``.
    """
    files = list(argv[2:])
    return files if files and list(argv[:2]) == _HOOK_CALL else None


def lint(repo_root: Path, files: list[str], check_lint: Check, check_links: Check) -> int:
    """Run the lint, and the link check when no fixer runs.

    With autofix on, the hook makes the link check in its own job (markdown-links),
    beside the other readers.

    Returns:
        An ADR-035 exit code.
    """
    lint_ok = check_lint(repo_root, files)
    wants_links = bool(files) and os.environ.get("SKIP_AUTOFIX") == "1"
    links_ok = check_links(repo_root, files) if wants_links else True
    return 0 if lint_ok and links_ok else 1


def _installed_bin(manifest: Path, version: str) -> Path | None:
    """Find the program of an installed npm package.

    Returns:
        Its path, or None when the package is broken or has another version.
    """
    try:
        package = json.loads(manifest.read_text(encoding="utf-8"))
        if package["version"] != version:
            return None
        program = manifest.parent / package["bin"][package["name"]]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return program if program.is_file() else None


def cached_runner(package: str) -> tuple[str, ...] | None:
    """Find the command that starts ``name@version`` from the npx cache.

    npx spends more CPU time on its own start than the linter spends on one file.

    Returns:
        The command, or None when the exact version is not in the cache. The caller
        then uses npx, which downloads it.
    """
    name, _, version = package.rpartition("@")
    node = shutil.which("node")
    if node is None:
        return None
    cache = Path(os.environ.get(_CACHE_VARIABLE) or Path.home() / ".npm") / "_npx"
    manifests = sorted(cache.glob(f"*/node_modules/{name}/package.json"))
    programs = (_installed_bin(manifest, version) for manifest in manifests)
    return next(((node, str(program)) for program in programs if program), None)


def run(repo_root: Path, files: list[str]) -> int:
    """Lint ``files`` with the same two checks that ``pre_pr`` uses.

    Returns:
        An ADR-035 exit code.
    """
    runner = cached_runner(MARKDOWNLINT_CLI2_PACKAGE) or MARKDOWNLINT_RUNNER
    check_lint = partial(validate_markdown_lint, runner=runner)
    return lint(repo_root, files, check_lint, validate_staged_md_links)
