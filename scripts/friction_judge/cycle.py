"""The four cycle steps: scan, ingest, file, record. Each reads and writes the run directory."""

from __future__ import annotations

import json
import os
import re
import tempfile
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from scripts.friction_judge import actions, hub, ledger, scorers, transcripts
from scripts.friction_judge.findings import (
    KEY_MARKER_RE,
    Finding,
    issue_body,
    issue_title,
    read_findings,
    write_findings,
)
from scripts.friction_judge.github_io import REPO_ROOT, GitHub, GitHubError, LabelError

DEFAULT_CONFIG = REPO_ROOT / ".project-toolkit" / "operations" / "friction-judge" / "config.json"
LEDGER_BODY = (
    "Machine state for the friction judge (`scripts/friction_judge`). "
    "Each comment records one cycle as JSON: the scan window, the sources it read, "
    "the issues it filed, the scan cost, and the cadence decision. "
    "The judge reads these records to lower its cadence or to abort. "
    "Nobody needs to read this issue.\n"
)
_SLUG_UNSAFE = re.compile(r"[^A-Za-z0-9]")


class CycleError(RuntimeError):
    """A cycle step cannot continue. ``code`` is the exit code."""

    def __init__(self, message: str, code: int) -> None:
        super().__init__(message)
        self.code = code


def load_config(path: Path) -> dict[str, Any]:
    try:
        return dict(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError) as exc:
        raise CycleError(f"cannot read config {path}: {exc}", 2) from exc


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


