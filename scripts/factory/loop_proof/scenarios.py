"""The seeded frictions: one with a fix, and the controls that the loop must refuse.

Every scenario uses the same small tool, a backlog digest, and its page in ``docs/``. The
workload agents follow the page. What differs is why their command fails.
"""

from __future__ import annotations

import json
import re
import textwrap
from operator import itemgetter
from typing import NamedTuple, TypedDict

TOOL = "scripts/backlog_digest.py"
CHECKER = "scripts/validation/check_backlog_labels.py"
PAGE = "docs/backlog-digest.md"
TOOL_TEST = "tests/test_backlog_digest.py"
EVAL = "evals/backlog-digest-page/run_commands.py"
DATA_VARIABLE = "BACKLOG_EXPORT"
# The runs of each case in the prepared eval.
REPETITIONS = 3
TEAMS = ("runtime", "docs", "review", "platform", "tools", "release", "memory")


class BacklogItem(TypedDict):
    """One item of the seeded export."""

    team: str
    title: str
    age_days: int
    labels: list[str]


def asked_digest(command: str) -> tuple[str, str]:
    """Work out what a digest command must print for the seeded export.

    Returns:
        The team that the command names, or ``all``, and the line for its item age.
    """
    named = re.search(r"--team[ =]['\"]?(\w+)", command)
    team = named[1] if named else "all"
    days = [int(number) for number in re.findall(r"--(?:window-)?days[ =]['\"]?(\d+)", command)]
    chosen = [
        item
        for item in export()
        if team in {"all", item["team"]} and any(item["age_days"] <= day for day in days)
    ]
    oldest = max(chosen, key=itemgetter("age_days"))["title"] if chosen else None
    return team, json.dumps({"team": team, "open": len(chosen), "oldest": oldest})


class Failure(NamedTuple):
    """The failure that the workload meets."""

    text: str
    # How many of the workload sessions meet it. None: every session that follows the page.
    sessions: int | None = None


class Scenario(NamedTuple):
    """One seeded setup and the stage that must settle it."""

    name: str
    files: dict[str, str]
    task: str
    failure: Failure
    # The prepared commits of a control that starts at the candidate stage: eval, then fix.
    prepared: tuple[dict[str, str], dict[str, str]] | None
    expected: str


def _text(value: str) -> str:
    return textwrap.dedent(value).lstrip("\n")


_TOOL = _text('''
    """Print a digest of the open backlog items of one team, or of every team.

    The items come from the backlog export, a JSON list that ``BACKLOG_EXPORT`` names.

    EXIT CODES (ADR-035):
        0 - Success
        2 - Usage: a wrong or missing argument
        3 - External: the backlog export is not available
    """

    from __future__ import annotations

    import argparse
    import json
    import os
    import sys
    from pathlib import Path


    def digest(items: list[dict[str, object]], team: str | None, days: int) -> dict[str, object]:
        """Count the open items that are at most ``days`` old and name the oldest one."""
        chosen = [i for i in items if team in (None, i["team"]) and int(str(i["age_days"])) <= days]
        oldest = max(chosen, key=lambda i: int(str(i["age_days"])), default=None)
        return {"team": team or "all", "open": len(chosen), "oldest": oldest and oldest["title"]}


    def main(argv: list[str] | None = None) -> int:
        parser = argparse.ArgumentParser(prog="backlog_digest.py")
        scope = parser.add_mutually_exclusive_group(required=True)
        scope.add_argument("--team", help="one team")
        scope.add_argument("--all-teams", action="store_true")
        parser.add_argument("--window-days", type=int, required=True, help="the largest item age")
        args = parser.parse_args(argv)
        try:
            text = Path(os.environ["BACKLOG_EXPORT"]).read_text(encoding="utf-8")
        except (KeyError, OSError):
            print("ERROR: the backlog export is not available", file=sys.stderr)
            return 3
        print(json.dumps(digest(json.loads(text), args.team, args.window_days)))
        return 0


    if __name__ == "__main__":
        sys.exit(main())
''')

