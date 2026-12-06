"""Browser tests of the skill report: an optional offline smoke test and the open_report bound.

The offline smoke test needs Playwright and its Chromium and skips without them. The
open_report tests always run: they replace subprocess.run with a recorder, so no browser child
starts.
"""

from __future__ import annotations

import struct
from pathlib import Path
from types import SimpleNamespace
from typing import IO, TYPE_CHECKING, Any

import pytest
import render_report
from render_report import DIFF_CLAMP_PX, render_page

from tests.require_support import require
from tests.step_mutants import function_mutant_of

if TYPE_CHECKING:
    import types


def _write_report(directory: Path) -> Path:
    additions = "".join(f"+新しい手順 {index} 🧪 café <safe>\n" for index in range(80))
    diff = "--- a/SKILL.md\n+++ b/SKILL.md\n@@ -1 +1,80 @@\n-古い手順\n" + additions
    report_path = directory / "report 日本語.html"
    report_path.write_text(
        render_page(
            {
                "handle": "offline-smoke",
                "title": "日本語 🧪 report",
                "scores": {"overall": 0.9},
                "suggestions": [
                    {
                        "skill": "日本語",
                        "change": "更新",
                        "diff": diff,
                        "proposed_path": "proposals/SKILL.md",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return report_path


def _check_diff_expansion(page: Any, expect: Any) -> None:
    view = page.locator("[data-pierre-diff]")
    expect(view).to_have_attribute("data-rendered", "true")
    expect(view.locator(".diff-fallback")).to_have_count(0)
    expect(view.locator("diffs-container")).to_have_count(1)
    expect(view.locator("diffs-container")).to_contain_text("新しい手順 79 🧪 café <safe>")
    expect(view.locator("[data-error-wrapper]")).to_have_count(0)
    wrap = page.locator(".diff-wrap")
    expect(wrap).to_have_attribute("data-overflowing", "true")
    toggle = page.get_by_role("button", name="Show more", exact=True)
    expect(toggle).to_be_visible()
    collapsed_height = view.evaluate("(node) => node.getBoundingClientRect().height")
    assert collapsed_height <= DIFF_CLAMP_PX
    toggle.click()
    expect(wrap).to_have_attribute("data-collapsed", "false")
    expanded_height = view.evaluate("(node) => node.getBoundingClientRect().height")
    assert expanded_height > collapsed_height
    page.get_by_role("button", name="Show less", exact=True).click()
    expect(wrap).to_have_attribute("data-collapsed", "true")
    assert view.evaluate("(node) => node.getBoundingClientRect().height") == collapsed_height
    print(f"diff: Unicode rendered, expanded {collapsed_height}px -> {expanded_height}px")


def test_offline_report_diff_expands_and_share_downloads_png(tmp_path: Path) -> None:
    api = pytest.importorskip("playwright.sync_api", reason="optional browser smoke dependency")
    report_path = _write_report(tmp_path)
    errors, requests = [], []
    with api.sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            with browser.new_context(offline=True, accept_downloads=True) as context:
                context.route("https://**/*", lambda route: route.abort())
                context.route("http://**/*", lambda route: route.abort())
                page = context.new_page()
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on("request", lambda outgoing: requests.append(outgoing.url))
                page.on(
                    "console",
                    lambda message: (
                        errors.append(message.text) if message.type == "error" else None
                    ),
                )
                page.goto(report_path.as_uri())
                api.expect(page.get_by_role("link", name="Request access")).to_have_count(0)
                _check_diff_expansion(page, api.expect)
                with page.expect_download() as downloaded:
                    page.get_by_role("button", name="Share", exact=True).click()
                download = downloaded.value
                assert download.failure() is None
                assert download.suggested_filename == "offline-smoke-skill-report.png"
                image = Path(download.path()).read_bytes()
                assert image[:8] == b"\x89PNG\r\n\x1a\n"
                assert image[12:16] == b"IHDR"
                # report_script.py: drawCard(2) exports a 2x 1200x675 canvas.
                assert struct.unpack(">II", image[16:24]) == (2400, 1350)
                assert len(image) > 10_000
                assert requests == [report_path.as_uri()]
                assert errors == []
                print(f"PNG: {download.suggested_filename}, 2400x1350, {len(image)} bytes")
                print("network: only local report requested; page/console errors: 0")
        finally:
            browser.close()


# Browser child bound of render_report.open_report (issue #8031). The test in test_render_report.py
# once read a clock around a real browser child, and a loaded runner can stretch that clock with
# correct code. The checks below hold the same behavior as a recorded argument: the child run gets
# BROWSER_TIMEOUT_SECONDS. The run is a recorder, so no child spawns.
_BROWSER_TIMEOUT = 0.5


def _assert_the_child_run_is_bounded(
    open_report: types.FunctionType, report_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    timeouts: list[float | None] = []

    def recorded_run(
        command: list[str],
        *,
        timeout: float | None = None,
        **_options: IO[str] | str | bool | int | None,
    ) -> SimpleNamespace:
        timeouts.append(timeout)
        return SimpleNamespace(args=command, returncode=0, stdout="", stderr="")

    monkeypatch.setitem(open_report.__globals__, "BROWSER_TIMEOUT_SECONDS", _BROWSER_TIMEOUT)
    monkeypatch.setattr("subprocess.run", recorded_run)

    opened = open_report(report_path)

    # repr keeps the check exact: 1 and "yes" fail it, and an identity test on True adds an
    # anti-slop count finding.
    require(repr(opened) == "True", f"open_report returned {opened!r} for a child that exited 0")
    require(
        timeouts == [_BROWSER_TIMEOUT],
        f"the browser child run got timeouts {timeouts}, expected [{_BROWSER_TIMEOUT}] "
        "(BROWSER_TIMEOUT_SECONDS)",
    )


def test_the_browser_child_run_gets_the_browser_timeout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _assert_the_child_run_is_bounded(render_report.open_report, tmp_path / "r.html", monkeypatch)


def test_the_child_bound_check_fails_when_the_run_has_no_timeout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Negative control: the same check on a copy that passes no timeout to the child run."""
    unbounded = function_mutant_of(
        render_report, "open_report", "timeout=BROWSER_TIMEOUT_SECONDS,", "timeout=None,"
    )

    with pytest.raises(AssertionError, match="the browser child run got timeouts"):
        _assert_the_child_run_is_bounded(unbounded, tmp_path / "r.html", monkeypatch)
