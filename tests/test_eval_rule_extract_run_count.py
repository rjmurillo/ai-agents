"""Black-box eval for the rule extraction run floor (issue #7683)."""

import errno
import json
import sys
from pathlib import Path

import pytest

from scripts.run_with_receipt_child import run_child

_OPTIMIZER = Path(__file__).resolve().parents[1] / "scripts/eval/optimize-artifact.py"
_EXIT_CONFIG = 2
_LINK_UNAVAILABLE_ERRNOS = {errno.ENOSYS, errno.ENOTSUP, errno.EOPNOTSUPP, errno.EXDEV}
_LINK_UNAVAILABLE_WINERRORS = {1, 50, 1314}  # Invalid function, unsupported, privilege not held.


@pytest.fixture
def reports(tmp_path):
    scores = {"activation_score": 5, "citation_score": 5, "behavior_score": 5}
    result = {"scores": scores}
    scenarios = [{"id": "S1", "mechanisms": {"full": result}}]
    sampled = [
        {"id": "S1", "mechanisms": {"full": {"scores": scores, "score_samples": [scores, scores]}}}
    ]

    def envelope(second):
        return {
            "run": {"timestamp_utc": f"2026-12-19T12:00:0{second}+00:00"},
            "rules": {"alpha": {"scenarios": scenarios}},
        }

    payloads = {
        "bare": scenarios,
        "bare_twin": scenarios,
        "sampled": sampled,
        "envelope_a": envelope(1),
        "envelope_b": envelope(2),
        "envelope_copy": envelope(1),
    }
    paths = {}
    for name, payload in payloads.items():
        path = tmp_path / f"{name}.json"
        path.write_text(
            json.dumps(payload, indent=2 if name == "envelope_copy" else None), encoding="utf-8"
        )
        paths[name] = path
    return paths


def _extract(paths):
    code, capture, _ = run_child(
        [sys.executable, str(_OPTIMIZER), "extract", "--kind", "rule", "--input", *map(str, paths)],
        timeout_seconds=10,
    )
    return code, capture.stream_bytes("out").decode("utf-8")


def _check_config_error(code, stdout, message):
    if code != _EXIT_CONFIG:
        pytest.fail(f"expected exit {_EXIT_CONFIG}, got {code}: {stdout}")
    diagnostic = json.loads(stdout)
    if (
        diagnostic["type"] != "ConfigError"
        or message not in diagnostic["error"]
        or "results" in diagnostic
    ):
        pytest.fail(f"expected a configuration error containing {message!r}: {stdout}")


@pytest.mark.parametrize(
    ("names", "task_id"),
    [
        (("bare", "bare_twin"), "S1"),
        (("envelope_a", "envelope_b"), "alpha::S1"),
    ],
    ids=("two-legacy-reports-with-equal-scores", "two-timestamped-reports"),
)
def test_extract_accepts_two_reports(reports, names, task_id):
    code, stdout = _extract([reports[name] for name in names])

    if code != 0 or json.loads(stdout)["results"] != {task_id: True}:
        pytest.fail(f"expected a successful extraction of {task_id}: {stdout}")


@pytest.mark.parametrize(
    "names",
    [
        ("bare",),
        ("sampled",),
        ("envelope_a",),
        ("bare", "bare"),
        ("envelope_a", "envelope_copy"),
        ("envelope_a", "envelope_b", "envelope_copy"),
    ],
    ids=(
        "one-array",
        "one-with-judge-repeats",
        "one-envelope",
        "repeated-path",
        "copy",
        "extra-copy",
    ),
)
def test_extract_refuses_too_few_or_reused_reports(reports, names):
    code, stdout = _extract([reports[name] for name in names])

    _check_config_error(code, stdout, "at least two" if len(names) == 1 else "duplicate")


@pytest.mark.parametrize("link_method", ["symlink_to", "hardlink_to"])
def test_extract_refuses_an_alias_of_the_same_report(reports, tmp_path, link_method):
    alias = tmp_path / "alias.json"
    try:
        getattr(alias, link_method)(reports["bare"])
    except (NotImplementedError, PermissionError) as exc:
        pytest.skip(f"{link_method} unavailable: {exc}")
    except OSError as exc:
        if (
            exc.errno not in _LINK_UNAVAILABLE_ERRNOS
            and getattr(exc, "winerror", None) not in _LINK_UNAVAILABLE_WINERRORS
        ):
            raise
        pytest.skip(f"{link_method} unavailable: {exc}")

    code, stdout = _extract([reports["bare"], alias])

    _check_config_error(code, stdout, "duplicate")
