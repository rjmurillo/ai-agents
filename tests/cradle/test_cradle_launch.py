"""Tests for a command that the runner starts on the host."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.cradle import tree
from scripts.cradle.proxy import GatewayLog
from scripts.cradle.run import judge_status
from scripts.cradle.sandbox import CradleError
from scripts.cradle.stream import read_transcript
from scripts.cradle.tree import Limit, copied_to, launch
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path


def test_a_command_cannot_change_what_it_said(tmp_path: Path) -> None:
    doors = "for door in '>' '<' '<>'; do (eval \"exec 3$door/proc/$$/fd/1\") || echo shut; done"
    done = launch(["sh", "-c", f"echo first; {doors} 2>/dev/null"], "", tmp_path, Limit(10))
    expect_equal((done.code, done.stream), (0, b"first\n" + 3 * b"shut\n"))


LONG_THEN_HANG = "yes 0123456789 | head -c 20000000; exec sleep 30"


def test_a_killed_run_keeps_the_end_of_a_long_output(tmp_path: Path) -> None:
    done = launch(["sh", "-c", LONG_THEN_HANG], "", tmp_path, Limit(2))
    expect_equal((done.code, done.fault), (None, ""))
    expect(len(done.stream) > len(b"0123456789\n") * 1000, "the output is short")
    whole = b"0123456789\n" * (len(done.stream) // 11 + 1)
    expect(whole.startswith(done.stream), "the output has a hole")


def test_a_long_output_arrives_whole(tmp_path: Path) -> None:
    done = launch(["head", "-c", "3000000", "/dev/zero"], "", tmp_path, Limit(30))
    expect_equal((done.code, len(done.stream)), (0, 3_000_000))


def test_a_killed_run_keeps_its_output(tmp_path: Path) -> None:
    done = launch(["sh", "-c", "cat; echo err >&2; exec sleep 30"], "in\n", tmp_path, Limit(0.5))
    expect_equal((done.code, done.stream, done.stderr), (None, b"in\n", "err\n"))


def test_an_endless_output_ends_the_run_as_a_fault_of_the_host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    limit = 1_000_000
    monkeypatch.setattr(tree, "MAX_OUTPUT_BYTES", limit)
    done = launch(["sh", "-c", "exec yes"], "", tmp_path, Limit(30))
    expect(done.code not in {0, None}, f"the command ran on: {done.code}")
    expect(len(done.stream) <= limit, "the output has no limit")
    status, why = judge_status(done, read_transcript(b""), GatewayLog(9))
    expect_equal((status, why), ("infrastructure_error", "the stdout is longer than 1000000 bytes"))


def test_a_copy_that_cannot_be_written_does_not_block_the_writer(tmp_path: Path) -> None:
    faults: list[str] = []
    with copied_to(tmp_path / "none/stdout", faults) as end:
        end.settimeout(10)
        with pytest.raises(BrokenPipeError):
            end.sendall(b"x" * 50_000_000)
    expect_equal(faults, ["the host could not write the stdout: FileNotFoundError"])


def test_a_command_ends_with_its_own_code(tmp_path: Path) -> None:
    expect_equal(launch(["sh", "-c", "exit 7"], "", tmp_path, Limit(10)).code, 7)


def test_the_host_environment_does_not_reach_a_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CRADLE_CANARY", "canary")
    seen = launch(["env"], "", tmp_path, Limit(10)).stream.decode()
    expect("canary" not in seen, seen)


def test_a_command_that_cannot_start_is_no_timeout(tmp_path: Path) -> None:
    with pytest.raises(CradleError):
        launch(["true"] * 3_000_000, "", tmp_path, Limit(10))
