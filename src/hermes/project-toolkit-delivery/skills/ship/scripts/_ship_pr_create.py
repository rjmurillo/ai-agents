"""The host create call and the failed-push log for ``ship_pr.py publish`` (ADR-127).

Owns the GitHub create (``new_pr.py``) and the Azure DevOps create
(``az repos pr create``), the parse of what each prints, and the STOP each
failure maps to. Off Windows the create runs in its own process group, so a
timeout or a cancelling signal triggers group cleanup through ``kill_child``.
A signal kill ends ``STOP: pr-create-failed``, exit 3, with
the rerun note: the PR may already exist, and ``publish`` detects it.

Stdlib only, Python 3.10 floor.
"""

from __future__ import annotations

import contextlib
import re
import runpy
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import argparse
    from pathlib import Path

    import _ship_common as common
    import _ship_remote as remote_mod
    import _ship_signals as signals_mod
    import ship_detect as detect_mod
    from ship_detect import Context, Halt
else:
    common = sys.modules["_ship_common"]  # ship_pr.py loads it first
    detect_mod = common.load_sibling("ship_detect")
    remote_mod = common.load_sibling("_ship_remote")
    signals_mod = common.load_sibling("_ship_signals")
    Halt = detect_mod.Halt

PR_TIMEOUT_SECONDS = 180  # the PR create's own cap; off Windows a timeout kills its group
_GH_AUTH_EXIT = 4  # gh's own exit code for an auth error
_RERUN_NOTE = "rerun publish; it detects an existing PR"
_GITHUB_PR_URL_RE = re.compile(r"https://[^\s/]+/[^\s/]+/[^\s/]+/pull/(\d+)")


def new_pr() -> Path:
    return common.skill_script("github", "pr", "new_pr.py")


def _create_halt(done: common.Completed) -> Halt:
    """Get the halt for a failed PR create.

    Returns:
        The mapped halt, with the rerun note for a timeout.
    """
    halt = detect_mod.query_halt("pr-create-failed", done)
    if done.returncode != common.TIMEOUT_CODE:
        return halt
    return Halt(halt.reason, halt.code, f"{halt.detail} ({_RERUN_NOTE})")


def _run_create(argv: list[str], ctx: Context) -> common.Completed | Halt:
    """Run the create in its own process group off Windows.

    Returns:
        The child result or a Halt after cancellation.
    """
    try:
        return common.run(
            argv, cwd=ctx.root, timeout=PR_TIMEOUT_SECONDS, group=not common.on_windows()
        )
    except (KeyboardInterrupt, SystemExit) as exc:  # run killed it (process group off Windows)
        detail = f"{signals_mod.cancel_cause(exc)}; {_RERUN_NOTE}"
        return Halt("pr-create-failed", common.EXIT_EXTERNAL, detail)


def _create_github(
    ctx: Context, args: argparse.Namespace, body: Path, result: common.Result
) -> common.Result:
    helper = new_pr()
    if not helper.is_file():
        return result.stop("pr-create-failed", common.EXIT_CONFIG, "new_pr.py not found")
    argv = [sys.executable, "-I", str(helper), "--title", args.title, "--base", ctx.base]
    argv.extend(
        ["--body", body.read_text(encoding="utf-8")]
        if common.on_windows()
        else ["--body-file", str(body)]
    )
    argv.extend(["--head", ctx.branch])  # the checkout may switch branch during the push
    if args.draft:
        argv.append("--draft")
    done = _run_create(argv, ctx)
    if isinstance(done, Halt):
        return result.stop(done.reason, done.code, done.detail)
    # new_pr.py echoes the title before it prints the new PR URL, so a title
    # holding a PR URL must not win: take the last URL printed.
    matches = list(_GITHUB_PR_URL_RE.finditer(done.stdout))
    match = matches[-1] if matches else None
    if done.returncode != 0 or match is None:
        halt = _create_halt(done)
        # new_pr.py exits 2 on its own config error. Any other code is gh's,
        # and gh uses 1 for an API error and 4 for an auth error.
        if done.returncode == _GH_AUTH_EXIT or halt.code == common.EXIT_AUTH:
            return result.stop("auth-failed", common.EXIT_AUTH, halt.detail)
        code = common.EXIT_CONFIG if done.returncode == common.EXIT_CONFIG else halt.code
        return result.stop(halt.reason, code, halt.detail)
    result.add("PR", f"host=github number={match.group(1)} url={match.group(0)}")
    return result.next("discharge")


