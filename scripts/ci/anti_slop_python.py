"""Count the published SlopCodeBench Python rules over tracked files.

The separately locked scb-check package supplies its original ast-grep rules.
Ruff uses exactly the upstream benchmark selectors. Both the branch and its
materialized base use this file's pinned ruleset and the same file scope.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tokenize
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from scripts.ci.count_ratchet import chunk, git_environment, tracked_files
from scripts.validation.portability_baseline import find_symlinked_component

SCB_PROJECT = Path(__file__).resolve().with_name("anti_slop_rules")

# SprocketLab/slop-code-bench at de70a479acce7b565d2d0c772f48d7c881c15510,
# src/slop_code/metrics/languages/python/constants.py, RUFF_CODES keys.
RUFF_SELECTORS = tuple(
    """
    AIR ERA FAST ANN401 ASYNC S BLE FBT B A001 A002 A003 A004 A005 A006 COM819
    C4 DTZ T10 DJ EXE FIX FA INT ISC ICN LOG INP PIE PYI PT Q001 Q002 Q003 Q004
    RSE RET SLF SIM SLOT TID251 TID253 TD TC ARG PTH FLY C90 NPY PD N PERF E711
    E712 E713 E714 E721 E722 E741 E742 E743 DOC F PLC PLE PLR PLW UP FURB RUF
    TRY F841 PGH G YTT EM
    """.split()
)


class ScanError(RuntimeError):
    """A scanner did not complete, so its count cannot be trusted."""


def _paths(repo_root: Path, files: Sequence[str] | None) -> list[str]:
    if files is None:
        files = tracked_files(repo_root, ("*.py", "*.pyi"), regular_only=True)
    if files is None:
        raise ScanError(f"cannot list tracked Python files in {repo_root}")
    paths = []
    for name in dict.fromkeys(files):
        path = repo_root / name
        if path.suffix not in {".py", ".pyi"} or name.startswith(
            ".project-toolkit/security/benchmarks/vulnerable_samples/"
        ):
            continue
        if find_symlinked_component(path, repo_root) is not None or not path.is_file():
            raise ScanError(f"tracked Python file cannot be read: {name}")
        if b"ast-grep-ignore" in path.read_bytes():
            with path.open("rb") as stream:
                if any(
                    token.type == tokenize.COMMENT and "ast-grep-ignore" in token.string
                    for token in tokenize.tokenize(stream.readline)
                ):
                    raise ScanError(f"Inline ast-grep ignore directive in {name}")
        paths.append(name)
    return paths


def _tool(name: str) -> str:
    candidate = shutil.which(name, path=str(Path(sys.executable).parent)) or shutil.which(name)
    if candidate is None:
        raise ScanError(f"{name} is unavailable; install the locked dev extra")
    return candidate


def scb_environment_path() -> Path:
    """Return the venv directory for the scb-check project, outside the tree.

    ``uv run --project`` otherwise creates ``anti_slop_rules/.venv`` inside the
    checkout. Every walker over ``scripts/`` then reads that venv's third-party
    packages as repository code, which red-lines the subprocess encoding guard
    whenever a scan ran earlier in the same job.

    The directory name carries a digest of ``uv.lock``, so a branch with a
    different lock never reuses or races another branch's environment. A
    relative ``XDG_CACHE_HOME`` is ignored, as the XDG spec says, because uv
    runs with ``cwd`` inside the checkout.

    Returns:
        A directory under an absolute ``XDG_CACHE_HOME``, else ``~/.cache``.
    """
    cache_home = os.environ.get("XDG_CACHE_HOME", "")
    base = Path(cache_home) if Path(cache_home).is_absolute() else Path.home() / ".cache"
    digest = hashlib.sha256((SCB_PROJECT / "uv.lock").read_bytes()).hexdigest()[:12]
    return base / "ai-agents" / f"anti-slop-rules-venv-{digest}"


def _run(
    command: list[str],
    root: Path,
    *,
    input_text: str | None = None,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = git_environment()
    env.update(extra_env or {})
    env.pop("GH_TOKEN", None)
    env.pop("GITHUB_TOKEN", None)
    try:
        result = subprocess.run(
            command,
            cwd=root,
            input=input_text,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=240,
        )
    except (OSError, UnicodeError, subprocess.TimeoutExpired) as exc:
        raise ScanError(f"{Path(command[0]).name} did not complete: {exc}") from exc
    if result.returncode not in {0, 1}:
        raise ScanError(f"{Path(command[0]).name} exited {result.returncode}: {result.stderr}")
    return result


def _ruff_codes(root: Path, binary: str) -> set[str]:
    """Get all currently active codes covered by the upstream selector prefixes."""
    result = _run([binary, "rule", "--all", "--output-format", "json"], root)
    if result.returncode:
        raise ScanError(f"Ruff rule catalog failed: {result.stderr}")
    records = json.loads(result.stdout)
    codes = {
        row["code"]
        for row in records
        if isinstance(row.get("code"), str)
        and row["code"].startswith(RUFF_SELECTORS)
        and row["status"].keys() & {"Stable", "Preview"}
    }
    if any(not any(code.startswith(selector) for code in codes) for selector in RUFF_SELECTORS):
        raise ScanError("the locked Ruff catalog does not support an upstream selector")
    return codes


def _ruff_counts(root: Path, paths: list[str]) -> dict[str, int]:
    binary = _tool("ruff")
    codes = _ruff_codes(root, binary)
    counts = Counter({f"py:ruff:{code}": 0 for code in codes})
    command = [
        binary,
        "check",
        "--isolated",
        "--no-cache",
        "--preview",
        "--ignore-noqa",
        "--select",
        ",".join(RUFF_SELECTORS),
        "--output-format",
        "json-lines",
        "--",
    ]
    for batch in chunk(paths):
        result = _run([*command, *batch], root)
        if result.returncode and not result.stdout.strip():
            raise ScanError(f"Ruff failed without diagnostics: {result.stderr}")
        for line in result.stdout.split("\n"):
            if not line.strip():
                continue
            record = json.loads(line)
            code = record.get("code")
            if code not in codes:
                raise ScanError(f"unexpected Ruff diagnostic: {code}: {record.get('message')}")
            counts[f"py:ruff:{code}"] += 1
    return dict(counts)


def _scb_counts(root: Path, paths: list[str]) -> dict[str, int]:
    result = _run(
        [
            "uv",
            "run",
            "--project",
            str(SCB_PROJECT),
            "--frozen",
            "python",
            str(SCB_PROJECT / "scan.py"),
        ],
        root,
        input_text=json.dumps(chunk(paths)),
        extra_env={
            "UV_PROJECT_ENVIRONMENT": os.environ.get("UV_PROJECT_ENVIRONMENT")
            or str(scb_environment_path())
        },
    )
    if result.returncode:
        raise ScanError(f"scb-check adapter failed: {result.stderr}")
    counts = json.loads(result.stdout)
    if not isinstance(counts, dict) or not counts:
        raise ScanError("scb-check returned no rule catalog")
    return counts


def scan(repo_root: Path, files: Sequence[str] | None = None) -> dict[str, int]:
    """Count each upstream rule separately, including rules with no findings."""
    paths = _paths(repo_root, files)
    counts = _ruff_counts(repo_root, paths) | _scb_counts(repo_root, paths)
    sys.stderr.write(f"anti-slop Python: examined {len(paths)} files\n")
    return dict(sorted(counts.items()))
