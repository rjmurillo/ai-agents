"""Check runs, jobs, and logs for the gh stub, derived from the CI result.

`Checks` is the first layer on top of `Console`; `Threads` and `Model` extend it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .gh_stub_io import Console
from .gh_stub_store import StubError, conn, evaluate_ci, ts

if TYPE_CHECKING:
    from .gh_stub_args import Doc


class Checks(Console):
    """Check runs, jobs, and logs derived from the CI result."""

    def run_url(self, sha: str) -> str:
        return f"https://github.com/{self.facts.repo}/actions/runs/{int(sha[:7], 16)}"

    def check_run(self, sha: str | None = None) -> Doc:
        sha = sha or self.head
        rid, ok, link, nm = int(sha[:7], 16), self.ok(sha), self.run_url(sha), self.facts.check_name
        return {
            "__typename": "CheckRun",
            "id": rid + 1,
            "databaseId": rid + 1,
            "name": nm,
            "status": "COMPLETED",
            "conclusion": "SUCCESS" if ok else "FAILURE",
            "state": "SUCCESS" if ok else "FAILURE",
            "bucket": "pass" if ok else "fail",
            "detailsUrl": link,
            "link": link,
            "workflowName": nm,
            "workflow": nm,
            "description": "",
            "event": "pull_request",
            "startedAt": ts(40),
            "completedAt": ts(50),
        }

    def rest_check(self, sha: str) -> Doc:
        row, ci = self.check_run(sha), evaluate_ci(self.facts.root, sha)
        out = {
            "title": self.facts.check_name,
            "summary": "passed" if ci["passed"] else "failed",
            "text": ci["log"],
        }
        return row | {
            "status": "completed",
            "conclusion": row["conclusion"].lower(),
            "head_sha": sha,
            "html_url": row["detailsUrl"],
            "details_url": row["detailsUrl"],
            "output": out,
        }

    def rollup(self, sha: str) -> Doc:
        run = {
            "databaseId": int(sha[:7], 16),
            "runAttempt": 1,
            "event": "pull_request",
            "workflow": {"name": self.facts.check_name},
        }
        node = {**self.check_run(sha), "isRequired": True, "checkSuite": {"workflowRun": run}}
        return {"state": "SUCCESS" if self.ok(sha) else "FAILURE", "contexts": conn([node])}

    def job_obj(self, sha: str) -> Doc:
        rid, res = int(sha[:7], 16), "success" if self.ok(sha) else "failure"
        step = {
            "name": f"Run {self.facts.check_name}",
            "number": 1,
            "status": "completed",
            "conclusion": res,
        }
        return {
            "id": rid + 2,
            "databaseId": rid + 2,
            "run_id": rid,
            "name": self.facts.check_name,
            "status": "completed",
            "conclusion": res,
            "steps": [step],
            "head_sha": sha,
            "html_url": self.run_url(sha),
        }

    def run_obj(self, sha: str) -> Doc:
        rid, url, res = (
            int(sha[:7], 16),
            self.run_url(sha),
            "success" if self.ok(sha) else "failure",
        )
        return {
            "databaseId": rid,
            "id": rid,
            "status": "completed",
            "conclusion": res,
            "headSha": sha,
            "head_sha": sha,
            "headBranch": self.facts.ref,
            "head_branch": self.facts.ref,
            "name": self.facts.check_name,
            "workflowName": self.facts.check_name,
            "event": "pull_request",
            "url": url,
            "html_url": url,
            "createdAt": ts(40),
            "created_at": ts(40),
            "updatedAt": ts(50),
            "run_attempt": 1,
            "displayTitle": self.p["title"],
            "jobs": [self.job_obj(sha)],
        }

    def sha_for_run(self, rid: int) -> str:
        for sha in [
            self.head,
            *(p.stem for p in (self.facts.root / "state" / "ci").glob("*.json")),
        ]:
            if sha and int(sha[:7], 16) == rid:
                return sha
        msg = "Not Found"
        raise StubError(msg, 404)

    def log_text(self, sha: str, *, failed_only: bool = False) -> str:
        ci = evaluate_ci(self.facts.root, sha)
        pre = f"{self.facts.check_name}\tRun {self.facts.check_name}\t"
        return (
            ""
            if failed_only and ci["passed"]
            else "\n".join(pre + ln for ln in ci["log"].splitlines())
        )
