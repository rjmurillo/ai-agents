"""Tests for the socket filter, run in a small interpreter of its program."""

from __future__ import annotations

import errno
import struct

import pytest

from scripts.oneshot_cases.socket_filter import MACHINES, build_filter
from tests.lib.expectations import expect_equal

ALLOW, KILL, REFUSE = 0x7FFF0000, 0x80000000, 0x00050000
LOAD, IF_EQUAL, IF_BIT = 0x20, 0x15, 0x45


def judge(machine: str, number: int, first: int = 0, arch: int | None = None) -> int:
    """Run the program on one call, as the kernel does.

    Returns:
        The verdict.
    """
    data = struct.pack("=IIQQ", number, arch or MACHINES[machine].arch, 0, first)
    steps = list(struct.iter_unpack("=HBBI", build_filter(machine)))
    held = place = 0
    while True:
        code, skip_if, skip_else, value = steps[place]
        place += 1
        if code == LOAD:
            held = struct.unpack_from("=I", data, value)[0]
        elif code == IF_EQUAL:
            place += skip_if if held == value else skip_else
        elif code == IF_BIT:
            place += skip_if if held & value else skip_else
        else:
            return int(value)


@pytest.mark.parametrize("machine", MACHINES)
def test_each_kind_of_call_gets_its_verdict(machine: str) -> None:
    calls = MACHINES[machine]
    for family in range(64):
        want = ALLOW if family in {1, 2, 10, 16} else REFUSE | errno.EAFNOSUPPORT
        expect_equal((family, judge(machine, calls.socket, family)), (family, want))
    for number in calls.keyring:
        expect_equal(judge(machine, number), REFUSE | errno.EPERM)
    expect_equal(judge(machine, 425), REFUSE | errno.ENOSYS)
    expect_equal(judge(machine, 0), ALLOW)


@pytest.mark.parametrize("machine", MACHINES)
def test_no_other_table_of_calls_is_open(machine: str) -> None:
    socket = MACHINES[machine].socket
    expect_equal(judge(machine, socket | 0x40000000, 40), REFUSE | errno.ENOSYS)
    expect_equal(judge(machine, 102, 1, arch=0x40000003), KILL)


def test_an_unknown_machine_gets_no_filter() -> None:
    with pytest.raises(ValueError, match="'sparc64'"):
        build_filter("sparc64")