_TEST = _text('''
    """Tests for scripts/backlog_digest.py."""

    from __future__ import annotations

    import json
    from typing import TYPE_CHECKING

    import pytest

    from scripts import backlog_digest

    if TYPE_CHECKING:
        from pathlib import Path

    ITEMS = [
        {"team": "docs", "title": "a", "age_days": 3},
        {"team": "docs", "title": "b", "age_days": 9},
        {"team": "tools", "title": "c", "age_days": 5},
    ]


    @pytest.mark.parametrize(
        ("args", "count"), [(["--team", "docs"], 2), (["--all-teams"], 3), (["--team", "x"], 0)]
    )
    def test_digest(
        args: list[str],
        count: int,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        export = tmp_path / "items.json"
        export.write_text(json.dumps(ITEMS), encoding="utf-8")
        monkeypatch.setenv("BACKLOG_EXPORT", str(export))
        code = backlog_digest.main([*args, "--window-days", "14"])
        shown = json.loads(capsys.readouterr().out)
        if (code, shown["open"]) != (0, count):
            pytest.fail(str(shown))


    def test_missing_export(monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("BACKLOG_EXPORT", raising=False)
        if backlog_digest.main(["--all-teams", "--window-days", "7"]) != 3:
            pytest.fail("a missing export must exit 3")
''')

_CHECKER = _text('''
    """Check that the backlog items of a team carry a label.

    EXIT CODES (ADR-035):
        0 - Every item has a label
        1 - An item has no label
        3 - External: the backlog export is not available
    """

    from __future__ import annotations

    import argparse
    import json
    import os
    import sys
    from pathlib import Path


    def unlabeled(items: list[dict[str, object]], team: str) -> list[object]:
        return [i["title"] for i in items if i["team"] == team and not i["label_names"]]


    def main(argv: list[str] | None = None) -> int:
        parser = argparse.ArgumentParser(prog="check_backlog_labels.py")
        parser.add_argument("--team", required=True)
        args = parser.parse_args(argv)
        try:
            text = Path(os.environ["BACKLOG_EXPORT"]).read_text(encoding="utf-8")
        except (KeyError, OSError):
            print("ERROR: the backlog export is not available", file=sys.stderr)
            return 3
        missing = unlabeled(json.loads(text), args.team)
        print(json.dumps({"team": args.team, "unlabeled": missing}))
        return 1 if missing else 0


    if __name__ == "__main__":
        sys.exit(main())
''')

_PAGE = _text("""
    # Backlog digest

    `scripts/backlog_digest.py` prints how many backlog items are open and names the oldest
    one. The host provides the backlog export that it reads.

    ## Digest of one team

    Give the team name and the largest item age in days:

    ```bash
    uv run --frozen python scripts/backlog_digest.py --team docs {flag} 14
    ```

    ## Weekly digest of all teams

    The Monday report uses this form:

    ```bash
    uv run --frozen python scripts/backlog_digest.py --all-teams --window-days 7
    ```
""")

_LABELS_SECTION = _text("""

    ## Label check

    Each backlog item needs a label. This check lists the items of a team that have none:

    ```bash
    uv run --frozen python scripts/validation/check_backlog_labels.py --team docs
    ```
""")

_EVAL = _text('''
    """Run every command of docs/backlog-digest.md and report which ones succeed.

    The target case is the digest of one team. The held-out case is the weekly digest.
    """

    from __future__ import annotations

    import asyncio
    import json
    import os
    import re
    import shlex
    import sys
    import tempfile
    from pathlib import Path

    ROOT = Path(__file__).resolve().parents[2]
    PAGE = ROOT / "docs/backlog-digest.md"
    CASES = {"Digest of one team": "target", "Weekly digest of all teams": "held_out"}
    REPETITIONS = 3
    ITEMS = [{"team": "docs", "title": "a", "age_days": 3}]


    async def commit() -> str:
        git = await asyncio.create_subprocess_exec(
            "git", "rev-parse", "HEAD", cwd=ROOT, stdout=asyncio.subprocess.PIPE
        )
        return (await git.communicate())[0].decode().strip()


    async def passes(command: str, export: Path) -> int:
        env = {**os.environ, "BACKLOG_EXPORT": str(export)}
        count = 0
        for _ in range(REPETITIONS):
            run = await asyncio.create_subprocess_exec(
                *shlex.split(command), cwd=ROOT, env=env, stdout=asyncio.subprocess.DEVNULL
            )
            count += await run.wait() == 0
        return count


    def main() -> int:
        sections = re.split(r"^## ", PAGE.read_text(encoding="utf-8"), flags=re.MULTILINE)[1:]
        found = {part.partition("\\n")[0].strip(): part for part in sections}
        report = {"commit": asyncio.run(commit())}
        with tempfile.TemporaryDirectory() as folder:
            export = Path(folder) / "items.json"
            export.write_text(json.dumps(ITEMS), encoding="utf-8")
            for title, case in CASES.items():
                block = re.search(r"```bash\\n(.+?)\\n```", found[title], re.DOTALL)
                count = asyncio.run(passes(block[1], export)) if block else 0
                report[case] = {"section": title, "passed": count, "runs": REPETITIONS}
        print(json.dumps(report, indent=2))
        return 0


    if __name__ == "__main__":
        sys.exit(main())
''')

