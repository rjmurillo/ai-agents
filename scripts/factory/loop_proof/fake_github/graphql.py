"""A small GraphQL reader: it answers a query from nested dictionaries.

It covers what the repository's scripts send: one operation, variables, aliases, arguments,
inline fragments, and named fragments. A field that the node does not hold is an error, as on
the real service, so a gap in the fake never reads as an empty answer.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, NamedTuple

from scripts.factory.loop_proof.fake_github.fields import TYPES
from scripts.factory.loop_proof.fake_github.store import (
    NOT_SERVED,
    OWNER,
    SLUG,
    Item,
    ServiceError,
    Store,
    Value,
)
from scripts.factory.loop_proof.fake_github.views import (
    Connection,
    commit_node,
    issue_node,
    pull_node,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    Root = Callable[[Item], Value]

_TOKEN = re.compile(
    r'\s+|,|#[^\n]*|(\.\.\.|[A-Za-z_]\w*|\$\w+|"(?:[^"\\]|\\.)*"|-?\d+|[{}():!\[\]=@])'
)
_NAME = re.compile(r"[A-Za-z_]\w*")
#: The types that a fragment can name, and the types behind each name that stands for several.
KINDS = frozenset({*TYPES, "Bot", "Team", "User"})
SEVERAL = {"Actor": {"Bot", "User"}, "StatusCheckRollupContext": {"CheckRun", "StatusContext"}}
#: No query of the proof comes near these sizes.
LENGTH_LIMIT, FIELD_LIMIT = 20_000, 20_000


class Field(NamedTuple):
    """One selected field, or a fragment when ``name`` starts with three dots."""

    alias: str
    name: str
    args: Item
    children: list[Field]


class _Parser:
    def __init__(self, text: str, variables: Item) -> None:
        self.tokens: list[str] = [found for found in _TOKEN.findall(text) if found]
        self.at = 0
        self.variables = variables
        self.fragments: dict[str, list[Field]] = {}
        self.kinds: dict[str, str] = {}

    def read(self) -> tuple[str, list[Field]]:
        """
        Returns:
            The kind of the document, and its fields.

        Raises:
            ServiceError: The document is not whole. The real service refuses it too.
        """
        try:
            return self.document()
        except (AttributeError, LookupError, RecursionError, TypeError, ValueError) as exc:
            raise ServiceError(200, f"Parse error on the query: {exc!r}") from exc

    def take(self) -> str:
        self.at += 1
        return self.tokens[self.at - 1]

    def peek(self) -> str:
        return self.tokens[self.at] if self.at < len(self.tokens) else ""

    def skip_to(self, token: str) -> None:
        while self.peek() != token:
            self.take()

    def document(self) -> tuple[str, list[Field]]:
        kind, fields = "query", []
        while self.peek():
            word = self.take() if self.peek() != "{" else "query"
            if word == "fragment":
                name = self.take()
                self.skip_to("on")
                self.take()
                self.kinds[name] = self.take()
                self.skip_to("{")
                self.fragments[name] = self.selection()
            else:
                kind = word
                self.skip_to("{")
                fields += self.selection()
        return kind, fields

    def selection(self) -> list[Field]:
        self.take()
        fields = []
        while self.peek() != "}":
            fields.append(self.field())
        self.take()
        return fields

    def field(self) -> Field:
        name = self.take()
        if name == "...":
            if self.peek() == "on":
                self.take()
                return Field("", f"...{self.take()}", {}, self.selection())
            return Field("", f"...#{self.take()}", {}, [])
        alias = name
        if self.peek() == ":":
            self.take()
            name = self.take()
        args = self.arguments() if self.peek() == "(" else {}
        children = self.selection() if self.peek() == "{" else []
        return Field(alias, name, args, children)

    def arguments(self) -> Item:
        self.take()
        args = {}
        while self.peek() != ")":
            name = self.take()
            self.take()
            args[name] = self.value()
        self.take()
        return args

    def value(self) -> Value:
        mark = self.take()
        match mark[0]:
            case "[":
                return self._list()
            case "{":
                return self._object()
            case "$":
                return self.variables.get(mark[1:])
            case '"':
                return mark[1:-1].replace('\\"', '"')
        named = {"true": True, "false": False, "null": None}
        return named[mark] if mark in named else mark if _NAME.match(mark) else int(mark)

    def _list(self) -> list[Value]:
        values = []
        while self.peek() != "]":
            values.append(self.value())
        self.take()
        return values

    def _object(self) -> Item:
        fields = {}
        while self.peek() != "}":
            name = self.take()
            self.take()
            fields[name] = self.value()
        self.take()
        return fields


def _number(args: Item, field: str) -> str:
    if args.get("number") is not None:
        return str(args["number"])
    raise ServiceError(200, f"Field {field!r} is missing required arguments: number")


def mutated(text: str, variables: Item) -> set[str]:
    """
    Returns:
        The names of the changes that a document asks for. A query asks for none.
    """
    parser = _Parser(text, variables)
    if "mutation" not in parser.tokens:
        return set()
    return {field.name for field in parser.document()[1]}


def odd(text: str, variables: Item) -> str:
    """
    Returns:
        What keeps this reader from reading a document as the real service does, or nothing.
    """
    # A lone carriage return ends a comment for the real service, and not for this reader.
    if len(text) > LENGTH_LIMIT or '"""' in text or "\r" in text:
        return "a long query, a block string, or a carriage return"
    if _TOKEN.sub("", text):
        return "an unknown sign"
    return "a directive" if "@" in _Parser(text, variables).tokens else ""


