"""Read one skill or one agent at one git ref, for the ADR-127 evidence check.

``check_skill_rewrite_evidence.py`` owns the gate. This module owns the
read-only git access, the prompt surface, the ``metadata.shape`` and
``allowed-tools`` frontmatter, the ``reference`` grant allowlist, and the
moved-line count behind trigger 4.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

_REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [p for p in (str(_REPO_ROOT),) if p not in sys.path]

from scripts.hook_utilities.frontmatter_block import split_frontmatter  # noqa: E402

SHAPES = frozenset({"driver", "reference"})
SKILL_DIRS = ("src/claude/skills/{n}", ".claude/skills/{n}")
PLUGIN_DIR = "src/claude"
AGENT_DIR = f"{PLUGIN_DIR}/agents"


# Trigger 4: at least this many SKILL.md lines of at least this length must
# reappear verbatim in references/. Measured on 400 first-parent commits of
# main to c0b72f8539 (2026-11-25): 5 skill changes in 4 commits fire. In
# each, SKILL.md shrank and a reference file gained the removed lines.
MOVE_MIN_LINES = 3
MOVE_MIN_CHARS = 32
# A ``git cat-file --batch`` header is ``<object id> <type> <size>``.
_BATCH_HEADER_FIELDS = 3

# A `reference` skill may hold only these grants (ADR-127 decision 1). An
# allowlist, not a denylist: a denylist of push and PR-write forms leaked
# `git -C . push`, `uv:*`, and list-form grants in review.
# Delegation tools (Task, Agent) are out: a subagent can hold any grant.
# Working-tree writes stay in, since ADR-127 decision 1 says a file write
# does not make a skill a driver; a write beside any Bash grant still fails.
_REFERENCE_TOOLS = frozenset(
    {
        "Read",
        "Grep",
        "Glob",
        "LS",
        "Skill",
        "TodoWrite",
        "Write",
        "Edit",
        "MultiEdit",
        "NotebookEdit",
        "WebFetch",
        "WebSearch",
        "AskUserQuestion",
    }
)
_READ_MCP = re.compile(r"^mcp__[\w-]+__(?:get|list|read|search|find|query)[\w-]*$")
_MCP_WRITE_WORD = re.compile(r"replace|write|create|delete|update|edit|set|add|insert|rename|move")
_WRITE_TOOLS = frozenset({"Write", "Edit", "MultiEdit", "NotebookEdit"})
_GRANT = re.compile(r"(?P<tool>[A-Za-z][\w.-]*)(?:\((?P<inner>[^)]*)\))?")
_READ_BASH = re.compile(
    r"^(?:git (?:diff|log|show|status|rev-parse|ls-files|ls-tree|merge-base|blame|cat-file)"
    r"|git branch --show-current|date|ls|wc|python3 -m json\.tool)(?:[: ]|$)"
)
_INTERPRETER = r"(?:python3|uv run --frozen python)(?: -I)?\s*:?\s*"
# A Bash grant holding a path climb or a shell operator can chain past the
# command it names, so it never counts as read-only. `git diff --output`
# writes a file and `--ext-diff` runs a program. This reads the grant text
# only: a `*` in a grant still lets the model add these flags at run time.
_UNSAFE_BASH = re.compile(
    r"\.\.|[;&|`<>]|\$\(|\s-O|--output|--ext-diff|--textconv|--open-files-in-pager"
)


class GitError(RuntimeError):
    """A git command failed; the check cannot see the repository state."""


class Git:
    """Read-only git access rooted at one repository."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def _run(
        self, *args: str, ok_codes: tuple[int, ...] = (0,), stdin: bytes | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        try:
            proc = subprocess.run(
                ["git", "-C", str(self.root), *args],
                capture_output=True,
                check=False,
                timeout=60,
                input=stdin,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise GitError(f"git {' '.join(args)}: {exc}") from exc
        if proc.returncode not in ok_codes:
            err = proc.stderr.decode("utf-8", "replace").strip()
            raise GitError(f"git {' '.join(args)} exited {proc.returncode}: {err}")
        return proc

    def text(self, *args: str, stdin: bytes | None = None) -> str:
        return self._run(*args, stdin=stdin).stdout.decode("utf-8", "replace")

    def files(self, ref: str, prefix: str) -> list[str]:
        out = self._run("ls-tree", "-r", "-z", "--name-only", ref, "--", prefix).stdout
        return [p for p in out.decode("utf-8", "replace").split("\0") if p]

    def tree_blobs(self, ref: str, prefix: str) -> dict[str, str]:
        """Path to blob id for each file at *ref* under *prefix* (a file or a directory)."""
        out = self._run("ls-tree", "-r", "-z", ref, "--", prefix).stdout
        entries = filter(None, out.decode("utf-8", "replace").split("\0"))
        return {path: meta.split()[2] for meta, _, path in (e.partition("\t") for e in entries)}

    def regular_files(self, ref: str, prefix: str) -> list[str]:
        """Paths at *ref* under *prefix* whose mode is a regular file.

        A symlink (120000) or a submodule (160000) is left out, as the receipt writer skips a
        symlink in the working tree.

        Returns:
            The regular file paths, in ``git ls-tree`` order.
        """
        out = self._run("ls-tree", "-r", "-z", ref, "--", prefix).stdout
        entries = filter(None, out.decode("utf-8", "replace").split("\0"))
        rows = (e.partition("\t") for e in entries)
        return [path for meta, _, path in rows if meta.split()[0].startswith("100")]

    def sha256_of_files(self, ref: str, paths: list[str]) -> dict[str, str]:
        """Hash the bytes of each path at *ref* with one ``git cat-file --batch`` run.

        Returns:
            Path to the SHA-256 of its bytes.

        Raises:
            GitError: A path holds a newline, git fails, an object is not a blob, or the
                output is short or malformed.
        """
        if any("\n" in p for p in paths):
            msg = "a path with a newline cannot go through git cat-file --batch"
            raise GitError(msg)
        request = "".join(f"{ref}:{p}\n" for p in paths).encode("utf-8")
        out = self._run("cat-file", "--batch", stdin=request).stdout
        found: dict[str, str] = {}
        pos = 0
        for path in paths:
            end = out.find(b"\n", pos)
            if end < 0:
                msg = f"git cat-file --batch: output ends before the header of {ref}:{path}"
                raise GitError(msg)
            header = out[pos:end].split()
            if len(header) != _BATCH_HEADER_FIELDS or header[1] != b"blob":
                msg = f"git cat-file --batch: {ref}:{path} is not a blob"
                raise GitError(msg)
            start = end + 1
            if not header[2].isdigit() or start + int(header[2]) > len(out):
                msg = f"git cat-file --batch: output is short or malformed for {ref}:{path}"
                raise GitError(msg)
            size = int(header[2])
            found[path] = hashlib.sha256(out[start : start + size]).hexdigest()
            pos = start + size + 1
        return found

    def adding_commit(self, ref: str, path: str) -> str | None:
        """The newest commit reachable from *ref* that added *path*, or None when none shows it.

        A merge shows no diff without ``-m``, so a file that only a merge
        commit introduced has no entry here. ``--topo-order`` puts every
        child before its parents, so the first line is the newest add: the
        one that put the file at *ref*, not an older add of a path that was
        deleted and reused. ``--literal-pathspecs`` stops a file named
        ``*.json`` from matching its neighbours.
        """
        out = self.text(
            "--literal-pathspecs",
            "log",
            "--full-history",
            "--topo-order",
            "--diff-filter=A",
            "--format=%H",
            ref,
            "--",
            path,
        )
        shas = out.split()
        return shas[0] if shas else None

    def blob(self, ref: str, path: str) -> bytes:
        return self._run("cat-file", "blob", f"{ref}:{path}").stdout

    def is_ancestor(self, ancestor: str, descendant: str) -> bool | None:
        """True or False, or None when git cannot find *ancestor* (exit 128)."""
        proc = self._run("merge-base", "--is-ancestor", ancestor, descendant, ok_codes=(0, 1, 128))
        return None if proc.returncode == 128 else proc.returncode == 0


@dataclass
class SkillSide:
    """One skill at one ref."""

    skill_md_path: str | None = None
    skill_md: str = ""
    references: dict[str, str] = field(default_factory=dict)
    shape: str | None = None
    allowed_tools: str = ""
    tools_error: str | None = None
    error: str | None = None

    @property
    def surface(self) -> str:
        """The text `load_prompt_surface_from_file` feeds the model."""
        return "\n".join([self.skill_md, *(self.references[k] for k in sorted(self.references))])


def _decode(data: bytes) -> str:
    """Decode as `Path.read_text` does: strict UTF-8, universal newlines."""
    return data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")


def read_skill(git: Git, ref: str, name: str) -> SkillSide:
    """Load a skill's rendered prompt surface and frontmatter at *ref*."""
    side = SkillSide()
    for template in SKILL_DIRS:
        base = template.format(n=name)
        listing = git.files(ref, f"{base}/")
        if f"{base}/SKILL.md" not in listing:
            continue
        side.skill_md_path = f"{base}/SKILL.md"
        try:
            side.skill_md = _decode(git.blob(ref, side.skill_md_path))
            for path in listing:
                rest = path.removeprefix(f"{base}/references/")
                if rest != path and "/" not in rest and rest.endswith(".md"):
                    side.references[rest] = _decode(git.blob(ref, path))
        except UnicodeDecodeError as exc:
            side.error = f"{ref}: prompt surface is not UTF-8: {exc}"
            return side
        _read_frontmatter(side, ref)
        return side
    return side


def _read_frontmatter(side: SkillSide, ref: str) -> None:
    """Fill shape and grants from the leading block.

    The fences come from ``scripts/hook_utilities/frontmatter_block.py``, so
    a ``----`` or ``--- `` fence reads here as it does for every other check.
    The YAML load stays ``yaml.safe_load``: a skill file that repeats a key
    is the frontmatter validator's finding, not this one.
    """
    split = split_frontmatter(side.skill_md)
    try:
        front = yaml.safe_load(split.raw) if split.found else None
    except yaml.YAMLError as exc:
        side.error = f"{ref}: frontmatter is not valid YAML: {exc}"
        return
    front = front if isinstance(front, dict) else {}
    metadata = front.get("metadata")
    shape = metadata.get("shape") if isinstance(metadata, dict) else None
    valid = isinstance(shape, str) and shape in SHAPES
    if shape is not None and not valid:
        side.error = f"{ref}: metadata.shape is {shape!r}; it must be driver or reference"
    side.shape = shape if valid else None
    tools = front.get("allowed-tools")
    if isinstance(tools, list) and all(isinstance(t, str) for t in tools):
        tools = ", ".join(tools)
    if tools is not None and not isinstance(tools, str):
        side.tools_error = f"allowed-tools is a {type(tools).__name__}, not a string or list"
    side.allowed_tools = tools if isinstance(tools, str) else ""


def _split_grants(allowed_tools: str) -> list[str]:
    """Split on commas outside parentheses; blank segments are dropped.

    The whole string is consumed, so a token the grant pattern cannot match
    stays visible to the caller. A pattern that only searched would skip it.
    """
    grants, depth, start = [], 0, 0
    for index, char in enumerate(allowed_tools):
        if char == "(":
            depth += 1
        elif char == ")":
            depth = max(depth - 1, 0)
        elif char == "," and depth == 0:
            grants.append(allowed_tools[start:index].strip())
            start = index + 1
    grants.append(allowed_tools[start:].strip())
    return [g for g in grants if g]


def reference_grant_findings(name: str, allowed_tools: str) -> list[str]:
    """Grants outside the `reference` allowlist (ADR-127 decision 1).

    Bash is allowed only for a read-only command or for an interpreter that
    runs a script under this skill's own ``scripts/`` directory. A reference
    skill whose own script pushes is still a driver; a reviewer owns that.

    Every comma-separated token must parse as ``Tool`` or ``Tool(inner)``.
    A token that does not, such as ``*`` or ``mcp__x__*``, is a finding: the
    frontmatter validator reads ``*`` as a live wildcard grant.
    """
    own_script = re.compile(rf"^{_INTERPRETER}\S*skills/{re.escape(name)}/scripts/\S*$")
    problems = []
    grants = _split_grants(allowed_tools)
    for grant in grants:
        match = _GRANT.fullmatch(grant)
        if match is None:
            problems.append(f"shape is reference but allowed-tools grants {grant}")
            continue
        tool, inner = match.group("tool"), match.group("inner")
        if tool == "Bash":
            ok = (
                inner is not None
                and "," not in inner
                and not _UNSAFE_BASH.search(inner)
                and bool(_READ_BASH.match(inner.strip()) or own_script.match(inner.strip()))
            )
        else:
            ok = inner is None and (
                tool in _REFERENCE_TOOLS
                or bool(_READ_MCP.match(tool) and not _MCP_WRITE_WORD.search(tool.split("__")[-1]))
            )
        if not ok:
            problems.append(f"shape is reference but allowed-tools grants {grant}")
    writes = sorted({g for g in grants if g in _WRITE_TOOLS})
    if writes and any(g.startswith("Bash") for g in grants):
        problems.append(
            f"shape is reference but allowed-tools grants {writes} beside a Bash grant; "
            "the model could write a script or a git config and run it"
        )
    return problems


def moved_lines(base: SkillSide, head: SkillSide) -> int:
    """Count lines removed from SKILL.md that reappear in an added reference line.

    Only lines of at least `MOVE_MIN_CHARS` count, so blank lines, headings,
    and table rules do not make a coincidental match.
    """
    removed = {
        line[2:].strip()
        for line in difflib.ndiff(base.skill_md.splitlines(), head.skill_md.splitlines())
        if line.startswith("- ") and len(line[2:].strip()) >= MOVE_MIN_CHARS
    }
    added: set[str] = set()
    for name, text in head.references.items():
        old = {line.strip() for line in base.references.get(name, "").splitlines()}
        added |= {line.strip() for line in text.splitlines()} - old
    return len(removed & added)


def plugin_rows(git: Git, ref: str, plugin_dir: str = PLUGIN_DIR) -> list[list[str]]:
    """Sorted ``[path relative to plugin_dir, file sha256]`` rows of the regular files at *ref*.

    The plugin tree the runner stages is ``src/claude``. This is the row set that
    ``_skillopt_evidence_receipt.agent_tree_sha256`` hashes in the working tree.

    Returns:
        The rows, sorted by path.
    """
    prefix = f"{plugin_dir}/"
    files = git.regular_files(ref, prefix)
    shas = git.sha256_of_files(ref, files)
    return sorted([path[len(prefix) :], shas[path]] for path in files)


def rows_digest(rows: list[list[str]]) -> str:
    """Hash rows as the receipt writer does: canonical JSON over the sorted rows.

    The conformance tests ``test_the_surface_hash_matches_the_writer`` and
    ``test_the_tree_hash_matches_the_writer`` in ``tests/validation/test_agent_rewrite_gate.py``
    fail when this digest and the writer's digest differ.

    Returns:
        The SHA-256 hex digest.
    """
    text = json.dumps(sorted(rows), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_agent(git: Git, ref: str, name: str) -> SkillSide:
    """Read one agent at one ref. Only the existence of ``src/claude/agents/<name>.md`` matters.

    Returns:
        A side whose ``skill_md_path`` is the agent file, or None when it is absent.
    """
    path = f"{AGENT_DIR}/{name}.md"
    return SkillSide(skill_md_path=path if path in git.files(ref, path) else None)


def agent_prompt_surface_sha256(git: Git, ref: str, name: str) -> str:
    """Hash the one row ``[["<name>.md", sha256]]``, as the receipt writer hashes the file.

    Conformance test: ``test_the_surface_hash_matches_the_writer``.

    Returns:
        The SHA-256 hex digest of that row.
    """
    path = f"{AGENT_DIR}/{name}.md"
    return rows_digest([[f"{name}.md", hashlib.sha256(git.blob(ref, path)).hexdigest()]])


def agent_tree_sha256(rows: list[list[str]], name: str) -> str:
    """Hash the plugin tree *rows* (from :func:`plugin_rows`) except ``agents/<name>.md``.

    Conformance test: ``test_the_tree_hash_matches_the_writer``.

    Returns:
        The SHA-256 hex digest of the rows that are left.
    """
    skipped = f"agents/{name}.md"
    return rows_digest([row for row in rows if row[0] != skipped])
