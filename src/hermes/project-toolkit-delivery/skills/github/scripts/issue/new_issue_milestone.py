#!/usr/bin/env python3
"""Milestone check for new_issue.py (issue #6033).

``check_milestone`` runs before the issue exists. It confirms the milestone
with the lookup in ``set_issue_milestone.py``, so a misspelled milestone exits
3 with Type NotFound and creates nothing; a retry after fixing the argument is safe.

new_issue.py passes the checked milestone to ``gh issue create`` itself, so no
issue exists without it and no post-create edit can fail and orphan the issue.

``set_issue_milestone.py`` puts the plugin ``lib`` directory on ``sys.path``
when it loads, so this module reuses its ``write_skill_error`` rather than
repeating that bootstrap.
"""

from __future__ import annotations

import importlib.util
import os
import sys


def _load_lookup():
    """Load set_issue_milestone.py from beside this script, by file path.

    Loading by path keeps a same-named module elsewhere on sys.path from
    replacing the lookup.
    """
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "set_issue_milestone.py")
    spec = importlib.util.spec_from_file_location("_new_issue_set_milestone", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load milestone lookup: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_lookup = _load_lookup()
write_skill_error = _lookup.write_skill_error
# Loading the lookup imported github_core.api; reuse its shared classifier
# rather than adding another copy of the auth markers.
_is_auth_failure = sys.modules["github_core.api"].is_auth_failure_text


def _failure_kind(message: str) -> tuple[int, str]:
    """Map a failed gh call to exit 4 for a credential fault, else exit 3."""
    return (4, "AuthError") if _is_auth_failure(message) else (3, "ApiError")


def _error(message: str, code: int, error_type: str, fmt: str, extra: dict[str, object]) -> int:
    write_skill_error(
        message,
        code,
        error_type=error_type,
        output_format=fmt,
        script_name="new_issue.py",
        extra=extra,
    )
    return code


def check_milestone(owner: str, repo: str, milestone: str | None, fmt: str) -> int | None:
    """Confirm the milestone exists before the issue is created.

    Returns:
        ``None`` when the milestone exists or none was requested, otherwise the
        exit code to return from ``main``. No issue exists on any failure path.
    """
    if milestone is None:
        return None
    extra: dict[str, object] = {"milestone": milestone}
    try:
        titles = _lookup._get_milestone_titles(owner, repo)
    except _lookup._MilestoneTimeoutError as err:
        return _error(f"{err}. No issue was created.", 3, "Timeout", fmt, extra)
    except _lookup._MilestoneQueryError as err:
        code, error_type = _failure_kind(str(err))
        return _error(f"{err}. No issue was created.", code, error_type, fmt, extra)
    except FileNotFoundError:
        message = "GitHub CLI (gh) is not installed or not on PATH. No issue was created."
        return _error(message, 4, "AuthError", fmt, extra)
    if milestone in titles:
        return None
    message = f"Milestone '{milestone}' does not exist in {owner}/{repo}. No issue was created."
    return _error(message, 3, "NotFound", fmt, extra)
