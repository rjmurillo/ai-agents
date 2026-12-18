"""The four cycle steps: scan, ingest, file, record. Each reads and writes the run directory."""

from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, NotRequired, TypedDict, Unpack

from scripts.friction_judge import ledger, scorers, sources
from scripts.friction_judge.filing import FileOptions, Filer, private_file
from scripts.friction_judge.findings import Finding, read_findings, write_findings
from scripts.friction_judge.github_io import REPO_ROOT, GitHub, GitHubError
from scripts.friction_judge.ledger import find_ledger, ledger_history
from scripts.friction_judge.sources import iso_z

if TYPE_CHECKING:
    from collections.abc import Mapping

    from scripts.friction_judge.schema import (
        Config,
        CycleRecord,
        FilingPlan,
        IngestResult,
        SampleRow,
        ScanMeta,
        ScanResult,
        Verdict,
    )

DEFAULT_CONFIG = REPO_ROOT / ".project-toolkit" / "operations" / "friction-judge" / "config.json"
LEDGER_BODY = (
    "Machine state for the friction judge (`scripts/friction_judge`). "
    "Each comment records one cycle as JSON: the scan window, the sources it read, "
    "the issues it filed, the scan cost, and the cadence decision. "
    "The judge reads these records to lower its cadence or to abort. "
    "Nobody needs to read this issue.\n"
)
_SLUG_UNSAFE = re.compile(r"[^A-Za-z0-9]")


class RecordOptions(TypedDict):
    """The keyword arguments of ``record``."""

    scan_tokens: int | None
    now: datetime
    dry_run: NotRequired[bool]


class CycleError(RuntimeError):
    """A cycle step cannot continue. ``code`` is the exit code."""

    def __init__(self, message: str, code: int) -> None:
        super().__init__(message)
        self.code = code


def load_config(path: Path) -> Config:
    try:
        config: Config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        message = f"cannot read config {path}: {exc}"
        raise CycleError(message, 2) from exc
    return config


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value).astimezone(UTC)


def prepare_run_dir(path: Path) -> Path:
    """Create an owner-only run directory outside the repository.

    Returns:
        The resolved, empty directory.

    Raises:
        CycleError: The directory is inside the repository or holds files.
    """
    resolved = path.resolve()
    if resolved == REPO_ROOT or REPO_ROOT in resolved.parents:
        message = f"run directory {resolved} is inside the repository"
        raise CycleError(message, 2)
    resolved.mkdir(parents=True, exist_ok=True, mode=0o700)
    if any(resolved.iterdir()):
        message = f"run directory {resolved} is not empty"
        raise CycleError(message, 2)
    resolved.chmod(0o700)
    return resolved


