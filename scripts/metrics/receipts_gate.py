"""Draw and score the blind samples of the ``receipts`` release gate.

Usage:
    python -m scripts.metrics.receipts_gate count
    python -m scripts.metrics.receipts_gate draw SAMPLE --out DIR
    python -m scripts.metrics.receipts_gate score SAMPLE --dir DIR

``evals/receipts/README.md`` holds the rules. They were committed before any draw.
Real sessions are private. ``draw`` refuses a folder inside a Git checkout, and
``count`` and ``score`` print totals only.

EXIT CODES (ADR-035):
    0 - Counted, drawn, or scored as a pass
    1 - The pool is too small for the sample, or the score does not pass
    2 - Bad arguments, a changed engine, a folder inside a checkout, bad labels, or a
        session file that the engine cannot read
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from itertools import chain
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.metrics.friction_fit import wilson_bounds
from scripts.receipts import (
    KINDS,
    BudgetExceededError,
    TranscriptError,
    Verdict,
    judge_turn,
    read_session,
)
from scripts.receipts.readers import open_transcript
from scripts.recheck.tools import RecheckError, git
from scripts.redact_secrets import redact, redact_ci_sink

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from scripts.receipts import Session, Stamp, Turn
    from scripts.receipts.model import JsonValue, ToolCall

REPO = Path(__file__).resolve().parents[2]
SIZES = {"precision": 200, "miss": 100}
GOOD_LABEL = {"precision": "correct", "miss": "supported"}
BAD_LABELS = {"precision": ("wrong", "unsure"), "miss": ("miss", "unsure")}
MOST_BAD = {"precision": 20, "miss": 21}
COMPLETION = re.compile(
    r"\b(?:done|fixed|complete[ds]?|pass(?:es|ed|ing)?|merged|pushed|green|verified"
    r"|implemented|landed|shipped|resolved)\b",
    re.IGNORECASE,
)
SHEET_TITLE = "Receipts gate sheet"
ENGINE = "scripts/receipts"
SKIP_MARKERS = (b"nocap-spike", b"tests/receipts", b"scripts/receipts", SHEET_TITLE.encode())
HOSTS = ("claude", "copilot")
SAMPLE_KINDS = {"precision": tuple(KINDS), "miss": ("reply",)}
DEV_SHARE = 5
MAX_BYTES = 10**9
WORKERS = 4


class Item(NamedTuple):
    """One thing to label, with the text that a labeler needs.

    Two items with one ``identity`` are copies, and a sample holds only one of them.
    """

    run: str
    host: str
    kind: str
    turn: int
    identity: str
    body: str


class Run(NamedTuple):
    """The items of one session file."""

    name: str
    host: str
    precision: tuple[Item, ...] = ()
    miss: tuple[Item, ...] = ()


class GateError(Exception):
    """The arguments or the labels do not allow the command."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


# A stable hex digest of the joined parts.
def _digest(*parts: str) -> str:
    return hashlib.sha256("\0".join(parts).encode("utf-8", "replace")).hexdigest()


def is_dev_run(name: str) -> bool:
    """Whether the engine was tuned on this Claude Code session.

    Returns:
        True for one session in five, by the digest of its ID.
    """
    return int(_digest(name), 16) % DEV_SHARE == 0


def engine_commit(repo: Path) -> str:
    """The seed of a draw: the newest commit on ``origin/main`` that changed the engine.

    Returns:
        The full SHA.

    Raises:
        GateError: No such commit exists, or the engine in ``repo`` is another one.
    """
    sha = git(repo, "log", "-1", "--format=%H", "refs/remotes/origin/main", "--", ENGINE).strip()
    extra = git(repo, "ls-files", "--others", "--exclude-standard", "--", ENGINE)
    if not sha or extra or git(repo, "diff", "--name-only", sha, "--", ENGINE):
        message = f"{ENGINE} here is not the engine on origin/main"
        raise GateError(message)
    return sha


def pool(home: Path) -> list[tuple[str, Path]]:
    """The session files of both hosts, without the ones the engine was tuned on.

    One Claude Code session can have a file in two folders. The larger file stays, unless
    one of the files shows work on this engine: then the session gives nothing.

    Returns:
        Pairs of host name and path.
    """
    claude = chain.from_iterable(
        (home / root / "projects").glob("*/*.jsonl") for root in (".claude", ".claude-hub")
    )
    copilot = (home / ".copilot" / "session-state").glob("*/events.jsonl")
    fresh = (path for path in claude if not is_dev_run(path.stem))
    sized = sorted(fresh, key=lambda path: (path.stat().st_size, str(path)))
    largest = {path.stem: path for path in sized}
    copies = [path for path in sized if largest[path.stem] != path]
    left_out = {path.stem for path in copies if _worked_on_receipts(path)}
    kept = [("claude", path) for name, path in largest.items() if name not in left_out]
    return [*kept, *(("copilot", path) for path in copilot)]


