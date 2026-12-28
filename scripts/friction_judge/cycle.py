"""The four cycle steps: scan, ingest, file, record. Each reads and writes the run directory."""

from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, NotRequired, TypedDict, Unpack, cast

from scripts.factory import violations_ledger
from scripts.friction_judge import abort, ledger, scorers, settlements, sources
from scripts.friction_judge.filing import FileOptions, Filer, private_file
from scripts.friction_judge.filing_gate import FilingGateError
from scripts.friction_judge.findings import Finding, read_findings, write_findings
from scripts.friction_judge.github_io import REPO_ROOT, GitHub, GitHubError, LabelError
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
LEDGER_MARKER = "<!-- friction-judge-ledger -->"
LEDGER_BODY = (
    f"{LEDGER_MARKER}\n"
    "Machine state for the friction judge (`scripts/friction_judge`). "
    "Each comment records one cycle as JSON: the scan window, the sources it read, "
    "the issues it filed, the scan cost, and the cadence decision. "
    "The judge reads these records to lower its cadence or to abort. "
    "Nobody needs to read this issue.\n"
)
MILESTONE_KEYS = {"milestone_default": "Future", "release_milestone": "v0.7.0"}
_SLUG_UNSAFE = re.compile(r"[^A-Za-z0-9]")
SOURCE_NAMES = ("hub", "actions", "transcripts")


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
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        message = f"cannot read config {path}: {exc}"
        raise CycleError(message, 2) from exc
    # An older config lacks these keys: use the defaults. A blank milestone_default would
    # turn milestone assignment off while filing continued, so a present value must be real.
    keys = cast("dict[str, object]", config)
    for key, default in MILESTONE_KEYS.items():
        value = keys.setdefault(key, default)
        if not isinstance(value, str) or not value.strip():
            message = f"config {path}: {key} must be a non-blank string, got {value!r}"
            raise CycleError(message, 2)
        keys[key] = value.strip()
    _check_dispatcher_ledger(keys.get("dispatcher_ledger"), path)
    return config


def _check_dispatcher_ledger(ledger: object, path: Path) -> None:
    # The key is optional. A partial one would crash the queue report after every other read.
    if ledger is None:
        return
    fields = ledger if isinstance(ledger, dict) else {}
    numbers = [fields.get(key) for key in ("issue", "state_comment")]
    author = fields.get("author")
    if not all(type(n) is int for n in numbers) or not isinstance(author, str) or not author:
        message = (
            f"config {path}: dispatcher_ledger needs the integers issue and state_comment "
            f"and the string author, got {ledger!r}"
        )
        raise CycleError(message, 2)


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


def source_starts(
    config: Config, history: list[CycleRecord], start: datetime, end: datetime
) -> dict[str, datetime]:
    """The window start for each source.

    A source that was unavailable in the latest cycles reads again from the
    start of the first cycle it missed, so an outage leaves no gap. The
    ``max_hours`` window still bounds every read.

    Returns:
        The start time by source name.
    """
    floor = end - timedelta(hours=config["window"]["max_hours"])
    starts: dict[str, datetime] = {}
    for name in SOURCE_NAMES:
        source_start = start
        for past in reversed(history):
            if ledger.source_up(past["sources"].get(name, "")):
                break
            source_start = min(source_start, _parse(past["window_start"]))
        starts[name] = max(source_start, floor)
    return starts


def scan(
    config: Config, gh: GitHub, run_dir: Path, now: datetime, env: Mapping[str, str]
) -> ScanResult:
    """Validate the factory violations ledger, then scan the current window.

    Returns:
        The scan metadata plus the number of findings and samples written.

    Raises:
        CycleError: The cycle ledger cannot be read or the prior cycle aborted.
    """
    violations = violations_ledger.read_entries()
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
    starts = source_starts(config, history, start, end)
    hub_read = sources.read_hub(config, env, starts["hub"], end)
    actions_read = sources.read_actions(config, gh, starts["actions"], end)
    transcripts_read = sources.read_transcripts(config, env, starts["transcripts"], end)
    found = [*hub_read.findings, *actions_read.findings, *transcripts_read.findings]
    samples = _sample(config, transcripts_read.files, found, run_dir, (starts["transcripts"], end))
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
        "violations": violations,
    }
    write_findings(run_dir / "findings.json", found, meta)
    (run_dir / "samples.json").write_text(json.dumps(samples, indent=2) + "\n", encoding="utf-8")
    return {**meta, "findings": len(found), "samples": len(samples)}


