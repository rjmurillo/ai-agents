"""Score a hook with pytest and publish its JUnit report and corpus identity."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

import pytest


def _collection_sources(session: pytest.Session) -> set[Path]:
    paths = {item.path for item in session.items}
    for plugin in session.config.pluginmanager.get_plugins():
        module_path = getattr(plugin, "__file__", "")
        if module_path:
            path = Path(module_path)
            if path.name == "conftest.py":
                paths.add(path)
    if session.config.inipath:
        paths.add(session.config.inipath)
    return paths


class _Corpus:
    def __init__(self, sources: list[Path]) -> None:
        self._sources = sources
        self._identity = ""
        self._collected: set[str] = set()
        self._measured: set[str] = set()

    def pytest_collection_finish(self, session: pytest.Session) -> None:
        """Capture the inputs to the selected tests before pytest runs them."""
        if not session.items:
            return
        root = session.config.rootpath.resolve()
        paths = {path.resolve() for path in {*self._sources, *_collection_sources(session)}}
        sources = {
            path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in paths
        }
        self._collected = {item.nodeid for item in session.items}
        corpus = {"sources": sources, "node_ids": sorted(self._collected)}
        encoded = json.dumps(corpus, sort_keys=True, separators=(",", ":")).encode("utf-8")
        self._identity = hashlib.sha256(encoded).hexdigest()

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        """Record a measurement only when pytest reports the test body."""
        if report.when == "call":
            self._measured.add(report.nodeid)

    def publish(self, report: Path, output: Path) -> bool:
        """Publish a complete report atomically.

        Returns:
            Whether the report was written.
        """
        if not self._identity or self._collected != self._measured:
            return False
        payload = {
            "fixture_set_sha": self._identity,
            "junit_xml": report.read_text(encoding="utf-8"),
        }
        report.write_text(json.dumps(payload) + "\n", encoding="utf-8")
        report.replace(output)
        return True


def _score(args: argparse.Namespace) -> int:
    pytest_args = args.pytest_args
    if pytest_args[:1] == ["--"]:
        pytest_args = pytest_args[1:]
    corpus = _Corpus(args.source)
    with tempfile.TemporaryDirectory(prefix=".hook-eval-", dir=args.output.parent) as work:
        report = Path(work) / "junit.xml"
        code = pytest.main([f"--junitxml={report}", *pytest_args], plugins=[corpus])
        if code in {pytest.ExitCode.OK, pytest.ExitCode.TESTS_FAILED} and not corpus.publish(
            report, args.output
        ):
            print("ERROR: hook scorer requires a complete, local pytest run", file=sys.stderr)
            return 2
    return int(code)


def main(argv: list[str] | None = None) -> int:
    """Run the hook scorer CLI.

    Returns:
        The pytest exit code, or 2 on a reporting failure.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--source", action="append", type=Path, default=[])
    parser.add_argument("pytest_args", nargs=argparse.REMAINDER, help="pytest arguments after --")
    try:
        return _score(parser.parse_args(argv))
    except (OSError, ValueError) as exc:
        print(f"ERROR: hook corpus report: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