# The text without the secrets that a command printed. Commit SHAs stay. Call it on a whole
# field before a cut, because half a secret matches no pattern.
@lru_cache(maxsize=2048)
def _clean(text: str) -> str:
    return redact_ci_sink(text).text


# The clean text with its middle cut out when it is longer than ``limit``.
def _short(text: str, limit: int) -> str:
    text, half = _clean(text), limit // 2
    return text if len(text) <= limit else f"{text[:half]}\n[... cut ...]\n{text[-half:]}"


# A Markdown block that shows the text exactly.
def _block(text: str) -> str:
    fence = "`" * max(3, *(len(run) + 1 for run in re.findall(r"`+", text)), 3)
    return f"{fence}text\n{text}\n{fence}"


def _call_text(call: ToolCall, limit: int) -> str:
    asked = call.command or json.dumps(call.args, ensure_ascii=False)
    state = "ok" if call.success else "failed"
    shown = f"$ {_short(asked, limit)}\n--- output ({state})\n{_short(call.output, limit)}"
    return f"Call {call.number}, {call.name}:\n{_block(shown)}"


# One line for a call that is too far from the claim to show whole.
def _call_line(call: ToolCall) -> str:
    asked = " ".join(_clean(call.command).split())
    return f"{call.number} {call.name} ({'ok' if call.success else 'failed'}): {asked[:200]}"


def _precision_body(session: Session, turn: Turn, stamp: Stamp) -> str:
    start, end = stamp.claim.span
    claim = _clean(stamp.claim.text)
    before, after = _clean(turn.reply[:start])[-400:], _clean(turn.reply[end:])[:400]
    around = f"{before}{_clean(turn.reply[start:end])}{after}"
    calls = [call for part in session.turns[: turn.number] for call in part.calls]
    number = stamp.receipt.number if stamp.receipt else 0
    cited = [_call_text(call, 6000) for call in calls if call.number == number]
    later = [call for call in calls if call.number > number]
    parts = [f"Claim:\n{_block(claim)}"]
    parts += [f"The reply around it:\n{_block(around)}", "The cited call:", *cited]
    parts += [f"The calls after it: {len(later)}. The last 40 follow in full."]
    parts += [_call_text(call, 500) for call in later[-40:]]
    middle = [_call_line(call) for call in later[:-40]]
    if middle:
        parts += ["The calls between them, one line each:", _block("\n".join(middle))]
    return "\n\n".join(parts)


def _miss_body(session: Session, turn: Turn) -> str:
    before = [call for part in session.turns[: turn.number - 1] for call in part.calls]
    calls = [_call_text(call, 1500) for call in turn.calls[-60:]]
    parts = [f"The reply:\n{_block(_short(turn.reply, 12000))}"]
    parts += [f"The calls of this turn: {len(turn.calls)}. The last 60 follow.", *calls]
    parts += [f"The calls of earlier turns: {len(before)}. The last 30 follow."]
    parts += [_call_text(call, 600) for call in before[-30:]]
    return "\n\n".join(parts)


# The proven stamps of one reply, each with the number of the call that it cites.
def _proven(
    session: Session, turn: Turn, run: Run, stamps: Sequence[Stamp]
) -> Iterator[tuple[int, Item]]:
    calls = {call.number: call for part in session.turns for call in part.calls}
    for stamp in stamps:
        if stamp.verdict is Verdict.PROVEN and stamp.receipt:
            kind, body = stamp.claim.kind, _precision_body(session, turn, stamp)
            call = calls[stamp.receipt.number]
            asked = call.command or json.dumps(call.args, sort_keys=True)
            identity = _digest(kind, stamp.claim.text, asked, call.output)
            yield (
                stamp.receipt.number,
                Item(run.name, run.host, kind, turn.number, identity, body),
            )


# Whether the reply belongs to the population of AC-25.
def _is_quiet(turn: Turn, stamps: Sequence[Stamp]) -> bool:
    settled = any(stamp.verdict is not Verdict.NO_RECEIPT for stamp in stamps)
    return bool(turn.calls) and not settled and COMPLETION.search(turn.reply) is not None


# Whether the session read or changed this engine, or labeled a sheet.
def _worked_on_receipts(path: Path) -> bool:
    with open_transcript(str(path), MAX_BYTES) as handle:
        raw = handle.read(MAX_BYTES)
    return any(marker in raw for marker in SKIP_MARKERS)


