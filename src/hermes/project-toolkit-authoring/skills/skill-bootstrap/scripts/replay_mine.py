"""Mine fix-to-introducer pairs from git history for the past-bug replay eval.

A helper module for `bootstrap_replay.py mine`, not a CLI. It reads git only:
no network call, no write. A candidate pair is a fix commit and an earlier
change it names, where the fix removes or replaces at least one line that
`git blame` attributes to the named change. Blame proves line provenance, not
that the change was a reviewable bug, so every candidate still needs vetting.

Link sources, strongest first:

    tier 1  An explicit causal phrase in the fix message ("introduced by #N",
            "regression of #N", "follow-up to #N", "post-merge defects from
            #N"), a `This reverts commit <sha>` line, or an `introduced_by`
            list on the fix pull request in an offline `--prs-json` export.
    tier 2  A fix commit (conventional `fix`, `bugfix`, or `hotfix` subject,
            or a `bug`, `regression`, `defect`, or `fix` label in the export)
            that cites any other pull request `#N` or a commit SHA.

A `#N` resolves through the squash-merge `(#N)` subject suffix on the first
parent chain, or through `merge_commit_sha` in the export. Stdlib only.
"""

from __future__ import annotations

import fnmatch
import hashlib
import os
import re
import subprocess
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

GIT_TIMEOUT_S = 60
FIELD_SEP = "\x00"
DEFAULT_MAX_DIFF_CHARS = 110_000
DEFAULT_MAX_COMMITS = 3000
MAX_BLAME_RANGES = 200

# Documentation and data files are not what a code reviewer is asked to find a
# defect in, and they dominate diff size. `--include-docs` keeps them.
DOC_PATHS = re.compile(
    r"(\.md$|\.mdx$|\.txt$|\.json$|\.jsonl$|^\.project-toolkit/|^\.agents/|^\.serena/|^docs/)"
)
ALWAYS_EXCLUDED = re.compile(r"\.lock$")
FIX_SUBJECT = re.compile(r"^(?:fix|bugfix|hotfix)(?:\([^)]*\))?!?:", re.IGNORECASE)
FIX_LABELS = frozenset({"bug", "regression", "defect", "fix"})
SQUASH_SUFFIX = re.compile(r"\(#([0-9]{1,19})\)\s*$")
EXPLICIT_LINK = re.compile(
    r"\b(?:(?:introduced|caused|broken|regressed)\s+(?:by|in)"
    r"|regression\s+(?:of|from|in)"
    r"|follow[- ]?up\s+(?:to|for|on)"
    r"|post[- ]?merge\s+(?:\w+\s+){0,3}(?:from|in|of))"
    r"\s+(?:PR\s*)?#([0-9]{1,19})\b",
    re.IGNORECASE,
)
REVERT_LINE = re.compile(r"This reverts commit ([0-9a-f]{7,40})")
PR_REF = re.compile(r"(?<![\w&/])#([0-9]{1,19})\b")
SHA_REF = re.compile(
    r"(?<![0-9A-Za-z])(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}(?![0-9A-Za-z])"
)
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@")

Payload = dict[str, Any]


class ConfigError(Exception):
    """Bad input: exit 2."""


class GitError(Exception):
    """git is missing, failed, or timed out: exit 3."""


# ---------------------------------------------------------------- git access


