"""Sample archived Claude Code transcripts and report offline failure signals."""

import argparse
import hashlib
import json
import re
import sys
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

from scripts.failure_classifier.classifier import SHELL_TOOLS, check_command, classify
from scripts.failure_classifier.transcript import events_from_records

_TEST = re.compile(
    r"(?:(?:uv run|python3? -m|npx) )*"
    r"(?:pytest|py\.test|unittest|jest|vitest|mocha|(?:npm|pnpm|yarn) (?:run )?test"
    r"|(?:go|cargo|dotnet) test)(?: |$)"
)


def records(path: Path) -> Iterator[dict[str, object]]:
    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
                if isinstance(record, dict) and isinstance(record.get("type"), str):
                    yield record
                    continue
            except json.JSONDecodeError:
                pass
            raise ValueError(f"invalid transcript record at line {number}")


def score(path: Path) -> dict[str, int]:
    events = events_from_records(records(path))
    if not events:
        raise ValueError("no completed tool calls")
    previous = None
    redundant = 0
    for event in events:
        command = check_command(event.input) if event.tool in SHELL_TOOLS else None
        if event.ok and command and _TEST.match(command) and not re.search(r"[;&|<>$`\n]", command):
            key = (event.tool, command)
            redundant += int(key == previous)
            previous = key
        else:
            previous = None
    return {"redundant_tests": redundant, "failed_retry": classify(events).failed_retry}


def summarize(scores: list[dict[str, int]]) -> dict[str, object]:
    modes = {}
    for mode in scores[0]:
        counts = [row[mode] for row in scores]
        affected = sum(count > 0 for count in counts)
        modes[mode] = {
            "occurrences": sum(counts),
            "affected_runs": affected,
            "run_fraction": affected / len(scores),
        }
    return {"runs": len(scores), "modes": modes}


def report(root: Path, size: int, seed: int) -> dict[str, object]:
    if size < 1:
        raise ValueError("sample size must be positive")
    candidates = []
    for group in root.iterdir():
        if group.is_symlink() or not group.is_dir():
            continue
        for path in group.iterdir():
            if path.suffix == ".jsonl" and not path.is_symlink() and path.is_file():
                name = path.relative_to(root).as_posix()
                identifier = hashlib.sha256(name.encode()).hexdigest()
                rank = hashlib.sha256(f"{seed}:{identifier}".encode()).digest()
                candidates.append((rank, identifier, path))
    if not candidates:
        raise ValueError("expected GROUP/RUN.jsonl under the archive root")

    groups = defaultdict(list)
    runs = []
    for _, identifier, path in sorted(candidates)[:size]:
        try:
            counts = score(path)
        except (ValueError, OSError, RecursionError) as exc:
            raise ValueError(f"cannot score run {identifier}: {exc}") from exc
        groups[path.parent.name].append(counts)
        runs.append({"id": identifier, "group": path.parent.name, "counts": counts})
    return {
        "population": len(candidates),
        "seed": seed,
        "organization": summarize([row for rows in groups.values() for row in rows]),
        "groups": {name: summarize(rows) for name, rows in groups.items()},
        "sample": runs,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="directory containing GROUP/RUN.jsonl")
    parser.add_argument("--size", type=int, default=100)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    try:
        result = report(args.archive, args.size, args.seed)
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
