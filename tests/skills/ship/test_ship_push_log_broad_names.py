"""Names such as ``AWS_CREDS`` and bare API keys are masked in the saved push log."""

from __future__ import annotations

import pytest

from tests.require_support import require as verify
from tests.skills.ship.test_ship_push_log import install_redactor

VALUE = "abc123"
# Key shapes are joined from parts, so that no scanner reads this file as a leak.
LINES = [
    "AWS_CREDS=" + VALUE * 2,
    "SLACK_WEBHOOK_URL=https://hooks.slack" + ".com/services/T0/B0/" + VALUE,
    "sent sk-" + "ant-api03-" + VALUE * 4,
    "sent sk-" + "proj-" + VALUE * 4,
    "sent AI" + "zaSy" + VALUE * 6,
    "AWS_CREDS:\n  " + VALUE * 2,
    "credentials:\n  password: " + VALUE * 2,
    "  credentials:\npassword:\n  " + VALUE * 2,
    "token:\n  AWS_CREDS:\n    " + VALUE * 2,
]


@pytest.fixture(autouse=True)
def _redactor(fakes):
    install_redactor(fakes)


@pytest.mark.parametrize("line", LINES)
def test_a_broad_name_or_bare_key_is_removed(scripts, tmp_path, line):
    stdout = f"{line}\nFAILED tests/test_x.py::test_token\n"
    path, cause = scripts[3].create_mod.write_push_log(tmp_path, "push", ["exit 1", stdout, ""])
    verify(not cause, cause)
    log = (tmp_path / path).read_text(encoding="utf-8")
    verify(VALUE not in log, log)
    verify("FAILED tests/test_x.py::test_token\n" in log, log)
