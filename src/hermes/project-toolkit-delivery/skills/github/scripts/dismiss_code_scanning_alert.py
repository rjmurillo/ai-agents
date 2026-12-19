#!/usr/bin/env python3
"""Preview or apply a maintainer-approved false-positive dismissal.

Exit 0 on a preview, verified dismissal, or matching prior dismissal.
Exit 1 on a rule or state mismatch, 2 on invalid input, 3 on an
unconfirmed API operation, and 4 on an authorization refusal.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

_SCRIPT = Path(__file__).resolve()


def _bootstrap_file() -> Path:
    configured_root = os.environ.get("COPILOT_PLUGIN_ROOT") or os.environ.get("CLAUDE_PLUGIN_ROOT")
    roots = [Path(configured_root).resolve()] if configured_root else []
    if _SCRIPT.parent.parts[-3:] == ("skills", "github", "scripts"):
        roots.append(_SCRIPT.parents[3])
    for root in roots:
        helper = root / "skills" / "github" / "scripts" / "skill_bootstrap.py"
        if helper.is_file() and (root / "lib" / "github_core").is_dir():
            return helper
    print("GitHub skill bootstrap not found", file=sys.stderr)
    sys.exit(2)


def _configure_plugin_lib() -> None:
    helper = _bootstrap_file()
    spec = spec_from_file_location("skill_bootstrap", helper)
    if spec is None or spec.loader is None:
        print("GitHub skill bootstrap not found", file=sys.stderr)
        sys.exit(2)
    bootstrap = module_from_spec(spec)
    spec.loader.exec_module(bootstrap)
    bootstrap.ensure_plugin_paths(str(helper), discovery="ancestors")


_configure_plugin_lib()

from github_core.api import (
    gh_api_get,
    is_auth_failure_text,
    is_rate_limit_refusal,
    resolve_repo_params,
)
from github_core.gh_client import GhCliClient
from github_core.output import add_output_format_arg, write_skill_error, write_skill_output

_MAX_COMMENT_LENGTH = 280


def _failure(
    message: str, output_format: str, *, error_type: str = "ApiError", code: int = 3
) -> int:
    write_skill_error(
        message, code, error_type=error_type, output_format=output_format, script_name=_SCRIPT.name
    )
    return code


def _api_error(error: str, operation: str, output_format: str) -> int:
    status = re.search(r"\bHTTP (\d{3})\b", error)
    http_code = status.group(1) if status else ""
    lowered = error.lower()
    code, error_type = 3, "ApiError"
    if is_rate_limit_refusal(error):
        error_type = "RateLimitError"
    elif (
        http_code == "401"
        or is_auth_failure_text(error)
        or "set the gh_token environment variable" in lowered
        or (http_code == "403" and "resource not accessible by personal access token" in lowered)
    ):
        code, error_type = 4, "AuthError"
    elif http_code == "404":
        error_type = "NotFound"
    detail = f" (HTTP {http_code})" if http_code else ""
    return _failure(
        f"Could not confirm {operation}{detail}",
        output_format,
        error_type=error_type,
        code=code,
    )


def _matches_alert(alert: dict, number: int, rule_id: str) -> bool:
    rule = alert.get("rule")
    return alert.get("number") == number and isinstance(rule, dict) and rule.get("id") == rule_id


def _matches_dismissal(alert: dict, dismissal: dict[str, str]) -> bool:
    return all(alert.get(key) == value for key, value in dismissal.items())


def _apply_alert(endpoint: str, dismissal: dict[str, str], args: argparse.Namespace) -> int:
    operation = f"update of {args.owner}/{args.repo} alert {args.alert}"
    try:
        updated = GhCliClient().rest_patch(endpoint, dismissal)
    except TimeoutError:
        return _failure(
            f"GitHub timed out during {operation}. Read the alert before retrying.",
            args.output_format,
            error_type="Timeout",
        )
    except OSError:
        return _failure(f"Could not start GitHub CLI for {operation}", args.output_format)
    except RuntimeError as exc:
        return _api_error(str(exc), operation, args.output_format)
    except ValueError:
        updated = None

    if (
        not isinstance(updated, dict)
        or not _matches_alert(updated, args.alert, args.rule_id)
        or not _matches_dismissal(updated, dismissal)
    ):
        return _failure(
            f"GitHub returned no matching dismissal for {operation}. Read the alert before retrying.",
            args.output_format,
            error_type="VerificationFailed",
        )
    return 0


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--owner", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--alert", type=int, required=True, help="Code-scanning alert number")
    parser.add_argument("--rule-id", required=True, help="Expected CodeQL rule ID")
    parser.add_argument("--message", required=True, help="Evidence for the false positive")
    parser.add_argument("--apply", action="store_true", help="Apply the dismissal after review")
    add_output_format_arg(parser)
    args = parser.parse_args(argv)
    args.message = args.message.strip()
    if not args.owner.strip() or not args.repo.strip():
        parser.error("Provide an explicit repository owner and name")
    if (
        args.alert < 1
        or not args.rule_id.strip()
        or not 1 <= len(args.message) <= _MAX_COMMENT_LENGTH
    ):
        parser.error("Provide a positive alert number, rule ID, and a 1 to 280 character message")
    return args


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    repo = resolve_repo_params(args.owner, args.repo)
    endpoint = f"repos/{repo.owner}/{repo.repo}/code-scanning/alerts/{args.alert}"
    dismissal = {
        "state": "dismissed",
        "dismissed_reason": "false positive",
        "dismissed_comment": args.message,
    }
    alert, error = gh_api_get(endpoint)
    if error or not isinstance(alert, dict):
        return _api_error(
            error, f"read of {repo.owner}/{repo.repo} alert {args.alert}", args.output_format
        )

    status = "dry_run"
    detail = ""
    if not _matches_alert(alert, args.alert, args.rule_id):
        detail = "The alert does not match the expected alert number and rule"
    elif _matches_dismissal(alert, dismissal):
        status = "already_dismissed"
    elif alert.get("state") != "open":
        detail = "The alert is neither open nor dismissed with the supplied reason and message"
    if detail:
        return _failure(detail, args.output_format, error_type="VerificationFailed", code=1)

    if args.apply and status == "dry_run":
        code = _apply_alert(endpoint, dismissal, args)
        if code != 0:
            return code
        status = "dismissed"

    write_skill_output(
        {
            "repository": f"{repo.owner}/{repo.repo}",
            "alert": args.alert,
            "rule_id": args.rule_id,
            "target_state": dismissal["state"],
            "dismissed_reason": dismissal["dismissed_reason"],
            "status": status,
        },
        output_format=args.output_format,
        human_summary=f"{repo.owner}/{repo.repo} alert {args.alert}: {status}",
        script_name=_SCRIPT.name,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
