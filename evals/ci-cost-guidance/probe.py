"""Open-ended generation probe through claudex (hub gateway, no API key).

usage: probe.py <tag> <system_prompt_file> <task_file> <checks_json> <n>
Each run: claudex -p with the system prompt, no tools, empty cwd. Each check is
{"name", "regex", "want": true|false}. Prints per-check pass counts as JSON.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

tag, sysf, taskf, checksf, n = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5])
system = Path(sysf).read_text() if sysf != "-" else ""
task = Path(taskf).read_text()
checks = json.loads(Path(checksf).read_text())
out = Path(os.environ.get("PROBE_OUT", tempfile.gettempdir())) / "ci-cost-probes" / tag
out.mkdir(parents=True, exist_ok=True)
env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
env["CLAUDEX_MODEL"] = os.environ.get("PROBE_MODEL", "claude-sonnet-5-5")
env["CLAUDEX_EFFORT"] = "low"


def one(i):
    with tempfile.TemporaryDirectory() as d:
        cmd = ["claudex", "-p", "--tools", "", "--setting-sources", "", "--no-session-persistence"]
        if system:
            cmd += ["--system-prompt", system]
        cmd.append(task)
        r = subprocess.run(cmd, cwd=d, env=env, capture_output=True, text=True, timeout=600)
    (out / f"run{i}.txt").write_text(r.stdout + ("\n[stderr]\n" + r.stderr if r.returncode else ""))
    return r.stdout


texts = list(ThreadPoolExecutor(5).map(one, range(n)))
res = {"tag": tag, "n": n, "empty": sum(1 for t in texts if not t.strip()), "checks": {}}
for c in checks:
    hit = sum(
        1
        for t in texts
        if t.strip() and bool(re.search(c["regex"], t, re.I | re.S | re.M)) == c["want"]
    )
    res["checks"][c["name"]] = hit
print(json.dumps(res))
(out / "summary.json").write_text(json.dumps(res, indent=2))
