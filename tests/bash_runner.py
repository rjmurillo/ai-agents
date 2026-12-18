"""One subprocess call site for tests that replay a command from a guide.

Tests that run a shell block from a guide, or a skill script from an install
layout, share this runner instead of each owning a ``subprocess.run`` call.
The runner lives in ``evals/workflow_value/forge/runner.py``. This module
re-exports it so existing test imports keep working.
"""

from __future__ import annotations

from evals.workflow_value.forge.runner import CommandResult, run_attached, run_command

__all__ = ["CommandResult", "run_attached", "run_command"]
