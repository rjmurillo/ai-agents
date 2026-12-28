"""Turn a raw job log into the text a case shows (issue #8336).

The lines stay as the runner printed them. Only four things go: the timestamp the
download adds, terminal codes, secrets and personal data, and the lines before and
after the failed step. A long step is cut in the middle, and the cut says so.
"""

from __future__ import annotations

import re

from scripts.redact_secrets import redact_ci_sink

MAX_CHARS = 16_000
#: A traceback starts early in a section and the summary ends it, so both ends stay.
HEAD_SHARE = 0.6
#: Longer than a private key, the longest secret that can span a cut.
MARGIN = 8_000

_STAMP = re.compile(r"^\ufeff?\d{4}-\d\d-\d\dT[\d:.]+Z ?")
_TERMINAL = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07\n]*\x07|[\x00-\x08\x0b-\x1f\x7f]")
_STEP = "##[group]Run "
_ERROR = "##[error]"
_FAILURES = re.compile(r"^=+ (?:FAILURES|ERRORS) =+$")
_TEST_LINE = re.compile(r"^(?:FAILED|ERROR) (?P<test>tests/\S+\.py(?:::.*?)?)(?: - .*)?$")


def clean_lines(raw: str) -> list[str]:
    """Return the lines of a downloaded log without timestamps and terminal codes."""
    return [_TERMINAL.sub("", _STAMP.sub("", line)) for line in raw.splitlines()]


def failed_step(lines: list[str]) -> list[str]:
    """Return the lines of the first failed step, up to its last error line."""
    errors = [index for index, line in enumerate(lines) if line.startswith(_ERROR)]
    if not errors:
        return lines
    starts = [i for i, line in enumerate(lines[: errors[0]]) if line.startswith(_STEP)]
    start = starts[-1] if starts else 0
    later = (i for i in range(errors[0], len(lines)) if lines[i].startswith(_STEP))
    stop = next(later, len(lines))
    last = max(index for index in errors if index < stop)
    return lines[start : last + 1]


def excerpt(raw: str, limit: int = MAX_CHARS) -> str:
    """Return the failed step of a log, redacted and at most about ``limit`` long.

    A pytest step starts at its failure section, because the lines before it only
    list the tests that passed.
    """
    lines = failed_step(clean_lines(raw))
    begin = next((i for i, line in enumerate(lines) if _FAILURES.match(line)), 0)
    text = "\n".join(lines[begin:]).strip() + "\n"
    if len(text) <= limit:
        return redact_ci_sink(text).text
    return cut_middle(text, limit)


def cut_middle(text: str, limit: int) -> str:
    """Keep both ends of a long text and say how many lines went.

    Each end is redacted with a margin past the cut, so a secret that spans the cut is
    whole when the redaction sees it. A log can have megabytes, so the rest is not read.
    """
    keep = int(limit * HEAD_SHARE)
    first = redact_ci_sink(text[: keep + MARGIN]).text
    last = redact_ci_sink(text[-(limit - keep + MARGIN) :]).text
    head = first[:keep].rsplit("\n", 1)[0]
    tail = last[-(limit - keep) :].split("\n", 1)[-1]
    cut = max(text.count("\n") - head.count("\n") - tail.count("\n"), 1)
    return f"{head}\n[... about {cut} lines cut ...]\n{tail}"


def failed_tests(raw: str) -> list[str]:
    """Return the pytest ids that the summary of a log reports as failed."""
    found = (_TEST_LINE.match(line) for line in clean_lines(raw))
    return list(dict.fromkeys(match["test"] for match in found if match))
