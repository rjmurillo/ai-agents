"""Every script under scripts/validation and build/scripts must have a caller.

The sibling module ``test_ci_scripts_are_wired`` asks whether a workflow step
names a script literally. That is the right question for ``scripts/ci``, where
every guard is invoked directly, and it found nothing there.

Pointed at the two larger directories the same question reports 59 of 89
scripts unwired (issue #3341). That number is an artifact of the model, not a
defect count. Most of those scripts are invoked through an aggregator
(``pre_pr.py``, ``build_all.py``), imported as a library by something a
workflow does run, or called from a hook or a skill. Literal reference cannot
see any of that, and an allowlist with 59 entries would reproduce the defect
from #3329 with extra ceremony: a list nobody reads, silencing a guard nobody
trusts.

This asks the question the failure mode actually poses. #3329 was two guards
that shipped with green tests and no caller anywhere. So: is this script
reachable from anything that runs? Reachability follows imports and executable
script-path literals, ignoring comments and docstrings, transitively from four
entry surfaces:

- a live ``run:`` body in a workflow or composite action
- a git hook, via ``lefthook.yml`` or ``.githooks/``
- a skill, via helper scripts named by its ``SKILL.md``
- an eval runner, via the command paths under ``evals/`` in ``evals/README.md``

Workflow, hook, and skill documentation can name an entry point. Once a
``SKILL.md`` names a helper script, the graph follows that helper's imports and
executable string literals.

Under that model the scripts (128 under scripts/validation plus 30 under
build/scripts at the time of this edit) yield seven unreachable, real decisions
recorded in ``_NO_CALLER`` below rather than a bulk exemption.

What this does not do: prove the caller is correct, or that the script would
pass if run. The entry below is unreachable precisely because it fails
against the current tree, which is tracked separately. Reachability is the
floor, not the ceiling.
"""

from __future__ import annotations

import ast
import functools
import re
from collections.abc import Iterable
from pathlib import Path
from typing import NamedTuple

import pytest

from tests.ci.test_ci_scripts_are_wired import _live_run_blocks, _strip_commented_lines

_REPO_ROOT = Path(__file__).resolve().parents[2]
_GUARDED_DIRS = ("scripts/validation", "build/scripts")

# Spelled-out counts, so the module docstring can be checked against reality.
_NUMBER_WORDS = {
    0: "no",
    1: "one",
    2: "two",
    3: "three",
    4: "four",
    5: "five",
    6: "six",
    7: "seven",
    8: "eight",
    9: "nine",
    10: "ten",
    11: "eleven",
    12: "twelve",
}

# Directories searched when following a reference from one script to another.
_CALLER_ROOTS = (
    "scripts",
    "build",
    "evals",
    ".claude/hooks",
    ".claude/skills",
    "src/copilot-cli/skills",
    "src/claude",
)

# Scripts with no caller on any entry surface. Each needs a non-empty reason,
# so adding one is a decision rather than a way to silence this test.
_NO_CALLER: dict[str, str] = {
    "scripts/validation/validate_seed_parity.py": (
        "Forensic tool, and its own module docstring says so: 'This is a "
        "FORENSIC TOOL, not a regression gate. Do NOT add it to CI.' It answers "
        "a one-time historical question about how the review axes under "
        "REQ-008 were seeded. Wiring it would make it a gate it was explicitly "
        "written not to be."
    ),
    "scripts/validation/check_handoff_resume.py": (
        "Run by an agent at resume time, not by a workflow, hook, or skill. The "
        "orchestrator Resume Check and the HANDOFF.md template name it, and "
        "agent prose is not an entry surface this graph follows. Wiring it into "
        "CI would run it against a handoff that does not exist there, and "
        "wiring it into a SKILL.md adds a ratcheted upstream-path reference to a "
        "shipped skill (issue #5766)."
    ),
    "scripts/validation/check_plugin_scanner_score.py": (
        "The on-demand local twin of CI's Plugin Scanner check. The pre-push "
        "hook ran it until 2026-11-27, when ADR-104 moved the score to CI. "
        "plugin-scanner.yml runs the pinned scanner action, not this script, "
        "and names it as the local twin in a comment. A developer runs it by "
        "hand before a push that touches plugin surfaces. "
        "tests/validation/test_check_plugin_scanner_score.py and "
        "test_check_plugin_scanner_run.py are its callers."
    ),
    "scripts/validation/smoke_quota_report.py": (
        "Its workflow steps ran after the model smoke legs, which PR #7654 deleted "
        "on 2026-11-27. Until 2027-01-01 only a file pattern in the pre-push hook "
        "named it, and no hook ran it. tests/validation/test_smoke_quota_report.py "
        "and test_smoke_gate_report_parity.py are its callers."
    ),
    "build/scripts/copilot_launcher.py": (
        "A reference renderer, not a runner. No workflow, hook, or skill calls "
        "it. The launcher strings in pr-review-config.yaml are pasted from "
        "render_launcher(), and tests/build_scripts/test_copilot_launcher.py "
        "fails any entry that drifts from that function's output (issue #5521). "
        "Its caller is the test suite."
    ),
    "build/scripts/plugin_run_fix.py": (
        "A migration command a person runs, not a gate. ADR-121 rollout steps 4 and 5 "
        "run it by hand on a batch of authored files, then commit the result. No "
        "workflow, hook, or skill calls it, and wiring it would make CI rewrite files. "
        "Its gate is the plugin-root validator, whose message names it, and "
        "tests/build_scripts/test_plugin_run_fix.py runs it end to end. Its caller is "
        "the test suite."
    ),
    "build/scripts/plugin_run_rewrite.py": (
        "The pure text rewrite behind plugin_run_fix.py, imported only by that command, "
        "so it is reachable only when the command is. tests/build_scripts/"
        "test_plugin_run_rewrite.py drives it directly."
    ),
}


def _guarded_scripts() -> list[Path]:
    scripts: list[Path] = []
    for directory in _GUARDED_DIRS:
        base = _REPO_ROOT / directory
        if base.is_dir():
            scripts.extend(p for p in sorted(base.glob("*.py")) if p.name != "__init__.py")
    return scripts


@functools.lru_cache(maxsize=1)
def _python_sources() -> tuple[Path, ...]:
    skip = ("__pycache__", ".venv", ".cache", "worktrees", "node_modules")
    sources: list[Path] = []
    for root in _CALLER_ROOTS:
        base = _REPO_ROOT / root
        if not base.is_dir():
            continue
        sources.extend(
            p
            for p in base.rglob("*.py")
            if not any(s in p.relative_to(_REPO_ROOT).parts for s in skip)
        )
    return tuple(sources)