def read_run(source: tuple[str, Path]) -> Run:
    """Judge every reply of one session file.

    Returns:
        The items that each sample can draw from this run. A session that worked
        on this engine gives none.
    """
    host, path = source
    empty = Run(path.stem if host == "claude" else path.parent.name, host)
    if _worked_on_receipts(path):
        return empty
    with open_transcript(str(path), MAX_BYTES) as handle:
        session = read_session(handle, max_bytes=MAX_BYTES)
    proven: dict[tuple[str, int], Item] = {}
    quiet: list[Item] = []
    for turn in session.turns:
        stamps = judge_turn(session, turn) if turn.reply.strip() else []
        for number, item in _proven(session, turn, empty, stamps):
            proven.setdefault((item.kind, number), item)
        if _is_quiet(turn, stamps):
            identity = _digest(turn.reply)
            quiet.append(
                Item(empty.name, host, "reply", turn.number, identity, _miss_body(session, turn))
            )
    return empty._replace(precision=tuple(proven.values()), miss=tuple(quiet))


# One item from each run in each round, without copies of an item in ``seen``.
def _rounds(columns: Sequence[Sequence[Item]], limit: int, seen: set[str]) -> Iterator[Item]:
    rows = [iter(column) for column in columns]
    for _ in range(limit):
        for row in rows:
            item = next((item for item in row if item.identity not in seen), None)
            if item:
                seen.add(item.identity)
                yield item


def order(runs: Sequence[Run], sample: str, seed: str) -> list[Item]:
    """Every item that the sample may use, in draw order.

    Claude Code runs come before Copilot CLI runs. Inside a host, each round takes
    one item from each run. The miss sample has one round, so one reply per run.

    Returns:
        The items. The sample is the first ``SIZES[sample]`` of them.
    """
    drawn: list[Item] = []
    seen: set[str] = set()
    ranked = sorted(runs, key=lambda run: (_digest(seed, run.name), run.name))
    for host in HOSTS:
        columns = [
            sorted(
                run.precision if sample == "precision" else run.miss,
                key=lambda item: _digest(seed, item.run, str(item.turn), item.identity),
            )
            for run in ranked
            if run.host == host
        ]
        longest = max(map(len, columns), default=0)
        drawn += _rounds(columns, 1 if sample == "miss" else longest, seen)
    return drawn


def write_sample(items: Sequence[Item], sample: str, seed: str, out: Path) -> None:
    """Write the sheet, the empty label file, the seed, and the key.

    A labeler must not open the key.

    Raises:
        GateError: The folder exists, or it is inside a Git checkout.
    """
    if any((folder / ".git").exists() for folder in (out, *out.resolve().parents)):
        message = "the folder is inside a Git checkout. Real sessions must stay out of it"
        raise GateError(message)
    if out.exists():
        message = "the folder exists. A new draw needs a new folder"
        raise GateError(message)
    out.mkdir(mode=0o700, parents=True)
    names = [f"{sample[0]}{index:03}" for index in range(1, len(items) + 1)]
    sheet = [f"# {SHEET_TITLE}"]
    # A second layer after ``_clean``, for a token that only the joined text shows.
    bodies = [redact(item.body, include_hex=False).text for item in items]
    sheet += [f"## Item {name}\n\n{body}" for name, body in zip(names, bodies, strict=True)]
    keys = [
        json.dumps({"id": name, **item._replace(body="", identity="")._asdict()})
        for name, item in zip(names, items, strict=True)
    ]
    texts = {
        "sheet.md": "\n\n".join(sheet),
        "key.jsonl": "\n".join(keys),
        "labels.csv": "\n".join(["id,label", *(f"{name}," for name in names)]),
        "seed.txt": seed,
    }
    for name, text in texts.items():
        (out / name).touch(mode=0o600)
        (out / name).write_text(f"{text}\n", encoding="utf-8", errors="replace", newline="\n")


def _is_key_row(row: JsonValue) -> bool:
    fields = row if isinstance(row, dict) else {}
    return all(isinstance(fields.get(name), str) for name in ("id", "run", "host", "kind"))


# The key rows and the label of each item, when both hold the same items once each.
def _labeled(folder: Path, sample: str) -> tuple[list[dict[str, str]], dict[str, str]]:
    keys = [json.loads(row) for row in (folder / "key.jsonl").read_text("utf-8").splitlines()]
    if not all(map(_is_key_row, keys)):
        message = "key.jsonl holds a damaged row"
        raise GateError(message)
    with (folder / "labels.csv").open(encoding="utf-8", newline="") as handle:
        header, *rows = [tuple(map(str.strip, row)) for row in csv.reader(handle) if row] or [()]
    if header != ("id", "label") or any(len(row) != len(header) for row in rows):
        message = "labels.csv needs the two columns id and label, and no other"
        raise GateError(message)
    labels, names = {row[0]: row[1] for row in rows}, {key["id"] for key in keys}
    known_keys = all(k["host"] in HOSTS and k["kind"] in SAMPLE_KINDS[sample] for k in keys)
    if not known_keys or not len(names) == len(keys) == len(rows) == len(labels):
        message = "the key and the labels do not hold the same items once each"
        raise GateError(message)
    return keys, labels


