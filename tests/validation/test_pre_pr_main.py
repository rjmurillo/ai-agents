"""Integration tests for the scripts.validation.pre_pr main entry point.

Split from tests/test_validation_pre_pr.py (issue #6211).
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from scripts.validation.pre_pr import main
from tests.lib.expectations import expect_equal
from tests.validation.pre_pr_main_helpers import sequence_with_passing_gates


class TestMain:
    """Integration tests for main entry point. Every gate is a stub."""

    @pytest.mark.parametrize(
        "slow_gate",
        ["YAML Style Validation", "Path Normalization", "Agent Drift Detection"],
    )
    def test_quick_mode_skips_slow_checks(self, slow_gate: str) -> None:
        """A slow gate that fails blocks a full run and does not run in quick mode."""
        stubs = sequence_with_passing_gates(failing=slow_gate)
        with patch("pre_pr_sequence._SEQUENCE", new=stubs):
            expect_equal(main([]), 1)
            expect_equal(main(["--quick"]), 0)
