"""Failed shell calls that are the agent's own doing, or a verdict, not a gap.

``workaround_candidates`` looks for a failure in a process, script, skill, or
tool that a later call got past. Most failed calls in a session are not that.
``is_self_inflicted`` names the kinds that are safe to tell apart by pattern:

- the agent's inline program or scratch script crashed;
- the command failed on a file it had just written (a probe under edit);
- a scratch file the agent meant to write first was missing;
- the target already existed, so a rerun of the agent's own step failed;
- the output is a verdict line (``[FAIL] ...``): the tool worked and said no;
- a safety check denied the command.

``is_workaround_noise`` adds kinds that make a poor workaround lead. A caller that
counts failures across sessions must not use it, because a wrong path that many
sessions hit is a finding there:

- the output holds any other verdict: a test or linter summary, a failed Git
  hook step, a compiler diagnostic;
- the call asked for help text, and a trailing probe set the exit code;
- a file or directory is missing;
- the harness could not run its safety check;
- the harness cut the traceback of an inline program.

``names_a_blocker`` answers the opposite question: which failures say outright
that the environment stood in the way. ``workarounds`` asks it first, so a named
blocker counts even from a check command or an inline program.

The patterns come from local transcripts, read on 2026-11-28 and 2026-12-23, and
from other standard wordings of the same messages. A miss here leaves a noisy lead
in the report; a wrong match drops a real one.

Stdlib only, plus ``command_shape``.
"""

from __future__ import annotations

import posixpath
import re

from scripts.failure_classifier.command_shape import shell_write_targets

SCAN_MAX_CHARS = 20_000
_PROBE_NAME_MIN = 4
SCRATCH_PATH_MARKERS: tuple[str, ...] = ("/scratch/", posixpath.join("/", "tmp", ""))
# Only a file the agent can run is a probe under edit. An output file such as
# build.log is not: its name in an error says where the shell wrote, not who owns it.
_PROBE_SUFFIXES = (".py", ".sh", ".ps1", ".js", ".ts", ".rb", ".pl")

_SCRATCH = "(?:" + "|".join(re.escape(marker) for marker in SCRATCH_PATH_MARKERS) + ")"
# A traceback frame in ``<string>`` or ``<stdin>`` (``python -c``, a heredoc), or
# in a file under a scratch path.
_OWN_CODE_CRASH = re.compile(
    r'File "(?:<(?:string|stdin)>|[^"\n]{0,400}' + _SCRATCH + r'[^"\n]{0,400})", line \d+'
)
_MISSING_SCRATCH_FILE = re.compile(
    r"(?m)^.{0,400}" + _SCRATCH + r".{0,400}(?:No such file or directory|cannot access)"
    r"|^.{0,200}(?:No such file or directory|cannot access).{0,400}" + _SCRATCH
)
_ALREADY_EXISTS = re.compile(r"\balready exists\b")
_VERDICT_LINE = re.compile(r"(?m)^\s*(?:\x1b\[[\d;]*m)?\[FAIL\]")
_SAFETY_DENIAL = "denied this command"


def is_self_inflicted(command: str, error: str) -> bool:
    """True when the failed ``command`` with output ``error`` is not a gap.

    Returns:
        True when the failed ``command`` with output ``error`` is not a gap.
    """
    text = error[:SCAN_MAX_CHARS]
    return bool(
        _OWN_CODE_CRASH.search(text)
        or _MISSING_SCRATCH_FILE.search(text)
        or _ALREADY_EXISTS.search(text)
        or _VERDICT_LINE.search(text)
        or _SAFETY_DENIAL in text
    ) or any(
        len(name) >= _PROBE_NAME_MIN and name.endswith(_PROBE_SUFFIXES) and name in text
        for name in {posixpath.basename(target) for target in shell_write_targets(command)}
    )


