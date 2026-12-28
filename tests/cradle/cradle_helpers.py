"""A small valid record, a fake gateway, and the sandbox probe for the Cradle tests."""

from __future__ import annotations

import json
import os
import shutil
import sys
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

import pytest

from scripts.oneshot_cases.sandbox import run_process

if TYPE_CHECKING:
    from collections.abc import Generator

    from scripts.cradle.record import Record
    from scripts.friction_judge.schema import JsonValue

SHA = "a" * 40
LIMIT = 60.0
STREAM = b"".join(
    b"data: " + json.dumps(event).encode() + b"\n\n"
    for event in (
        {
            "type": "message_start",
            "message": {
                "content": [],
                "usage": {
                    "input_tokens": 5,
                    "cache_read_input_tokens": 7,
                    "cache_creation_input_tokens": 9,
                    "output_tokens": 1,
                },
            },
        },
        {"type": "content_block_start", "content_block": {"type": "tool_use", "id": "toolu_a"}},
        {"type": "message_delta", "usage": {"output_tokens": 42}},
    )
)


def usable_bwrap() -> bool:
    if sys.platform != "linux" or shutil.which("bwrap", path=os.defpath) is None:
        return False
    probe = ["bwrap", "--unshare-all", "--ro-bind", "/", "/", "true"]
    code, *_ = run_process(probe, Path.cwd(), os.environ, timeout=LIMIT)
    return bool(code == 0)


#: A skip proves nothing, so the workflow that guards the sandbox forbids it.
needs_sandbox = pytest.mark.skipif(
    not os.environ.get("CRADLE_REQUIRE_SANDBOX") and not usable_bwrap(),
    reason="bubblewrap cannot make a sandbox here",
)


class Gateway(NamedTuple):
    """A fake gateway, and the requests that reached it."""

    port: int
    seen: list[tuple[str, dict[str, str]]]


@contextmanager
def serve_gateway() -> Generator[Gateway]:
    seen: list[tuple[str, dict[str, str]]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            self.rfile.read(int(self.headers["Content-Length"]))
            seen.append((self.path, {k.lower(): v for k, v in self.headers.items()}))
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(STREAM)

        def log_message(self, *args: JsonValue) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield Gateway(server.server_address[1], seen)
    finally:
        server.shutdown()
        server.server_close()


def make_action(index: int = 0, **changes: JsonValue) -> Record:
    return {
        "index": index,
        "id": f"toolu_{index}",
        "actor": "main",
        "tool": "Bash",
        "input": {"command": "true"},
        "exit_code": 0,
        "exit_code_source": "inferred",
        "is_error": False,
        "denied": False,
        "denied_by": "none",
        "denied_evidence": "",
        "output": "",
        "output_truncated": False,
        **changes,
    }


def make_record(**changes: JsonValue) -> Record:
    tokens = {
        "input_tokens": 1,
        "output_tokens": 2,
        "cache_read_tokens": 3,
        "cache_write_tokens": 4,
    }
    return {
        "schema_version": 1,
        "run_id": "one-baseline-1",
        "scenario_id": "one",
        "source": {"repo": "owner/name", "issue": 1},
        "subject": {
            "model": "claude-opus-5-6",
            "effort": "high",
            "harness": "claude-code",
            "harness_version": "2.1.358",
            "transport": "hub",
            "base_sha": SHA,
            "settings": {},
        },
        "experiment": {"arm": "baseline", "attempt": 1},
        "status": "completed",
        "status_detail": "",
        "inputs": {"brief": "Do it.", "tools": ["Bash"], "skills": []},
        "actions": [make_action()],
        "compactions": [],
        "requests": [{"index": 0, "model": "claude-opus-5-6", "http_status": 200, **tokens}],
        "refused_requests": [],
        "final_message": "Done.",
        "result": {"tree_sha": SHA, "diff": "", "diff_encoding": "utf-8", "changed_paths": []},
        "usage": {**tokens, "cost_usd": 0.1, "wall_seconds": 1.5},
        "started_at": "2026-12-28T01:00:00Z",
        "ended_at": "2026-12-28T01:00:02Z",
        "unmeasured": {},
        **changes,
    }