def _clamp(value: float | str, low: int, high: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return low
    return min(max(number, low), high)


def _read_ledger(gh: GitHub, config: Config) -> tuple[tuple[int, str] | None, list[CycleRecord]]:
    try:
        found = find_ledger(gh, config)
        return found, ledger_history(gh, found)
    except GitHubError as exc:
        message = f"cannot read the ledger: {exc}"
        raise CycleError(message, 3) from exc


def _scan_window(config: Config, history: list[CycleRecord], end: datetime) -> tuple[datetime, int]:
    # The window start and the cadence for this cycle.
    window = config["window"]
    start = end - timedelta(hours=window["first_cycle_hours"])
    cadence = int(config["cadence"]["initial_minutes"])
    if history:
        last_end = min(_parse(history[-1]["window_end"]), end)
        start = max(last_end, end - timedelta(hours=window["max_hours"]))
        cadence = _clamp(
            history[-1]["decision"]["cadence_minutes"],
            cadence,
            int(config["cadence"]["max_minutes"]),
        )
    return start, cadence


def scan(
    config: Config, gh: GitHub, run_dir: Path, now: datetime, env: Mapping[str, str]
) -> ScanResult:
    """Read every source for the window since the last cycle.

    Writes ``findings.json`` and ``samples.json`` into ``run_dir``.

    Returns:
        The scan metadata plus the number of findings and samples written.

    Raises:
        CycleError: The ledger says the judge aborted, or GitHub cannot read the ledger.
    """
    found_ledger, history = _read_ledger(gh, config)
    if history and history[-1]["decision"]["action"] == "abort":
        reason = history[-1]["decision"]["reason"]
        message = (
            f"the ledger records an abort ({reason}); the judge stays stopped. "
            f"Fix the cause, then close ledger #{found_ledger[0] if found_ledger else '?'} "
            "so the next cycle opens a new ledger"
        )
        raise CycleError(message, 1)
    end = now.astimezone(UTC).replace(microsecond=0)
    start, cadence = _scan_window(config, history, end)
    hub_read = sources.read_hub(config, env, start, end)
    actions_read = sources.read_actions(config, gh, start, end)
    transcripts_read = sources.read_transcripts(config, env, start, end)
    found = [*hub_read.findings, *actions_read.findings, *transcripts_read.findings]

    spend_ids = {i for f in found if f.key.startswith("hub:spend-anomaly:") for i in f.ids}
    samples: list[SampleRow] = []
    for scorer in config["scorers"]:
        picked = scorers.sample_sessions(
            transcripts_read.files,
            spend_ids,
            scorer["sampling_rate"],
            scorer["max_sessions"],
            iso_z(end),
        )
        samples += scorers.write_samples(
            picked, run_dir, iso_z(start)[:-1], iso_z(end)[:-1], scorer
        )

    meta: ScanMeta = {
        "window_start": iso_z(start),
        "window_end": iso_z(end),
        "cadence_minutes": cadence,
        "ledger_issue": found_ledger[0] if found_ledger else None,
        "sources": {
            "hub": hub_read.state,
            "actions": actions_read.state,
            "transcripts": transcripts_read.state,
        },
        "sessions_read": transcripts_read.sessions_read,
    }
    write_findings(run_dir / "findings.json", found, meta)
    (run_dir / "samples.json").write_text(json.dumps(samples, indent=2) + "\n", encoding="utf-8")
    return {**meta, "findings": len(found), "samples": len(samples)}


def load_verdicts(path: Path) -> list[Verdict]:
    """Read the verdict list the scorer agents wrote.

    Returns:
        The verdicts, not yet checked against the verdict contract.

    Raises:
        CycleError: The file does not hold a JSON list.
    """
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, list):
        verdicts: list[Verdict] = payload
        return verdicts
    message = "verdicts file must hold a JSON list"
    raise CycleError(message, 2)


def ingest(config: Config, run_dir: Path, verdicts: list[Verdict]) -> IngestResult:
    """Turn scorer verdicts into findings. Re-running replaces this step's earlier findings.

    Returns:
        The verdict count and the number of scorer findings written.

    Raises:
        CycleError: A verdict breaks the contract, or names a scorer the config lacks.
    """
    found, meta = read_findings(run_dir / "findings.json")
    rows: list[SampleRow] = json.loads((run_dir / "samples.json").read_text(encoding="utf-8"))
    samples = {row["session_id"]: row for row in rows}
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
        message = f"verdicts name unknown scorers: {sorted(unknown)}"
        raise CycleError(message, 1)
    meta["verdicts"] = len(verdicts)
    write_findings(run_dir / "findings.json", kept + added, meta)
    return {"verdicts": len(verdicts), "scorer_findings": len(added)}


def file_findings(
    config: Config, gh: GitHub, run_dir: Path, **options: Unpack[FileOptions]
) -> FilingPlan:
    """Dedupe findings against open issues and file the new ones.

    A finding whose key marks an open ``friction`` issue is a duplicate. A
    finding whose search terms hit other open issues is held as a possible
    duplicate until the runner names it in ``duplicates`` or ``file_anyway``.

    Returns:
        The filing plan, also written to ``filing.json``.

    Raises:
        CycleError: GitHub cannot be read or written.
    """
    filer = Filer(gh, config, run_dir, options)
    filing_path = run_dir / "filing.json"
    try:
        filer.run()
    except GitHubError as exc:
        private_file(filing_path, json.dumps(filer.plan, indent=2) + "\n")
        message = f"GitHub failed while filing: {exc}"
        raise CycleError(message, 3) from exc
    private_file(filing_path, json.dumps(filer.plan, indent=2) + "\n")
    return filer.plan


