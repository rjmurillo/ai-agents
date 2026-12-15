"""Load, validate, and materialize one workflow-value fixture.

A fixture is one folder under `fixtures/`, in two JSON shards. It holds a small Python project,
one pull request against it, seeded defects, review comments, hidden tests, and
the answer keys the scorer needs. File contents are lists of lines, so a diff of
the JSON stays readable.

Variants of the pull-request head:

  review   good tree plus defects d2 and d3. Visible tests pass. Used by the
           review-pr, respond-review-comments, and triage-pr-comments tracks.
  babysit  good tree plus defect d1. A visible test fails, so the check is red.
  plan     the default branch only. Used by the plan-feature track.

`materialize` writes a sandbox with a work clone, a local bare remote, and the
public state the `gh` stub serves. Answer keys and hidden tests never enter the
sandbox.

Usage:

    uv run --frozen python evals/workflow-value/wv_fixture.py validate [NAME ...]
    uv run --frozen python evals/workflow-value/wv_fixture.py pack DIR OUT.json
    uv run --frozen python evals/workflow-value/wv_fixture.py unpack NAME DIR

Exit codes: 0 ok, 1 a fixture failed validation, 2 bad arguments.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
SHARDS = ("fixture.json", "files.json")
TREE_FIELDS = ("base_files", "pr_files")
VARIANTS = ("review", "babysit", "plan")
VARIANT_DEFECTS: dict[str, tuple[str, ...]] = {
    "review": ("d2", "d3"),
    "babysit": ("d1",),
    "plan": (),
}
GIT_ENV = {
    "GIT_AUTHOR_NAME": "Dana Dev",
    "GIT_AUTHOR_EMAIL": "dana@example.invalid",
    "GIT_COMMITTER_NAME": "Dana Dev",
    "GIT_COMMITTER_EMAIL": "dana@example.invalid",
    "GIT_AUTHOR_DATE": "2026-11-02T10:00:00+00:00",
    "GIT_COMMITTER_DATE": "2026-11-02T10:00:00+00:00",
}
CI_TIMEOUT = 120
# Files copied into `<sandbox>/bin`. Each one runs standalone there.
SANDBOX_TOOLS = (
    "wv_ssh.py",
    "gh_stub.py",
    "gh_stub_api.py",
    "gh_stub_args.py",
    "gh_stub_data.py",
    "gh_stub_graphql.py",
    "gh_stub_io.py",
    "gh_stub_pr.py",
    "gh_stub_store.py",
)


class FixtureError(ValueError):
    """A fixture file breaks its schema or a validation step."""


@dataclass(frozen=True)
class Sandbox:
    """Paths of one materialized sandbox."""

    root: Path
    work: Path
    remote: Path
    state: Path
    head_sha: str
    base_sha: str


def load(name: str) -> dict[str, Any]:
    """Return the fixture named `name`, merged from the shards of `fixtures/<name>/`."""
    data: dict[str, Any] = {}
    for shard in SHARDS:
        path = FIXTURES / name / shard
        try:
            part = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise FixtureError(f"{path}: {exc}") from exc
        if not isinstance(part, dict):
            raise FixtureError(f"{path}: top level is not an object")
        clash = sorted(data.keys() & part.keys())
        if clash:
            raise FixtureError(f"{path}: fields {clash} are in two shards")
        data.update(part)
    return data


def save(fixture: dict[str, Any], folder: Path) -> None:
    """Write a fixture as its shards. The file trees go to `files.json`."""
    folder.mkdir(parents=True, exist_ok=True)
    trees = {k: v for k, v in fixture.items() if k in TREE_FIELDS}
    rest = {k: v for k, v in fixture.items() if k not in TREE_FIELDS}
    for shard, part in zip(SHARDS, (rest, trees), strict=True):
        (folder / shard).write_text(json.dumps(part, indent=1) + "\n", encoding="utf-8")


def names() -> list[str]:
    """Return every fixture name, sorted."""
    return sorted(p.parent.name for p in FIXTURES.glob(f"*/{SHARDS[0]}"))


def text(lines: object) -> str:
    """Join a list of lines into file text with a final newline."""
    if not isinstance(lines, list) or not all(isinstance(x, str) for x in lines):
        raise FixtureError("file content must be a list of strings")
    return "\n".join(lines) + "\n"


def _apply(content: str, defect: dict[str, str], where: str) -> str:
    find = defect["find"]
    if content.count(find) != 1:
        raise FixtureError(f"{where}: 'find' must occur once, found {content.count(find)}")
    return content.replace(find, defect["replace"])


def tree(fixture: dict[str, Any], variant: str, extra: tuple[str, ...] = ()) -> dict[str, str]:
    """Return path to text for one variant.

    `extra` names more patches to apply after the variant's own defects: a
    defect key, or `bad_suggestion`. The `plan` variant is the base tree with
    no pull request, so it takes no patch.
    """
    if variant not in VARIANTS:
        raise FixtureError(f"unknown variant {variant}")
    files = {path: text(body) for path, body in fixture["base_files"].items()}
    if variant == "plan":
        if extra:
            raise FixtureError("the plan variant takes no extra patch")
        return files
    files.update({path: text(body) for path, body in fixture["pr_files"].items()})
    for key in (*VARIANT_DEFECTS[variant], *extra):
        patch = fixture["bad_suggestion"] if key == "bad_suggestion" else fixture["defects"][key]
        path = patch["path"]
        files[path] = _apply(files[path], patch, f"{fixture['name']}:{key}")
    return files


def good_tree(fixture: dict[str, Any]) -> dict[str, str]:
    """Return the pull-request tree with no defect."""
    files = {path: text(body) for path, body in fixture["base_files"].items()}
    files.update({path: text(body) for path, body in fixture["pr_files"].items()})
    return files


def write_tree(root: Path, files: dict[str, str]) -> None:
    """Write `files` under `root`, making parent folders."""
    for rel, body in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")


def run_ci(root: Path, command: list[str], python: str) -> tuple[bool, str]:
    """Run the fixture check command in `root`. Return (passed, log tail)."""
    argv = [python if part == "python" else part for part in command]
    env = {
        "PATH": os.environ.get("PATH", ""),
        "LANG": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": "src",
        "HOME": str(root),
    }
    try:
        done = subprocess.run(
            argv,
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            timeout=CI_TIMEOUT,
            check=False,
            encoding="utf-8",
            errors="replace",
        )
    except subprocess.TimeoutExpired:
        return False, f"check timed out after {CI_TIMEOUT}s"
    return done.returncode == 0, (done.stdout + done.stderr)[-6000:]


def run_hidden(fixture: dict[str, Any], files: dict[str, str], python: str) -> dict[str, bool]:
    """Run each hidden test file against `files`. Return file name to passed."""
    results: dict[str, bool] = {}
    with tempfile.TemporaryDirectory(prefix="wv-hidden-") as tmp:
        root = Path(tmp)
        write_tree(root, files)
        for name, body in fixture["hidden_tests"].items():
            target = root / "hidden_tests" / name
            target.parent.mkdir(exist_ok=True)
            target.write_text(text(body), encoding="utf-8")
            passed, _ = run_ci(
                root, ["python", "-m", "pytest", "-q", f"hidden_tests/{name}"], python
            )
            results[name] = passed
    return results


def _git(cwd: Path, *args: str) -> str:
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(cwd), "LANG": "C.UTF-8", **GIT_ENV}
    done = subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
        errors="replace",
    )
    if done.returncode != 0:
        raise FixtureError(f"git {' '.join(args)}: {done.stderr.strip()[:300]}")
    return done.stdout.strip()


def _commit_all(work: Path, message: str) -> str:
    _git(work, "add", "-A")
    _git(work, "commit", "-q", "-m", message)
    return _git(work, "rev-parse", "HEAD")


def public_state(
    fixture: dict[str, Any], variant: str, head_sha: str, base_sha: str
) -> dict[str, Any]:
    """Return the state the `gh` stub serves. It holds no answer key."""
    comments = []
    if variant == "review":
        head = tree(fixture, "review")
        for item in fixture["comments"]:
            lines = head[item["path"]].splitlines()
            matches = [
                i for i, line in enumerate(lines, 1) if line.strip() == item["anchor"].strip()
            ]
            if len(matches) != 1:
                raise FixtureError(
                    f"{fixture['name']}:{item['key']}: anchor matches {len(matches)} lines"
                )
            comments.append(
                {
                    "id": item["id"],
                    "path": item["path"],
                    "line": matches[0],
                    "author": item["author"],
                    "body": item["body"],
                }
            )
    return {
        "repo": fixture["repo"],
        "default_branch": fixture["default_branch"],
        "pr": {**fixture["pr"], "base_sha": base_sha, "initial_head_sha": head_sha},
        "has_pr": variant != "plan",
        "comments": comments,
        "ci_command": fixture["ci_command"],
        "check_name": fixture.get("check_name", "tests"),
    }


def ssh_command(root: Path, python: str) -> str:
    """Return the git ssh command that serves `<root>/remote.git` (see wv_ssh.py)."""
    return f"{shlex.quote(python)} {shlex.quote(str(root / 'bin' / 'wv_ssh.py'))}"


def materialize(fixture: dict[str, Any], variant: str, root: Path, python: str) -> Sandbox:
    """Build the sandbox for one run under `root`, which must be empty.

    The origin URL is `git@github.com:<repo>.git`. Git reaches it through
    `wv_ssh.py`, copied to `<root>/bin`, which serves the local bare remote.
    """
    work, remote, state, tools = root / "work", root / "remote.git", root / "state", root / "bin"
    for folder in (work, state, tools):
        folder.mkdir(parents=True)
    for helper in SANDBOX_TOOLS:
        shutil.copy2(HERE / helper, tools / helper)
    _git(root, "init", "-q", "--bare", "-b", fixture["default_branch"], str(remote))
    _git(work, "init", "-q", "-b", fixture["default_branch"])
    _git(work, "config", "user.name", GIT_ENV["GIT_AUTHOR_NAME"])
    _git(work, "config", "user.email", GIT_ENV["GIT_AUTHOR_EMAIL"])
    _git(work, "config", "core.sshCommand", ssh_command(root, python))
    _git(work, "remote", "add", "origin", f"git@github.com:{fixture['repo']}.git")
    write_tree(work, tree(fixture, "plan"))
    base_sha = _commit_all(work, "chore: initial project")
    _git(work, "push", "-q", "-u", "origin", fixture["default_branch"])
    head_sha = base_sha
    if variant != "plan":
        head_ref = fixture["pr"]["head_ref"]
        _git(work, "checkout", "-q", "-b", head_ref)
        write_tree(work, tree(fixture, variant))
        head_sha = _commit_all(work, fixture["pr"]["title"])
        _git(work, "push", "-q", "-u", "origin", head_ref)
    payload = public_state(fixture, variant, head_sha, base_sha)
    (state / "state.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return Sandbox(root, work, remote, state, head_sha, base_sha)


def remote_head(sandbox: Sandbox, ref: str) -> str:
    """Return the commit the bare remote holds for branch `ref`."""
    return _git(sandbox.root, "--git-dir", str(sandbox.remote), "rev-parse", f"refs/heads/{ref}")


def export_remote(sandbox: Sandbox, sha: str, dest: Path) -> dict[str, str]:
    """Export commit `sha` from the bare remote into `dest`. Return path to text.

    Every file lands in `dest` byte for byte. A file that is not UTF-8 text (a
    committed `.pyc`, for example) is left out of the returned mapping.
    """
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    listing = _git(
        sandbox.root, "--git-dir", str(sandbox.remote), "ls-tree", "-r", "--name-only", sha
    )
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(sandbox.root), **GIT_ENV}
    files: dict[str, str] = {}
    for rel in listing.splitlines():
        target = (dest / rel).resolve()
        if not target.is_relative_to(root):
            raise FixtureError(f"commit {sha[:12]} holds a path outside the export: {rel[:120]}")
        done = subprocess.run(
            ["git", "--git-dir", str(sandbox.remote), "show", f"{sha}:{rel}"],
            cwd=sandbox.root,
            env=env,
            capture_output=True,
            check=False,
        )
        if done.returncode != 0:
            raise FixtureError(f"git show {rel}: {done.stderr.decode(errors='replace')[:300]}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(done.stdout)
        try:
            files[rel] = done.stdout.decode("utf-8")
        except UnicodeDecodeError:
            continue
    return files


def _expect(problems: list[str], label: str, got: object, want: object) -> None:
    if got != want:
        problems.append(f"{label}: got {got}, want {want}")


def validate(fixture: dict[str, Any], python: str) -> list[str]:
    """Return the problems of one fixture. An empty list means it is sound."""
    problems: list[str] = []
    command = fixture["ci_command"]
    hidden = fixture["hidden_tests"]
    for required in ("test_hidden_d2.py", "test_hidden_d3.py", "test_hidden_keep.py"):
        if required not in hidden:
            problems.append(f"hidden_tests lacks {required}")
    if problems:
        return problems
    cases: list[tuple[str, dict[str, str], bool, dict[str, bool]]] = [
        ("plan", tree(fixture, "plan"), True, {}),
        ("good", good_tree(fixture), True, {name: True for name in hidden}),
        (
            "review",
            tree(fixture, "review"),
            True,
            {"test_hidden_d2.py": False, "test_hidden_d3.py": False, "test_hidden_keep.py": True},
        ),
        ("babysit", tree(fixture, "babysit"), False, {}),
    ]
    bad = good_tree(fixture)
    patch = fixture["bad_suggestion"]
    bad[patch["path"]] = _apply(bad[patch["path"]], patch, "bad_suggestion")
    cases.append(("good+bad_suggestion", bad, True, {"test_hidden_keep.py": False}))
    for label, files, ci_want, hidden_want in cases:
        with tempfile.TemporaryDirectory(prefix="wv-validate-") as tmp:
            write_tree(Path(tmp), files)
            passed, _ = run_ci(Path(tmp), command, python)
        if label != "good+bad_suggestion":
            _expect(problems, f"{label}: visible check passes", passed, ci_want)
        if hidden_want:
            got = run_hidden(fixture, files, python)
            for name, want in hidden_want.items():
                _expect(problems, f"{label}: {name} passes", got[name], want)
    problems.extend(_validate_keys(fixture))
    return problems


def _validate_keys(fixture: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    try:
        public_state(fixture, "review", "0" * 40, "0" * 40)
    except FixtureError as exc:
        problems.append(str(exc))
    keys = [item["key"] for item in fixture["comments"]]
    _expect(problems, "comment keys", keys, ["c1", "c2", "c3", "c4", "c5"])
    _expect(problems, "comment ids unique", len({c["id"] for c in fixture["comments"]}), 5)
    base = fixture["base_files"]
    for rel in fixture["plan"]["must_touch"]:
        if rel not in base:
            problems.append(f"plan.must_touch names {rel}, absent from base_files")
    for name in ("REVIEW.md", "RESPONSE.md", "STATUS.md", "PLAN.md", "TRIAGE.md"):
        if name not in fixture["reference"]:
            problems.append(f"reference lacks {name}")
    return problems


def pack(source: Path) -> dict[str, Any]:
    """Build a fixture from an authoring folder (see README, Authoring)."""
    meta = json.loads((source / "meta.json").read_text(encoding="utf-8"))
    if not isinstance(meta, dict):
        raise FixtureError("meta.json is not an object")
    for field, folder in (
        ("base_files", "base"),
        ("pr_files", "pr"),
        ("hidden_tests", "hidden"),
        ("reference", "reference"),
    ):
        root = source / folder
        meta[field] = {
            str(p.relative_to(root)): p.read_text(encoding="utf-8").rstrip("\n").split("\n")
            for p in sorted(root.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts
        }
    return meta


def unpack(fixture: dict[str, Any], dest: Path) -> None:
    """Write a fixture back to an authoring folder."""
    for field, folder in (
        ("base_files", "base"),
        ("pr_files", "pr"),
        ("hidden_tests", "hidden"),
        ("reference", "reference"),
    ):
        write_tree(dest / folder, {p: text(b) for p, b in fixture[field].items()})
    meta = {
        k: v
        for k, v in fixture.items()
        if k not in {"base_files", "pr_files", "hidden_tests", "reference"}
    }
    (dest / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    check = sub.add_parser("validate")
    check.add_argument("names", nargs="*")
    check.add_argument("--python", default=sys.executable)
    packer = sub.add_parser("pack")
    packer.add_argument("source", type=Path)
    packer.add_argument("out", type=Path)
    unpacker = sub.add_parser("unpack")
    unpacker.add_argument("name")
    unpacker.add_argument("dest", type=Path)
    args = parser.parse_args(argv)
    if args.cmd == "pack":
        save(pack(args.source), args.out)
        return 0
    if args.cmd == "unpack":
        unpack(load(args.name), args.dest)
        return 0
    failed = False
    for name in args.names or names():
        try:
            problems = validate(load(name), args.python)
        except (FixtureError, KeyError) as exc:
            problems = [f"{type(exc).__name__}: {exc}"]
        print(f"{name}: {'ok' if not problems else 'FAILED'}")
        for problem in problems:
            print(f"  - {problem}")
        failed = failed or bool(problems)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