_TAIL_MAX_CHARS = 4_000
_ANSI = re.compile(r"\x1b\[[\d;]*m")
# ``Step 1 failed`` and ``stage 2/3 failed`` name one step. ``1 failed`` is a count of tests.
# A Git hook pads its line with many dots. ``Connecting... Failed`` is one step as well.
_FAILED_COUNT = (
    r"(?:(?<![A-Za-z] )|(?<=[Tt]est )|(?<=[Tt]ests ))(?<![#/.-])\b[1-9]\d* failed\b(?! to\b)"
)
# A test runner, linter, compiler, or Git hook that ran and reported a failure.
_VERDICT = re.compile(
    r"(?m)\[FAIL\]|^[ \t]*FAIL\b|^(?:FAILED|ERROR) \S+::|\bFailed![ \t]+- Failed:"
    r"|" + _FAILED_COUNT + r"|\bfailed: tests?\b"
    r"|^FAILED \((?:failures|errors)=|\b\d+ passed\b[^\n]{0,80}\b[1-9]\d* errors?\b"
    r"|^\S{0,3} ?fail [1-9]\d*[ \t]*$|^Found [1-9]\d* errors?\b"
    r"|^[ \t]*(?:E[ \t]+)?AssertionError\b"
    r"|: error [A-Z]{2,6}\d{2,6}: "
    r"|\.{4}[ \t]*Failed[ \t]*$|\bpre-(?:commit|push)\b[^\n]{0,40}\bFAILED\b"
)
_HELP_FLAG = re.compile(r"\s(?:--help|-h)(?![\w-])")
_USAGE_LINE = re.compile(r"(?mi)^[ \t]*usage:")
# A name such as ``gone.py`` is a file, not a program on the PATH.
_NAME_CHAR = r"[^\s'\"`\u2018\u2019/\\:]"
_NOT_A_SCRIPT = r"(?!" + _NAME_CHAR + r"*(?:" + "|".join(map(re.escape, _PROBE_SUFFIXES)) + r")\b)"
# A bare name that the system tried to run. A name with a separator or a drive is a path.
_PROGRAM = _NOT_A_SCRIPT + _NAME_CHAR + "+"
# The other half: a path or a script name.
_WRONG_NAME = (
    r"(?=[^\s'\"`]*(?:[/\\][^\s'\"`]|(?:" + "|".join(map(re.escape, _PROBE_SUFFIXES)) + r")\b))"
    r"[^\s'\"`]+"
)
_SH_PREFIX = r"^(?:/\S*/)?(?:da|ba)?sh: (?:(?:line )?\d+: )?"
_SH_BUILTIN = r"(?:declare|local|shopt|source|typeset|\[\[)"


def _not_found(name: str) -> str:
    # Each way a shell or a runtime says that it could not find the program ``name``.
    return (
        # Bash puts the name first and zsh puts it last.
        r"(?:^|[\s'\"`])" + name + r"['\"`]?: command not found\b(?!: )"
        r"|\bcommand not found: ['\"`]?" + name + r"(?=['\"`\s]|$)"
        r"|" + _SH_PREFIX + r"(?!" + _SH_BUILTIN + r":)" + name + r": not found$"
        r"|\bfailed to spawn: `" + name + r"`"
        r"|\"" + name + r"\\?\": executable file not found in\b"
        r"|\bspawn " + name + r" ENOENT\b"
        # cmd.exe and PowerShell.
        r"|'" + name + r"' is not recognized as (?:an internal|(?:the|a) name of a cmdlet)\b"
    )


