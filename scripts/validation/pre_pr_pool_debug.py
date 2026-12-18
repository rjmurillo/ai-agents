"""``PRE_PR_POOL_DEBUG=1``: print the debug records of the gate pool on standard error.

Where a pool module turns an error into a fallback, it prints a one-line note
and logs a debug record that holds the traceback. Nothing shows a debug record
by default, so the note is all that a run prints. With the variable set to 1,
the caller and each worker print the records too. A worker holds its gate's
standard error, so its records arrive with that gate's output.

The pool modules get the one logger named here, so the one switch covers each
record.
"""

from __future__ import annotations

import logging
import os
import sys

#: Set this variable to ``1`` to print the pool's debug records.
DEBUG_ENV = "PRE_PR_POOL_DEBUG"

#: The name of the one logger of the pool modules.
LOGGER = "scripts.validation.pre_pr_pool"
logger = logging.getLogger(LOGGER)


class _OnStderr(logging.Handler):
    """Write each record where ``sys.stderr`` points when the record arrives."""

    def emit(self, record: logging.LogRecord) -> None:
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