def _sample(
    config: Config,
    files: list[Path],
    found: list[Finding],
    run_dir: Path,
    window: tuple[datetime, datetime],
) -> list[SampleRow]:
    # Pick the sessions each scorer judges, spend outliers first, and write them out.
    start, end = window
    spend_ids = {i for f in found if f.key.startswith("hub:spend-anomaly:") for i in f.ids}
    samples: list[SampleRow] = []
    for scorer in config["scorers"]:
        picked = scorers.sample_sessions(
            files, spend_ids, scorer["sampling_rate"], scorer["max_sessions"], iso_z(end)
        )
        samples += scorers.write_samples(
            picked, run_dir, iso_z(start)[:-1], iso_z(end)[:-1], scorer
        )
    return samples


def load_verdicts(path: Path) -> list[Verdict]:
    """Read the verdict list the scorer agents wrote.

    Returns:
        The verdicts, not yet checked against the verdict contract.

    Raises:
        CycleError: The file is unreadable, is not UTF-8 JSON, or does not hold a JSON list.
    """
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        message = f"cannot read verdicts {path}: {exc}"
        raise CycleError(message, 2) from exc
    if isinstance(payload, list) and all(isinstance(v, dict) for v in payload):
        verdicts: list[Verdict] = payload
        return verdicts
    message = "verdicts file must hold a JSON list of objects"
    raise CycleError(message, 2)


def ingest(config: Config, run_dir: Path, verdicts: list[Verdict]) -> IngestResult:
    """Replace prior ingest findings.

    Returns:
        Counts of verdicts and resulting findings.

    Raises:
        CycleError: A scorer verdict is invalid.
    """
    found, meta = read_findings(run_dir / "findings.json")
    rows: list[SampleRow] = json.loads((run_dir / "samples.json").read_text(encoding="utf-8"))
    samples = {row["session_id"]: row for row in rows}
    kept = [f for f in found if not f.source.startswith(("scorer:", settlements.SOURCE))]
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
    count = settlements.write_ingested(run_dir, kept + added, meta)
    return {"verdicts": len(verdicts), "scorer_findings": len(added), "settlement_findings": count}


def file_findings(
    config: Config, gh: GitHub, run_dir: Path, **options: Unpack[FileOptions]
) -> FilingPlan:
    """Dedupe findings against open issues and file the new ones.

    A finding whose key marks an open ``friction`` issue is a duplicate. A
    finding whose search terms hit other open issues is held as a possible
    duplicate until the runner names it in ``duplicates`` or ``file_anyway``.

    Check every body against friction schema v1 before creating issues. On a
    validation failure, ``filing.json`` records an incomplete plan.

    Returns:
        The filing plan, also written to ``filing.json``.

    Raises:
        CycleError: GitHub cannot be read or written.
        FilingGateError: A body breaks friction schema v1. ``main`` exits 1.
        ReviewError: An existing settlement issue needs its evidence or metadata updated.
    """
    filer = Filer(gh, config, run_dir, options)
    filing_path = run_dir / "filing.json"
    try:
        filer.run()
        filer.plan["complete"] = True
    except GitHubError as exc:
        private_file(filing_path, json.dumps(filer.plan, indent=2) + "\n")
        message = f"GitHub failed while filing: {exc}"
        raise CycleError(message, 3) from exc
    except (FilingGateError, settlements.ReviewError):
        private_file(filing_path, json.dumps(filer.plan, indent=2) + "\n")
        raise
    private_file(filing_path, json.dumps(filer.plan, indent=2) + "\n")
    return filer.plan


def scan_transcript(
    env: Mapping[str, str], cwd: Path, root_env: str, since: datetime | None = None
) -> Path | None:
    """This run's session transcript for ``cwd``, when it can be told apart from others.

    A host that keeps no transcripts (for example a container) has none. With
    ``since``, the transcript is the one file written at or after the cycle
    start. When two or more were, another session shares this checkout and
    its usage would be charged to this cycle, so none is returned. The cycle
    then records its scan cost as unmeasured instead of using a wrong one.

    Returns:
        The transcript path, or None.
    """
    root = env.get(root_env, "").strip() or str(Path.home() / ".claude")
    folder = Path(root) / "projects" / _SLUG_UNSAFE.sub("-", str(cwd))
    files = (
        sorted(folder.glob("*.jsonl"), key=lambda p: p.stat().st_mtime) if folder.is_dir() else []
    )
    if since is not None:
        files = [f for f in files if f.stat().st_mtime >= since.timestamp()]
        return files[0] if len(files) == 1 else None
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
    # Create the ledger issue when missing, post the record, then file an abort issue on abort.
    # The record goes first: once the ledger holds the abort, scan stays stopped even when
    # filing the abort issue fails. A retry of record files the missing abort issue.
    number = found_ledger[0] if found_ledger else _create_ledger(config, gh, run_dir)
    gh.comment(number, private_file(run_dir / "cycle.md", ledger.render_record(current)))
    if current["decision"]["action"] == "abort":
        current["abort_issue"] = abort.file_abort(config, gh, run_dir, current, number)
    return number


