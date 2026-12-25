"""Read the Python source of a test file for the one-shot cases (issue #8331).

Which tests a file holds, which names they need, and which text they expect. No I/O.
"""

from __future__ import annotations

import ast
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping, Sequence

#: A shorter expected text is too common to say what a test needs.
MIN_TEXT = 4
#: The name of a stand-in for a base class that the file does not define.
ELSEWHERE = "?"


class NodeId(NamedTuple):
    """One test function, without its parameters."""

    path: str
    group: str
    name: str


def parse_test_id(classname: str, name: str, paths: Iterable[str]) -> NodeId | None:
    """
    Returns:
        The file in ``paths`` that a junit ``classname`` and ``name`` belong to.
    """
    for path in sorted(paths, key=len, reverse=True):  # a folder can share a file's name
        module = path.removesuffix(".py").replace("/", ".")
        if classname == module or classname.startswith(module + "."):
            break
    else:
        return None
    return NodeId(path, classname[len(module) + 1 :], name.partition("[")[0])


def functions(tree: ast.Module) -> dict[tuple[str, str], ast.AST]:
    """
    Returns:
        Every function in a test file, keyed by its dotted class path and name. A
        class also holds what it inherits from a class of the same file.
    """
    found: dict[tuple[str, str], ast.AST] = {}
    methods: dict[str, dict[str, ast.AST]] = {}  # per class: what its own body defines
    shadows: dict[str, type] = {"object": object}  # empty classes, for Python's method order

    def visit(parent: ast.AST, group: str) -> None:
        for node in ast.iter_child_nodes(parent):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found[group, node.name] = node
            elif isinstance(node, ast.ClassDef):
                own = f"{group}.{node.name}" if group else node.name
                visit(node, own)
                inherit(node, group, own)
            else:  # an ``if`` or a ``try`` can hold a test too
                visit(node, group)

    def inherit(node: ast.ClassDef, group: str, own: str) -> None:
        methods[own] = {name: code for (at, name), code in found.items() if at == own}
        names = [ast.unparse(base) for base in node.bases]
        near = [shadows.get(f"{group}.{name}", shadows.get(name)) for name in names]
        bases = [base or type(ELSEWHERE, (), {}) for base in near]
        try:
            shadows[own] = type(own, tuple(bases), {})
        except TypeError:  # Python would refuse this class too
            shadows[own] = type(own, (type(ELSEWHERE, (), {}),), {})
        for ancestor in shadows[own].__mro__[1:-1]:
            if ancestor.__name__ == ELSEWHERE:
                return  # its methods are unknown, and they win over what follows
            for name, code in methods[ancestor.__name__].items():
                found.setdefault((own, name), code)

    visit(tree, "")
    return found


def _names(node: ast.AST) -> set[str]:
    """
    Returns:
        The names test code takes from elsewhere. Its own variables do not count.
    """
    own = {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and not _loads(n)}
    names: set[str] = set()
    for item in ast.walk(node):
        if isinstance(item, ast.Name) and item.id not in own:
            names.add(item.id)
        elif isinstance(item, ast.Attribute):
            names.add(item.attr)
        elif isinstance(item, ast.keyword) and item.arg:
            names.add(item.arg)
        elif isinstance(item, ast.Constant) and isinstance(item.value, str):
            names.update(part for part in item.value.split(".") if part.isidentifier())
    return names


def _loads(node: ast.Name) -> bool:
    return isinstance(node.ctx, ast.Load)


def _parameters(node: ast.AST) -> set[str]:
    return {item.arg for item in ast.walk(node) if isinstance(item, ast.arg)}


_BLOCKS = (
    *(ast.If, ast.For, ast.While, ast.With, ast.Try, ast.TryStar, ast.Match),
    *(ast.ExceptHandler, ast.match_case),
)


def import_time_names(source: str) -> set[str]:
    """
    Returns:
        The names a test file uses on import: outside every function body.
    """
    names: set[str] = set()

    def visit(body: Iterable[ast.AST]) -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                defaults = [d for d in node.args.kw_defaults if d is not None]
                for part in (*node.decorator_list, *node.args.defaults, *defaults):
                    names.update(_names(part))
            elif isinstance(node, ast.ClassDef):
                for part in (*node.decorator_list, *node.bases):
                    names.update(_names(part))
                visit(node.body)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                names.update(alias.name for alias in node.names)
            elif isinstance(node, _BLOCKS):
                visit(ast.iter_child_nodes(node))
            else:
                names.update(_names(node))

    visit(ast.parse(source).body)
    return names


