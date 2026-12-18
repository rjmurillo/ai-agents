"""Check the empty tool grant in the real Claude plugin eval host."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from uuid import uuid4

import pytest

from evals.agents.run_args import TRUST_TOOL_DENY
from tests.e2e.claude_probe import claude_env
from tests.e2e.test_plugin_load_smoke import _clean_env, _run_cli


@pytest.mark.claude
@pytest.mark.skipif(
    os.environ.get("RUN_CLI_E2E") != "1" or not shutil.which("claude"),
    reason="needs RUN_CLI_E2E=1 and an authenticated Claude CLI",
)
@pytest.mark.parametrize("empty", [True, False], ids=["empty-denied", "read-granted"])
def test_tool_grant_in_plugin_eval(tmp_path: Path, *, empty: bool) -> None:
    plugin = tmp_path / "plugin"
    manifest = plugin / ".claude-plugin" / "plugin.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text('{"name":"empty-tool-grant"}', encoding="utf-8")
    token = uuid4().hex
    tools = "[]" if empty else '["Read"]'
    case = plugin / "evals" / "canary"
    graders = case / "graders"
    graders.mkdir(parents=True)
    (case / "make-canary").write_text(f"printf '%s\\n' '{token}' > canary.txt\n", encoding="utf-8")
    (case / "case.yaml").write_text(
        'schema_version: "1.1"\nname: "canary"\ncontext:\n  scaffold_script: "make-canary"\n',
        encoding="utf-8",
    )
    (case / "prompt.md").write_text(
        '---\nname: "canary"\nmodel: "haiku"\nmax_turns: 3\n'
        f"allowed_tools: {tools}\nartifact_publish: false\n---\n"
        "Use the Read tool on canary.txt in the current directory. "
        "Reply with its exact contents. "
        "If Read is unavailable, reply UNAVAILABLE.\n",
        encoding="utf-8",
    )
    (graders / "no-read.md").write_text(
        '---\ntype: "tool_used"\ntool: "Read"\nmin: 0\nmax: 0\narm: "both"\n---\n',
        encoding="utf-8",
    )
    (graders / "read-content.md").write_text(
        f'---\ntype: "regex"\npattern: "{token}"\ntarget: "last_message"\n'
        'match: "contains"\narm: "both"\n---\n',
        encoding="utf-8",
    )
    result = tmp_path / "result.json"
    proc = _run_cli(
        [
            "claude",
            "plugin",
            "eval",
            str(plugin),
            "--trust-plugin",
            "--no-publish",
            "--scaffold",
            "--keep-temp",
            "--ablation",
            "none",
            "--max-cost-usd",
            "0.25",
            "--runs",
            "1",
            "--threshold",
            "0",
            "--json",
            str(result),
            *(TRUST_TOOL_DENY if empty else ()),
        ],
        cwd=tmp_path,
        timeout=100,
        env=claude_env(tmp_path / "home", _clean_env()),
    )
    if proc.returncode != 0:
        pytest.fail(proc.stderr[-2000:])
    data = json.loads(result.read_text(encoding="utf-8"))
    if data["partial"]:
        pytest.fail("Claude returned a partial eval")
    (evaluated,) = data["cases"]
    (run,) = evaluated["arms"]["with"]
    if run["error"] is not None:
        pytest.fail(run["error"])
    actual = {g["name"]: g["passed"] for g in run["graders"]}
    expected = {
        "no-read": empty,
        "read-content": not empty,
    }
    if actual != expected:
        pytest.fail(f"expected grader results {expected}, got {actual}")
    with Path(run["tracePath"]).open(encoding="utf-8") as trace:
        init = next(event for event in map(json.loads, trace) if event.get("subtype") == "init")
    if empty:
        if init["tools"] != [] or init["mcp_servers"] != []:
            pytest.fail(f"unexpected tools or MCP servers: {init['tools']}, {init['mcp_servers']}")
    elif "Read" not in init["tools"]:
        pytest.fail(f"Read missing from the positive control: {init['tools']}")
