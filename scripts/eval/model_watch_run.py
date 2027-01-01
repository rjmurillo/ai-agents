#!/usr/bin/env python3
"""Child commands and output hygiene for `model_watch.py` (issue #8325).

`run_command` runs one argv with no shell. `redacting` wraps any `RunCmd` so
that no child output reaches a report reason, a detail cell, an issue body,
or stderr before `scripts/redact_secrets.py` has scrubbed it. The exact secret
values come from the environment mapping that `model_watch.main` threads in:
every variable whose name contains TOKEN, KEY, SECRET, or PASSWORD
(case-insensitive) and whose value has at least eight characters. In stderr, which
becomes a FAILED row's reason on a public issue, it also hides the model gateway.

Stdlib only: this runs under a bare `python3` in CI.
"""

from __future__ import annotations

import importlib
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from eval_transport.endpoint_hosts import UNPARSEABLE_HOST, url_host
from eval_transport.redaction import redact_gateway_secrets
from model_watch_values import RunResult

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from model_watch_values import RunCmd

SECRET_NAME_RE = re.compile(r"TOKEN|KEY|SECRET|PASSWORD", re.IGNORECASE)
MIN_SECRET_LEN = 8
BASE_URL_ENV = "ANTHROPIC_BASE_URL"
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

# The shared runner and redactor live under the repository's `scripts`
# package, which a bare `python3 scripts/eval/model_watch.py` cannot reach until
# the repository root is on sys.path. The names are literals.
run_with_receipt_child = importlib.import_module("scripts.run_with_receipt_child")
redact_ci_sink = importlib.import_module("scripts.redact_secrets").redact_ci_sink


def run_command(argv: Sequence[str], timeout_s: int) -> RunResult:
    """Run one argv through the shared runner, which stops the whole process group on timeout.

    On a timeout the message comes last in stderr, so `tail_text` keeps it.

    Returns:
        The exit code (-1 on a timeout or a missing executable) and the captured output.
    """
    try:
        code, capture, timed_out = run_with_receipt_child.run_child(list(argv), timeout_s)
    except OSError as exc:
        return RunResult(-1, "", f"cannot start {argv[0]}: {exc}")
    out = capture.stream_bytes("out").decode("utf-8", errors="replace")
    err = capture.stream_bytes("err").decode("utf-8", errors="replace")
    if timed_out:
        return RunResult(-1, out, f"{err}\ntimed out after {timeout_s}s")
    return RunResult(int(code), out, err)


def secret_values(environ: Mapping[str, str]) -> tuple[str, ...]:
    """Pick the environment values that must never reach a report.

    Returns:
        The values of credential-named variables that are long enough to redact exactly.
    """
    return tuple(
        value
        for name, value in environ.items()
        if SECRET_NAME_RE.search(name) and len(value) >= MIN_SECRET_LEN
    )


def redact_text(text: str, environ: Mapping[str, str]) -> str:
    """Redact credential values and token shapes from one string.

    Returns:
        The text with secrets replaced.
    """
    return str(redact_ci_sink(text, secret_values=secret_values(environ)).text)


def hide_gateway(text: str, environ: Mapping[str, str]) -> str:
    """Remove the gateway's address, custom header values, and URL credentials.

    Only for stderr, which is free text. The report takes named fields from stdout.
    `redact_gateway_secrets` already removes an address that `urlsplit` refuses.

    Returns:
        The text with each of them replaced.
    """
    text = redact_gateway_secrets(text, environ)
    address = url_host(environ.get(BASE_URL_ENV, "").strip())
    if address == UNPARSEABLE_HOST:
        return text
    names = "|".join(re.escape(name) for name in (address, re.sub(r":\d+$", "", address)))
    return re.sub(rf"(?<![\w.-])(?:{names})(?![\w-])", "[gateway]", text, flags=re.IGNORECASE)


def redacting(run_cmd: RunCmd, environ: Mapping[str, str]) -> RunCmd:
    """Wrap `run_cmd` so both output streams pass through `redact_ci_sink`.

    Returns:
        A `RunCmd` with the same exit code and redacted stdout and stderr.
    """
    secrets = secret_values(environ)

    def run(argv: Sequence[str], timeout_s: int) -> RunResult:
        result = run_cmd(argv, timeout_s)
        return RunResult(
            result.returncode,
            str(redact_ci_sink(result.stdout, secret_values=secrets).text),
            str(redact_ci_sink(hide_gateway(result.stderr, environ), secret_values=secrets).text),
        )

    return run