def _create_ado(
    ctx: Context, args: argparse.Namespace, body: Path, result: common.Result
) -> common.Result:
    argv = [
        "az",
        "repos",
        "pr",
        "create",
        "--output",
        "json",
        "--title",
        args.title,
        "--description",
        f"@{body}",
        "--source-branch",
        ctx.branch,
        "--target-branch",
        ctx.base,
        "--draft",
        "true" if args.draft else "false",
    ]
    done = _run_create(argv, ctx)
    if isinstance(done, Halt):
        return result.stop(done.reason, done.code, done.detail)
    if done.returncode != 0:
        halt = _create_halt(done)
        return result.stop(halt.reason, halt.code, halt.detail)
    data = common.parse_json(done.stdout)
    if not isinstance(data, dict) or not isinstance(data.get("pullRequestId"), int):
        return result.stop("pr-create-failed", common.EXIT_EXTERNAL, "az returned no pullRequestId")
    pr_id = data["pullRequestId"]
    raw_repository = data.get("repository")
    repository = raw_repository if isinstance(raw_repository, dict) else {}
    web_url = str(repository.get("webUrl", ""))
    url = f"{web_url}/pullrequest/{pr_id}" if web_url else "unknown"
    result.add("PR", f"host=ado number={pr_id} url={url}")
    if str(data.get("description", "")).startswith("@"):
        return result.stop(
            "description-upload-failed",
            common.EXIT_EXTERNAL,
            f"PR {pr_id} is open with the file path as its description; ask the user",
        )
    return result.next("discharge")


def create_pr(
    ctx: Context, args: argparse.Namespace, body: Path, result: common.Result
) -> common.Result:
    """Create the PR on the context's host.

    Returns:
        The updated result with the PR or a STOP.
    """
    if ctx.host == "github":
        return _create_github(ctx, args, body, result)
    return _create_ado(ctx, args, body, result)


def write_push_log(root: Path, title: str, printed: list[str]) -> tuple[str, str]:
    """Write the outcome, stdout, and stderr in ``printed`` to a new owner-only scratch file.

    Secrets are masked by pattern and by this process's credential variables. Each stream is
    redacted alone, because an unterminated private key takes all text after it.

    Returns:
        The path under ``root`` and ``""``, or ``unavailable`` and ``no-redactor`` or ``write-failed``.
    """
    log = f"{title}: {printed[0]}"
    named = (v for k, v in common.child_env().items() if remote_mod.SECRET_NAME_RE.search(k))
    secrets = sorted((v for v in named if len(v) >= remote_mod.MIN_SECRET_CHARS), key=len)[::-1]
    cut_early = (v for v in secrets if not remote_mod.LATE_SECRET_RE.fullmatch(v))
    early = "|".join(map(re.escape, cut_early)) or r"(?!)"
    late = "|".join(map(re.escape, secrets)) or r"(?!)"
    script = common.skill_script("github", "issue", "redact_secrets.py")
    with contextlib.suppress(Exception):  # any redactor fault: write no raw text, keep the STOP
        sink = runpy.run_path(str(script))["redact_ci_sink"]
        for name, raw in zip(("stdout", "stderr"), printed[1:], strict=True):
            text = re.sub(early, remote_mod.mask_value, raw)  # the URL cut can split a value
            text = remote_mod.PRIVATE_KEY_RE.sub("[redacted: private-key]", text)
            text = remote_mod.strip_userinfo(text, for_log=True)
            # The mail rule takes the end of a value before an `@`, so the whole login is cut here.
            text = re.sub(rf"(?:{late})[\w.%+-]{{0,64}}(?=@)", "***", text)
            text = re.sub(r"(?<![\w.%+-])[\w.%+-]*\*\*\*[\w.%+-]*(?=@)", "***", text)
            text = common.mask_lines(text, lambda part, **options: sink(part, **options).text)
            log += f"\n== {name} ==\n" + re.sub(late, "***", text)
        path = common.write_private(root, "push-log", ".txt", f"{log}\n")
        saved = path and path.relative_to(root.resolve()).as_posix()
        return (saved, "") if saved else ("unavailable", "write-failed")
    return "unavailable", "no-redactor"
