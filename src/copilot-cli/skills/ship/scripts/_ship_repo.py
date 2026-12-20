"""Map PR and remote URLs to the hosted repository they name, and find the local remote that tracks one.

Stdlib only, Python 3.10 floor. ``RepoRef`` names a repository on a host. ``pr_repo``
reads it from a PR URL and ``repo_ref`` from a git remote URL. ``upstream`` and
``remote_for`` use them to find the repository that owns a PR and the remote that
tracks it. ``base_remote`` combines them: the remote that holds an open PR's target branch.
``web_host`` maps a remote host to the web host a PR URL must name.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

    import _ship_common as common
else:
    common = sys.modules["_ship_common"]

# A GitHub PR URL: https://<host>/<owner>/<repo>/pull/<number>, as gh prints it.
_PR_URL_RE = re.compile(
    r"^https://(?P<host>[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?)"
    r"/(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+)/pull/(?P<number>[0-9]+)/?$"
)
_URL_PATH_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://[^/?#]*/([^?#\s]*)")
_SCP_PATH_RE = re.compile(r"^(?:[^@/:\s]+@)?[^/:\s]+:([^/\s]\S*)$")
_NAME_RE = re.compile(r"[A-Za-z0-9_.-]+")
_REMOTE_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
# A remote URL path names the repository by its last two parts: owner and repository.
_OWNER_REPO_PARTS = 2
# The port-443 ssh endpoint and the web host whose repositories it serves. Only this pair
# is mapped: an Enterprise host that starts with "ssh." keeps its own name.
_PORT_443_WEB_HOSTS = {"ssh.github.com": "github.com"}


@dataclass(frozen=True)
class RepoRef:
    """A repository on a host: from a PR URL, or from a git remote URL."""

    host: str
    owner: str
    repo: str

    @property
    def key(self) -> tuple[str, str, str]:
        """The identity to compare: host, owner, and repository names are case-insensitive."""
        return (self.host.lower(), self.owner.lower(), self.repo.lower())

    @property
    def slug(self) -> tuple[str, str]:
        """Owner and repository, case-insensitive, with no host.

        A remote can name its host by an ssh config alias (``git@work-gh:o/r.git``) or a
        port-443 ssh host (``ssh.github.com``), so the host of a remote and of a PR URL
        can differ for one repository. The slug ignores the host for that case.
        """
        return (self.owner.lower(), self.repo.lower())


def pr_repo(url: str, pr: int) -> RepoRef | None:
    """The repository that owns PR ``pr``, read from its URL; None when the URL is not that PR's.

    Returns:
        The repository, or None when ``url`` is not that PR's URL.
    """
    match = _PR_URL_RE.match(url)
    if match is None or int(match["number"]) != pr:
        return None
    return RepoRef(match["host"].lower(), match["owner"], match["repo"])


def web_host(remote_host: str) -> str | None:
    """The web host that a git remote host serves, or None when it names no web host.

    ``ssh.github.com`` serves ``github.com``. Any other host with a dot is its own web
    host. A host with no dot, such as the ssh config alias ``work-gh``, names no host
    that ``gh`` can query, so it returns None.

    Returns:
        The lowercase web host, or None for a host with no dot.
    """
    host = remote_host.lower()
    host = _PORT_443_WEB_HOSTS.get(host, host)
    return host if "." in host else None


def repo_ref(url: str) -> RepoRef | None:
    """The repository a remote URL names, or None when it is not an allowed ``owner/repo`` form.

    Reads ``https://``, ``ssh://``, and scp-like URLs, with or without ``.git``, a trailing
    slash, userinfo, or a port. The last two path parts are the owner and repository.

    Returns:
        The repository, or None when ``url`` is not an allowed ``owner/repo`` form.
    """
    url = url.strip()
    host = common.remote_host(url)
    match = (_URL_PATH_RE if "://" in url else _SCP_PATH_RE).match(url)
    if not host or not match:
        return None
    parts = match.group(1).strip("/").removesuffix(".git").split("/")
    if len(parts) < _OWNER_REPO_PARTS or not all(_NAME_RE.fullmatch(part) for part in parts[-2:]):
        return None
    return RepoRef(host, parts[-2], parts[-1])


def _remote_repo(root: Path, name: str) -> RepoRef | None:
    done = common.git(["remote", "get-url", name], cwd=root)
    return repo_ref(done.stdout) if done.returncode == 0 else None


def upstream(root: Path, pr: int | None, pr_url: str) -> RepoRef | None:
    """The repository that owns the open PR when origin is another one, else None.

    Origin counts as the PR's repository when it names the same owner and repository,
    case-insensitive, whatever its host: an ssh alias or ``ssh.github.com:443`` is
    still that repository. A different owner is a fork, so the PR's repository returns.

    None also covers a PR URL that does not parse (Azure DevOps) and an origin
    URL that does not name an owner and repository: both keep ``origin``.

    Returns:
        The PR's repository when it differs from origin, else None.
    """
    owner = pr_repo(pr_url, pr) if pr is not None else None
    origin = _remote_repo(root, "origin") if owner is not None else None
    if owner is None or origin is None or owner.slug == origin.slug:
        return None
    return owner


def remote_for(root: Path, repo: RepoRef) -> str | None:
    """A git remote whose URL names ``repo``, or None.

    A remote that matches host, owner, and repository wins. Failing that, the first remote
    on the port-443 ssh host of the PR host (``ssh.github.com`` for ``github.com``) with the
    same owner and repository is accepted. A remote on any other host, a mirror or an ssh
    config alias, never matches: its ref can be stale, so the caller stops instead.

    Returns:
        The remote name, or None when no remote names ``repo``.
    """
    names = common.git(["remote"], cwd=root).stdout.split()
    port_443 = None
    for name in names:
        found = _remote_repo(root, name) if _REMOTE_NAME_RE.fullmatch(name) else None
        if found is None:
            continue
        if found.key == repo.key:
            return name
        if port_443 is None and found.key == (f"ssh.{repo.key[0]}", *repo.slug):
            port_443 = name
    return port_443


def base_remote(root: Path, pr: int | None, pr_url: str) -> tuple[str | None, str]:
    """The remote that holds the PR's target branch, and the repository label to show for it.

    ``origin`` with an empty label when no other repository owns the PR. For a PR that
    belongs to another repository, the remote that names it with the ``<owner>/<repo>``
    label; ``None`` with that label when no remote names it.

    Returns:
        The remote name or None, and the repository label (empty for origin).
    """
    owner = upstream(root, pr, pr_url)
    if owner is None:
        return "origin", ""
    return remote_for(root, owner), f"{owner.owner}/{owner.repo}"
