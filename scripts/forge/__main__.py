"""The Forge: versioned behavior profiles that fidelity tests grade against.

Usage::

    uv run python -m scripts.forge hub-call --start D --end D
    uv run python -m scripts.forge build --start D --end D --hub-results FILE
    uv run python -m scripts.forge list
    uv run python -m scripts.forge get --kind skill --name review --at D
    uv run python -m scripts.forge check --kind skill --name review --at D --candidate V
    uv run python -m scripts.forge sources --kind skill --name review --at D

Exit codes: 0 the answer is on stdout, 1 the baseline is not gradeable or the
candidate differs from it, 2 the input or the store is unusable.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from scripts.forge.build import build_all, catalog, current_picks
from scripts.forge.hub import hub_call, parse_results
from scripts.forge.measure import compare, holds
from scripts.forge.schema import ForgeError, NotGradeableError, Subject, Window
from scripts.forge.store import Forge
from scripts.forge.transcripts import collect, session_ref, transcript_paths

if TYPE_CHECKING:
    from collections.abc import Sequence

    from scripts.forge.schema import Check, Profile
    from scripts.friction_judge.schema import TranscriptSettings

EXIT_OK = 0
EXIT_LOGIC = 1
EXIT_CONFIG = 2

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_STORE = REPO_ROOT / ".project-toolkit/factory/forge"
ROUTER = REPO_ROOT / ".project-toolkit/factory/router/router.yaml"
JUDGE_CONFIG = REPO_ROOT / ".project-toolkit/operations/friction-judge/config.json"
PLUGIN = REPO_ROOT / "src/claude"
TOP_LIMIT = 10


def grade(baseline: Profile, candidate: Profile) -> tuple[bool, list[Check]]:
    """Grade a candidate against a baseline. This is the fidelity test.

    Returns:
        Whether the candidate behaves like the baseline, and each check.

    Raises:
        ForgeError: The two profiles were measured from different stores.
    """
    if baseline["graded_source"] != candidate["graded_source"]:
        message = (
            f"baseline is from {baseline['graded_source']}, "
            f"candidate is from {candidate['graded_source']}"
        )
        raise ForgeError(message)
    checks = compare(baseline["metrics"], candidate["metrics"])
    return holds(checks), checks


def _print(value: object) -> None:
    print(json.dumps(value, indent=2, sort_keys=True))


def _closed_window(args: argparse.Namespace) -> Window:
    window = Window.parse(args.start, args.end)
    if window.end > datetime.now(UTC).date().isoformat():
        message = f"window is still open: it ends {window.end}"
        raise ForgeError(message)
    return window


def _transcript_settings() -> TranscriptSettings:
    config = json.loads(JUDGE_CONFIG.read_text(encoding="utf-8"))
    settings: TranscriptSettings = config["sources"]["transcripts"]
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
        ForgeError: The hub results are unusable, or no subject was seen.
    """
    window = _closed_window(args)
    picks = current_picks(ROUTER)
    try:
        saved = json.loads(args.hub_results.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        message = f"hub results unreadable: {exc}"
        raise ForgeError(message) from exc
    hub = parse_results(saved, picks, window)
    settings = _transcript_settings()
    tallies = collect(_transcript_files(settings, window), window, settings)
    profiles = build_all(window, tallies, hub, picks, catalog(PLUGIN), args.limit)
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
    store = Forge(args.store)
    _print(store.baseline(_subject(args), args.at, require_gradeable=not args.allow_ungradeable))
    return EXIT_OK


def cmd_check(args: argparse.Namespace) -> int:
    """Grade a stored candidate version against the baseline at a date.

    Returns:
        The exit code.
    """
    store, subject = Forge(args.store), _subject(args)
    baseline = store.baseline(subject, args.at)
    same, checks = grade(baseline, store.load(subject, args.candidate))
    _print({"baseline": baseline["version"], "digest": baseline["digest"], "checks": checks})
    return EXIT_OK if same else EXIT_LOGIC


def cmd_sources(args: argparse.Namespace) -> int:
    """Print the local transcripts behind a baseline, from its session refs.

    Returns:
        The exit code.

    Raises:
        ForgeError: The baseline was graded from the hub, which has no local file.
    """
    baseline = Forge(args.store).baseline(_subject(args), args.at, require_gradeable=False)
    refs = set(baseline["sources"]["transcripts"].get("session_refs", []))
    if not refs:
        message = "this baseline is graded from the hub: run hub-call for its window"
        raise ForgeError(message)
    window = Window(baseline["window"]["start"], baseline["window"]["end"])
    found = {
        ref: path
        for path in _transcript_files(_transcript_settings(), window)
        if (ref := session_ref(path.stem)) in refs
    }
    for ref, path in sorted(found.items()):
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
    except NotGradeableError as exc:
        print(f"forge: {exc}", file=sys.stderr)
        return EXIT_LOGIC
    except ForgeError as exc:
        print(f"forge: {exc}", file=sys.stderr)
        return EXIT_CONFIG


if __name__ == "__main__":
    sys.exit(main())