def _create_ledger(config: Config, gh: GitHub, run_dir: Path) -> int:
    # ledger.json keeps the number of a ledger this run created. A retry labels it, not a new one.
    pending = run_dir / "ledger.json"
    label = config["ledger"]["label"]
    if pending.is_file():
        number = int(json.loads(pending.read_text(encoding="utf-8"))["number"])
        gh.label_owned(number, LEDGER_MARKER, [label])
        return number
    try:
        created = gh.new_issue(
            title=config["ledger"]["title"],
            body_file=private_file(run_dir / "ledger.md", LEDGER_BODY),
            labels=[label],
            blocked_by="The friction judge, which reads its prior cycles to set cadence and abort",
            signal="No ledger issue exists for the judge's cycle records",
        )
    except LabelError as exc:
        private_file(pending, json.dumps({"number": exc.number}) + "\n")
        raise
    private_file(pending, json.dumps({"number": int(created["number"])}) + "\n")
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
    dry_run = bool(options.get("dry_run"))
    found, meta = read_findings(run_dir / "findings.json")
    plan = _checked_plan(run_dir, dry_run=dry_run)
    settlements.require_filed(found, plan, dry_run=dry_run)
    current = _cycle_record(found, meta, plan, options["scan_tokens"], options["now"])
    try:
        return _commit(config, gh, run_dir, current, dry_run=dry_run)
    except GitHubError as exc:
        message = f"GitHub failed while recording: {exc}"
        raise CycleError(message, 3) from exc


def _check_ledger(gh: GitHub, run_dir: Path, found_ledger: tuple[int, str] | None) -> None:
    # Record writes only to the ledger this run scanned against, or to one this run created.
    scanned = read_findings(run_dir / "findings.json")[1].get("ledger_issue")
    pending = run_dir / "ledger.json"
    admitted = scanned
    if admitted is None and pending.is_file():
        admitted = int(json.loads(pending.read_text(encoding="utf-8"))["number"])
    found = found_ledger[0] if found_ledger else None
    # A ledger this run created but could not label is not found by label yet. It must
    # still be open: a closed ledger is never read again, so a record there is lost.
    created_here = (
        scanned is None
        and found is None
        and admitted is not None
        and gh.issue_state(admitted) == "OPEN"
    )
    if found != admitted and not created_here:
        message = (
            f"the open ledger is #{found}, but this run scanned against #{admitted}; "
            "the ledger changed, so start a new run instead of recording this one"
        )
        raise CycleError(message, 1)


def _commit(
    config: Config, gh: GitHub, run_dir: Path, current: CycleRecord, *, dry_run: bool
) -> CycleRecord:
    # Decide the cadence and write the record once per run. A retry returns the committed one.
    found_ledger = find_ledger(gh, config)
    _check_ledger(gh, run_dir, found_ledger)
    history = ledger_history(gh, found_ledger)
    committed = _committed(history, current)
    if found_ledger and committed and not dry_run:
        return abort.finish_committed(config, gh, run_dir, committed, found_ledger[0])
    current["decision"] = ledger.decide(history, current, config["cadence"])
    if not dry_run:
        current["ledger_issue"] = _write_ledger(config, gh, run_dir, current, found_ledger)
    return current


def _checked_plan(run_dir: Path, *, dry_run: bool) -> FilingPlan:
    # The filing plan, when it is complete enough to record.
    filing_path = run_dir / "filing.json"
    if not filing_path.is_file():
        message = "run the file step before record"
        raise CycleError(message, 1)
    plan: FilingPlan = json.loads(filing_path.read_text(encoding="utf-8"))
    if plan.get("dry_run") and not dry_run:
        message = "filing.json comes from a dry run; run the file step without --dry-run first"
        raise CycleError(message, 1)
    if plan.get("unlabeled"):
        numbers = sorted(plan["unlabeled"].values())
        message = f"issues {numbers} have no label; run the file step again"
        raise CycleError(message, 1)
    if not plan.get("complete"):
        message = "the file step did not finish; run it again before record"
        raise CycleError(message, 1)
    return plan


def _committed(history: list[CycleRecord], current: CycleRecord) -> CycleRecord | None:
    # The ledger record of this same run, when an earlier record call posted it.
    window = (current["window_start"], current["window_end"])
    return next(
        (r for r in reversed(history) if (r["window_start"], r["window_end"]) == window), None
    )


def default_run_dir() -> Path:
    return Path(tempfile.mkdtemp(prefix="friction-judge-"))


def environment() -> Mapping[str, str]:
    return os.environ