def test_python_sources_keeps_checkout_nested_under_worktrees(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Skip tokens are path-relative so agent worktree parents do not hide all files."""
    repo = tmp_path / ".claude" / "worktrees" / "issue-4159"
    included = repo / "scripts" / "caller.py"
    relative_skip = repo / "scripts" / "worktrees" / "scratch.py"
    cache_skip = repo / "scripts" / "__pycache__" / "cached.py"
    for source in (included, relative_skip, cache_skip):
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text("print('reachable')\n", encoding="utf-8")

    monkeypatch.setitem(globals(), "_REPO_ROOT", repo)
    _python_sources.cache_clear()
    try:
        assert _python_sources() == (included,)
    finally:
        _python_sources.cache_clear()


def _module_name(rel: str) -> str:
    module = rel[: -len(".py")].replace("/", ".")
    return module.removesuffix(".__init__")


def _literal_dynamic_imports(tree: ast.AST) -> set[str]:
    return {
        arg.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and ast.unparse(node.func) == "importlib.import_module"
        for arg in node.args[:1]
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
    }


def _imported_modules(tree: ast.AST, caller: str) -> set[str]:
    """Resolve imports to in-repo module names."""
    modules = _literal_dynamic_imports(tree)
    caller_module = _module_name(caller)
    package = caller_module if caller.endswith("/__init__.py") else caller_module.rpartition(".")[0]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = package.split(".") if package else []
                keep = max(0, len(parts) - node.level + 1)
                prefix = ".".join(parts[:keep])
                base = ".".join(part for part in (prefix, node.module or "") if part)
            else:
                base = node.module or ""
            if base:
                modules.add(base)
            for alias in node.names:
                if alias.name != "*":
                    modules.add(".".join(part for part in (base, alias.name) if part))
    return modules


_EXECUTION_CALLS = frozenset(
    {
        "call",
        "check_call",
        "check_output",
        "exec",
        "execv",
        "execve",
        "execute",
        "invoke",
        "launch",
        "popen",
        "run",
        "run_command",
        "run_path",
        "spawnv",
    }
)


def _call_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id.lower()
    if isinstance(node, ast.Attribute):
        return node.attr.lower()
    return ""


def _is_execution_call(name: str) -> bool:
    return name.strip("_") in _EXECUTION_CALLS or any(
        marker in name for marker in ("subprocess", "execute", "invoke", "launch", "popen", "spawn")
    )


def _string_literals(node: ast.AST) -> set[str]:
    return {
        child.value
        for child in ast.walk(node)
        if isinstance(child, ast.Constant) and isinstance(child.value, str)
    }


def _names_in(nodes: Iterable[ast.AST]) -> set[str]:
    return {child.id for node in nodes for child in ast.walk(node) if isinstance(child, ast.Name)}


def _forwards_parameter(
    function: ast.FunctionDef | ast.AsyncFunctionDef, calls: list[ast.Call]
) -> bool:
    """True when an execution-like call inside ``function`` receives a parameter."""
    arguments = function.args
    params = {a.arg for a in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs)}
    if arguments.vararg:
        params.add(arguments.vararg.arg)
    if not params:
        return False
    end = function.end_lineno or function.lineno
    return any(
        function.lineno <= call.lineno <= end
        and params & _names_in((*call.args, *(kw.value for kw in call.keywords)))
        for call in calls
    )


def _wrapper_helper_calls(
    functions: list[ast.FunctionDef | ast.AsyncFunctionDef],
    execution_calls: list[ast.Call],
    other_calls: list[ast.Call],
) -> list[ast.Call]:
    """Return calls to same-file helpers that forward a parameter to an execution call.

    A caller wired through ``_run_x("scripts/validation/x.py")`` names the script,
    but the call name matches no execution marker, so only the helper's own body
    was inspected and the script looked orphaned (issue #6564). Resolution is one
    level and same-file: a helper that wraps another helper, or one imported from
    a sibling module, is not followed. Requiring a forwarded parameter keeps an
    unrelated function that happens to spawn a process from crediting its callers.
    """
    helpers = {
        function.name.lower()
        for function in functions
        if _forwards_parameter(function, execution_calls)
    }
    return [
        ast.Call(
            func=call.func, args=[*call.args, *(kw.value for kw in call.keywords)], keywords=[]
        )
        for call in other_calls
        if _call_name(call.func) in helpers
    ]


def _execution_string_literals(tree: ast.AST) -> set[str]:
    """Return strings passed positionally to execution-like calls.

    One ``ast.walk`` classifies every node, and the assignment bindings are
    built only for a file that has an execution-like call. The earlier shape
    walked the whole tree three times for all 1301 sources, and this test's
    ``_reference_graph`` then ran once per xdist worker (one test builds it now,
    issue #8055), so under 48 workers and a coverage tracer it passed the 120 s
    pytest-timeout (issue #6239 hook run).
    """
    assigns: list[tuple[list[ast.expr], ast.expr]] = []
    calls: list[ast.Call] = []
    other_calls: list[ast.Call] = []
    functions: list[ast.FunctionDef | ast.AsyncFunctionDef] = []
    dicts: list[ast.Dict] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            assigns.append((node.targets, node.value))
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            assigns.append(([node.target], node.value))
        elif isinstance(node, ast.Call):
            (calls if _is_execution_call(_call_name(node.func)) else other_calls).append(node)
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            functions.append(node)
        elif isinstance(node, ast.Dict):
            dicts.append(node)

    literals: set[str] = set()
    if calls:
        calls.extend(_wrapper_helper_calls(functions, calls, other_calls))
        bindings: dict[str, set[str]] = {}
        for targets, value in assigns:
            strings = _string_literals(value)
            for target in targets:
                if isinstance(target, ast.Name):
                    bindings.setdefault(target.id, set()).update(strings)
        for call in calls:
            for argument in call.args:
                literals.update(_string_literals(argument))
                literals.update(
                    literal
                    for child in ast.walk(argument)
                    if isinstance(child, ast.Name)
                    for literal in bindings.get(child.id, ())
                )
    for node in dicts:
        for key, value in zip(node.keys, node.values, strict=True):
            if (
                isinstance(key, ast.Constant)
                and isinstance(key.value, str)
                and key.value.lower() in {"command", "driver", "executable", "script"}
            ):
                literals.update(_string_literals(value))
    return literals


@functools.lru_cache(maxsize=1)
def _source_paths() -> tuple[str, ...]:
    return tuple(path.relative_to(_REPO_ROOT).as_posix() for path in _python_sources())


@functools.lru_cache(maxsize=1)
def _source_index() -> dict[str, tuple[str, ...]]:
    """Every in-repo Python source under `_CALLER_ROOTS`, keyed by module name."""
    index: dict[str, list[str]] = {}
    for rel in _source_paths():
        index.setdefault(_module_name(rel), []).append(rel)
    return {module: tuple(paths) for module, paths in index.items()}


@functools.lru_cache(maxsize=1)
def _source_paths_by_name() -> dict[str, tuple[str, ...]]:
    by_name: dict[str, list[str]] = {}
    for rel in _source_paths():
        by_name.setdefault(Path(rel).name, []).append(rel)
    return {name: tuple(paths) for name, paths in by_name.items()}


def _mentions_token(text: str, token: str) -> bool:
    return re.search(rf"(?<![\w.-]){re.escape(token)}(?![\w.-])", text) is not None


_SCRIPT_TOKEN_RE = re.compile(r"(?<![\w.-])(?:[\w.-]+/)*[\w.-]+\.py(?![\w.-])")
_MODULE_TOKEN_RE = re.compile(r"(?<![\w.-])[A-Za-z_]\w*(?:\.[A-Za-z_]\w*){2,}(?![\w.-])")


def _invoked_scripts(tree: ast.AST, caller: str) -> set[str]:
    """Resolve script paths passed to execution-like calls without basename collisions."""
    caller_dir = Path(caller).parent
    invoked: set[str] = set()
    source_paths = frozenset(_source_paths())
    for literal in _execution_string_literals(tree):
        normalized = literal.replace("\\", "/")
        for token in _SCRIPT_TOKEN_RE.findall(normalized):
            rel_token = token.lstrip("/")
            if rel_token in source_paths:
                invoked.add(rel_token)
                continue
            name = Path(token).name
            matches = _source_paths_by_name().get(name, ())
            sibling = (caller_dir / name).as_posix()
            if sibling in matches:
                invoked.add(sibling)
            elif len(matches) == 1:
                invoked.add(matches[0])
    return invoked


def _resolve_import(
    index: dict[str, tuple[str, ...]],
    module: str,
    caller: str,
) -> tuple[str, ...]:
    """Resolve an import exactly, relative to its caller, or by unique bare name."""
    if module in index:
        return index[module]

    package = _module_name(caller).rpartition(".")[0]
    sibling = ".".join(part for part in (package, module) if part)
    if sibling in index:
        return index[sibling]

    if "." in module:
        return ()
    matches = [
        paths for name, paths in index.items() if name == module or name.endswith(f".{module}")
    ]
    return matches[0] if len(matches) == 1 else ()


_PLUGIN_FLAG_RE = re.compile(r"-p([A-Za-z_][\w.]*)")


def _plugin_flag_modules(tree: ast.AST) -> set[str]:
    """Return module names loaded by a ``-p<module>`` pytest flag literal.

    ``pytest -pNAME`` imports NAME before collection, so a string that is exactly
    that flag is a load site no import statement or script path shows. A docstring
    that merely mentions the flag does not match, because the whole string must be
    the flag. ``-pno:name`` (disable) fails the identifier pattern on the colon.
    """
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            match = _PLUGIN_FLAG_RE.fullmatch(node.value)
            if match:
                modules.add(match.group(1))
    return modules


def _plugin_flag_edges(source: str, rel: str, index: dict[str, tuple[str, ...]]) -> set[str]:
    """Resolve ``-p<module>`` flags in ``source`` to in-repo sources.

    A source without a quoted ``-p`` skips the AST walk, so the 1300-file graph
    build pays one substring test per file (see ``_execution_string_literals``).
    Only an exact module name in ``index`` counts, so a third-party plugin adds
    no edge.
    """
    if '"-p' not in source and "'-p" not in source:
        return set()
    return {
        path
        for module in _plugin_flag_modules(ast.parse(source, filename=rel))
        for path in index.get(module, ())
    }


@functools.lru_cache(maxsize=1)
def _reference_graph() -> dict[str, frozenset[str]]:
    """Map every Python source to every in-repo source it imports or names.

    Edges point at any file under `_CALLER_ROOTS`, not only at guarded
    scripts. Restricting the targets to guarded scripts would break the
    closure the moment a chain ran through two ordinary modules: a workflow
    that calls `a.py`, which imports `b.py`, which imports the guarded
    `c.py`, would leave `c.py` looking unreachable because no edge ever
    reaches `b.py` to be followed.
    """
    index = _source_index()
    graph: dict[str, frozenset[str]] = {}
    for path in _python_sources():
        rel = path.relative_to(_REPO_ROOT).as_posix()
        try:
            source = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            # The file existed when `_python_sources` listed it, but another
            # process deleted it before this read. A vanished file cannot make
            # a guarded script reachable or unreachable, so skip the stale edge.
            continue
        except (OSError, UnicodeError) as exc:
            raise RuntimeError(f"Cannot inspect Python source {rel}: {exc}") from exc
        try:
            tree = ast.parse(source)
        except SyntaxError as exc:
            raise RuntimeError(f"Cannot parse Python source {rel}: {exc}") from exc
        # `_SCRIPT_TOKEN_RE` needs a literal `.py`, and a string literal's text
        # appears verbatim in its source, so a file without `.py` names no
        # script and skips the three-pass AST scan.
        reached = _invoked_scripts(tree, rel) if ".py" in source else set()
        for module in _imported_modules(tree, rel):
            reached.update(_resolve_import(index, module, rel))
        reached.update(_plugin_flag_edges(source, rel, index))
        graph[rel] = frozenset(reached - {rel})
    return graph


def _module_path(rel: str) -> str:
    """`scripts/validation/x.py` as `scripts.validation.x`, the `-m` spelling."""
    return rel[: -len(".py")].replace("/", ".")


def _read_text(path: Path, surface: str) -> str:
    """Read one entry surface, naming the file when it cannot be read.

    Without the path in the message an unreadable file surfaces as a bare
    OSError from somewhere inside a reachability computation, which tells the
    next reader nothing about which surface to go look at.
    """
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        rel = path.relative_to(_REPO_ROOT).as_posix()
        raise RuntimeError(f"Cannot inspect {surface} {rel}: {exc}") from exc


def _text_of(patterns: tuple[str, ...]) -> str:
    chunks: list[str] = []
    for pattern in patterns:
        for path in _REPO_ROOT.glob(pattern):
            if path.is_file():
                chunks.append(_read_text(path, "entry surface"))
    return "\n".join(chunks)


@functools.lru_cache(maxsize=1)
def _entry_points() -> frozenset[str]:
    """Scripts named directly by a workflow step, a git hook, a skill, or an eval runner.

    Three spellings count, because all three appear in this repository:
    the repo-relative path, the bare file name, and the dotted module form
    that ``python -m`` takes. Missing the third is not hypothetical: this
    guard's first run reported ``passive_context_budget.py`` unreachable
    while ``passive-context-budget.yml`` runs
    ``python3 -m scripts.validation.passive_context_budget --ci``, and took
    ``token_budget.py`` down with it because it is only imported from there.
    """
    workflow_text = "\n".join(_strip_commented_lines(body) for _, body in _live_run_blocks())
    # Hook configs are YAML and shell, where `#` opens a comment, so a
    # commented-out command must not seed the closure. SKILL.md files are
    # markdown, where `#` opens a heading and carries real prose; stripping
    # those would drop live entry points. The asymmetry is deliberate.
    hook_text = _strip_commented_lines(
        _text_of(("lefthook.yml", ".config/lefthook.yml", ".githooks/*"))
    )
    skill_patterns = (
        ".claude/skills/*/SKILL.md",
        "src/copilot-cli/skills/*/SKILL.md",
    )
    skill_documents = [
        (skill_md, _read_text(skill_md, "skill entry surface"))
        for pattern in skill_patterns
        for skill_md in _REPO_ROOT.glob(pattern)
    ]
    skill_text = "\n".join(text for _, text in skill_documents)
    corpus = "\n".join((workflow_text, hook_text, skill_text))
    # A pull request workflow runs the base commit's copy from `trusted-base/`.
    script_tokens = {
        token.removeprefix("./").removeprefix("trusted-base/")
        for token in _SCRIPT_TOKEN_RE.findall(corpus)
    }
    module_tokens = set(_MODULE_TOKEN_RE.findall(corpus))
    named = {
        rel for rel in _source_paths() if rel in script_tokens or _module_path(rel) in module_tokens
    }
    eval_tokens = set(_SCRIPT_TOKEN_RE.findall(_text_of(("evals/README.md",))))
    named.update(rel for rel in _source_paths() if rel.startswith("evals/") and rel in eval_tokens)
    for skill_md, text in skill_documents:
        skill_dir = skill_md.parent
        local_tokens = set(_SCRIPT_TOKEN_RE.findall(text))
        local_names = {Path(token).name for token in local_tokens}
        for helper in skill_dir.glob("scripts/**/*.py"):
            helper_rel = helper.relative_to(_REPO_ROOT).as_posix()
            local_rel = helper.relative_to(skill_dir).as_posix()
            if local_rel in local_tokens or helper.name in local_names:
                named.add(helper_rel)
    return frozenset(named)


def _compute_reachable() -> frozenset[str]:
    """Transitive closure of the entry points over the reference graph."""
    graph = _reference_graph()
    seen = set(_entry_points())
    stack = list(seen)
    while stack:
        for target in graph.get(stack.pop(), ()):
            if target not in seen:
                seen.add(target)
                stack.append(target)
    return frozenset(seen)


@functools.lru_cache(maxsize=1)
def _reachable() -> frozenset[str]:
    """Transitive closure of the entry points, built once per process."""
    return _compute_reachable()


class _RealTree(NamedTuple):
    """The reference graph and the reachable set of the checked-out repository."""

    graph: dict[str, frozenset[str]]
    reachable: frozenset[str]


def _check_the_graph_covers_more_than_one_file(tree: _RealTree) -> None:
    assert len(tree.graph) > 1, "the probe is not walking the tree"


def _check_the_graph_reaches_files_that_are_not_guarded_scripts(tree: _RealTree) -> None:
    """Edges must cover ordinary modules, or the closure stops at one hop.

    An earlier version of `_reference_graph` pointed edges only at
    guarded scripts. That still resolved a workflow-to-guarded chain,
    but silently broke on `entry.py -> ordinary.py -> guarded.py`:
    nothing ever put `ordinary.py` on the stack, so `guarded.py` looked
    unreachable. Reaching at least one non-guarded file is the
    observable difference between the two models.
    """
    guarded = {p.relative_to(_REPO_ROOT).as_posix() for p in _guarded_scripts()}
    reached = {t for targets in tree.graph.values() for t in targets}
    assert reached - guarded, (
        "every graph edge lands on a guarded script, so the closure cannot "
        "cross an ordinary module and multi-hop chains read as unreachable"
    )


def _check_a_multi_hop_chain_through_ordinary_modules_resolves(tree: _RealTree) -> None:
    """The graph must contain chains deeper than one hop.

    This checks the precondition the closure walk depends on, not the
    walk itself: if every source sat one edge from an entry point, a
    non-transitive `_reachable` would look correct and the guard would
    pass for the wrong reason.
    """
    depth = {rel: 0 for rel in _entry_points()}
    stack = list(depth)
    while stack:
        current = stack.pop()
        for target in tree.graph.get(current, ()):
            if target not in depth:
                depth[target] = depth[current] + 1
                stack.append(target)
    assert max(depth.values(), default=0) >= 2, (
        "no source is more than one hop from an entry point, which means "
        "the closure is not actually transitive"
    )


def _check_a_known_aggregated_script_is_reachable(tree: _RealTree) -> None:
    """pre_pr.py fans out to most of scripts/validation and runs from a hook.

    Anchoring on it means a regression that breaks aggregator-following
    shows up as a named failure rather than as 40 per-script ones.
    """
    assert "scripts/validation/pre_pr.py" in tree.reachable


def _check_a_script_that_exists_nowhere_is_not_reachable(tree: _RealTree) -> None:
    assert "scripts/validation/definitely_not_a_real_script.py" not in tree.reachable


def _check_a_module_invoked_with_dash_m_is_reachable(tree: _RealTree) -> None:
    """passive-context-budget.yml uses `python3 -m`, not a file path.

    This is the concrete case the path-only probe missed on its first run.
    """
    assert "scripts/validation/passive_context_budget.py" in tree.reachable


def _check_a_library_reached_only_through_a_dash_m_entry_point_is_reachable(
    tree: _RealTree,
) -> None:
    """token_budget.py has exactly one importer, and it is that module."""
    assert "scripts/validation/token_budget.py" in tree.reachable


def _check_the_testmon_plugin_is_reachable_through_the_hook_policy_flag(tree: _RealTree) -> None:
    assert "scripts/validation/testmon_scoped_sync.py" in tree.reachable


def _check_no_caller_entries_are_still_unreachable(tree: _RealTree) -> None:
    """A newly wired script must leave the allowlist before it can regress."""
    reachable_exemptions = sorted(set(_NO_CALLER) & tree.reachable)
    assert not reachable_exemptions, (
        f"_NO_CALLER entries are now reachable: {reachable_exemptions}. Remove "
        "their exemptions so a future caller regression fails this guard."
    )


_PROBE_CHECKS = (
    ("the graph covers more than one file", _check_the_graph_covers_more_than_one_file),
    (
        "the graph reaches files that are not guarded scripts",
        _check_the_graph_reaches_files_that_are_not_guarded_scripts,
    ),
    (
        "a multi-hop chain through ordinary modules resolves",
        _check_a_multi_hop_chain_through_ordinary_modules_resolves,
    ),
    ("a known aggregated script is reachable", _check_a_known_aggregated_script_is_reachable),
    (
        "a script that exists nowhere is not reachable",
        _check_a_script_that_exists_nowhere_is_not_reachable,
    ),
    (
        "a module invoked with dash m is reachable",
        _check_a_module_invoked_with_dash_m_is_reachable,
    ),
    (
        "a library reached only through a dash m entry point is reachable",
        _check_a_library_reached_only_through_a_dash_m_entry_point_is_reachable,
    ),
    (
        "the testmon plugin is reachable through the hook policy flag",
        _check_the_testmon_plugin_is_reachable_through_the_hook_policy_flag,
    ),
    (
        "no allowlist entry is reachable any more",
        _check_no_caller_entries_are_still_unreachable,
    ),
)


def test_the_real_tree_is_reachable(subtests: pytest.Subtests) -> None:
    """Every guarded script has a caller, and the probe that says so works (issue #8055).

    One test, so one reference-graph build per run. The earlier shape was one
    parametrized test per script plus nine checks that each needed the graph.
    xdist gave them to up to four workers, each paying the 12 s build inside a
    test, so the module cost workers x build seconds (measurements in issue
    #8055). A failed subtest is reported by name, with the script in its label.
    """
    tree = _RealTree(_reference_graph(), _reachable())
    for label, check in _PROBE_CHECKS:
        with subtests.test(label):
            check(tree)
    for script in _guarded_scripts():
        rel = script.relative_to(_REPO_ROOT).as_posix()
        with subtests.test("the script is reachable from something that runs", script=script.name):
            if rel in _NO_CALLER:
                pytest.skip(_NO_CALLER[rel])
            assert rel in tree.reachable, (
                f"{rel} is not reachable from any workflow step, git hook, skill, or eval "
                f"runner, directly or through anything they call. A script nothing runs is "
                f"not a guard, and its own tests stay green while it protects nothing "
                f"(issue #3329). Wire it, delete it, or add it to _NO_CALLER with a "
                f"reason."
            )


_REAL_TREE_CACHES = (
    _source_paths,
    _source_index,
    _source_paths_by_name,
    _reference_graph,
    _entry_points,
    _reachable,
)


def _clear_real_tree_caches() -> None:
    for cached in _REAL_TREE_CACHES:
        cached.cache_clear()


def test_the_real_tree_accessors_share_one_graph_build(monkeypatch: pytest.MonkeyPatch) -> None:
    """Repeated reads of the graph and the reachable set build the graph once (issue #8055).

    Two real sources stand in for the repository, so this test does not pay the
    12 s build. A build resolves the imports of each source once, so the count of
    those calls is the number of builds times the number of sources. It is a
    count, not a clock.
    """
    sources = tuple(p for p in _python_sources() if p.is_file())[:2]
    resolved: list[str] = []
    real_imported_modules = _imported_modules

    def counting_imported_modules(tree: ast.AST, caller: str) -> set[str]:
        resolved.append(caller)
        return real_imported_modules(tree, caller)

    module = "tests.ci.test_validation_scripts_are_reachable"
    monkeypatch.setattr(f"{module}._python_sources", lambda: sources)
    monkeypatch.setattr(f"{module}._imported_modules", counting_imported_modules)
    _clear_real_tree_caches()
    try:
        _reference_graph()
        _reachable()
        _reference_graph()
        _reachable()
    finally:
        _clear_real_tree_caches()
    if len(resolved) != len(sources):
        pytest.fail(
            f"{len(resolved)} import resolutions for {len(sources)} sources over four reads: "
            "the reference graph was built more than once"
        )


_REAL_TREE_ACCESSORS = frozenset({"_reference_graph", "_reachable", "_compute_reachable"})

# Tests allowed to name a real-tree accessor: the one test that builds the real
# graph, and the tests that swap in a tiny tree before they read it.
_TESTS_THAT_MAY_READ_THE_GRAPH = frozenset(
    {
        "test_the_real_tree_is_reachable",
        "test_the_real_tree_accessors_share_one_graph_build",
        "test_a_python_source_that_vanishes_mid_walk_is_skipped",
        "test_an_unreadable_python_source_still_fails_hard",
    }
)


def _mentions_a_real_tree_accessor(node: ast.AST) -> bool:
    return any(
        (isinstance(inner, ast.Name) and inner.id in _REAL_TREE_ACCESSORS)
        or (isinstance(inner, ast.Attribute) and inner.attr in _REAL_TREE_ACCESSORS)
        for inner in ast.walk(node)
    )


def _tests_that_name_a_real_tree_accessor(source: str) -> set[str]:
    """Find the tests and fixtures in ``source`` that mention a real-tree accessor.

    Returns:
        The names of those functions.
    """
    return {
        node.name
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and (
            node.name.startswith("test_")
            or any("fixture" in ast.unparse(item) for item in node.decorator_list)
        )
        and _mentions_a_real_tree_accessor(node)
    }


def test_only_one_test_builds_the_real_graph() -> None:
    """A second test that needs the real graph brings back workers x build seconds (issue #8055).

    xdist can run each such test on a different worker, and each worker would
    build the graph inside its test. Fold a new real-tree check into
    `_PROBE_CHECKS` instead.
    """
    named = _tests_that_name_a_real_tree_accessor(Path(__file__).read_text(encoding="utf-8"))
    extra = sorted(named - _TESTS_THAT_MAY_READ_THE_GRAPH)
    if extra:
        pytest.fail(f"tests that read the real graph outside the one allowed test: {extra}")


def test_a_second_real_graph_reader_is_caught() -> None:
    """A test, a fixture, and an attribute read each count; a plain test does not."""
    source = (
        "def test_a():\n    _reachable()\n\n"
        "def test_b():\n    pass\n\n"
        "@pytest.fixture\ndef tree():\n    return module._reference_graph()\n"
    )
    found = _tests_that_name_a_real_tree_accessor(source)
    if found != {"test_a", "tree"}:
        pytest.fail(f"the guard found {sorted(found)}, expected test_a and tree")


def test_every_no_caller_entry_carries_a_reason() -> None:
    """An empty reason turns the allowlist into a silent opt-out."""
    for name, reason in _NO_CALLER.items():
        assert reason.strip(), f"_NO_CALLER[{name!r}] needs a reason"


def test_every_no_caller_entry_still_exists() -> None:
    """A stale entry silently exempts nothing and hides a deleted script."""
    present = {p.relative_to(_REPO_ROOT).as_posix() for p in _guarded_scripts()}
    stale = sorted(set(_NO_CALLER) - present)
    assert not stale, (
        f"_NO_CALLER names scripts that no longer exist: {stale}. Remove them, "
        f"or the list stops describing the repository."
    )


def test_the_allowlist_stays_small_enough_to_read() -> None:
    """The failure this guards is a list nobody reads.

    59 entries would be the literal-reference model's answer. The bound is
    generous against the six real entries so that ordinary churn does not trip
    it, and tight enough that a bulk exemption has to argue for itself.
    """
    assert len(_NO_CALLER) <= 12, (
        f"{len(_NO_CALLER)} allowlist entries. Past a dozen this is a bulk "
        f"exemption rather than a set of decisions, which is the #3329 defect "
        f"with extra ceremony."
    )


class TestTheReachabilityProbeWorks:
    """Guard the guard: a broken probe makes every case above vacuous."""

    def test_entry_points_are_not_empty(self) -> None:
        assert _entry_points(), (
            "no script is named by any workflow, hook, or skill, so every "
            "reachability assertion is vacuous"
        )

    def test_a_python_source_that_vanishes_mid_walk_is_skipped(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        real_source = next(p for p in _python_sources() if p.is_file())
        vanished = _REPO_ROOT / "scripts" / "__vanished_probe__.py"
        assert not vanished.exists()
        monkeypatch.setattr(
            "tests.ci.test_validation_scripts_are_reachable._python_sources",
            lambda: (real_source, vanished),
        )
        _source_paths.cache_clear()
        _source_index.cache_clear()
        _source_paths_by_name.cache_clear()
        _reference_graph.cache_clear()
        try:
            graph = _reference_graph()
        finally:
            _source_paths.cache_clear()
            _source_index.cache_clear()
            _source_paths_by_name.cache_clear()
            _reference_graph.cache_clear()

        real_rel = real_source.relative_to(_REPO_ROOT).as_posix()
        vanished_rel = vanished.relative_to(_REPO_ROOT).as_posix()
        assert real_rel in graph
        assert vanished_rel not in graph
        assert all(vanished_rel not in targets for targets in graph.values())

    def test_an_unreadable_python_source_still_fails_hard(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        unreadable = _REPO_ROOT / "scripts" / "__unreadable_probe__.py"
        monkeypatch.setattr(
            "tests.ci.test_validation_scripts_are_reachable._python_sources",
            lambda: (unreadable,),
        )
        real_read_text = Path.read_text

        def raise_permission_error(self: Path, *args, **kwargs) -> str:
            if self == unreadable:
                raise PermissionError("permission denied")
            return real_read_text(self, *args, **kwargs)

        monkeypatch.setattr(Path, "read_text", raise_permission_error)
        _source_paths.cache_clear()
        _source_index.cache_clear()
        _source_paths_by_name.cache_clear()
        _reference_graph.cache_clear()
        try:
            with pytest.raises(RuntimeError, match=r"__unreadable_probe__\.py"):
                _reference_graph()
        finally:
            _source_paths.cache_clear()
            _source_index.cache_clear()
            _source_paths_by_name.cache_clear()
            _reference_graph.cache_clear()

    def test_reachability_is_transitive(self) -> None:
        """An aggregator's callees count, which is the whole point."""
        graph = {"a.py": frozenset({"b.py"}), "b.py": frozenset({"c.py"}), "c.py": frozenset()}
        seen, stack = {"a.py"}, ["a.py"]
        while stack:
            for target in graph.get(stack.pop(), ()):
                if target not in seen:
                    seen.add(target)
                    stack.append(target)
        assert seen == {"a.py", "b.py", "c.py"}

    def test_an_import_is_resolved(self) -> None:
        tree = ast.parse(
            'import scripts.validation.pre_pr\nimportlib.import_module("actual_guard")\n'
            "importlib.import_module(name)"
        )
        assert _imported_modules(tree, "entry.py") == {"scripts.validation.pre_pr", "actual_guard"}

    def test_a_relative_import_is_resolved_from_the_caller(self) -> None:
        tree = ast.parse("from . import models")
        assert "scripts.memory.models" in _imported_modules(
            tree,
            "scripts/memory/loader.py",
        )

    def test_a_mention_in_a_comment_is_not_an_import(self) -> None:
        tree = ast.parse("# import ghost_module\nx = 1")
        assert _imported_modules(tree, "entry.py") == set()

    def test_the_dotted_module_spelling_is_recognized(self) -> None:
        assert _module_path("scripts/validation/x.py") == "scripts.validation.x"
        assert _module_path("build/scripts/y.py") == "build.scripts.y"


class TestExecutionStringLiterals:
    def test_executable_string_is_detected(self) -> None:
        tree = ast.parse('subprocess.run(["python", "scripts/validation/pre_pr.py"])')
        assert "scripts/validation/pre_pr.py" in _execution_string_literals(tree)

    def test_help_and_log_strings_are_ignored(self) -> None:
        tree = ast.parse(
            'parser.add_argument("--x", help="Used by pre_pr.py")\n'
            'logger.info("Run pre_pr.py manually")\n'
        )
        assert _execution_string_literals(tree) == set()

    def test_bare_name_collision_does_not_seed_every_copy(self) -> None:
        assert "scripts/validation/validate_review_marker.py" not in _entry_points()

    def test_filename_substrings_do_not_count_as_mentions(self) -> None:
        assert not _mentions_token("validate_pr_description.py", "pr_description.py")
        assert not _mentions_token("manifest_counts.py", "counts.py")


class TestTheDocstringMatchesTheAllowlist:
    """A hardcoded count in prose drifts the moment the list changes."""

    def test_the_stated_unreachable_count_is_the_real_one(self) -> None:
        stated = f"yield {_NUMBER_WORDS[len(_NO_CALLER)]} unreachable"
        assert __doc__ is not None
        assert stated in __doc__, (
            f"module docstring should say {stated!r}; it drifts every time "
            f"_NO_CALLER changes unless something checks it"
        )


class TestInvokedScripts:
    @pytest.mark.parametrize(
        ("literal", "expected"),
        [
            ("scripts/validation/foo.py", {"scripts/validation/foo.py"}),
            ("foo.py", {"scripts/other/foo.py"}),
        ],
        ids=["exact-path", "bare-sibling"],
    )
    def test_exact_paths_precede_bare_name_fallback(
        self,
        monkeypatch: pytest.MonkeyPatch,
        literal: str,
        expected: set[str],
    ) -> None:
        fake_paths = (
            "scripts/validation/foo.py",
            "scripts/other/foo.py",
        )
        fake_by_name = {
            "foo.py": ("scripts/validation/foo.py", "scripts/other/foo.py"),
        }
        monkeypatch.setattr(
            "tests.ci.test_validation_scripts_are_reachable._source_paths",
            lambda: fake_paths,
        )
        monkeypatch.setattr(
            "tests.ci.test_validation_scripts_are_reachable._source_paths_by_name",
            lambda: fake_by_name,
        )
        tree = ast.parse(f"subprocess.run(['python', {literal!r}])")
        assert _invoked_scripts(tree, "scripts/other/caller.py") == expected


class TestCommentedHookLinesDoNotSeedReachability:
    """A commented-out hook command must not count as an entry point.

    `_entry_points` builds one corpus from workflow `run:` bodies, hook
    configs, and SKILL.md files. Workflow bodies were comment-stripped from
    the start; hook configs were not, so a `#` line in `lefthook.yml` or a
    `.githooks/*` script that named a `*.py` path could mark a script
    reachable when nothing ran it. That is the false-green this whole module
    exists to prevent.
    """

    def test_a_commented_hook_line_is_stripped(self) -> None:
        body = "# uv run python scripts/validation/ghost.py --ci\nreal --flag\n"

        assert "ghost.py" not in _strip_commented_lines(body)

    def test_an_indented_comment_is_stripped(self) -> None:
        # lefthook.yml nests commands, so a comment is rarely at column zero.
        body = "    #   python3 -m scripts.validation.ghost\n    run: real\n"

        assert "scripts.validation.ghost" not in _strip_commented_lines(body)

    def test_a_live_hook_line_survives(self) -> None:
        # The converse: stripping must not swallow the commands that do run.
        body = "  run: uv run python scripts/validation/live.py --ci\n"

        assert "scripts/validation/live.py" in _strip_commented_lines(body)

    def test_markdown_headings_are_not_treated_as_comments(self) -> None:
        # SKILL.md text is deliberately NOT stripped: `#` opens a heading
        # there, and a heading can sit above a live script reference.
        skill_body = "## Scripts\n\nRun `scripts/validation/live.py` to check.\n"

        assert "scripts/validation/live.py" in skill_body

    def test_the_hook_corpus_is_stripped_in_the_entry_point_builder(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A commented hook line does not reach `_entry_points`.

        Behavioral, not textual: the helper being imported is not the same as
        the helper being applied, and that gap is the state this module
        shipped in before the fix.
        """
        # Pick a source that the real corpus does not already reach; rglob
        # order is filesystem order, so "first file" can land on a live entry
        # point after any deletion under scripts/ (seen on PR #5743).
        _entry_points.cache_clear()
        live = _entry_points()
        guarded = next(p for p in _source_paths() if p not in live)
        module = "tests.ci.test_validation_scripts_are_reachable"
        monkeypatch.setattr(f"{module}._live_run_blocks", lambda: ())
        monkeypatch.setattr(
            f"{module}._text_of",
            lambda patterns: f"# uv run python {guarded}\n" if "lefthook.yml" in patterns else "",
        )
        _entry_points.cache_clear()
        try:
            assert guarded not in _entry_points(), (
                f"{guarded} was named only in a comment but counted as an entry point"
            )
        finally:
            _entry_points.cache_clear()


class TestUnreadableEntrySurfacesNameTheFile:
    """An unreadable entry surface reports its path, not a bare decode error.

    `_text_of` wrapped its reads from the start. The per-skill SKILL.md scan in
    `_entry_points` used a raw `read_text`, so a file with a bad encoding failed
    there with no indication of which surface broke. Both now go through
    `_read_text`, which also collapsed the two passes over the SKILL.md corpus
    into one.
    """

    def test_a_decode_error_names_the_path(self) -> None:
        bad = _REPO_ROOT / "tests" / "ci" / "__unreadable_probe__.md"
        bad.write_bytes(b"\xff\xfe\x00 not utf-8 \xc3\x28")
        try:
            with pytest.raises(RuntimeError, match=r"__unreadable_probe__\.md"):
                _read_text(bad, "entry surface")
        finally:
            bad.unlink()

    def test_the_message_carries_the_surface_label(self) -> None:
        """The label distinguishes a workflow surface from a skill surface."""
        bad = _REPO_ROOT / "tests" / "ci" / "__labelled_probe__.md"
        bad.write_bytes(b"\xff\xfe\x00 \xc3\x28")
        try:
            with pytest.raises(RuntimeError, match=r"skill entry surface"):
                _read_text(bad, "skill entry surface")
        finally:
            bad.unlink()

    def test_a_readable_file_returns_its_text(self) -> None:
        good = _REPO_ROOT / "tests" / "ci" / "__readable_probe__.md"
        good.write_text("# heading\n", encoding="utf-8")
        try:
            assert _read_text(good, "entry surface") == "# heading\n"
        finally:
            good.unlink()

    def test_each_skill_md_is_read_once(self, monkeypatch) -> None:
        """`_entry_points` reads the SKILL.md corpus in a single pass.

        The earlier shape called `_text_of(skill_patterns)` and then re-globbed
        the same files in the per-skill loop, reading every SKILL.md twice.
        Counting the reads is what proves the second pass is gone.
        """
        counts: dict[str, int] = {}
        real = _read_text

        def counting(path: Path, surface: str) -> str:
            if path.name == "SKILL.md":
                counts[path.as_posix()] = counts.get(path.as_posix(), 0) + 1
            return real(path, surface)

        monkeypatch.setattr("tests.ci.test_validation_scripts_are_reachable._read_text", counting)
        _entry_points.cache_clear()
        try:
            _entry_points()
        finally:
            _entry_points.cache_clear()

        assert counts, "no SKILL.md was read; the scan patterns matched nothing"
        repeated = {rel: n for rel, n in counts.items() if n != 1}
        assert not repeated, f"SKILL.md files read more than once: {repeated}"


def _literals(source: str) -> set[str]:
    return _execution_string_literals(ast.parse(source))


_HELPER = """
def _run_x(path):
    return subprocess.run(["python", path])
"""


def test_literal_passed_to_wrapper_helper_is_credited() -> None:
    """A `_run_x` helper that forwards its parameter credits its callers (issue #6564)."""
    source = _HELPER + 'def go():\n    _run_x("scripts/validation/foo.py")\n'
    assert "scripts/validation/foo.py" in _literals(source)


def test_keyword_argument_to_wrapper_helper_is_credited() -> None:
    source = _HELPER + 'def go():\n    _run_x(path="scripts/validation/foo.py")\n'
    assert "scripts/validation/foo.py" in _literals(source)


def test_method_and_async_wrapper_helpers_are_credited() -> None:
    source = (
        "class Runner:\n"
        "    def _run_y(self, target):\n"
        "        return subprocess.run(['python', target])\n"
        "    def go(self):\n"
        "        self._run_y('scripts/validation/m.py')\n"
        "async def _run_z(target):\n"
        "    await asyncio.create_subprocess_exec('python', target)\n"
        "async def go():\n"
        "    await _run_z('scripts/validation/a.py')\n"
    )
    assert {"scripts/validation/m.py", "scripts/validation/a.py"} <= _literals(source)


def test_variadic_wrapper_helper_is_credited() -> None:
    source = (
        "def _run_all(*scripts):\n"
        "    subprocess.run(['python', *scripts])\n"
        "def go():\n"
        "    _run_all('scripts/validation/v.py')\n"
    )
    assert "scripts/validation/v.py" in _literals(source)


def test_call_to_non_wrapper_function_is_not_credited() -> None:
    source = _HELPER + 'def go():\n    helper("scripts/validation/bar.py")\n'
    assert "scripts/validation/bar.py" not in _literals(source)


def test_function_that_does_not_forward_a_parameter_is_not_a_wrapper() -> None:
    source = (
        "def _run_fixed(label):\n"
        "    subprocess.run(['git', 'status'])\n"
        "def go():\n"
        "    _run_fixed('scripts/validation/unrelated.py')\n"
    )
    assert "scripts/validation/unrelated.py" not in _literals(source)


def test_function_without_parameters_is_not_a_wrapper() -> None:
    source = (
        "def _run_none():\n"
        "    subprocess.run(['git', 'status'])\n"
        "def go():\n"
        "    _run_none('scripts/validation/unrelated.py')\n"
    )
    assert "scripts/validation/unrelated.py" not in _literals(source)


def test_helper_wrapping_another_helper_is_not_followed() -> None:
    """Resolution stops at one level, as the helper's docstring states."""
    source = (
        _HELPER
        + "def _outer(path):\n    _run_x(path)\n"
        + 'def go():\n    _outer("scripts/validation/deep.py")\n'
    )
    assert "scripts/validation/deep.py" not in _literals(source)


def test_file_without_execution_call_yields_nothing() -> None:
    source = (
        'def _run_x(path):\n    return path\ndef go():\n    _run_x("scripts/validation/foo.py")\n'
    )
    assert _literals(source) == set()


class TestPytestPluginFlags:
    """A `-p<module>` flag loads that module, so it is a caller (issue #6406)."""

    _INDEX: dict[str, tuple[str, ...]] = {
        "scripts.validation.plug": ("scripts/validation/plug.py",)
    }

    def test_a_plugin_flag_literal_names_the_module(self) -> None:
        tree = ast.parse('FLAGS = ("--testmon", "-pscripts.validation.plug")')
        assert _plugin_flag_modules(tree) == {"scripts.validation.plug"}

    def test_a_flag_in_a_call_argument_is_found(self) -> None:
        tree = ast.parse('run(["pytest", "-pscripts.validation.plug"])')
        assert _plugin_flag_modules(tree) == {"scripts.validation.plug"}

    def test_a_flag_with_a_space_is_not_a_module(self) -> None:
        tree = ast.parse('x = "-p scripts.validation.plug"')
        assert _plugin_flag_modules(tree) == set()

    def test_the_disable_form_is_not_a_module(self) -> None:
        tree = ast.parse('x = "-pno:testmon"')
        assert _plugin_flag_modules(tree) == set()

    def test_a_docstring_that_mentions_a_flag_is_not_a_load_site(self) -> None:
        tree = ast.parse('"""Load it with -pscripts.validation.plug on the command line."""')
        assert _plugin_flag_modules(tree) == set()

    def test_a_source_without_the_flag_skips_the_walk(self) -> None:
        assert _plugin_flag_edges("x = 1\n", "scripts/a.py", self._INDEX) == set()

    def test_a_flag_resolves_to_the_in_repo_source(self) -> None:
        source = 'FLAGS = ("-pscripts.validation.plug",)\n'
        assert _plugin_flag_edges(source, "scripts/a.py", self._INDEX) == {
            "scripts/validation/plug.py"
        }

    def test_a_flag_for_an_unknown_module_adds_no_edge(self) -> None:
        source = 'FLAGS = ("-pthird_party.plugin",)\n'
        assert _plugin_flag_edges(source, "scripts/a.py", self._INDEX) == set()
