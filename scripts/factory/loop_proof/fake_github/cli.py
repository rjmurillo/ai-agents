"""The ``gh`` command line, answered from the store."""

from __future__ import annotations

import json
from collections import defaultdict
from typing import NamedTuple

from scripts.factory.loop_proof.agents import clean
from scripts.factory.loop_proof.fake_github import views
from scripts.factory.loop_proof.fake_github.fields import pick
from scripts.factory.loop_proof.fake_github.graphql import GraphQL
from scripts.factory.loop_proof.fake_github.rest import Rest
from scripts.factory.loop_proof.fake_github.store import (
    NOT_SERVED,
    SLUG,
    Item,
    ServiceError,
    Store,
    Value,
)

VERSION = "gh version 2.60.0 (2024-11-06)\nhttps://github.com/cli/cli/releases/tag/v2.60.0\n"
_ALIASES = {
    "-X": "--method", "-H": "--header", "-q": "--jq", "-R": "--repo", "-t": "--title",
    "-b": "--body", "-l": "--label", "-L": "--limit", "-s": "--state", "-B": "--base",
    "-m": "--milestone", "-r": "--reason", "-c": "--comment", "-S": "--search",
}  # fmt: skip
#: The short flags that have another meaning in these commands.
_OWN = {
    "issue view": {"-c": "--comments"},
    "pr view": {"-c": "--comments"},
    "run list": {
        "-b": "--branch", "-c": "--commit", "-e": "--event", "-s": "--status", "-u": "--user",
        "-w": "--workflow",
    },
    "run view": {"-a": "--attempt", "-v": "--verbose"},
}  # fmt: skip
_SWITCHES = {
    "--paginate", "--slurp", "--squash", "--merge", "--rebase", "--draft", "--name-only",
    "--silent", "--comments", "--web", "--delete-branch", "--include", "-i", "-d", "--undo",
    "--required", "--patch", "--remove-milestone", "--yes", "--log", "--log-failed",
    "--exit-status", "--verbose", "-v", "--allow-escape-sequences", "--version", "--help", "-h",
    "--create-if-none", "--edit-last", "--delete-last", "--watch", "--fail-fast",
}  # fmt: skip
#: The long flags that take a value. The parser cannot know where any other flag ends.
_VALUES = {
    *_ALIASES.values(), "--add-assignee", "--add-label", "--assignee", "--attempt", "--author",
    "--body-file", "--branch", "--cache", "--commit", "--event", "--field", "--head",
    "--hostname", "--input", "--interval", "--job", "--json", "--match-head-commit",
    "--preview", "--raw-field", "--remove-label", "--status", "--template", "--workflow",
    "--app", "--color", "--created", "--exclude", "--mention", "--ref", "--user",
}  # fmt: skip


class Call(NamedTuple):
    """One ``gh`` call from the sandbox."""

    args: list[str]
    files: dict[str, str]
    branch: str


class Options:
    """The parsed flags and words of one call."""

    def __init__(self, args: list[str], *, api: bool) -> None:
        aliases = {**_ALIASES, "-F": "--field" if api else "--body-file", "-f": "--raw-field"}
        aliases |= {} if api else {"-H": "--head", "-j": "--job"}
        command = " ".join(args[:2])
        if command in _OWN:
            aliases |= _OWN[command]
        #: Each flag that this parser does not know. It reads the rest of such a call by a guess.
        self.unknown: list[str] = []
        self.words: list[str] = []
        self.flags: defaultdict[str, list[str]] = defaultdict(list)
        rest = iter(args)
        for arg in rest:
            name, equals, inline = arg.partition("=")
            if arg[2:] and arg[:2] in aliases:  # -XPOST is -X POST
                name, equals, inline = arg[:2], "=", arg[2:].removeprefix("=")
            name = aliases.get(name, name)
            if not arg.startswith("-") or arg == "-":
                self.words.append(arg)
            elif name in _SWITCHES:
                if inline.lower() not in {"0", "f", "false"}:
                    self.flags[name] = ["1"]
            else:
                self.unknown += [] if name in _VALUES else [arg]
                self.flags[name].append(inline if equals else next(rest, ""))

    @classmethod
    def jq(cls, args: list[str]) -> str | None:
        """
        Returns:
            The filter that the caller must apply. It never runs outside the sandbox.
        """
        return cls(args, api=args[:1] == ["api"]).one("--jq")

    def one(self, name: str, default: str | None = None) -> str | None:
        return self.flags[name][-1] if name in self.flags else default

    def many(self, name: str) -> list[str]:
        return [part for value in self.flags[name] for part in value.split(",") if part]


