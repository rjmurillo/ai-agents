"""pre_pr suppresses its banners when it runs as a hook job or fails.

Split from tests/test_validation_pre_pr.py (issue #6211). This file
holds the runs that must not print the guidance. test_pre_pr_banner_shown.py
holds the runs that must.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest

from scripts.validation.pre_pr import main
from tests.validation.pre_pr_main_helpers import (
    sequence_with_failing_python_syntax,
    sequence_with_passing_gates,
)


class TestHookModeBanner:
    """Hook mode and failed runs suppress the banner. Issue #4506.

    The rationale, and what SKIP_AUTOFIX=1 marks, is in the class of the same
    name in test_pre_pr_banner_shown.py.
    """

    @patch(
        "pre_pr_sequence._SEQUENCE",
        new_callable=sequence_with_passing_gates,
    )
    def test_hook_mode_does_not_print_pr_ready_banner(
        self,
        _mock_sequence: Any,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """SKIP_AUTOFIX=1 (hook mode) must suppress the PR-ready banner. Issue #4506."""
        with patch.dict("os.environ", {"SKIP_AUTOFIX": "1"}):
            result = main(["--quick"])

        assert result == 0
        captured = capsys.readouterr()
        assert "Verify the push landed" not in captured.out
        assert "sibling hook jobs" in captured.out

    @patch(
        "pre_pr_sequence._SEQUENCE",
        new_callable=sequence_with_failing_python_syntax,
    )
    def test_hook_mode_failure_does_not_print_either_banner(
        self,
        _mock_sequence: Any,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """A failing run in hook mode must not print either banner."""
        with patch.dict("os.environ", {"SKIP_AUTOFIX": "1"}):
            result = main(["--quick"])

        assert result == 1
        captured = capsys.readouterr()
        assert "Verify the push landed" not in captured.out
        assert "sibling hook jobs" not in captured.out
