"""The Forge: versioned behavior profiles that fidelity tests grade against.

Usage::

    uv run python -m scripts.forge hub-call --start D --end D
    uv run python -m scripts.forge build --start D --end D --hub-results FILE
    uv run python -m scripts.forge list
    uv run python -m scripts.forge get --kind skill --name review --at D
    uv run python -m scripts.forge check --kind skill --name review --at D --candidate V
    uv run python -m scripts.forge sources --kind skill --name review --at D

Exit codes: 0 the answer is on stdout, 1 a profile is not gradeable or the
candidate differs from the baseline, 2 an input, a source, or the store is unusable.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.forge.build import (
    build_all,
    catalog,
    current_picks,
    graded_source,
    select_subjects,
)
from scripts.forge.hub import hub_call, parse_results
from scripts.forge.labels import session_ref
from scripts.forge.measure import grade
from scripts.forge.schema import ForgeError, Subject, Window
from scripts.forge.store import DEFAULT_STORE, Forge
from scripts.forge.transcripts import collect, transcript_paths
from scripts.friction_judge.schema import TranscriptSettings

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.forge.hub import HubProfileCall
    from scripts.forge.schema import Check, Profile

EXIT_OK = 0
EXIT_LOGIC = 1
EXIT_CONFIG = ForgeError.exit_code

REPO_ROOT = Path(__file__).resolve().parents[2]
ROUTER = REPO_ROOT / ".project-toolkit/factory/router/router.yaml"
JUDGE_CONFIG = REPO_ROOT / ".project-toolkit/operations/friction-judge/config.json"
PLUGIN = REPO_ROOT / "src/claude"
TOP_LIMIT = 10


class Comparison(TypedDict):
    """What ``check`` prints."""

    baseline: str
    digest: str
    checks: list[Check]


def _print(value: Profile | HubProfileCall | Comparison) -> None:
    print(json.dumps(value, indent=2, sort_keys=True))


def _note(text: str) -> None:
    print(f"forge: {text}", file=sys.stderr)


def _closed_window(args: argparse.Namespace) -> Window:
    window = Window.parse(args.start, args.end)
    if window.end > datetime.now(UTC).date().isoformat():
        message = f"window is still open: it ends {window.end}"
        raise ForgeError(message)
    return window


def _transcript_settings() -> TranscriptSettings:
    try:
        config = json.loads(JUDGE_CONFIG.read_text(encoding="utf-8"))
        found = config["sources"]["transcripts"]
        settings = TranscriptSettings(
            root_env=found["root_env"],
            slug_contains=found["slug_contains"],
            exclude_branch_prefixes=found["exclude_branch_prefixes"],
            exclude_cwd_patterns=found["exclude_cwd_patterns"],
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        message = f"transcript settings unreadable in {JUDGE_CONFIG.name}: {exc!r}"
        raise ForgeError(message) from exc
    return settings


def _transcript_files(settings: TranscriptSettings, window: Window) -> list[Path]:
    root = os.environ.get(settings["root_env"], "").strip()
    if not root:
        message = f"{settings['root_env']} is not set"
        raise ForgeError(message)
    return transcript_paths(Path(root), settings["slug_contains"], window)


def _subject(args: argparse.Namespace) -> Subject:
    return Subject.parse(args.kind, args.name, args.effort)


def cmd_hub_call(args: argparse.Namespace) -> int:
    """Print the gateway call whose saved answer ``build`` reads.

    Returns:
        The exit code.
    """
    _print(hub_call(current_picks(ROUTER), _closed_window(args)))
    return EXIT_OK


def cmd_build(args: argparse.Namespace) -> int:
    """Build and store one version per subject.

    Returns:
        The exit code.

    Raises:
        ForgeError: An input is unusable, or no subject was seen.
    """
    if args.limit < 0:
        message = f"--limit is below zero: {args.limit}"
        raise ForgeError(message)
    window = _closed_window(args)
    picks = current_picks(ROUTER)
    try:
        saved = json.loads(args.hub_results.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        message = f"hub results unreadable: {exc}"
        raise ForgeError(message) from exc
    hub = parse_results(saved, picks, window)
    settings = _transcript_settings()
    seen = collect(_transcript_files(settings, window), window, settings)
    _note(
        f"read {seen.files} transcript files: left out {seen.eval_files} of eval sessions, "
        f"found {seen.no_effort} records without an effort level"
    )
    subjects = select_subjects(picks, seen.tallies, catalog(PLUGIN), args.limit)
    profiles = build_all(window, subjects, seen.tallies, hub)
    built = {(profile["kind"], profile["name"], profile["effort"]) for profile in profiles}
    for pick in picks:
        if tuple(pick) not in built:
            _note(f"no profile of {pick.slug}: no session in its store ({graded_source(pick)})")
    if not profiles:
        message = "no store saw any subject in the window"
        raise ForgeError(message)
    written = Forge(args.store).add(profiles)
    for profile in profiles:
        print(_row(profile))
    print(f"{len(written)} written, {len(profiles) - len(written)} already stored")
    return EXIT_OK


def _row(profile: Profile) -> str:
    failed = [check["name"] for check in profile["stability"] if check["status"] == "fail"]
    verdict = "gradeable" if profile["gradeable"] else f"not gradeable ({', '.join(failed)})"
    slug = f"{profile['name']}@{profile['effort']}" if profile["effort"] else profile["name"]
    sessions = profile["metrics"]["sessions"]
    return f"{profile['kind']} {slug} {profile['version']} sessions={sessions} {verdict}"


def cmd_list(args: argparse.Namespace) -> int:
    """Print one line per stored version.

    Returns:
        The exit code.
    """
    store = Forge(args.store)
    for subject in store.subjects():
        for version in store.versions(subject):
            print(_row(store.load(subject, version)))
    return EXIT_OK


def cmd_get(args: argparse.Namespace) -> int:
    """Print the baseline of a subject at a date.

    Returns:
        The exit code.
    """
    store, subject = Forge(args.store), _subject(args)
    _print(store.baseline(subject, args.at, require_gradeable=not args.allow_ungradeable))
    if not store.is_settled(subject, args.at):
        _note(f"a later build can change the answer for {args.at}: pin the digest")
    return EXIT_OK


def cmd_check(args: argparse.Namespace) -> int:
    """Grade a stored candidate version against the baseline at a date.

    Returns:
        The exit code.

    Raises:
        ForgeError: The candidate window starts before the baseline window ends.
    """
    store, subject = Forge(args.store), _subject(args)
    baseline = store.baseline(subject, args.at)
    candidate = store.load(subject, args.candidate)
    if candidate["window"]["start"] < baseline["window"]["end"]:
        # Sessions in both windows would hide a change.
        message = f"{args.candidate} starts before the baseline {baseline['version']} ends"
        raise ForgeError(message)
    same, checks = grade(baseline, candidate)
    _print({"baseline": baseline["version"], "digest": baseline["digest"], "checks": checks})
    return EXIT_OK if same else EXIT_LOGIC


def cmd_sources(args: argparse.Namespace) -> int:
    """Print the local transcripts behind a baseline, from its session refs.

    One session can have many files: each subagent run writes its own.

    Returns:
        The exit code.

    Raises:
        ForgeError: The baseline was graded from the hub, which has no local file.
    """
    subject = _subject(args)
    baseline = Forge(args.store).baseline(subject, args.at, require_gradeable=False)
    source = baseline["sources"]["transcripts"]
    if "session_refs" not in source:
        message = "this baseline is graded from the hub: run hub-call for its window"
        raise ForgeError(message)
    window = Window(baseline["window"]["start"], baseline["window"]["end"])
    settings, refs = _transcript_settings(), set(source["session_refs"])
    found: set[str] = set()
    for path in _transcript_files(settings, window):
        tallies = collect([path], window, settings).tallies
        here = refs.intersection(map(session_ref, tallies.get(subject) or ()))
        found |= here
        for ref in sorted(here):
            print(f"{ref} {path}")
    print(f"{len(found)} of {len(refs)} sessions found on this host")
    return EXIT_OK


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scripts.forge", description=__doc__.splitlines()[0] if __doc__ else ""
    )
    parser.add_argument("--store", type=Path, default=DEFAULT_STORE)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, handler in (("hub-call", cmd_hub_call), ("build", cmd_build)):
        command = commands.add_parser(name)
        command.set_defaults(handler=handler)
        command.add_argument("--start", required=True)
        command.add_argument("--end", required=True)
        if name == "build":
            command.add_argument("--hub-results", type=Path, required=True)
            command.add_argument("--limit", type=int, default=TOP_LIMIT)
    commands.add_parser("list").set_defaults(handler=cmd_list)
    for name, handler in (("get", cmd_get), ("check", cmd_check), ("sources", cmd_sources)):
        command = commands.add_parser(name)
        command.set_defaults(handler=handler)
        command.add_argument("--kind", required=True)
        command.add_argument("--name", required=True)
        command.add_argument("--effort", default="")
        command.add_argument("--at", required=True)
        if name == "get":
            command.add_argument("--allow-ungradeable", action="store_true")
        if name == "check":
            command.add_argument("--candidate", required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command.

    Returns:
        The exit code.
    """
    args = _parser().parse_args(argv)
    try:
        return int(args.handler(args))
    except ForgeError as exc:
        _note(str(exc))
        return exc.exit_code
    except OSError as exc:
        _note(f"file error: {exc}")
        return EXIT_CONFIG


if __name__ == "__main__":
    sys.exit(main())