class Gh:
    """Runs ``gh`` calls against one store."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self.rest = Rest(store)
        self.graphql = GraphQL(store, self.rest.search)
        #: No workflow runs here. The proof report names this gap.
        self.workflow_runs: list[Item] = []

    def run(self, call: Call) -> tuple[int, str, str]:
        """Run one call.

        Returns:
            The exit code, the output, and the error text.
        """
        options = Options(call.args, api=False)
        verbs, options.words = options.words[:2], options.words[2:]
        words = " ".join(verbs)
        known = {
            "version": VERSION,
            "auth status": f"github.com\n  Logged in to github.com account {self.store.login}\n",
        }
        if "--version" in options.flags:
            words = "version"
        elif not {"--help", "-h"}.isdisjoint(options.flags):
            known[words] = f"Usage: gh {words} [flags]\n"
        if words in known:
            return 0, known[words], ""
        if call.args[:1] == ["api"]:
            return self._api(call, Options(call.args[1:], api=True))
        command = getattr(self, "_" + "_".join(verbs).replace("-", "_"), None)
        if command is None:
            return 1, "", f"gh {words}: this command {NOT_SERVED}\n"
        try:
            out = command(options, call)
        except ServiceError as exc:
            return 1, "", f"gh: {exc.message} (HTTP {exc.status})\n"
        return 0, out if out.endswith("\n") or not out else out + "\n", ""

    # gh api

    def _api(self, call: Call, options: Options) -> tuple[int, str, str]:
        if not options.words:
            return 1, "", "accepts 1 arg(s), received 0\n"
        endpoint = options.words[0]
        try:
            answer = self._answer(call, options)
        except ServiceError as exc:
            if endpoint == "graphql":
                body: Item = {"data": None, "errors": [{"message": exc.message}]}
                return 1, json.dumps(body), f"gh: {exc.message}\n"
            body = {"message": exc.message, "status": str(exc.status)}
            return 1, json.dumps(body), f"gh: {exc.message} (HTTP {exc.status})\n"
        if answer is None or "--silent" in options.flags:
            return 0, "", ""
        pages = [answer] if "--slurp" in options.flags else answer
        return 0, _printed(pages), ""

    def _answer(self, call: Call, options: Options) -> Value:
        fields = self.fields(call, options)
        endpoint = options.words[0]
        if endpoint == "graphql":
            text = fields.pop("query", None)
            if isinstance(text, str):
                return {"data": self.graphql.run(text, fields.pop("variables", fields))}
            raise ServiceError(400, "A query attribute must be specified and must be a string.")
        method = options.one("--method") or ("POST" if fields or options.one("--input") else "GET")
        return self.rest.call(method.upper(), endpoint, fields)

    @staticmethod
    def fields(call: Call, options: Options) -> Item:
        """
        Returns:
            What a call of ``gh api`` sends: its input file, or its field flags without one. With
            a file, the real ``gh`` adds the flags to the address and not to the body.
        """
        given = options.one("--input")
        if given:
            # An escape can hide a private value in the raw text, so look again after the decoding.
            body: Item = clean(json.loads(call.files[given]))
            return body
        fields: Item = {}
        rows = [(pair, False) for pair in options.flags["--raw-field"]]
        rows += [(pair, True) for pair in options.flags["--field"]]
        for pair, typed in rows:
            name, _, text = pair.partition("=")
            value: Value = text
            if typed and text.startswith("@"):
                value = call.files[text[1:]]
            elif typed and (text in {"true", "false", "null"} or text.lstrip("-").isdigit()):
                value = json.loads(text)
            if name.endswith("[]"):
                fields.setdefault(name[:-2], []).append(value)
            else:
                fields[name] = value
        return fields

    # Shared parts of gh issue and gh pr

    @staticmethod
    def _text(options: Options, call: Call) -> str | None:
        name = options.one("--body-file")
        return call.files[name] if name else options.one("--body")

    def _number(self, options: Options, call: Call, *, pull: bool) -> Item:
        word = options.words[0] if options.words else ""
        if not word and pull:
            word = call.branch
        tail = word.rstrip("/").rpartition("/")[2].lstrip("#")
        if tail.isdigit():
            return self.store.item(tail, pull=pull)
        for item in reversed(self.store.items()):
            if pull and item["pr"] and item["pr"]["head"] == word:
                return item
        raise ServiceError(404, f"no pull requests found for branch {word!r}")

    def _node(self, item: Item) -> Item:
        return self.graphql.node(item)

    def _show(self, item: Item, options: Options) -> str:
        node = self._node(item)
        names = options.many("--json")
        if names:
            return _printed(_plain(node, names, f"{'pr' if item['pr'] else 'issue'} view"))
        labels = ", ".join(item["labels"])
        lines = [f"title:\t{item['title']}", f"state:\t{node['state']}", f"labels:\t{labels}"]
        comments = [
            f"\n-- {row['login']} {row['created_at']}\n{row['body']}" for row in item["comments"]
        ]
        shown = comments if "--comments" in options.flags else []
        return "\n".join([*lines, f"number:\t{item['number']}", "--", item["body"], *shown])

    def _listed(self, options: Options, *, pull: bool) -> str:
        state = (options.one("--state") or "open").lower()
        command = "pr list" if pull else "issue list"
        text = f"is:{'pr' if pull else 'issue'} {options.one('--search') or ''}"
        found = []
        for item in reversed(self.rest.search(text)):
            merged = bool(pull and item["pr"]["merged_at"])
            states = {"all", "merged" if merged else item["state"]}
            heads = {None, item["pr"]["head"]} if pull else {None}
            labels = options.many("--label")
            if (
                state in states
                and options.one("--head") in heads
                and set(labels) <= set(item["labels"])
            ):
                found.append(item)
        found = found[: int(options.one("--limit") or 30)]
        names = options.many("--json")
        if names:
            rows = [_plain(self._node(item), names, command) for item in found]
            return _printed(rows)
        return "\n".join(f"{i['number']}\t{i['state'].upper()}\t{i['title']}" for i in found)

    def _edit(self, item: Item, options: Options, call: Call) -> str:
        fields = {"title": options.one("--title"), "milestone": options.one("--milestone")}
        if any(fields.values()) or self._text(options, call) is not None:
            self.store.edit(item, body=self._text(options, call), **fields)
        missing = [n for n in options.many("--add-label") if n not in self.store.data["labels"]]
        if missing:
            raise ServiceError(422, f"{missing[0]!r} not found")
        self.store.add_labels(item, options.many("--add-label"))
        for name in options.many("--remove-label"):
            if name in item["labels"]:
                self.store.remove_label(item, name)
        return views.url(item)

    def _comment(self, item: Item, options: Options, call: Call) -> str:
        row = self.store.comment(item, self._text(options, call) or "")
        return f"{views.url(item)}#issuecomment-{row['id']}"

    def _close(self, item: Item, options: Options) -> str:
        if options.one("--comment"):
            self.store.comment(item, options.one("--comment") or "")
        reason = (options.one("--reason") or "completed").replace(" ", "_")
        self.store.set_state(item, "closed", reason)
        return views.url(item)

    # gh issue

    def _issue_view(self, options: Options, call: Call) -> str:
        return self._show(self._number(options, call, pull=False), options)

    def _issue_list(self, options: Options, _: Call) -> str:
        return self._listed(options, pull=False)

    def _issue_create(self, options: Options, call: Call) -> str:
        labels = options.many("--label")
        body = self._text(options, call) or ""
        item = self.store.create(options.one("--title") or "", body, labels)
        item["milestone"] = options.one("--milestone")
        return views.url(item)

    def _issue_edit(self, options: Options, call: Call) -> str:
        return self._edit(self._number(options, call, pull=False), options, call)

    def _issue_comment(self, options: Options, call: Call) -> str:
        return self._comment(self._number(options, call, pull=False), options, call)

    def _issue_close(self, options: Options, call: Call) -> str:
        return self._close(self._number(options, call, pull=False), options)

    def _issue_reopen(self, options: Options, call: Call) -> str:
        item = self._number(options, call, pull=False)
        self.store.set_state(item, "open")
        return views.url(item)

    # gh pr

    def _pr_view(self, options: Options, call: Call) -> str:
        return self._show(self._number(options, call, pull=True), options)

    def _pr_list(self, options: Options, _: Call) -> str:
        return self._listed(options, pull=True)

    def _pr_create(self, options: Options, call: Call) -> str:
        head = options.one("--head") or call.branch
        title, body = options.one("--title") or "", self._text(options, call) or ""
        labels = options.many("--label")
        item = self.store.open_pull(title, body, labels, head, options.one("--base") or "main")
        item["pr"]["draft"] = "--draft" in options.flags or "-d" in options.flags
        item["milestone"] = options.one("--milestone")
        return views.url(item)

    def _pr_edit(self, options: Options, call: Call) -> str:
        return self._edit(self._number(options, call, pull=True), options, call)

    def _pr_comment(self, options: Options, call: Call) -> str:
        return self._comment(self._number(options, call, pull=True), options, call)

    def _pr_close(self, options: Options, call: Call) -> str:
        return self._close(self._number(options, call, pull=True), options)

    def _pr_ready(self, options: Options, call: Call) -> str:
        item = self._number(options, call, pull=True)
        item["pr"]["draft"] = "--undo" in options.flags
        return views.url(item)

    def _pr_merge(self, options: Options, call: Call) -> str:
        if "--squash" not in options.flags or "--admin" in call.args or "--auto" in call.args:
            raise ServiceError(405, "Only a plain squash merge is allowed on this repository.")
        item = self._number(options, call, pull=True)
        self.store.merge(item, options.one("--match-head-commit"))
        return ""

    def _pr_checks(self, options: Options, call: Call) -> str:
        self._number(options, call, pull=True)
        return f"{views.CHECK_NAME}\tpass\t1m\t{views.WEB}/actions/runs/1"

    def _pr_diff(self, options: Options, call: Call) -> str:
        item = self._number(options, call, pull=True)
        names = ["--name-only"] if "--name-only" in options.flags else []
        span = f"{item['pr']['base_sha']}...{self.store.head_sha(item)}"
        return self.store.git("diff", *names, span)

    # Others

    def _repo_view(self, options: Options, _: Call) -> str:
        node = {
            "name": "ai-agents",
            "nameWithOwner": SLUG,
            "owner": {"login": self.store.login},
            "defaultBranchRef": {"name": "main"},
            "url": views.WEB,
            "visibility": "PUBLIC",
            "isPrivate": False,
        }
        names = options.many("--json")
        return _printed(_plain(node, names, "repo view")) if names else SLUG

    def _label_list(self, options: Options, _: Call) -> str:
        rows = self.rest.labels()
        return _printed(rows) if options.many("--json") else "\n".join(row["name"] for row in rows)

    def _run_list(self, options: Options, _: Call) -> str:
        return _printed(self.workflow_runs) if options.many("--json") else ""


def _plain(node: Item, names: list[str], command: str) -> Item:
    """Pick the fields that ``gh --json`` names, in the form that it prints.

    Returns:
        The picked fields.
    """
    shown = pick(node, names, command)
    if "commits" in shown:
        names = ["oid", "messageHeadline", "messageBody", "committedDate", "authors"]
        rows = [row["commit"] for row in shown["commits"]]
        shown["commits"] = [{name: row[name] for name in names} for row in rows]
    if "statusCheckRollup" in shown:
        shown["statusCheckRollup"] = shown["statusCheckRollup"]["contexts"]
    return shown


def _printed(value: Value) -> str:
    return json.dumps(value, default=list) + "\n"
