"""The detached half of a loop job: run one command and keep its exit code.

``loop_job`` starts this file with the job's lock as open file 3. It takes its own
session, so a harness that stops the starting command does not stop the job.
The lock stays held for as long as this process lives. Open file 4 is a second lock that
the command holds too, so the command is still known when only this process was killed.
Run it only through ``loop_job``:
    python loop_job_runner.py RESULT_FILE COMMAND [ARGUMENT ...]
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

CANNOT_START = 127
LOCK_FILE = 3


def run(command: list[str]) -> int:
    """Run the command to its end.

    Returns:
        Its exit code, the negative signal number when a signal stopped it, or 127
        when it cannot start.
    """
    try:
        # A process that the command leaves behind must not hold the lock.
        close_lock = [(os.POSIX_SPAWN_CLOSE, LOCK_FILE)]
        child = os.posix_spawnp(command[0], command, os.environ, file_actions=close_lock)
    except OSError as exc:
        print(f"cannot start {command[0]}: {exc}", file=sys.stderr, flush=True)
        return CANNOT_START
    return os.waitstatus_to_exitcode(os.waitpid(child, 0)[1])


def main(argv: list[str]) -> None:
    os.setsid()
    result, *command = argv
    target = Path(result)
    draft = target.with_suffix(".tmp")
    draft.write_text(json.dumps({"exit_code": run(command)}), encoding="utf-8")
    draft.replace(target)


if __name__ == "__main__":
    main(sys.argv[1:])
