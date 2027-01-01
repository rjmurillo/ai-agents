"""The state of the fake GitHub repository.

Issues, pull requests, labels, and comments live in one JSON file. Branches and merges are
real: they live in the bare clone that the sandbox uses as ``origin``.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from scripts.factory.loop_proof import process

if TYPE_CHECKING:
    from pathlib import Path

# Any JSON value.
Value = Any
Item = dict[str, Any]
OWNER = "rjmurillo"
NAME = "ai-agents"
SLUG = f"{OWNER}/{NAME}"
MAIN = "refs/heads/main"
FIRST_NUMBER = 9001
# An agent can write this repository, so its git gets no variable of the host.
ENVIRONMENT = {"PATH": "/usr/bin:/bin", "HOME": "/", "LANG": "C.UTF-8"}
IDENTITY = ("-c", f"user.name={OWNER}", "-c", f"user.email={OWNER}@example.invalid")


#: Marks an answer that the real service has and this fake does not.
NOT_SERVED = "is not served by this host"


class ServiceError(RuntimeError):
    """An answer that the real service gives with an HTTP error status."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class Store:
    """One repository: its items, and the git operations that a merge needs."""

    def __init__(self, state_file: Path, git_dir: Path, jail: tuple[str, ...] = ()) -> None:
        self.state_file = state_file
        self.git_dir = git_dir
        self.jail = jail
        self.login = OWNER
        self.data: Item = {"items": {}, "labels": {}, "milestones": [], "ids": FIRST_NUMBER}
        if state_file.exists():
            self.data = json.loads(state_file.read_text(encoding="utf-8"))

    def save(self) -> None:
        part = self.state_file.with_suffix(".part")
        part.write_text(json.dumps(self.data, indent=1), encoding="utf-8")
        part.replace(self.state_file)

    # Items

    def items(self) -> list[Item]:
        return list(self.data["items"].values())

    def item(self, number: int | str, *, pull: bool = False) -> Item:
        found: Item | None = self.data["items"].get(str(number))
        if found is None or (pull and not found["pr"]):
            raise ServiceError(404, "Not Found")
        return found

    def _next_id(self) -> int:
        number = int(self.data["ids"])
        self.data["ids"] = number + 1
        return number

    def create(self, title: str, body: str, labels: list[str], pull: Item | None = None) -> Item:
        moment = now()
        number = self._next_id()
        item: Item = {
            "number": number,
            "title": title,
            "body": body,
            "state": "open",
            "state_reason": None,
            "labels": [],
            "login": self.login,
            "created_at": moment,
            "updated_at": moment,
            "closed_at": None,
            "milestone": None,
            "assignees": [],
            "blocked_by": [],
            "comments": [],
            "events": [],
            "pr": pull,
        }
        self.data["items"][str(number)] = item
        self.add_labels(item, labels)
        return item

    def event(self, item: Item, name: str, **fields: Value) -> None:
        item["updated_at"] = now()
        row = {"id": self._next_id(), "event": name, "login": self.login, "created_at": now()}
        item["events"].append({**row, **fields})

    def edit(self, item: Item, **fields: Value) -> None:
        given = {name: value for name, value in fields.items() if value is not None}
        item.update(given)
        self.event(item, "edited", fields=sorted(given))

    def comment(self, item: Item, body: str) -> Item:
        moment = now()
        row: Item = {
            "id": self._next_id(),
            "number": item["number"],
            "body": body,
            "login": self.login,
            "created_at": moment,
            "updated_at": moment,
        }
        item["comments"].append(row)
        item["updated_at"] = moment
        return row

    def find_comment(self, comment_id: str) -> Item:
        for item in self.items():
            for row in item["comments"]:
                if str(row["id"]) == comment_id:
                    found: Item = row
                    return found
        raise ServiceError(404, "Not Found")

    def set_state(self, item: Item, state: str, reason: str | None = None) -> None:
        if item["state"] == state:
            return
        item["state"] = state
        item["state_reason"] = reason if state == "closed" else "reopened"
        item["closed_at"] = now() if state == "closed" else None
        self.event(item, "closed" if state == "closed" else "reopened")

    def add_labels(self, item: Item, names: list[str]) -> None:
        for name in names:
            self.data["labels"].setdefault(name, {"color": "ededed", "description": ""})
            if name not in item["labels"]:
                item["labels"].append(name)
                self.event(item, "labeled", label=name)

    def remove_label(self, item: Item, name: str) -> None:
        if name not in item["labels"]:
            raise ServiceError(404, "Label does not exist")
        item["labels"].remove(name)
        self.event(item, "unlabeled", label=name)

    # Git

    def git(self, *args: str, check: bool = True, text: str = "") -> str:
        command = [*self.jail, "git", *IDENTITY, "--git-dir", str(self.git_dir), *args]
        done = process.run(command, process.Setup(env=ENVIRONMENT, text=text))
        if check and done.code != 0:
            raise ServiceError(422, done.err.strip() or f"git {args[0]} failed")
        return done.out.strip() if done.code == 0 else ""

    def sha(self, ref: str) -> str:
        return self.git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False)

    def head_sha(self, item: Item) -> str:
        pull = item["pr"]
        if item["state"] == "open":
            pull["head_sha"] = self.sha(f"refs/heads/{pull['head']}") or pull["head_sha"]
        return str(pull["head_sha"])

    def merged_tree(self, item: Item) -> str:
        """Merge the pull request into ``main`` without a commit.

        Returns:
            The merged tree, or "" on a conflict.
        """
        done = self.git("merge-tree", "--write-tree", MAIN, self.head_sha(item), check=False)
        return done.splitlines()[0] if done else ""

    def open_pull(self, title: str, body: str, labels: list[str], head: str, base: str) -> Item:
        branch = head.rpartition(":")[2]
        head_sha = self.sha(f"refs/heads/{branch}")
        used = {i["pr"]["head"] for i in self.items() if i["pr"] and i["state"] == "open"}
        refusals = {
            "Head sha can't be blank, Base must be main": base != "main" or not head_sha,
            f"a pull request for branch {branch!r} already exists": branch in used,
            f"No commits between main and {branch}": not self.git(
                "rev-list", f"{MAIN}..{head_sha}"
            ),
        }
        for message, refused in refusals.items():
            if refused:
                raise ServiceError(422, message)
        pull = {
            "head": branch,
            "base": base,
            "head_sha": head_sha,
            "base_sha": self.sha(MAIN),
            "draft": False,
            "merged_at": None,
            "merge_sha": None,
        }
        return self.create(title, body, labels, pull)

    def merge(self, item: Item, expected: str | None = None) -> str:
        """Squash the pull request into ``main``.

        Returns:
            The merge commit.

        Raises:
            ServiceError: The pull request is not open, moved, a draft, or in conflict.
        """
        head = self.head_sha(item)
        if expected and expected != head:
            raise ServiceError(409, "Head branch was modified. Review and try the merge again.")
        ready = item["state"] == "open" and not item["pr"]["draft"]
        tree = self.merged_tree(item) if ready else ""
        if not tree:
            raise ServiceError(405, "Pull Request is not mergeable")
        base = self.sha(MAIN)
        message = f"{item['title']} (#{item['number']})\n\n{item['body']}\n"
        commit = self.git("commit-tree", tree, "-p", base, "-F", "-", text=message)
        self.git("update-ref", MAIN, commit, base)
        item["pr"].update(merged_at=now(), merge_sha=commit, base_sha=base)
        self.set_state(item, "closed")
        self.event(item, "merged", commit_id=commit)
        return commit
