"""Which commands the build rule proves, doubts, and ignores (PR #8691).

PR #8691 moved build detection out of commands.py into builds.py and split
the result into clear builds (a known command form) and unclear ones (a build
word in an unknown form). judge_build settles a build claim only from the
clear list and refuses it when the newest build word is unclear, so the split
itself is the behavior that needs proof. The shipped tests for the change
cover only its read count and caching, not this classification.
"""

from __future__ import annotations

import pytest

from scripts.receipts.builds import find_builds
from scripts.receipts.shell import parse
from tests.lib.expectations import expect_equal


def _kinds(command: str) -> tuple[int, int]:
    builds = find_builds(parse(command))
    return len(builds.clear), len(builds.unclear)


@pytest.mark.parametrize(
    "command",
    [
        "dotnet build",
        "dotnet publish -c Release",
        "cargo build",
        "cargo +nightly build",
        "npm run build",
        "npm --prefix web run build",
        "pnpm build",
        "yarn build",
        "bun run build",
        "make",
        "make build",
        "make -C web build",
        "gradle build",
        "mvn package",
        "tsc",
        "cmake --build .",
        "go build ./...",
        "docker build .",
        "docker compose build",
        "next build",
        "vite build",
        "swift build",
        "uv build",
    ],
)
def test_a_known_form_is_a_clear_build(command: str) -> None:
    """A command in a known form proves a build ran."""
    clear, unclear = _kinds(command)
    expect_equal(clear, 1)
    expect_equal(unclear, 0)


@pytest.mark.parametrize(
    "command",
    [
        # A task runner task that can build, in a form the rule cannot prove.
        "./gradlew assembleDebug",
        "gradlew check",
        "turbo build",
        "nx build web",
        "mvn verify",
        # Builds the images, but the segment itself starts services.
        "docker compose up --build",
        # A script or a make invocation whose target is unknown.
        "build.sh",
        "make -j8 -C web build",
        "make -j4",
        "make FOO=1",
        # The word "build" names a package, not a verb.
        "npm install build",
        "uv add build",
        "cargo test build",
        # A script runner can still build after one of these flags, so the
        # zero exit status settles nothing either way.
        "npm run build --if-present",
        "npm run build -- --dry-run",
    ],
)
def test_an_unknown_form_is_only_a_doubt(command: str) -> None:
    """A build word in an unknown form proves nothing and settles nothing."""
    clear, unclear = _kinds(command)
    expect_equal(clear, 0)
    expect_equal(unclear, 1)


@pytest.mark.parametrize(
    "command",
    [
        "dotnet test",
        "cargo test",
        "npm run test",
        "make test",
        "gradle test",
        "mvn test",
        "cmake .",
        "gradle unknownTask",
        "echo build",
        "git status",
        # Dry runs and question mode run no build at all (commands.is_dry_run).
        "make -n build",
        "make -q build",
        "gradle -m build",
        "dotnet build --dry-run",
    ],
)
def test_no_build_word_counts_as_a_build(command: str) -> None:
    """Tests, dry runs, and other verbs are neither clear nor unclear builds."""
    clear, unclear = _kinds(command)
    expect_equal(clear, 0)
    expect_equal(unclear, 0)