def scan_transcript(env: Mapping[str, str], cwd: Path, root_env: str) -> Path | None:
    """The newest session transcript for ``cwd``: the run that is recording its own cost.

    A host that keeps no transcripts (for example a container) has none. The
    cycle then records its scan cost as unmeasured instead of failing.

    Returns:
        The path of the most recently changed ``*.jsonl`` file, or None.
    """
    root = env.get(root_env, "").strip() or str(Path.home() / ".claude")
    folder = Path(root) / "projects" / _SLUG_UNSAFE.sub("-", str(cwd))
    files = (
        sorted(folder.glob("*.jsonl"), key=lambda p: p.stat().st_mtime) if folder.is_dir() else []
    )
    return files[-1] if files else None


def _cycle_record(
    found: list[Finding], meta: ScanMeta, plan: FilingPlan, scan_tokens: int | None, now: datetime
) -> CycleRecord:
    return {
        "cycle_id": iso_z(now),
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


def _write_ledger(
    config: Config,
    gh: GitHub,
    run_dir: Path,
    current: CycleRecord,
    found_ledger: tuple[int, str] | None,
) -> int:
    # Create the ledger issue when missing, file an abort issue on abort, and post the record.
    number = found_ledger[0] if found_ledger else _create_ledger(config, gh, run_dir)
    if current["decision"]["action"] == "abort":
        current["abort_issue"] = _file_abort(config, gh, run_dir, current, number)
    gh.comment(number, private_file(run_dir / "cycle.md", ledger.render_record(current)))
    return number


def _tokens_text(tokens: int | None) -> str:
    if tokens is None:
        return "unmeasured (no transcript of this run on the host)"
    return f"{tokens} tokens"


def _create_ledger(config: Config, gh: GitHub, run_dir: Path) -> int:
    body = private_file(run_dir / "ledger.md", LEDGER_BODY)
    created = gh.new_issue(
        title=config["ledger"]["title"],
        body_file=body,
        labels=[config["ledger"]["label"]],
        blocked_by="The friction judge, which reads its prior cycles to set cadence and abort",
        signal="No ledger issue exists for the judge's cycle records",
    )
    return int(created["number"])


def record(
    config: Config, gh: GitHub, run_dir: Path, **options: Unpack[RecordOptions]
) -> CycleRecord:
    """Append this cycle to the ledger and return the decision. On abort, file one abort issue.

    Returns:
        The cycle record with its decision. A dry run does not write to GitHub.

    Raises:
        CycleError: The filing step did not run, or GitHub fails.
    """
    found, meta = read_findings(run_dir / "findings.json")
    filing_path = run_dir / "filing.json"
    if not filing_path.is_file():
        message = "run the file step before record"
        raise CycleError(message, 1)
    plan: FilingPlan = json.loads(filing_path.read_text(encoding="utf-8"))
    current = _cycle_record(found, meta, plan, options["scan_tokens"], options["now"])
    try:
        found_ledger = find_ledger(gh, config)
        history = ledger_history(gh, found_ledger)
        current["decision"] = ledger.decide(history, current, config["cadence"])
        number = (
            None
            if options.get("dry_run")
            else _write_ledger(config, gh, run_dir, current, found_ledger)
        )
    except GitHubError as exc:
        message = f"GitHub failed while recording: {exc}"
        raise CycleError(message, 3) from exc
    if number is not None:
        current["ledger_issue"] = number
    return current


def _file_abort(
    config: Config, gh: GitHub, run_dir: Path, current: CycleRecord, ledger_number: int
) -> int:
    decision = current["decision"]
    cycle_id = current["cycle_id"]
    lines = [
        "<!-- friction-key: judge:abort -->",
        f"The friction judge stopped at cycle {cycle_id}: {decision['reason']}.",
        "",
        "## Evidence",
        "",
        f"- Scan window: {current['window_start']} to {current['window_end']}",
        *[
            f"- Source `{name}`: {state} ({cycle_id})"
            for name, state in sorted(current["sources"].items())
        ],
        f"- Scan cost: {_tokens_text(current['scan_tokens'])} ({cycle_id})",
        (f"- Token-measured friction this cycle: {current['friction_tokens']} tokens ({cycle_id})"),
        "",
        "## Recovery",
        "",
        "The scheduled run disables its schedule after it files this issue.",
        f"`scan` refuses to run while the last record on ledger #{ledger_number} is an abort.",
        f"Fix the cause, close this issue, close ledger #{ledger_number}, and enable the",
        "schedule again. The next cycle opens a new ledger and starts a new history.",
    ]
    body = private_file(run_dir / "abort.md", "\n".join(lines) + "\n")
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