# ``env`` shows a shebang whole, such as ``'python3 -u'``. In a CRLF script GNU prints
# ``'python3\r'``, uutils prints ``$'python3\r'``, and BusyBox prints a real CR.
_ENV_PROGRAM = (
    r"(?:/\S*/)?env: (?:can't execute )?\$?['\u2018]?"
    + _PROGRAM
    + r"(?: -[^'\u2019\n]*)?(?:\\r|\r)?['\u2019]?: "
)
# Node names a local file by path. A path inside an installed package is a broken install.
_LOCAL_MODULE = r"(?!(?:[^'\n]*[/\\:])?node_modules[/\\])(?:[./\\]|[a-z]:)"
# ``env: 'node': No such file or directory`` is a missing program, not a missing path.
# A bare name in Python can be either one, so it is not dropped here. Its only dots
# are in a version (``python3.12``), because ``r2.diff`` is a file. ``cannot access`` with
# another reason, such as ``Stale file handle``, is a fault in the system. A header that
# gcc cannot find is often a package that is not installed.
_MISSING_PATH = re.compile(
    r"(?mi)^(?!" + _ENV_PROGRAM + r"|.*No such file or directory: '[\w-]+(?:\.\d+)*'"
    r"|.*\bfatal error: [^\s:]+: No such file)"
    r".*(?:No such file or directory|cannot access (?!.*: (?!Not a directory)\w))"
    r"|\bcannot find (?:module|package) '"
    + _LOCAL_MODULE
    + r"|"
    + _not_found(_WRONG_NAME)
    + r"|"
    # A Bash builtin under sh is a wrong shell.
    + _SH_PREFIX
    + _SH_BUILTIN
    + r": not found$"
)
_CUT_INLINE_TRACEBACK = re.compile(r'File "<(?:string|stdin)>"')
_SAFETY_MARKERS: tuple[str, ...] = (
    _SAFETY_DENIAL,
    "so auto mode cannot determine the safety of",
)


def _scan_text(error: str) -> str:
    # A test summary comes last, so a long output keeps its start and its end.
    if len(error) > SCAN_MAX_CHARS + _TAIL_MAX_CHARS:
        error = f"{error[:SCAN_MAX_CHARS]}\n{error[-_TAIL_MAX_CHARS:]}"
    return _ANSI.sub("", error)


def is_workaround_noise(command: str, error: str) -> bool:
    """True when the failed ``command`` with output ``error`` is a poor workaround lead.

    Returns:
        True for every ``is_self_inflicted`` failure and for the finder-only kinds.
    """
    text = _scan_text(error)
    return is_self_inflicted(command, error) or bool(
        _VERDICT.search(text)
        or _MISSING_PATH.search(text)
        or _CUT_INLINE_TRACEBACK.search(text)
        or any(marker in text for marker in _SAFETY_MARKERS)
        or (_HELP_FLAG.search(command) and _USAGE_LINE.search(text))
    )


# The failure names something outside the call that stood in the way. A wrong
# flag or a refused value is left out: the same text covers the agent's own slip.
_BLOCKER = re.compile(
    r"No module named|ModuleNotFoundError|\bpackages? (?:is|are) missing\b"
    # Some tools give no name.
    r"|(?<!: )\bcommand not found\b(?!: )|\bnot installed\b|\bnot found\. Install\b"
    r"|^" + _ENV_PROGRAM + r"No such file|\bbad interpreter: No such file\b"
    r"|\bcannot find (?:module|package) '(?!" + _LOCAL_MODULE + r")[^'\n]+'"
    r"|"
    + _not_found(_PROGRAM)
    + r"|\b_execute_child\b[\s\S]{0,600}?No such file or directory: '"
    + _PROGRAM
    + r"'"
    # The loader names a library that is not installed. A stopped service leaves no socket.
    r"|\berror while loading shared libraries: |\bLibrary not loaded: "
    r"|(?:^|[\s'\"`])" + _PROGRAM + r": cannot open shared object file\b"
    r"|\bconnect: no such file or directory\b"
    r"|\.lock['\"]?: File exists|\bcould not (?:get|acquire)\b[^\n]{0,40}\block\b"
    r"|\bdatabase is locked\b|\bexecutables? already exist"
    r"|\bpermission denied\b|\bread-only file ?system\b|\boperation not permitted\b"
    r"|\b(?:group|world)-(?:writable|readable)\b|\bno space left\b"
    r"|\bno solution found when resolving\b",
    re.IGNORECASE | re.MULTILINE,
)


def names_a_blocker(error: str) -> bool:
    """True when ``error`` names a missing program, a held lock, or a denied write.

    A verdict or a safety denial that also holds such words is not a blocker.

    Returns:
        True when ``error`` names a missing program, a held lock, or a denied write.
    """
    text = _scan_text(error)
    return (
        _BLOCKER.search(text) is not None
        and _VERDICT.search(text) is None
        and not any(marker in text for marker in _SAFETY_MARKERS)
    )
