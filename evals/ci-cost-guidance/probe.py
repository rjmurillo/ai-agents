"""Open-ended generation probe through claudex (hub gateway, no API key).

usage: probe.py <tag> <system_prompt_file|-> <task_file> <checks_json> <n>

Each run calls `claudex -p` with the system prompt, no tools, and an empty
working directory. Each check is {"name", "regex", "want": true|false}; a run
passes a check when the regex match equals `want`. Prints per-check pass counts
as JSON. Raw outputs go to $PROBE_OUT/ci-cost-probes/<tag>/ (default: the
system temp directory).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FLAGS = re.I | re.S | re.M


def run_once(i: int, system: str, task: str, env: dict[str, str], out: Path) -> str:
    """Run one claudex call and save its output; return stdout."""
    cmd = ["claudex", "-p", "--tools", "", "--setting-sources", "", "--no-session-persistence"]
    if system:
        cmd += ["--system-prompt", system]
    cmd.append(task)
    with tempfile.TemporaryDirectory() as cwd:
        result = subprocess.run(
            cmd,
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
            check=False,
        )
    extra = "\n[stderr]\n" + result.stderr if result.returncode else ""
    (out / f"run{i}.txt").write_text(result.stdout + extra, encoding="utf-8")
    return result.stdout


def score(texts: list[str], checks: list[dict[str, object]]) -> dict[str, int]:
    """Count the non-empty runs that pass each check."""
    counts: dict[str, int] = {}
    for check in checks:
        pattern, want = str(check["regex"]), bool(check["want"])
        counts[str(check["name"])] = sum(
            1 for t in texts if t.strip() and bool(re.search(pattern, t, FLAGS)) == want
        )
    return counts


def main(argv: list[str]) -> int:
    if len(argv) != 5:
        print(__doc__, file=sys.stderr)
        return 2
    tag, sys_path, task_path, checks_path, n_text = argv
    system = Path(sys_path).read_text(encoding="utf-8") if sys_path != "-" else ""
    task = Path(task_path).read_text(encoding="utf-8")
    checks = json.loads(Path(checks_path).read_text(encoding="utf-8"))
    n = int(n_text)
    out = Path(os.environ.get("PROBE_OUT", tempfile.gettempdir())) / "ci-cost-probes" / tag
    out.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    env["CLAUDEX_MODEL"] = os.environ.get("PROBE_MODEL", "claude-sonnet-5-5")
    env["CLAUDEX_EFFORT"] = "low"
    with ThreadPoolExecutor(5) as pool:
        texts = list(pool.map(lambda i: run_once(i, system, task, env, out), range(n)))
    empty = sum(1 for t in texts if not t.strip())
    summary = {"tag": tag, "n": n, "empty": empty, "checks": score(texts, checks)}
    print(json.dumps(summary))
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return 3 if empty else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
