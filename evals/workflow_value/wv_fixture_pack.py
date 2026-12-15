"""Validate, pack, and unpack workflow-value fixtures, and the command line for them.

Usage:

    uv run --frozen python -m evals.workflow_value.wv_fixture_pack validate [NAME ...]
    uv run --frozen python -m evals.workflow_value.wv_fixture_pack pack DIR OUT_DIR
    uv run --frozen python -m evals.workflow_value.wv_fixture_pack unpack NAME DIR

Exit codes: 0 ok, 1 a fixture failed validation, 2 bad arguments.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from .wv_fixture import (
    apply_patch,
    fixture_folder,
    good_tree,
    leaves_root,
    load,
    names,
    public_state,
    run_hidden,
    run_isolated,
    save,
    text,
    tree,
    write_tree,
)
from .wv_fixture_parts import part_problems
from .wv_types import Doc, HarnessError, Json

REQUIRED_HIDDEN = ("test_hidden_d2.py", "test_hidden_d3.py", "test_hidden_keep.py")


def _expect(problems: list[str], label: str, got: Json, want: Json) -> None:
    if got != want:
        problems.append(f"{label}: got {got}, want {want}")


def _escaping_keys(fixture: Doc) -> list[str]:
    folder = Path("root")
    return [
        f"{field}: file key {key!r} leaves the fixture folder"
        for field in ("base_files", "pr_files", "hidden_tests")
        for key in fixture.get(field) or {}
        if leaves_root(folder, key)
    ]


def validate(fixture: Doc, python: str) -> list[str]:
    """Return the problems of one fixture. An empty list means it is sound.

    Returns:
        One text per problem.
    """
    early = _escaping_keys(fixture)
    early += [
        f"hidden_tests lacks {name}"
        for name in REQUIRED_HIDDEN
        if name not in fixture["hidden_tests"]
    ]
    return early or _run_cases(fixture, python)


def _run_cases(fixture: Doc, python: str) -> list[str]:
    command = fixture["ci_command"]
    hidden = fixture["hidden_tests"]
    problems: list[str] = []
    cases: list[tuple[str, dict[str, str], bool, dict[str, bool]]] = [
        ("plan", tree(fixture, "plan"), True, {}),
        ("good", good_tree(fixture), True, dict(zip(hidden, [True] * len(hidden), strict=True))),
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
    bad[patch["path"]] = apply_patch(bad[patch["path"]], patch, "bad_suggestion")
    cases.append(("good+bad_suggestion", bad, True, {"test_hidden_keep.py": False}))
    for label, files, ci_want, hidden_want in cases:
        with tempfile.TemporaryDirectory(prefix="wv-validate-") as tmp:
            write_tree(Path(tmp), files)
            passed, _ = run_isolated(Path(tmp), command, python)
        if label != "good+bad_suggestion":
            _expect(problems, f"{label}: visible check passes", passed, ci_want)
        if hidden_want:
            got = run_hidden(fixture, files, python)
            for name, want in hidden_want.items():
                _expect(problems, f"{label}: {name} passes", got[name], want)
    problems.extend(_validate_keys(fixture))
    return problems


def _validate_keys(fixture: Doc) -> list[str]:
    problems: list[str] = []
    try:
        public_state(fixture, "review", "0" * 40, "0" * 40)
    except HarnessError as exc:
        problems.append(str(exc))
    comments = fixture["comments"]
    _expect(problems, "comment keys", [c["key"] for c in comments], ["c1", "c2", "c3", "c4", "c5"])
    _expect(problems, "comment ids unique", len({c["id"] for c in comments}), 5)
    problems.extend(
        f"plan.must_touch names {rel}, absent from base_files"
        for rel in fixture["plan"]["must_touch"]
        if rel not in fixture["base_files"]
    )
    problems.extend(
        f"reference lacks {name}"
        for name in ("REVIEW.md", "RESPONSE.md", "STATUS.md", "PLAN.md", "TRIAGE.md")
        if name not in fixture["reference"]
    )
    return problems


def pack(source: Path) -> Doc:
    """Build a fixture from an authoring folder (see README, Authoring).

    Returns:
        The fixture document.

    Raises:
        HarnessError: When `meta.json` is not an object.
    """
    meta = json.loads((source / "meta.json").read_text(encoding="utf-8"))
    if not isinstance(meta, dict):
        msg = "meta.json is not an object"
        raise HarnessError(msg)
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


def unpack(fixture: Doc, dest: Path) -> None:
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
    (dest / "meta.json").write_text(
        json.dumps(meta, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


def main(argv: list[str] | None = None) -> int:
    """Run the command line.

    Returns:
        The exit code: 0 ok, 1 a fixture failed validation.
    """
    parser = argparse.ArgumentParser(
        description="Validate, pack, and unpack workflow-value fixtures."
    )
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
            fixture = load(name)
            problems = [*part_problems(fixture_folder(name)), *validate(fixture, args.python)]
        except (HarnessError, KeyError) as exc:
            problems = [f"{type(exc).__name__}: {exc}"]
        print(f"{name}: {'ok' if not problems else 'FAILED'}")
        for problem in problems:
            print(f"  - {problem}")
        failed = failed or bool(problems)
    return 1 if failed else 0


def run() -> None:
    """Run `main` and exit with its code."""
    sys.exit(main())


if __name__ == "__main__":
    run()
