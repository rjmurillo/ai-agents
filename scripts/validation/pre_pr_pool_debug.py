"""``PRE_PR_POOL_DEBUG=1``: print the debug records of the gate pool on standard error.

``pre_pr_pool``, ``pre_pr_pooled_gate``, ``pre_pr_pool_worker`` and
``pre_pr_jobs`` log a debug record that holds the traceback where they catch
an error and print a note for it. ``tests/validation/test_pre_pr_pool_debug.py``
fails for a handler in those modules that prints a note and logs no record.
Some places log a record and print no note, for example a gate that raises in
a worker, whose error goes back to the caller as the gate's result.
``pre_pr_pool_stop`` logs one record and prints no note: the caller could not
rename the pool's directory and removed it in place. The rest of that module
and ``pre_pr_pool_children`` log no record: the code that records and stops
child processes passes over an OS error and goes on.

Nothing shows a debug record by default. With the variable set to 1, the
caller and each worker print the records too. A worker holds its gate's
standard error, so its records arrive with that gate's output: a gate that
raises in a worker then has a traceback in its standard error that the same
gate does not have in a serial run.

Each module that logs gets the one logger named here, so the one switch
covers each record.
"""

from __future__ import annotations

import contextlib
import logging
import os
import sys

#: Set this variable to ``1`` to print the pool's debug records.
DEBUG_ENV = "PRE_PR_POOL_DEBUG"

#: The name of the one logger of the pool modules.
LOGGER = "scripts.validation.pre_pr_pool"
logger = logging.getLogger(LOGGER)


class _OnStderr(logging.Handler):
    """Write each record where ``sys.stderr`` points when the record arrives.

    A standard error that refuses the record, or that is closed, does not
    raise in the code that logs: a debug record must not change what a run
    does. The record is then lost, because standard error is the one place
    that shows it.
    """

    def emit(self, record: logging.LogRecord) -> None:
        with contextlib.suppress(OSError, ValueError):
            print(self.format(record), file=sys.stderr)


def show_debug_records() -> None:
    """Print this process's pool debug records when ``DEBUG_ENV`` is ``1``.

    A second call in one process adds no second handler.
    """
    if os.environ.get(DEBUG_ENV) != "1" or logger.handlers:
        return
    handler = _OnStderr()
    handler.setFormatter(logging.Formatter("DEBUG %(module)s: %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
