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

import codecs
import fnmatch
import hashlib
import os
import re
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from operator import itemgetter
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypedDict

import bootstrap_mine

if TYPE_CHECKING:
    from typing import Unpack

GIT_TIMEOUT_S = 60
FIELD_SEP = "\x00"
DEFAULT_MAX_DIFF_CHARS = 110_000
DEFAULT_MAX_COMMITS = 3000
MAX_BLAME_RANGES = 200
BLAME_HEADER_FIELDS = 3
SHA_LENGTH = 40
MERGE_PARENTS = 2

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
HUNK = re.compile(r"(?m)^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@")

Payload = dict[str, Any]
JsonValue = str | int | float | None | list[Any] | Payload
ConfigError = bootstrap_mine.ConfigError
GitError = bootstrap_mine.GitError


def require(condition: JsonValue, message: str) -> None:
    if not condition:
        raise ConfigError(message)


def run_git(repo: Path, *args: str) -> bootstrap_mine.GitResult:
    # A caller running in a hook can point git at a different repository.
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env["GIT_NO_LAZY_FETCH"] = "1"
    pins = (  # Pinned so user diff configuration cannot change the frozen evidence.
        "color.ui=false",
        "core.quotePath=false",
        "log.showSignature=false",
        "diff.context=3",
        "diff.suppressBlankEmpty=false",
        "diff.indentHeuristic=true",
        "diff.submodule=short",
    )
    base = ["--no-replace-objects", "--literal-pathspecs", *(a for p in pins for a in ("-c", p))]
    if args[0] == "show":
        args = (
            "show",
            "-O/dev/null",
            "--inter-hunk-context=0",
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
    return bootstrap_mine.run_git(repo, *base, *args, env=env, timeout=GIT_TIMEOUT_S)


def git(repo: Path, *args: str) -> str:
    proc = run_git(repo, *args)
    if proc.returncode != 0:
        message = f"git {' '.join(args[:3])} failed: {proc.stderr.strip()[:300]}"
        raise GitError(message)
    output: str = proc.stdout
    return output


def repo_root(path: Path) -> Path:
    if not path.is_dir():
        message = f"repository path is not a directory: {path}"
        raise ConfigError(message)
    proc = run_git(path, "rev-parse", "--show-toplevel")
    if proc.returncode != 0:
        message = f"not a git repository: {path}"
        raise ConfigError(message)
    return Path(proc.stdout.strip()).resolve()


def resolve_commit(repo: Path, ref: str) -> str | None:
    # Full SHA of `ref` as a commit, or None when it does not name one.
    if not ref or ref.startswith("-"):
        return None
    proc = run_git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    if proc.returncode not in {0, 1}:
        message = f"git rev-parse failed: {proc.stderr.strip()[:300]}"
        raise GitError(message)
    return proc.stdout.strip() if proc.returncode == 0 else None


def is_ancestor(repo: Path, older: str, newer: str) -> bool:
    proc = run_git(repo, "merge-base", "--is-ancestor", older, newer)
    if proc.returncode not in {0, 1}:
        message = f"git merge-base failed: {proc.stderr.strip()[:300]}"
        raise GitError(message)
    return bool(proc.returncode == 0)


# ---------------------------------------------------------------- file filter


def reviewable(names: Iterable[str], *, include_docs: bool, excludes: tuple[str, ...]) -> list[str]:
    return [
        name
        for name in names
        if name
        and not ALWAYS_EXCLUDED.search(name)
        and (include_docs or not DOC_PATHS.search(name))
        and not any(name.startswith(p) or fnmatch.fnmatchcase(name, p) for p in excludes)
    ]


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
    # First-parent commits newest first, each with sha, parents, date, subject, body.
    fmt = "--format=%H%x00%P%x00%ad%x00%s%x00%b"
    out = git(repo, "log", "-z", "--first-parent", f"-n{max_commits}", "--date=short", fmt, rev)
    commits = []
    fields = out.removesuffix(FIELD_SEP).split(FIELD_SEP) if out else []
    if len(fields) % 5:
        message = "malformed git history"
        raise GitError(message)
    for i in range(0, len(fields), 5):
        sha, parents, date = fields[i : i + 3]
        subject, body = fields[i + 3 : i + 5]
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


def positive_integer(value: JsonValue) -> bool:
    match value:
        case bool():
            return False
    return isinstance(value, int) and value > 0


def load_prs(raw: JsonValue) -> dict[int, Payload]:
    if raw is None:
        return {}
    items = raw.get("items") if isinstance(raw, Mapping) else raw
    if not isinstance(items, list):
        message = "--prs-json must be a list of pull requests or {'items': [...]}"
        raise ConfigError(message)
    index: dict[int, Payload] = {}
    for position, item in enumerate(items):
        where = f"--prs-json item {position}"
        require(
            isinstance(item, Mapping) and positive_integer(item.get("number")),
            f"{where} needs an integer number",
        )
        for key in ("introduced_by", "labels"):
            require(key not in item or isinstance(item[key], list), f"{where} {key} must be a list")
        require(item["number"] not in index, f"{where} has a duplicate number")
        require(
            all(map(positive_integer, item.get("introduced_by", ()))),
            f"{where} introduced_by needs positive PR numbers",
        )
        require(
            all(isinstance(x, str) for x in item.get("labels", ())), f"{where} labels need strings"
        )
        index[item["number"]] = dict(item)
    return index


def pr_to_sha(commits: list[Payload], prs: Mapping[int, Payload]) -> dict[int, str]:
    index = {c["pr"]: c["sha"] for c in reversed(commits) if c["pr"] is not None}
    for number, item in prs.items():
        merge = item.get("merge_commit_sha")
        if isinstance(merge, str) and re.fullmatch(r"[0-9a-f]{40}", merge):
            index.setdefault(number, merge)
    return index


def _index_history(commits: list[Payload], by_pr: dict[int, str]) -> dict[str, Payload]:
    # Prefer the parsed squash suffix. Never guess between shared merge SHAs.
    counts = Counter(by_pr.values())
    numbers = {sha: number for number, sha in by_pr.items() if counts[sha] == 1}
    return {c["sha"]: c | {"pr": c["pr"] or numbers.get(c["sha"])} for c in commits}


# ---------------------------------------------------------------- link extraction


def _references(commit: Payload, item: Payload) -> Iterator[tuple[str, str, int, str]]:
    message = f"{commit['subject']}\n{commit['body']}"
    own = commit["pr"]
    for match in EXPLICIT_LINK.finditer(message):
        if int(match.group(1)) != own:
            yield match.group(1), "pr", 1, match.group(0)
    yield from ((m.group(1), "sha", 1, m.group(0)) for m in REVERT_LINE.finditer(message))
    for number in item.get("introduced_by", ()):
        if isinstance(number, int) and number != own:
            yield str(number), "pr", 1, f"introduced_by #{number} in the host export"
    labels = {str(label).lower() for label in item.get("labels", ())}
    subject = commit["subject"]
    if FIX_SUBJECT.match(subject) or labels & FIX_LABELS:
        for match in PR_REF.finditer(message):
            if int(match.group(1)) != own:
                yield match.group(1), "pr", 2, subject
        for match in SHA_REF.finditer(message):
            if not commit["sha"].startswith(match.group(0)):
                yield match.group(0), "sha", 2, subject


def extract_links(commit: Payload, prs: Mapping[int, Payload]) -> list[Payload]:
    # Keep the strongest evidence for each reference, in message order.
    item = prs.get(commit["pr"]) or {}
    links: list[Payload] = []
    seen: set[tuple[str, str]] = set()
    for ref, kind, tier, evidence in _references(commit, item):
        if (kind, ref) not in seen:
            seen.add((kind, ref))
            links.append(
                {"ref": ref, "kind": kind, "tier": tier, "evidence": evidence.strip()[:200]}
            )
    return links


# ---------------------------------------------------------------- blame confirmation


def check_blame(blame: list[Payload], files: list[str]) -> None:
    require(isinstance(blame, list), "invalid blame lines")
    for entry in blame:
        lines = entry["lines"]
        require(
            entry["file"] in files
            and isinstance(lines, list)
            and all(map(positive_integer, lines)),
            "invalid blame lines",
        )


def removed_ranges(patch: str) -> dict[str, list[tuple[int, int]]]:
    # Per file, the (start, count) line ranges a `-U0` patch removes or replaces in its parent.
    ranges: dict[str, list[tuple[int, int]]] = {}
    # Only the first old-file header in each diff is metadata. SQL can delete "-- ...".
    for section in re.split(r"(?m)^diff --git ", patch):
        header = re.search(r"(?m)^--- (.*)$", section)
        if not header:
            continue
        path = header.group(1).removesuffix("\t")
        if path.startswith('"'):
            path = codecs.escape_decode(path[1:-1].encode())[0].decode(errors="replace")
        if not path.startswith("a/"):
            continue
        for match in HUNK.finditer(section):
            count = int(match.group(2) or 1)
            if count > 0:
                ranges.setdefault(path[2:], []).append((int(match.group(1)), count))
    return ranges


def introducer_commits(repo: Path, introducer: str) -> set[str]:
    # The commits a blame line may name: the introducer, or every commit a merge brought in.
    parents = git(repo, "rev-list", "--parents", "-n1", introducer).split()[1:]
    if len(parents) < MERGE_PARENTS:
        return {introducer}
    brought = git(repo, "rev-list", f"{parents[0]}..{introducer}").split()
    return set(brought) | {introducer}


def _blamed_lines(
    repo: Path, fix: str, path: str, spans: list[tuple[int, int]], owners: set[str]
) -> list[int]:
    # Past MAX_BLAME_RANGES, one whole-file blame; keep only the removed lines.
    # Ranges are compared, never expanded: a hunk count comes from untrusted patch text.
    few = spans if len(spans) <= MAX_BLAME_RANGES else []
    ranges = (a for s, c in few for a in ("-L", f"{s},+{c}"))
    flags = ("blame", "--no-textconv", "--porcelain", "--no-ignore-revs-file")
    output = git(repo, *flags, *ranges, f"{fix}^", "--", path)
    return sorted(
        int(parts[2])
        for parts in (row.split() for row in output.splitlines() if not row.startswith("\t"))
        if len(parts) >= BLAME_HEADER_FIELDS
        and len(parts[0]) == SHA_LENGTH
        and parts[0] in owners
        and re.fullmatch(r"[0-9]+", parts[2])
        and any(s <= int(parts[2]) < s + c for s, c in spans)
    )


def blame_overlap(repo: Path, introducer: str, fix: str, files: list[str]) -> list[Payload]:
    # Lines in `fix^` that `fix` removes or replaces and that blame gives to `introducer`.
    if not files:
        return []
    owners = introducer_commits(repo, introducer)
    patch = git(repo, "show", fix, "--first-parent", "--format=", "-U0", "--", *files)
    return [
        {"file": path, "lines": lines}
        for path, spans in sorted(removed_ranges(patch).items())
        if (lines := _blamed_lines(repo, fix, path, spans, owners))
    ]


# ---------------------------------------------------------------- mining


def _introducers(
    repo: Path, commit: Payload, links: list[Payload], by_pr: dict[int, str], funnel: dict[str, int]
) -> Iterator[tuple[str, Payload]]:
    seen: set[str] = set()
    for link in links:
        funnel["links_found"] += 1
        ref = link["ref"]
        revision = by_pr.get(int(ref), "") if link["kind"] == "pr" else ref
        sha = resolve_commit(repo, revision)
        if sha is None:
            funnel["unresolved_links"] += 1
        elif sha == commit["sha"]:
            funnel["self_links"] += 1
        elif sha in seen:
            funnel["duplicates"] += 1
        else:
            seen.add(sha)
            if is_ancestor(repo, sha, commit["parents"][0]):
                yield sha, link
            else:
                funnel["non_ancestor"] += 1


class MineOptions(TypedDict, total=False):
    max_commits: int
    max_diff_chars: int
    include_docs: bool
    excludes: tuple[str, ...]


def _shallow(repo: Path) -> bool:
    return git(repo, "rev-parse", "--is-shallow-repository").strip() == "true"


def mine(
    repo: Path, rev: str, *, prs: Mapping[int, Payload], **options: Unpack[MineOptions]
) -> Payload:
    max_commits = options.get("max_commits", DEFAULT_MAX_COMMITS)
    history = read_history(repo, rev, max_commits + 1)
    commits = history[:max_commits]
    by_pr = pr_to_sha(commits, prs)
    by_sha = _index_history(commits, by_pr)
    funnel = {
        "fix_commits": 0,
        "links_found": 0,
        "unresolved_links": 0,
        "self_links": 0,
        "non_ancestor": 0,
        "no_shared_reviewable_file": 0,
        "no_blame_overlap": 0,
        "over_size_cap": 0,
        "duplicates": 0,
    }

    def files(sha: str) -> list[str]:
        return reviewable(
            changed_files(repo, sha),
            include_docs=options.get("include_docs", False),
            excludes=options.get("excludes", ()),
        )

    candidates: list[Payload] = []
    for commit in by_sha.values():
        links = extract_links(commit, prs)
        if not links:
            continue
        funnel["fix_commits"] += 1
        if not commit["parents"]:
            continue
        resolved = list(_introducers(repo, commit, links, by_pr, funnel))
        if not resolved:
            continue
        fix_files = files(commit["sha"])
        for introducer, link in resolved:
            intro_files = files(introducer)
            shared = sorted(set(fix_files).intersection(intro_files))
            if not shared:
                funnel["no_shared_reviewable_file"] += 1
                continue
            hits = blame_overlap(repo, introducer, commit["sha"], shared)
            if not hits:
                funnel["no_blame_overlap"] += 1
                continue
            patch = commit_patch(repo, introducer, intro_files)
            if len(patch) > options.get("max_diff_chars", DEFAULT_MAX_DIFF_CHARS):
                funnel["over_size_cap"] += 1
                continue
            intro = by_sha.get(introducer) or {}
            candidates.append(
                {
                    "introducer": introducer,
                    "introducer_pr": intro.get("pr"),
                    "introducer_subject": intro.get("subject"),
                    "fix": commit["sha"],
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
    candidates.sort(key=itemgetter("link_tier", "fix_date", "fix", "introducer"))
    return {
        "candidates": candidates,
        "examined": {
            "commits_scanned": len(commits),
            **funnel,
            "candidates_emitted": len(candidates),
        },
        "truncated": len(history) > max_commits or _shallow(repo),
        "shallow": _shallow(repo),
    }
