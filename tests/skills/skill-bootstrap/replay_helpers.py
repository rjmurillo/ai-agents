"""Git fixtures for the past-bug replay tests: build a small history of bugs and fixes."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

SWALLOW = "    except Exception:\n        pass\n"
SURFACE = "    except OSError as exc:\n        raise RuntimeError(f'cannot read {path}') from exc\n"


def git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return proc.stdout


def new_repo(path: Path) -> Path:
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.name", "Test User")
    git(path, "config", "user.email", "test@example.com")
    git(path, "config", "commit.gpgsign", "false")
    (path / "README.md").write_text("# fixture\n", encoding="utf-8")
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "chore: initial commit")
    return path.resolve()


def commit(repo: Path, files: dict[str, str], message: str) -> str:
    for name, text in files.items():
        target = repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD").strip()


def loader(name: str, handler: str) -> str:
    return (
        f"def load_{name}(path):\n"
        "    try:\n"
        "        with open(path, encoding='utf-8') as handle:\n"
        "            return handle.read()\n"
        f"{handler}"
        "    return None\n"
    )


def planted_history(repo: Path, count: int) -> list[dict[str, Any]]:
    """`count` bug pairs: each introducer swallows an exception, each fix surfaces it.

    Every introducer and fix is a squash commit with a `(#N)` suffix, and every
    fix message names its introducer, so the miner can link and blame each one.
    """
    pairs: list[dict[str, Any]] = []
    for index in range(count):
        name = f"mod{index:02d}"
        path = f"pkg/{name}.py"
        intro_pr, fix_pr = 100 + index, 500 + index
        introducer = commit(
            repo,
            {path: loader(name, SWALLOW)},
            f"feat({name}): add the {name} loader (#{intro_pr})",
        )
        commit(
            repo,
            {f"notes/{name}.txt": "filler\n"},
            f"docs({name}): note the loader (#{300 + index})",
        )
        pairs.append(
            {
                "name": name,
                "path": path,
                "introducer": introducer,
                "intro_pr": intro_pr,
                "fix_pr": fix_pr,
            }
        )
    for pair in pairs:
        pair["fix"] = commit(
            repo,
            {pair["path"]: loader(pair["name"], SURFACE)},
            f"fix({pair['name']}): surface read errors (#{pair['fix_pr']})\n\n"
            f"Follow-up to #{pair['intro_pr']}: the loader hid every read failure.",
        )
    return pairs


def vetted_from(candidates: list[dict[str, Any]], klass: str = "error-handling") -> dict[str, Any]:
    pairs = [
        {
            "id": f"RP{position:02d}",
            "introducer": c["introducer"],
            "fix": c["fix"],
            "defect_class": klass,
            "defect_summary": f"The loader in {c['blame_lines'][0]['file']} swallows read errors.",
            "defect_files": [c["blame_lines"][0]["file"]],
            "link_evidence": c["link_evidence"],
        }
        for position, c in enumerate(candidates, start=1)
    ]
    return {
        "schema": "skill-bootstrap-replay-vetted/1",
        "selection": {"rule": "planted fixture: every mined pair is a swallowed exception"},
        "pairs": pairs,
    }


def write_json(path: Path, payload: Any) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path