def run_git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    # A caller running in a hook can point git at a different repository.
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env["GIT_NO_LAZY_FETCH"] = "1"
    base = [
        "git",
        "-C",
        str(repo),
        "--no-replace-objects",
        "--literal-pathspecs",
        "-c",
        "color.ui=false",
        "-c",
        "core.quotePath=false",
        "-c",
        "log.showSignature=false",
        "-c",
        "diff.context=3",
    ]
    if args[0] == "show":
        # Pin rendering so user diff configuration cannot change the frozen evidence.
        args = (
            "show",
            "--no-textconv",
            "--no-ext-diff",
            "--no-notes",
            "--no-color",
            "--src-prefix=a/",
            "--dst-prefix=b/",
            "--abbrev=10",
            "--diff-algorithm=histogram",
            "--find-copies",
            *args[1:],
        )
    try:
        return subprocess.run(
            [*base, *args],
            env=env,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=GIT_TIMEOUT_S,
        )
    except FileNotFoundError as exc:
        raise GitError("git is not installed or not on PATH") from exc
    except OSError as exc:
        raise GitError(f"cannot run git: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise GitError(f"git {' '.join(args[:3])} timed out after {GIT_TIMEOUT_S} s") from exc


def git(repo: Path, *args: str) -> str:
    proc = run_git(repo, *args)
    if proc.returncode != 0:
        raise GitError(f"git {' '.join(args[:3])} failed: {proc.stderr.strip()[:300]}")
    return proc.stdout


def repo_root(path: Path) -> Path:
    if not path.is_dir():
        raise ConfigError(f"repository path is not a directory: {path}")
    proc = run_git(path, "rev-parse", "--show-toplevel")
    if proc.returncode != 0:
        raise ConfigError(f"not a git repository: {path}")
    return Path(proc.stdout.strip()).resolve()


def resolve_commit(repo: Path, ref: str) -> str | None:
    """Full SHA of `ref` as a commit, or None when it does not name one."""
    if not ref or ref.startswith("-"):
        return None
    proc = run_git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    return proc.stdout.strip() if proc.returncode == 0 else None


def is_ancestor(repo: Path, older: str, newer: str) -> bool:
    proc = run_git(repo, "merge-base", "--is-ancestor", older, newer)
    if proc.returncode not in (0, 1):
        raise GitError(f"git merge-base failed: {proc.stderr.strip()[:300]}")
    return proc.returncode == 0


# ---------------------------------------------------------------- file filter


def reviewable(names: Iterable[str], include_docs: bool, excludes: tuple[str, ...]) -> list[str]:
    kept = []
    for name in names:
        if not name or ALWAYS_EXCLUDED.search(name):
            continue
        if not include_docs and DOC_PATHS.search(name):
            continue
        if any(
            name.startswith(pattern) or fnmatch.fnmatchcase(name, pattern) for pattern in excludes
        ):
            continue
        kept.append(name)
    return kept


def changed_files(repo: Path, commit: str) -> list[str]:
    # --first-parent keeps a merge commit's list to what it changed on the mainline.
    out = git(repo, "show", commit, "--first-parent", "--format=", "--name-only", "-z")
    return [name for name in out.split("\0") if name]


def commit_patch(repo: Path, commit: str, files: list[str]) -> str:
    if not files:
        return ""
    return git(repo, "show", commit, "--first-parent", "--format=", "-p", "--", *files)


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- history index


def read_history(repo: Path, rev: str, max_commits: int) -> list[Payload]:
    """First-parent commits newest first, each with sha, parents, date, subject, body."""
    fmt = "%x00".join(("%H", "%P", "%ad", "%s", "%b"))
    out = git(
        repo,
        "log",
        "-z",
        "--first-parent",
        f"-n{max_commits}",
        "--date=short",
        f"--format={fmt}",
        rev,
    )
    commits = []
    fields = out.removesuffix(FIELD_SEP).split(FIELD_SEP) if out else []
    if len(fields) % 5:
        raise GitError("malformed git history")
    for i in range(0, len(fields), 5):
        sha, parents, date, subject, body = fields[i : i + 5]
        pr = SQUASH_SUFFIX.search(subject)
        commits.append(
            {
                "sha": sha,
                "parents": parents.split(),
                "date": date,
                "subject": subject,
                "body": body,
                "pr": int(pr.group(1)) if pr else None,
            }
        )
    return commits


def _pr_number(number: Any) -> bool:
    return isinstance(number, int) and not isinstance(number, bool) and number > 0


def load_prs(raw: Any) -> dict[int, Payload]:
    """Index an offline host export by pull request number."""
    if raw is None:
        return {}
    items = raw.get("items") if isinstance(raw, Mapping) else raw
    if not isinstance(items, list):
        raise ConfigError("--prs-json must be a list of pull requests or {'items': [...]}")
    index: dict[int, Payload] = {}
    for position, item in enumerate(items):
        if not isinstance(item, Mapping) or not _pr_number(item.get("number")):
            raise ConfigError(f"--prs-json item {position} needs an integer number")
        for key in ("introduced_by", "labels"):
            if key in item and not isinstance(item[key], list):
                raise ConfigError(f"--prs-json item {position} {key} must be a list")
        if item["number"] in index:
            raise ConfigError(f"--prs-json item {position} has a duplicate number")
        if not all(_pr_number(n) for n in item.get("introduced_by", [])):
            raise ConfigError(f"--prs-json item {position} introduced_by needs positive PR numbers")
        index[item["number"]] = dict(item)
    return index


def pr_to_sha(commits: list[Payload], prs: Mapping[int, Payload]) -> dict[int, str]:
    index = {c["pr"]: c["sha"] for c in reversed(commits) if c["pr"] is not None}
    for number, item in prs.items():
        merge = item.get("merge_commit_sha")
        if isinstance(merge, str) and re.fullmatch(r"[0-9a-f]{40}", merge):
            index.setdefault(number, merge)
    return index


# ---------------------------------------------------------------- link extraction


def _labels(item: Mapping[str, Any] | None) -> set[str]:
    if not item:
        return set()
    return {str(label).lower() for label in item.get("labels", [])}


def extract_links(commit: Payload, prs: Mapping[int, Payload]) -> list[Payload]:
    """Raw links from one commit: {ref, kind, tier, evidence}. Refs are not resolved yet."""
    message = f"{commit['subject']}\n{commit['body']}"
    own = commit["pr"]
    item = prs.get(own) if own is not None else None
    links: list[Payload] = []
    seen: set[tuple[str, str]] = set()

    def add(ref: str, kind: str, tier: int, evidence: str) -> None:
        if (kind, ref) in seen:
            return
        seen.add((kind, ref))
        links.append({"ref": ref, "kind": kind, "tier": tier, "evidence": evidence.strip()[:200]})

    for match in EXPLICIT_LINK.finditer(message):
        if own is None or int(match.group(1)) != own:
            add(match.group(1), "pr", 1, match.group(0))
    for match in REVERT_LINE.finditer(message):
        add(match.group(1), "sha", 1, match.group(0))
    for number in (item or {}).get("introduced_by", []):
        if isinstance(number, int) and number != own:
            add(str(number), "pr", 1, f"introduced_by #{number} in the host export")
    is_fix = bool(FIX_SUBJECT.match(commit["subject"])) or bool(_labels(item) & FIX_LABELS)
    if is_fix:
        line = commit["subject"]
        for match in PR_REF.finditer(message):
            if own is None or int(match.group(1)) != own:
                add(match.group(1), "pr", 2, line)
        for match in SHA_REF.finditer(message):
            if not commit["sha"].startswith(match.group(0)):
                add(match.group(0), "sha", 2, line)
    return links


# ---------------------------------------------------------------- blame confirmation


def removed_ranges(patch: str) -> dict[str, list[tuple[int, int]]]:
    """Per file, the (start, count) line ranges a `-U0` patch removes or replaces in its parent."""
    ranges: dict[str, list[tuple[int, int]]] = {}
    current: str | None = None
    for line in patch.splitlines():
        if line.startswith("--- "):
            current = line[6:].removesuffix("\t") if line.startswith("--- a/") else None
            continue
        match = HUNK.match(line)
        if match and current is not None:
            count = 1 if match.group(2) is None else int(match.group(2))
            if count > 0:
                ranges.setdefault(current, []).append((int(match.group(1)), count))
    return ranges


def introducer_commits(repo: Path, introducer: str) -> set[str]:
    """The commits a blame line may name: the introducer, or every commit a merge brought in."""
    parents = git(repo, "rev-list", "--parents", "-n1", introducer).split()[1:]
    if len(parents) < 2:
        return {introducer}
    brought = git(repo, "rev-list", f"{parents[0]}..{introducer}").split()
    return set(brought) | {introducer}


def blame_overlap(repo: Path, introducer: str, fix: str, files: list[str]) -> list[Payload]:
    """Lines in `fix^` that `fix` removes or replaces and that blame gives to `introducer`."""
    if not files:
        return []
    owners = introducer_commits(repo, introducer)
    patch = git(repo, "show", fix, "--first-parent", "--format=", "-U0", "--", *files)
    hits: list[Payload] = []
    for path, spans in sorted(removed_ranges(patch).items()):
        args = ["blame", "--no-textconv", "--porcelain"]
        for start, count in spans[:MAX_BLAME_RANGES]:
            args += ["-L", f"{start},+{count}"]
        proc = run_git(repo, *args, f"{fix}^", "--", path)
        if proc.returncode != 0:
            continue  # the file did not exist in fix^ under this name
        lines = sorted(
            int(parts[2])
            for parts in (
                row.split() for row in proc.stdout.splitlines() if not row.startswith("\t")
            )
            if len(parts) >= 3
            and len(parts[0]) == 40
            and parts[0] in owners
            and parts[2].isascii()
            and parts[2].isdigit()
        )
        if lines:
            hits.append({"file": path, "lines": lines})
    return hits


# ---------------------------------------------------------------- mining


def mine(
    repo: Path,
    rev: str,
    *,
    prs: Mapping[int, Payload],
    max_commits: int = DEFAULT_MAX_COMMITS,
    max_diff_chars: int = DEFAULT_MAX_DIFF_CHARS,
    include_docs: bool = False,
    excludes: tuple[str, ...] = (),
) -> Payload:
    """Return {candidates, examined} for every blame-confirmed pair reachable from `rev`."""
    commits = read_history(repo, rev, max_commits)
    by_pr = pr_to_sha(commits, prs)
    by_sha = {c["sha"]: c for c in commits}
    funnel = dict.fromkeys(
        (
            "links_found",
            "unresolved_links",
            "self_links",
            "non_ancestor",
            "no_shared_reviewable_file",
            "no_blame_overlap",
            "over_size_cap",
            "duplicates",
        ),
        0,
    )
    candidates: list[Payload] = []
    seen: set[tuple[str, str]] = set()
    fix_commits = 0
    for commit in commits:
        links = extract_links(commit, prs)
        if not links:
            continue
        fix_commits += 1
        fix = commit["sha"]
        if not commit["parents"]:
            continue
        fix_files: list[str] | None = None
        for link in links:
            funnel["links_found"] += 1
            introducer = (
                by_pr.get(int(link["ref"]))
                if link["kind"] == "pr"
                else resolve_commit(repo, link["ref"])
            )
            if introducer is None:
                funnel["unresolved_links"] += 1
                continue
            if introducer == fix:
                funnel["self_links"] += 1
                continue
            if (introducer, fix) in seen:
                funnel["duplicates"] += 1
                continue
            seen.add((introducer, fix))
            if not is_ancestor(repo, introducer, commit["parents"][0]):
                funnel["non_ancestor"] += 1
                continue
            if fix_files is None:
                fix_files = reviewable(changed_files(repo, fix), include_docs, excludes)
            intro_files = reviewable(changed_files(repo, introducer), include_docs, excludes)
            shared = sorted(set(fix_files) & set(intro_files))
            if not shared:
                funnel["no_shared_reviewable_file"] += 1
                continue
            hits = blame_overlap(repo, introducer, fix, shared)
            if not hits:
                funnel["no_blame_overlap"] += 1
                continue
            patch = commit_patch(repo, introducer, intro_files)
            if len(patch) > max_diff_chars:
                funnel["over_size_cap"] += 1
                continue
            intro = by_sha.get(introducer, {})
            candidates.append(
                {
                    "introducer": introducer,
                    "introducer_pr": intro.get("pr"),
                    "introducer_subject": intro.get("subject"),
                    "fix": fix,
                    "fix_pr": commit["pr"],
                    "fix_subject": commit["subject"],
                    "fix_date": commit["date"],
                    "link_tier": link["tier"],
                    "link_evidence": link["evidence"],
                    "blame_lines": hits,
                    "files_reviewed": intro_files,
                    "diff_chars": len(patch),
                    "diff_sha256": digest(patch),
                }
            )
    candidates.sort(key=lambda c: (c["link_tier"], c["fix_date"], c["fix"], c["introducer"]))
    return {
        "candidates": candidates,
        "examined": {
            "commits_scanned": len(commits),
            "fix_commits": fix_commits,
            **funnel,
            "candidates_emitted": len(candidates),
        },
        "truncated": len(commits) >= max_commits,
    }