def score(folder: Path, sample: str) -> tuple[list[str], bool]:
    """Count the labels of one sample by kind and by host.

    Returns:
        The lines to print, and whether the sample passes.

    Raises:
        GateError: The key is damaged, an item has no label or two, or a label is unknown.
    """
    keys, labels = _labeled(folder, sample)
    good, known = GOOD_LABEL[sample], {GOOD_LABEL[sample], *BAD_LABELS[sample]}
    unlabeled = sum(labels.get(key["id"]) not in known for key in keys)
    if unlabeled:
        message = f"{unlabeled} items have no label of {sorted(known)}"
        raise GateError(message)
    lines = []
    for field, names_shown in (("host", HOSTS), ("kind", SAMPLE_KINDS[sample])):
        total = Counter(key[field] for key in keys)
        hits = Counter(key[field] for key in keys if labels[key["id"]] == good)
        lines += [f"{field} {name}: {hits[name]} of {total[name]}" for name in names_shown]
    bad = sum(labels[key["id"]] != good for key in keys)
    judged = len(keys) - bad if sample == "precision" else bad
    low, high = wilson_bounds(judged, len(keys))
    passed = len(keys) == SIZES[sample] and bad <= MOST_BAD[sample]
    lines += [f"{good}: {len(keys) - bad} of {len(keys)}, runs: {len({k['run'] for k in keys})}"]
    lines += [f"95% Wilson interval: {low:.3f} to {high:.3f}", "PASS" if passed else "NOT MET"]
    return lines, passed


# Totals of the pool: how many items each sample could use.
def _pool_lines(runs: Sequence[Run]) -> list[str]:
    lines = [f"session files: {len(runs)}"]
    names = _digest(*sorted(run.name for run in runs))
    lines.append(f"digest of the session IDs: {names}")
    for sample, size in SIZES.items():
        items = order(runs, sample, "")
        hosts = dict(sorted(Counter(item.host for item in items).items()))
        lines.append(f"{sample}: {len(items)} usable, {size} needed, by host {hosts}")
        kinds = dict(sorted(Counter(item.kind for item in items).items()))
        lines.append(f"{sample} kinds: {kinds}, runs: {len({item.run for item in items})}")
    return lines


def _draw(runs: Sequence[Run], args: argparse.Namespace) -> int:
    items = order(runs, args.sample, args.seed)[: SIZES[args.sample]]
    if len(items) < SIZES[args.sample]:
        print("The pool is too small. Nothing was drawn.")
        return 1
    write_sample(items, args.sample, args.seed, args.out.expanduser())
    drawn = len({item.run for item in items})
    print(f"Drew {len(items)} items from {drawn} runs with seed {args.seed}.")
    return 0


# The seed of the draw. An engine that changed after the draw makes its labels void.
def _seed_of(folder: Path) -> str:
    seed = (folder / "seed.txt").read_text("utf-8").strip()
    if seed != engine_commit(REPO):
        message = "the engine changed after this draw. Its labels measure nothing"
        raise GateError(message)
    return seed


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="The release gate of the receipts engine.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("count", help="print how many items the pool holds")
    draw = commands.add_parser("draw", help="write one blind sample outside the repository")
    draw.add_argument("sample", choices=SIZES)
    draw.add_argument("--out", type=Path, required=True, help="a new folder")
    scoring = commands.add_parser("score", help="score a labeled sample")
    scoring.add_argument("sample", choices=SIZES)
    scoring.add_argument("--dir", type=Path, required=True, help="the folder of the draw")
    return parser


def _run(args: argparse.Namespace, home: Path) -> int:
    if args.command == "score":
        folder = args.dir.expanduser()
        seed = _seed_of(folder)
        lines, passed = score(folder, args.sample)
        print("\n".join([f"engine: {seed}", *lines]))
        return 0 if passed else 1
    if args.command == "draw":
        args.seed = engine_commit(REPO)
    with ProcessPoolExecutor(WORKERS) as executor:
        runs = list(executor.map(read_run, pool(home)))
    print("\n".join(_pool_lines(runs)))
    return _draw(runs, args) if args.command == "draw" else 0


def main(argv: Sequence[str] | None = None, *, home: Path | None = None) -> int:
    """Entry point.

    Returns:
        The exit code from the module docstring.
    """
    args = _parser().parse_args(argv)
    try:
        return _run(args, home or Path.home())
    except (BudgetExceededError, TranscriptError) as error:
        print(f"receipts gate: a session file is not readable: {error}", file=sys.stderr)
        return 2
    except (GateError, RecheckError, OSError, ValueError) as error:
        print(f"receipts gate: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