def _private_file(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    path.chmod(0o600)
    return path


def prepare_run_dir(path: Path) -> Path:
    """Create an owner-only run directory outside the repository.

    Raises:
        CycleError: The directory is inside the repository or holds files.
    """
    resolved = path.resolve()
    if resolved == REPO_ROOT or REPO_ROOT in resolved.parents:
        raise CycleError(f"run directory {resolved} is inside the repository", 2)
    resolved.mkdir(parents=True, exist_ok=True, mode=0o700)
    if any(resolved.iterdir()):
        raise CycleError(f"run directory {resolved} is not empty", 2)
    resolved.chmod(0o700)
    return resolved


def find_ledger(gh: GitHub, config: Mapping[str, Any]) -> tuple[int, str] | None:
    """The open ledger issue and its author. Only a maintainer can apply its label."""
    title = config["ledger"]["title"]
    for issue in gh.list_issues(label=config["ledger"]["label"]):
        if issue["title"] == title:
            return int(issue["number"]), str(issue.get("author") or "")
    return None


def ledger_history(gh: GitHub, found: tuple[int, str] | None) -> list[dict[str, Any]]:
    """Cycle records written by the ledger author; comments from anyone else are ignored."""
    if found is None:
        return []
    number, author = found
    return ledger.parse_records(gh.issue_comments(number), author)


def _clamp(value: object, low: int, high: int) -> int:
    if not isinstance(value, (int, float, str)):
        return low
    try:
        number = int(value)
    except ValueError:
        return low
    return min(max(number, low), high)


def scan(
    config: dict[str, Any], gh: GitHub, run_dir: Path, now: datetime, env: Mapping[str, str]
) -> dict[str, Any]:
    """Read every source for the window since the last cycle.

    Writes ``findings.json`` and ``samples.json`` into ``run_dir``.

    Raises:
        CycleError: The ledger says the judge aborted, or GitHub cannot be read.
    """
    try:
        found_ledger = find_ledger(gh, config)
        history = ledger_history(gh, found_ledger)
    except GitHubError as exc:
        raise CycleError(f"cannot read the ledger: {exc}", 3) from exc
    if history and history[-1]["decision"]["action"] == "abort":
        raise CycleError(
            f"the ledger records an abort ({history[-1]['decision']['reason']}); "
            "the judge stays stopped",
            1,
        )
    window = config["window"]
    end = now.astimezone(UTC).replace(microsecond=0)
    start = end - timedelta(hours=window["first_cycle_hours"])
    if history:
        last_end = min(_parse(history[-1]["window_end"]), end)
        start = max(last_end, end - timedelta(hours=window["max_hours"]))
    cadence = int(config["cadence"]["initial_minutes"])
    if history:
        cadence = _clamp(
            history[-1]["decision"]["cadence_minutes"],
            cadence,
            int(config["cadence"]["max_minutes"]),
        )
    limits = config["thresholds"]
    sources: dict[str, str] = {}
    found: list[Finding] = []

    hub_start, hub_end = start.strftime("%Y-%m-%d %H:%M:%S"), end.strftime("%Y-%m-%d %H:%M:%S")
    try:
        client = hub.client_from_env(config["sources"]["hub"], env)
        found += hub.error_findings(client.query, hub_start, hub_end, limits["hub_error_min_count"])
        found += hub.failover_findings(
            client.query, hub_start, hub_end, limits["hub_failover_min_retries"]
        )
        found += hub.spend_findings(
            client.query, hub_start, hub_end, limits["spend_multiplier"], limits["spend_min_tokens"]
        )
        sources["hub"] = "ok"
    except hub.HubUnavailableError as exc:
        sources["hub"] = f"unavailable: {exc}"

    try:
        branch = config["sources"]["actions"]["branch"]
        failed = gh.workflow_runs(branch=branch, status="failure")
        runs = actions.runs_for_failing_workflows(
            failed,
            lambda path: gh.workflow_runs(
                branch=branch, status="completed", workflow=Path(path).name
            ),
            start,
            limits["actions_min_failures"],
        )
        found += actions.red_workflow_findings(
            runs, start, end, limits["actions_min_failures"], limits["actions_min_failure_rate"]
        )
        sources["actions"] = "ok"
    except GitHubError as exc:
        sources["actions"] = f"unavailable: {exc}"

    files: list[Path] = []
    try:
        settings = config["sources"]["transcripts"]
        root = env.get(settings["root_env"], "").strip()
        if not root:
            raise transcripts.TranscriptsUnavailableError(f"{settings['root_env']} is not set")
        files = transcripts.transcript_files(Path(root), settings["slug_contains"], start)
        tool_findings, sessions_read = transcripts.tool_failure_findings(
            files,
            _iso(start)[:-1],
            _iso(end)[:-1],
            limits["transcript_min_sessions"],
            limits["transcript_min_occurrences"],
        )
        found += tool_findings
        sources["transcripts"] = "ok"
    except (transcripts.TranscriptsUnavailableError, OSError) as exc:
        sources["transcripts"] = f"unavailable: {exc}"
        sessions_read = 0

    spend_ids = {i for f in found if f.key.startswith("hub:spend-anomaly:") for i in f.ids}
    samples: list[dict[str, Any]] = []
    for scorer in config["scorers"]:
        picked = scorers.sample_sessions(
            files, spend_ids, scorer["sampling_rate"], scorer["max_sessions"], _iso(end)
        )
        samples += scorers.write_samples(picked, run_dir, _iso(start)[:-1], _iso(end)[:-1], scorer)

    meta = {
        "window_start": _iso(start),
        "window_end": _iso(end),
        "cadence_minutes": cadence,
        "ledger_issue": found_ledger[0] if found_ledger else None,
        "sources": sources,
        "sessions_read": sessions_read,
    }
    write_findings(run_dir / "findings.json", found, meta)
    (run_dir / "samples.json").write_text(json.dumps(samples, indent=2) + "\n", encoding="utf-8")
    return {**meta, "findings": len(found), "samples": len(samples)}


def ingest(config: dict[str, Any], run_dir: Path, verdicts: list[dict[str, Any]]) -> dict[str, Any]:
    """Turn scorer verdicts into findings. Re-running replaces this step's earlier findings.

    Raises:
        CycleError: A verdict breaks the contract.
    """
    found, meta = read_findings(run_dir / "findings.json")
    samples = {
        row["session_id"]: row
        for row in json.loads((run_dir / "samples.json").read_text(encoding="utf-8"))
    }
    kept = [f for f in found if not f.source.startswith("scorer:")]
    added: list[Finding] = []
    for scorer in config["scorers"]:
        mine = [v for v in verdicts if v.get("scorer") == scorer["name"]]
        try:
            added += scorers.findings_from_verdicts(mine, scorer, samples)
        except ValueError as exc:
            raise CycleError(str(exc), 1) from exc
    unknown = {str(v.get("scorer")) for v in verdicts} - {s["name"] for s in config["scorers"]}
    if unknown:
        raise CycleError(f"verdicts name unknown scorers: {sorted(unknown)}", 1)
    meta = {k: v for k, v in meta.items() if k not in {"schema_version", "findings"}}
    meta["verdicts"] = len(verdicts)
    write_findings(run_dir / "findings.json", kept + added, meta)
    return {"verdicts": len(verdicts), "scorer_findings": len(added)}


def open_keys(gh: GitHub, label: str) -> dict[str, int]:
    keys: dict[str, int] = {}
    for issue in gh.list_issues(label=label):
        for key in KEY_MARKER_RE.findall(gh.issue_body(int(issue["number"]))):
            keys.setdefault(key, int(issue["number"]))
    return keys


def _remembered_duplicates(gh: GitHub, config: Mapping[str, Any]) -> dict[str, int]:
    """Duplicates an earlier cycle recorded, for issues that are still open.

    A runner can name an issue without a friction-key marker as a finding's
    duplicate. The ledger remembers the pair, so the next cycle does not file
    the finding again while that issue stays open.
    """
    known: dict[str, int] = {}
    for entry in ledger_history(gh, find_ledger(gh, config)):
        known.update({str(k): int(v) for k, v in entry.get("duplicates", {}).items()})
    states = {n: gh.issue_state(n) for n in set(known.values())}
    return {k: n for k, n in known.items() if states[n] == "OPEN"}


def file_findings(
    config: dict[str, Any],
    gh: GitHub,
    run_dir: Path,
    *,
    dry_run: bool,
    duplicates: dict[str, int],
    file_anyway: set[str],
) -> dict[str, Any]:
    """Dedupe findings against open issues and file the new ones.

    A finding whose key marks an open ``friction`` issue is a duplicate. A
    finding whose search terms hit other open issues is held as a possible
    duplicate until the runner names it in ``duplicates`` or ``file_anyway``.

    Raises:
        CycleError: GitHub cannot be read or written.
    """
    found, meta = read_findings(run_dir / "findings.json")
    label = config["label"]
    plan: dict[str, Any] = {
        "filed": {},
        "duplicates": {},
        "possible_duplicates": {},
        "dry_run": dry_run,
    }
    filing_path = run_dir / "filing.json"
    if filing_path.is_file():
        earlier = json.loads(filing_path.read_text(encoding="utf-8"))
        if not earlier.get("dry_run"):
            plan["filed"] = {k: v for k, v in earlier["filed"].items() if v}
    try:
        keyed = open_keys(gh, label)
        remembered = _remembered_duplicates(gh, config)
        for finding in found:
            if finding.key in plan["filed"]:
                continue
            if finding.key in keyed:
                plan["duplicates"][finding.key] = keyed[finding.key]
                continue
            if finding.key in duplicates:
                plan["duplicates"][finding.key] = duplicates[finding.key]
                continue
            if finding.key in remembered:
                plan["duplicates"][finding.key] = remembered[finding.key]
                continue
            terms = [t.replace('"', " ").replace("`", " ").strip() for t in finding.search_terms]
            hits = sorted(
                {
                    int(i["number"])
                    for term in terms
                    if len(term) >= 6
                    for i in gh.list_issues(search=f'"{term}" is:open is:issue')
                }
            )
            if hits and finding.key not in file_anyway:
                plan["possible_duplicates"][finding.key] = hits
                continue
            if dry_run:
                plan["filed"][finding.key] = None
                continue
            body = _private_file(
                run_dir / f"issue-{len(plan['filed'])}.md",
                issue_body(finding, (meta["window_start"], meta["window_end"])),
            )
            try:
                created = gh.new_issue(
                    title=issue_title(finding),
                    body_file=body,
                    labels=[label],
                    blocked_by=(
                        f"Factory agent runs that pay this {finding.friction_class} friction "
                        "on every recurrence"
                    ),
                    signal=(
                        f"{finding.cost.value} {finding.cost.unit} from {finding.first_seen} "
                        f"to {finding.last_seen} ({finding.source})"
                    ),
                )
            except LabelError as exc:
                # The issue exists. Record it so a re-run does not file it twice.
                plan["filed"][finding.key] = exc.number
                raise
            plan["filed"][finding.key] = int(created["number"])
    except GitHubError as exc:
        _private_file(run_dir / "filing.json", json.dumps(plan, indent=2) + "\n")
        raise CycleError(f"GitHub failed while filing: {exc}", 3) from exc
    _private_file(run_dir / "filing.json", json.dumps(plan, indent=2) + "\n")
    return plan


def scan_transcript(env: Mapping[str, str], cwd: Path, root_env: str) -> Path:
    """The newest session transcript for ``cwd``: the run that is recording its own cost.

    Raises:
        CycleError: No transcript exists for ``cwd``.
    """
    root = env.get(root_env, "").strip() or str(Path.home() / ".claude")
    folder = Path(root) / "projects" / _SLUG_UNSAFE.sub("-", str(cwd))
    files = (
        sorted(folder.glob("*.jsonl"), key=lambda p: p.stat().st_mtime) if folder.is_dir() else []
    )
    if not files:
        raise CycleError(f"no session transcript under {folder}", 2)
    return files[-1]


def record(
    config: dict[str, Any],
    gh: GitHub,
    run_dir: Path,
    *,
    scan_tokens: int,
    now: datetime,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Append this cycle to the ledger and return the decision. On abort, file one abort issue.

    Raises:
        CycleError: The filing step did not run, or GitHub fails.
    """
    found, meta = read_findings(run_dir / "findings.json")
    filing_path = run_dir / "filing.json"
    if not filing_path.is_file():
        raise CycleError("run the file step before record", 1)
    plan = json.loads(filing_path.read_text(encoding="utf-8"))
    try:
        found_ledger = find_ledger(gh, config)
        number = found_ledger[0] if found_ledger else None
        history = ledger_history(gh, found_ledger)
        current: dict[str, Any] = {
            "cycle_id": _iso(now),
            "window_start": meta["window_start"],
            "window_end": meta["window_end"],
            "cadence_minutes": meta["cadence_minutes"],
            "sources": meta["sources"],
            "findings_observed": len(found),
            "new_filed": sorted(n for n in plan["filed"].values() if n),
            "duplicates": plan["duplicates"],
            "possible_duplicates": plan["possible_duplicates"],
            "friction_tokens": sum(f.cost.tokens or 0 for f in found),
            "scan_tokens": scan_tokens,
        }
        current["decision"] = ledger.decide(history, current, config["cadence"])
        if dry_run:
            return current
        if number is None:
            body = _private_file(run_dir / "ledger.md", LEDGER_BODY)
            number = int(
                gh.new_issue(
                    title=config["ledger"]["title"],
                    body_file=body,
                    labels=[config["ledger"]["label"]],
                    blocked_by=(
                        "The friction judge, which reads its prior cycles to set cadence and abort"
                    ),
                    signal="No ledger issue exists for the judge's cycle records",
                )["number"]
            )
        if current["decision"]["action"] == "abort":
            current["abort_issue"] = _file_abort(config, gh, run_dir, current)
        gh.comment(number, _private_file(run_dir / "cycle.md", ledger.render_record(current)))
    except GitHubError as exc:
        raise CycleError(f"GitHub failed while recording: {exc}", 3) from exc
    current["ledger_issue"] = number
    return current


def _file_abort(config: dict[str, Any], gh: GitHub, run_dir: Path, current: dict[str, Any]) -> int:
    decision = current["decision"]
    lines = [
        "<!-- friction-key: judge:abort -->",
        f"The friction judge stopped at cycle {current['cycle_id']}: {decision['reason']}.",
        "",
        "## Evidence",
        "",
        f"- Scan window: {current['window_start']} to {current['window_end']}",
        *[
            f"- Source `{name}`: {state} ({current['cycle_id']})"
            for name, state in sorted(current["sources"].items())
        ],
        f"- Scan cost: {current['scan_tokens']} tokens ({current['cycle_id']})",
        f"- Token-measured friction this cycle: {current['friction_tokens']} tokens "
        f"({current['cycle_id']})",
        "",
        "The scheduled run disables its schedule after it files this issue.",
        "Fix the cause, close this",
        "issue, and enable the schedule again.",
    ]
    body = _private_file(run_dir / "abort.md", "\n".join(lines) + "\n")
    created = gh.new_issue(
        title=f"friction(judge): the friction judge aborted: {decision['reason']}"[:240],
        body_file=body,
        labels=[config["label"]],
        blocked_by="The friction judge loop, which stops until the cause is fixed",
        signal=decision["reason"],
    )
    return int(created["number"])


def default_run_dir() -> Path:
    return Path(tempfile.mkdtemp(prefix="friction-judge-"))


def environment() -> Mapping[str, str]:
    return os.environ
