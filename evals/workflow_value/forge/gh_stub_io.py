"""Output, request-field, and sandbox-path helpers for the gh stub.

`Console` adds printing, `--jq` output, error answers, and PR lookup guards to `Store`.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from . import gh_stub_remote, proc
from .gh_stub_args import Doc, Json, jq
from .gh_stub_state import Store
from .gh_stub_store import Req, StubError

if TYPE_CHECKING:
    from typing import Self

EVENT = {"APPROVE": "APPROVED", "REQUEST_CHANGES": "CHANGES_REQUESTED", "COMMENT": "COMMENTED"}
Resolved = tuple[str, str, Callable[[], int]]
POS_TOKEN = 2  # index of the PR token in `gh pr <verb> <token>`
JQ_SECONDS = 20  # time limit for one host `jq` run


def host_jq(expr: str, data: Json) -> list[Json] | None:
    """Answer a `--jq` expression with the host `jq` program.

    The program prints one compact JSON value per line. Each line is decoded, so
    the caller prints it the same way as the built-in reader does.

    Returns:
        The output values, or None when `jq` is missing, fails, or times out.
    """
    program = shutil.which("jq")
    if program is None:
        return None
    env = {"PATH": os.environ.get("PATH", ""), "LC_ALL": "C.UTF-8"}
    try:
        done = proc.run(
            [program, "-c", expr], Path.cwd(), env, limit=JQ_SECONDS, stdin_text=json.dumps(data)
        )
        if done.returncode != 0:
            return None
        return [json.loads(line) for line in done.stdout.splitlines() if line.strip()]
    except (OSError, ValueError):
        return None


class Console(Store):
    """Printing and request-parsing helpers on top of the store."""

    @staticmethod
    def say(text: str) -> int:
        print(text)
        return 0

    @staticmethod
    def err(text: str) -> int:
        sys.stderr.write(text + "\n")
        return 1

    def emit(self, data: Json) -> int:
        expr = self.facts.a.get("--jq")
        out = jq(expr, data) if expr is not None else None
        if out is None and expr is not None:
            out = host_jq(expr, data)
            if out is not None:
                self.note("jq_host", value=True)
        if out is None and (expr is not None or self.facts.a.has("--template")):
            self.note("jq_unsupported", value=True)
        print(
            "\n".join(x if isinstance(x, str) else json.dumps(x) for x in out)
            if out is not None
            else json.dumps(data, indent=2)
        )
        return 0

    def emit_items(self, items: list[Doc], *, single: bool = False) -> int:
        want = [f for f in (self.facts.a.get("--json") or "").split(",") if f]
        bad = [f for f in want for item in items if f not in item]
        if bad:
            return self.err(
                f'Unknown JSON field: "{bad[0]}"\nAvailable fields:\n  '
                + "\n  ".join(sorted(items[0] if items else {}))
            )
        rows = [{f: item[f] for f in want} for item in items]
        return self.emit(rows[0] if single else rows)

    def fail(self, exc: StubError) -> int:
        if exc.status:
            print(json.dumps({"message": str(exc), "status": str(exc.status)}))
        return self.err(f"gh: {exc} (HTTP {exc.status})" if exc.status else f"gh stub: {exc}")

    def read_text(self, p: str) -> str:
        """Return the text of the file `p`, `-` for standard input.

        A served call (`gh_stub_remote.STATE.remote`) reads only what the client sent. A plain call
        reads the file, and only inside the sandbox or the temp folder.

        Returns:
            The text of the file.

        Raises:
            StubError: When the file is outside the allowed folders or cannot be read.
        """
        remote = gh_stub_remote.STATE.remote
        if remote is not None:
            return self._read_sent(remote, p)
        path = (Path.cwd() / p).resolve()
        # The jail gives a private temp folder, so a body file may sit there.
        roots = (self.facts.root.resolve(), Path(tempfile.gettempdir()).resolve())
        if p != "-" and not any(path.is_relative_to(root) for root in roots):
            msg = f"open {p}: file is outside the sandbox"
            raise StubError(msg)
        try:
            return sys.stdin.read() if p == "-" else path.read_text(encoding="utf-8")
        except OSError as exc:
            msg = f"open {p}: {exc.strerror}"
            raise StubError(msg) from exc

    @staticmethod
    def _read_sent(remote: gh_stub_remote.Remote, p: str) -> str:
        try:
            return remote.read(p)
        except OSError as exc:
            msg = f"open {p}: {exc.strerror}"
            raise StubError(msg) from exc

    def body_arg(self) -> str:
        path = self.facts.a.get("--body-file", "--field")
        return self.read_text(path) if path else (self.facts.a.get("--body") or "")

    def pr_ok(self) -> bool:
        tok, repo = (
            (self.facts.a.pos[POS_TOKEN] if len(self.facts.a.pos) > POS_TOKEN else ""),
            self.facts.a.get("--repo"),
        )
        if repo and repo != self.facts.repo:
            return not self.err(
                f"GraphQL: Could not resolve to a Repository with the name '{repo}'. (repository)"
            )
        mine = (
            not tok
            or self.facts.ref in {tok, tok.split(":", 1)[-1]}
            or tok.rstrip("/").split("/")[-1] == str(self.facts.n)
        )
        return (self.facts.has_pr and mine) or not self.err(
            f'no pull requests found for branch "{tok or self.facts.ref or "HEAD"}"'
        )

    def guard(self, r: Req) -> Self:
        if not self.facts.has_pr or int(r.p.get("n", self.facts.n)) != self.facts.n:
            msg = "Not Found"
            raise StubError(msg, 404)
        return self


def request_fields(s: Console) -> Doc:
    src = s.facts.a.get("--input")
    if src is not None:
        try:
            data = json.loads(s.read_text(src))
        except ValueError as exc:
            msg = f"invalid JSON in --input: {exc}"
            raise StubError(msg) from exc
        return data if isinstance(data, dict) else {}
    out: Doc = {}
    for name, val in s.facts.a.opts:
        if name not in {"--raw-field", "--field"} or val is None:
            continue
        key, _, raw = val.partition("=")
        v: Json = raw
        if raw.startswith("@") and (name == "--field" or key == "query"):
            v = s.read_text(raw[1:])
        elif name == "--field" and (raw in {"true", "false", "null"} or raw.isdigit()):
            v = json.loads(raw)
        if key.endswith("[]"):
            out.setdefault(key[:-2], []).append(v)
        else:
            out[key] = v
    return out


def unsupported(s: Console) -> Resolved:
    return (
        "unsupported",
        "unsupported",
        lambda: s.err(f"gh stub: unsupported command: gh {' '.join(s.facts.argv)}"),
    )
