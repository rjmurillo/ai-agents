#!/usr/bin/python3
"""The git transport for https inside the sandbox: the one URL is the local bare clone."""

import asyncio
import os
import sys

ORIGIN = os.environ.get("LOOP_PROOF_ORIGIN", "/srv/origin.git")
URL = "https://github.com/rjmurillo/ai-agents"


async def _serve(service: str) -> int:
    git = await asyncio.create_subprocess_exec("git", service.removeprefix("git-"), ORIGIN)
    return await git.wait()


def main() -> int:
    if sys.argv[2].removesuffix("/").removesuffix(".git").lower() != URL:
        print(f"fatal: unable to access '{sys.argv[2]}': no such host", file=sys.stderr)
        return 128
    # Read without a buffer: git talks to the service on the same input next.
    with open(0, "rb", buffering=0, closefd=False) as calls:
        while line := calls.readline():
            command = line.decode().strip()
            if command.startswith("connect "):
                os.write(1, b"\n")
                return asyncio.run(_serve(command.split()[1]))
            if command == "capabilities":
                os.write(1, b"connect\n\n")
            elif not command:
                break
    return 0


if __name__ == "__main__":
    sys.exit(main())
