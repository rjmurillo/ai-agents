"""Give bubblewrap a filter for the system calls that a namespace does not cover.

A network namespace holds IP and unix sockets. It does not hold ``AF_VSOCK``, so a
sandboxed process could still reach a listener on the host or in a virtual machine
(shown on Linux 7.0, 2026-12-28). The filter allows the socket families that stay
in the namespace, and refuses the rest. It refuses ``io_uring``, which can open a
socket without the ``socket`` call, and the kernel keyring, which can hold a
secret of the host's session.
"""

from __future__ import annotations

import errno
import platform
import struct
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Sequence


class Calls(NamedTuple):
    """The audit id of a machine type, and its numbers for the filtered calls."""

    arch: int
    socket: int
    keyring: tuple[int, int, int]


MACHINES = {
    "x86_64": Calls(0xC000003E, 41, (248, 249, 250)),
    "aarch64": Calls(0xC00000B7, 198, (217, 218, 219)),
}
IO_URING_SETUP = 425
#: x86_64 has a second table of calls, and this bit selects it.
OTHER_TABLE = 0x40000000
#: Unix, IPv4, IPv6, and netlink, as Linux numbers them.
FAMILIES = (1, 2, 10, 16)
# Where the kernel puts the call number, the machine type, and the first argument.
NUMBER, ARCH, FIRST_ARGUMENT = 0, 4, 16
LOAD, IF_EQUAL, IF_BIT, RETURN = 0x20, 0x15, 0x45, 0x06
#: ``exec`` keeps the process id, so a time limit still stops bubblewrap itself.
WITH_FILTER = 'exec 9< <(printf "$0"); name=$1; shift; exec "$name" --seccomp 9 "$@"'
ALLOW, REFUSE, KILL = 0x7FFF0000, 0x00050000, 0x80000000


def _step(code: int, value: int, skip_if: int = 0, skip_else: int = 0) -> bytes:
    return struct.pack("=HBBI", code, skip_if, skip_else, value)


def _refuse_if(code: int, value: int, error: int) -> bytes:
    return _step(code, value, 0, 1) + _step(RETURN, REFUSE | error)


def build_filter(machine: str) -> bytes:
    """Write the filter program for one machine type.

    Returns:
        The program, in the form that ``bwrap --seccomp`` reads.

    Raises:
        ValueError: The numbers of the calls are not known for this machine type.
    """
    if machine not in MACHINES:
        message = f"no socket filter for the machine type {machine!r}"
        raise ValueError(message)
    calls = MACHINES[machine]
    program = _step(LOAD, ARCH) + _step(IF_EQUAL, calls.arch, 1, 0) + _step(RETURN, KILL)
    program += _step(LOAD, NUMBER) + _refuse_if(IF_BIT, OTHER_TABLE, errno.ENOSYS)
    program += _refuse_if(IF_EQUAL, IO_URING_SETUP, errno.ENOSYS)
    for number in calls.keyring:
        program += _refuse_if(IF_EQUAL, number, errno.EPERM)
    program += _step(IF_EQUAL, calls.socket, 1, 0) + _step(RETURN, ALLOW)
    program += _step(LOAD, FIRST_ARGUMENT)
    for family in FAMILIES:
        program += _step(IF_EQUAL, family, 0, 1) + _step(RETURN, ALLOW)
    return program + _step(RETURN, REFUSE | errno.EAFNOSUPPORT)


def guarded(argv: Sequence[str]) -> list[str]:
    """Put the filter into a bubblewrap command.

    Returns:
        A command that becomes the given one, with the filter in an open pipe.
    """
    program = "".join(f"\\{byte:03o}" for byte in build_filter(platform.machine()))
    return ["/bin/bash", "-c", WITH_FILTER, program, *argv]
