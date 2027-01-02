"""Parse a git remote URL, and pick the cause line of a failed call (ADR-127 decision 3 item 4).

Stdlib only, Python 3.10 floor. ``_ship_common`` loads this file by path and re-exports
``remote_host``, ``classify_host``, ``cause_line``, and ``CHILD_ENV_DROP``; ``clean`` calls
``strip_userinfo``. Also holds the credential patterns for the log of a failed push.
"""

from __future__ import annotations

import re

# ADR-127 decision 3 item 4: a remote URL must match an allowed scheme list.
# git also accepts transports such as ext::, file://, and git://; none of
# them is a GitHub or Azure DevOps remote, so they are refused.
ALLOWED_URL_SCHEMES = frozenset({"https", "ssh"})
# The authority ends at the first /, ?, or # (RFC 3986), so an @ after it
# is path, query, or fragment, never userinfo.
_URL_HOST_RE = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*)://(?:[^/?#@]*@)?([^/?#:\s]+)")
_SCP_HOST_RE = re.compile(r"^(?:[^@/:\s]+@)?([^/:\s]+):(?![/:])\S")
# One or more DNS labels: letters, digits, inner dashes. No empty label,
# no trailing dot, no bracket literal, at least two characters in all.
_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_PLAIN_HOST_RE = re.compile(rf"^(?=.{{2,253}}$){_LABEL}(?:\.{_LABEL})*$")
_ADO_HOSTS = frozenset({"dev.azure.com", "ssh.dev.azure.com"})
# Variables that would point a child at another repository or host than the
# checkout and its origin (ADR-127 decision 3 item 6). Calls that do not read
# the origin remote, such as gh api, name the host with --hostname instead.
# Git configuration (GIT_CONFIG_*, GIT_SSH_COMMAND) is user setup, not a
# target, and passes through.
CHILD_ENV_DROP = frozenset(
    {
        "GH_REPO",
        "GH_HOST",
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_COMMON_DIR",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_NAMESPACE",
    }
)


def remote_host(url: str) -> str | None:
    """Return the lowercase host of a git remote URL, or None when it is not allowed.

    Allowed forms: ``https://`` and ``ssh://`` URLs, and the scp-like
    ``[user@]host:path`` form. A local path, another scheme, and a transport
    such as ``ext::`` all return None.

    Returns:
        The lowercase host, or None when the URL is not allowed.
    """
    url = url.strip()
    if "://" in url:
        match = _URL_HOST_RE.match(url)
        if match is None or match.group(1).lower() not in ALLOWED_URL_SCHEMES:
            return None
        return _plain_host(match.group(2).lower())
    if url.startswith(("/", ".", "~")):
        return None
    match = _SCP_HOST_RE.match(url)
    return _plain_host(match.group(1).lower()) if match else None


def _plain_host(host: str) -> str | None:
    """Return ``host`` when it is a plain DNS-style name, else None.

    A host is at least two characters, starts with a letter or digit, and
    holds only letters, digits, dots, and dashes. That refuses a Windows
    drive path (C:\\repo), an ssh option (-oX=y:z), and a bracket literal.

    Returns:
        ``host`` when it is a plain DNS-style name, else None.
    """
    return host if _PLAIN_HOST_RE.fullmatch(host) else None


def classify_host(host: str) -> str:
    """Map a parsed host to ``ado`` or ``github``. Matches the host, not a substring.

    Returns:
        ``ado`` or ``github``.
    """
    if host in _ADO_HOSTS or host.endswith(".visualstudio.com"):
        return "ado"
    return "github"


# A token ends only at ASCII whitespace. Unicode spaces and control
# characters stay inside it, so a password holding one is still cut.
_SPACE_RE = re.compile(r"(?a)\s")

SECRET_NAME_RE = re.compile(  # variables whose values must not reach a saved log
    r"(?i)token|secret|passw|passphrase|key|auth|cookie|credential|creds|connection|dsn"
    r"|(^|_)pat$|pass$|_pwd$|webhook(_ur[il])?$"
)
PRIVATE_KEY_RE = re.compile(  # a whole block, to its end or to the end of the text
    r"(?s)-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----.*?"
    r"(?:-----END [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----|\Z)"
)
_SPACE_OR_CLOSING_QUOTE_RE = re.compile(r"(?a)\s|[\"'](?=[\s,;:}\])]|\Z)")
MIN_SECRET_CHARS = 8  # as in the redactor: a shorter value, such as ``1``, is ordinary text
# A value that the redactor must see first: it can be a name in the log, such as ``GITHUB_TOKEN`` or
# ``Authorization: Bearer``, and the redactor masks what follows a name. A run of 40 or more
# characters is a token, not a name.
# ``name_guard`` handles a value such as ``x/y-creds``, which ends in a newer name.
LATE_SECRET_RE = re.compile(
    r"(?ai)[\w-]{1,39}|[\"']?[\w./:-]{0,39} ?(?:key|secret|token|passw(?:or)?d|authorization"
    r"|(?:creds|credentials?|webhook(?:[ _-]?ur[il])?)(?=[\"'\s]*[:=]))"
    r"[\"'\s:=]*(?:(?:bearer|basic)[\"'\s:=]*)?"
)
BROAD_NAME_END_RE = re.compile(r"(?i)(?:creds|credentials?|webhook(?:[ _-]?ur[il])?)$")


def name_guard(value: str) -> str:
    """Give the check that follows ``value`` in the early cut of a saved log.

    Returns:
        For a value that ends in a name such as ``creds``, a pattern that fails if a value comes
        after it: the redactor must see that name first. An empty pattern for any other value.
    """
    return r"(?!\\*[\"']?[ \t]*[:=])" if BROAD_NAME_END_RE.search(value) else ""


def strip_userinfo(text: str, *, for_log: bool = False) -> str:
    """Drop everything between ``://`` and the last ``@`` of the same token.

    A token is the run of non-space characters after ``://``. Cutting to the
    last ``@`` removes a password that itself holds ``@`` or ``/``, at any
    length. A path segment holding ``@`` is over-redacted; that is the safe
    side. One pass over the text, so a long value stays linear.

    The cut can take a credential's name and keep the end of its value, as in compact JSON. So
    with ``for_log`` a token also ends at a closing quote, and one whose cut part is not a plain
    ``user:password`` becomes ``***``.

    Returns:
        ``text`` with the userinfo of every URL removed.
    """
    out: list[str] = []
    start = 0
    end_re = _SPACE_OR_CLOSING_QUOTE_RE if for_log else _SPACE_RE
    while True:
        marker = text.find("://", start)
        if marker < 0:
            out.append(text[start:])
            return "".join(out)
        token_start = marker + 3
        end = end_re.search(text, token_start)
        token_end = end.start() if end else len(text)
        token = text[token_start:token_end]
        userinfo, _, kept = token.rpartition("@")
        plain = not for_log or re.fullmatch(r"[\w.~%:+-]*", userinfo)
        out.extend([text[start:token_start], kept if plain else "***"])
        start = token_end


# Lines a helper prints after the real cause: they name the failure, not why.
_FOOTER_RE = re.compile(
    r"^(PR creation failed \(exit code|error: failed to push some refs|hint:|To \S)"
)


def cause_line(stderr: str, fallback: str) -> str:
    """The last stderr line that states a cause, skipping helper footer lines."""
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    causes = [line for line in lines if not _FOOTER_RE.match(line)]
    return (causes or lines or [fallback])[-1]