def _statements(body: Iterable[ast.AST]) -> Iterator[ast.AST]:
    """
    Yields:
        The statements of a module or class body, also inside its blocks.
    """
    for node in body:
        yield node
        if isinstance(node, _BLOCKS):
            yield from _statements(ast.iter_child_nodes(node))


def _named_texts(nodes: Iterable[ast.AST]) -> dict[str, list[ast.Constant]]:
    """
    Returns:
        Per name, every plain constant that a statement binds to it.
    """
    bound = [
        (item.id, node.value)
        for node in nodes
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(node.value, ast.Constant)
        for item in (node.targets if isinstance(node, ast.Assign) else [node.target])
        if isinstance(item, ast.Name)
    ]
    return {name: [text for other, text in bound if other == name] for name, _ in bound}


def _asserted_text(node: ast.AST, tree: ast.Module) -> set[str]:
    """
    Returns:
        The strings inside an ``assert`` or a ``match=`` argument of ``node``. A
        name stands for its constant in the test or the module, and an attribute
        for the constant of that name in any class of the file.
    """
    known = {**_named_texts(_statements(tree.body)), **_named_texts(ast.walk(node))}
    classes = [item for item in ast.walk(tree) if isinstance(item, ast.ClassDef)]
    held = [_named_texts(_statements(item.body)) for item in classes]
    asserts = [item.test for item in ast.walk(node) if isinstance(item, ast.Assert)]
    keywords = [item for item in ast.walk(node) if isinstance(item, ast.keyword)]
    roots = [*asserts, *(item.value for item in keywords if item.arg == "match")]
    used = [item for root in roots for item in ast.walk(root)]
    constants = [item for item in used if isinstance(item, ast.Constant)]
    names = {item.id for item in used if isinstance(item, ast.Name)}
    attributes = {item.attr for item in used if isinstance(item, ast.Attribute)}
    constants += [text for name in names & known.keys() for text in known[name]]
    for bound in held:
        constants += [text for name in attributes & bound.keys() for text in bound[name]]
    texts = {item.value.strip() for item in constants if isinstance(item.value, str)}
    return {text for text in texts if len(text) >= MIN_TEXT}


def names_and_texts(source: str, test: NodeId) -> tuple[set[str], set[str]]:
    """
    Returns:
        The names and asserted text of a test and the same-file helpers it reaches.
    """
    tree = ast.parse(source)
    known = functions(tree)
    exact = (test.group, test.name)
    queue = [node for key, node in known.items() if key == exact]
    queue = queue or [node for (_, name), node in known.items() if name == test.name]
    seen: set[int] = set()
    names: set[str] = set()
    texts: set[str] = set()
    while queue:
        node = queue.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        found = _names(node)
        names |= found
        texts |= _asserted_text(node, tree)
        reached = found | _parameters(node)  # a parameter can name a fixture in this file
        queue += [helper for (_, name), helper in known.items() if name in reached]
    return names, texts


def defined_names(source: str) -> set[str]:
    """
    Returns:
        What other code can name: functions, classes, parameters, constants, attributes.
    """
    tree = ast.parse(source)
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names |= {node.name, *_parameters(node.args)}
        elif isinstance(node, ast.ClassDef):
            names |= {node.name, *_assigned(node.body)}
        elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store):
            names.add(node.attr)
    return names | _assigned(tree.body)


def _assigned(body: Sequence[ast.stmt]) -> set[str]:
    """
    Returns:
        The names assigned directly in a module or class body.
    """
    targets: list[ast.expr] = []
    for node in body:
        if isinstance(node, ast.Assign):
            targets += node.targets
        elif isinstance(node, ast.AnnAssign):
            targets.append(node.target)
    return {n.id for target in targets for n in ast.walk(target) if isinstance(n, ast.Name)}


def function_bodies(sources: Mapping[str, str]) -> dict[NodeId | None, str]:
    """
    Returns:
        The code of every function in the test files, without its position.
    """
    return {
        NodeId(path, group, name): ast.dump(node)
        for path, source in sources.items()
        for (group, name), node in functions(ast.parse(source)).items()
    }