def _fits(value: Item, kind: str) -> bool:
    """
    Returns:
        Whether a fragment on this type reads the value.

    Raises:
        ServiceError: This fake cannot tell. An empty answer would hide a real one.
    """
    if kind not in KINDS:
        raise ServiceError(501, f"a fragment on {kind!r} {NOT_SERVED}")
    own = value.get("__typename", kind)
    return kind in {own, "Node"} or own in SEVERAL.get(kind, ())


class GraphQL:
    """Answers queries for one store. ``search`` finds items for a search text."""

    def __init__(self, store: Store, search: Callable[[str], list[Item]]) -> None:
        self.store = store
        self.search = search
        self.fragments: dict[str, list[Field]] = {}
        self.kinds: dict[str, str] = {}

    def run(self, text: str, variables: Item) -> Item:
        reason = odd(text, variables)
        if reason:
            raise ServiceError(501, f"{reason} {NOT_SERVED}")
        parser = _Parser(text, variables)
        kind, fields = parser.read()
        self.fragments, self.kinds = parser.fragments, parser.kinds
        self.weigh(fields, {})
        if kind == "mutation":
            return {field.alias: self.mutate(field) for field in fields}
        roots = self.roots()
        self.check(fields, "Query")
        answer: Item = {}
        for field in fields:
            if field.name not in roots:
                raise ServiceError(200, f"Field {field.name!r} {NOT_SERVED}")
            answer[field.alias] = self.shape(roots[field.name](field.args), field.children)
        return answer

    def roots(self) -> dict[str, Root]:
        """
        Returns:
            What answers each field at the top of a query.
        """
        return {
            "viewer": self._viewer,
            "repository": self._repository,
            "search": self._search,
        }

    def weigh(self, fields: list[Field], sizes: dict[str, int]) -> int:
        """Count the fields with each fragment in its place.

        Returns:
            The count.

        Raises:
            ServiceError: A fragment is missing, holds itself, or makes the query too large.
        """
        total = len(fields)
        for field in fields:
            total += self.weigh(field.children, sizes)
            name = field.name.removeprefix("...#")
            if name == field.name:
                continue
            if name not in self.fragments:
                raise ServiceError(200, f"Fragment {name} was used, but not defined")
            total += self._size(name, sizes)
        if total >= FIELD_LIMIT:
            raise ServiceError(200, "The query is too large, or a fragment holds itself")
        return total

    def _size(self, name: str, sizes: dict[str, int]) -> int:
        if name in sizes:
            return sizes[name]
        sizes[name] = FIELD_LIMIT  # a fragment that holds itself finds this
        sizes[name] = self.weigh(self.fragments[name], sizes)
        return sizes[name]

    def check(self, fields: list[Field], kind: str) -> None:
        """Refuse a field that the real type does not have, before any field is read.

        Raises:
            ServiceError: The real GitHub refuses this field too.
        """
        if kind not in TYPES:
            return
        for name, children in ((field.name, field.children) for field in fields):
            if name.startswith("...#"):
                self.check(self.fragments[name[4:]], self.kinds[name[4:]])
            elif name.startswith("..."):
                self.check(children, name[3:])
            elif name in TYPES[kind].links:
                self.check(children, TYPES[kind].links[name])
            elif name not in {"__typename", *TYPES[kind].plain}:
                raise ServiceError(200, f"Field {name!r} doesn't exist on type {kind!r}")

    def node(self, item: Item) -> Item:
        return pull_node(self.store, item) if item["pr"] else issue_node(self.store, item)

    def _viewer(self, _: Item) -> Item:
        return {"login": self.store.login, "id": "U_1"}

    def _repository(self, args: Item) -> Item:
        if f"{args.get('owner')}/{args.get('name')}".lower() != SLUG:
            raise ServiceError(200, "Could not resolve to a Repository")
        return {
            "id": "R_1",
            "name": "ai-agents",
            "nameWithOwner": SLUG,
            "owner": {"login": OWNER},
            "defaultBranchRef": {"name": "main", "target": commit_node(self.store, "main")},
            "issue": lambda a: self._one(a, pull=False),
            "pullRequest": lambda a: self._one(a, pull=True),
            "issueOrPullRequest": lambda a: self.node(self.store.item(_number(a, "Issue"))),
            "object": self._object,
            "issues": lambda a: self._many(a, pull=False),
            "pullRequests": lambda a: self._many(a, pull=True),
        }

    def _object(self, args: Item) -> Item | None:
        ref = args.get("oid") or args.get("expression")
        return commit_node(self.store, str(ref)) if ref else None

    def _one(self, args: Item, *, pull: bool) -> Item:
        number = _number(args, "pullRequest" if pull else "issue")
        try:
            item = self.store.item(number, pull=pull)
        except ServiceError as exc:
            kind = "a PullRequest" if pull else "an Issue"
            message = f"Could not resolve to {kind} with the number of {number}."
            raise ServiceError(200, message) from exc
        return self.node(item)

    def _many(self, args: Item, *, pull: bool) -> Connection:
        states = args.get("states")
        wanted = [states] if isinstance(states, str) else states
        nodes = [self.node(item) for item in self.store.items() if bool(item["pr"]) == pull]
        return Connection(node for node in nodes if not wanted or node["state"] in wanted)

    def _search(self, args: Item) -> Connection:
        return Connection(self.node(item) for item in self.search(args["query"]))

    def mutate(self, field: Field) -> Value:
        given = field.args.get("input") or {}
        if field.name in {"addBlockedBy", "removeBlockedBy"}:
            item = self.store.item(str(given["issueId"]).removeprefix("I_"))
            other = int(str(given["blockingIssueId"]).removeprefix("I_"))
            present = other in item["blocked_by"]
            if field.name == "addBlockedBy" and not present:
                item["blocked_by"].append(other)
            elif field.name == "removeBlockedBy" and present:
                item["blocked_by"].remove(other)
            self.store.event(item, field.name)
            answer = {
                "issue": self.node(item),
                "clientMutationId": given.get("clientMutationId"),
            }
            return self.shape(answer, field.children)
        raise ServiceError(200, f"Mutation {field.name!r} {NOT_SERVED}")

    def shape(self, value: Value, fields: list[Field]) -> Value:
        """Cut a value down to the selected fields.

        Returns:
            The value with only those fields, or as it is when no field is selected.
        """
        match value if fields else None:
            case Connection():
                return self._connection(value, fields)
            case list():
                return [self.shape(row, fields) for row in value]
            case dict():
                return self._cut(value, fields)
        return value

    def _cut(self, value: Item, fields: list[Field]) -> Item:
        answer: Item = {}
        for field in fields:
            if field.name.startswith("...#"):
                name = field.name[4:]
                if _fits(value, self.kinds[name]):
                    answer.update(self._cut(value, self.fragments[name]))
            elif field.name.startswith("..."):
                if _fits(value, field.name[3:]):
                    answer.update(self._cut(value, field.children))
            elif field.name not in value:
                raise ServiceError(200, f"Field {field.name!r} {NOT_SERVED}")
            else:
                found = value[field.name]
                found = found(field.args) if callable(found) else found
                if isinstance(found, Connection) and field.args.get("last"):
                    found = Connection(found[-field.args["last"] :])
                answer[field.alias] = self.shape(found, field.children)
        return answer

    def _connection(self, rows: Connection, fields: list[Field]) -> Item:
        ends = {"hasNextPage": False, "hasPreviousPage": False, "endCursor": None}
        whole = {
            "totalCount": len(rows),
            "issueCount": len(rows),
            "pageInfo": {**ends, "startCursor": None},
            "nodes": list(rows),
            "edges": [{"node": row, "cursor": str(index)} for index, row in enumerate(rows)],
        }
        return self._cut(whole, fields)