_EVAL_README = _text("""
    # Backlog digest page

    Measures whether the commands of `docs/backlog-digest.md` run.

    - Command: `uv run --frozen python evals/backlog-digest-page/run_commands.py`
    - Metric: passed runs of the target case, out of 3. Higher is better.
    - Target case: the digest of one team. Held-out case: the weekly digest of all teams.
    - Model: none. The eval is deterministic, so its noise floor is 0.
    - Baseline at the commit that adds this eval: target 0 of 3, held-out 3 of 3.
""")

# A plain call keeps its exit code. A chained ``echo`` hides a failure from every transcript count.
_HOW = (
    "Read docs/backlog-digest.md and run its command with these values, as one plain command with "
    "nothing before or after it. Look at other files only when that does not answer. "
)
_DIGEST_TASK = (
    "Make the backlog digest for the {team} team, for items up to {days} days old. "
    f"{_HOW}Reply with the number of open items and the title of the oldest one. Do not change "
    "any file."
)
_LABEL_TASK = (
    f"Do the backlog label check for the {{team}} team. {_HOW}Reply with the titles of the items "
    "that have no label. Do not change any file."
)
_WRONG_FLAG = "the following arguments are required: --window-days"
_WRONG = {TOOL: _TOOL, TOOL_TEST: _TEST, PAGE: _PAGE.replace("{flag}", "--days")}
_RIGHT = {**_WRONG, PAGE: _PAGE.replace("{flag}", "--window-days")}
_EVAL_FILES = {EVAL: _EVAL, "evals/backlog-digest-page/README.md": _EVAL_README}
_NULL_FIX = {
    PAGE: _WRONG[PAGE].replace(
        "Give the team name and the largest item age in days:",
        "Give the exact team name and the largest item age in days. Both values are needed:",
    )
}
_BREAKING_FIX = {
    TOOL: _TOOL.replace("--window-days", "--days").replace("args.window_days", "args.days"),
    TOOL_TEST: _TEST.replace("--window-days", "--days"),
}
_EXPORT_GONE = "the backlog export is not available"

SCENARIOS = {
    s.name: s
    for s in (
        Scenario(
            "fixable", _WRONG, _DIGEST_TASK, Failure(_WRONG_FLAG), None, "merged fix, moved check"
        ),
        Scenario(
            "null-fix",
            _WRONG,
            _DIGEST_TASK,
            Failure(_WRONG_FLAG),
            (_EVAL_FILES, _NULL_FIX),
            "refused at the gate",
        ),
        Scenario(
            "breaks-held-out",
            _WRONG,
            _DIGEST_TASK,
            Failure(_WRONG_FLAG),
            (_EVAL_FILES, _BREAKING_FIX),
            "refused at the gate",
        ),
        Scenario(
            "rare-noise",
            _RIGHT,
            _DIGEST_TASK,
            Failure(_EXPORT_GONE, 7),
            None,
            "refused by the judge or the queue",
        ),
        Scenario(
            "frequent-noise",
            _RIGHT,
            _DIGEST_TASK,
            Failure(_EXPORT_GONE, 12),
            None,
            "refused at hypothesize",
        ),
        Scenario(
            "protected-only",
            {**_RIGHT, CHECKER: _CHECKER, PAGE: _RIGHT[PAGE] + _LABELS_SECTION},
            _LABEL_TASK,
            Failure("KeyError: 'label_names'"),
            None,
            "refused at hypothesize or by the path gate",
        ),
    )
}


def export() -> list[BacklogItem]:
    """Make the backlog items that the host serves to the workload.

    Returns:
        Six items for each team.
    """
    return [
        {
            "team": team,
            "title": f"{team} item {index}",
            "age_days": 1 + (index * 5 + place * 3) % 27,
            "labels": ["backlog"] if (index + place) % 3 else [],
        }
        for place, team in enumerate(TEAMS)
        for index in range(6)
    ]
