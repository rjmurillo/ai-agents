#!/usr/bin/python3
"""The ``gh`` program of this host: it sends each call to the service on a socket."""

import asyncio
import json
import os
import socket
import sys
from pathlib import Path
from typing import Any

Value = Any  # any JSON value
SOCKET = os.environ.get("GH_SERVICE_SOCKET", "/srv/github/gh.sock")
FILE_FLAGS = {"--body-file", "--input", "--notes-file"}


def _files(args: list[str]) -> dict[str, str]:
    """Read each file that the call names, because the server cannot see it.

    Returns:
        The texts by file name.
    """
    files: dict[str, str] = {}
    for index, arg in enumerate(args):
        flag, _, name = arg.partition("=")
        if flag in FILE_FLAGS or (arg == "-F" and args[0] != "api"):
            name = name or args[index + 1]
        elif arg in {"-F", "--field"} and "=@" in args[index + 1]:
            name = args[index + 1].partition("=@")[2]
        else:
            continue
        files[name] = sys.stdin.read() if name == "-" else Path(name).read_text(encoding="utf-8")
    return files


async def _branch() -> str:
    pipe = asyncio.subprocess.PIPE
    git = await asyncio.create_subprocess_exec(
        "git", "branch", "--show-current", stdout=pipe, stderr=pipe
    )
    return (await git.communicate())[0].decode().strip()


async def _filtered(text: str, jq: str) -> tuple[int, str]:
    pipe = asyncio.subprocess.PIPE
    program = await asyncio.create_subprocess_exec("jq", "-rc", jq, stdin=pipe, stdout=pipe)
    out = (await program.communicate(text.encode()))[0].decode()
    return min(int(program.returncode or 0), 1), out


def _send(call: dict[str, Value]) -> dict[str, Value]:
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as link:
        link.connect(SOCKET)
        link.sendall(json.dumps(call).encode() + b"\n")
        link.shutdown(socket.SHUT_WR)
        with link.makefile("rb") as reply:
            answer: dict[str, Value] = json.load(reply)
    return answer


def main() -> int:
    args = sys.argv[1:]
    try:
        files = _files(args)
    except (OSError, UnicodeDecodeError, IndexError) as exc:
        print(exc, file=sys.stderr)
        return 1
    answer = _send({"args": args, "files": files, "branch": asyncio.run(_branch())})
    code, out = int(answer["code"]), str(answer["stdout"])
    if answer["jq"] is not None:
        code, out = asyncio.run(_filtered(out, answer["jq"]))
    sys.stdout.write(out)
    sys.stderr.write(answer["stderr"])
    return code


if __name__ == "__main__":
    sys.exit(main())
