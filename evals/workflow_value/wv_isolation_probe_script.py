# taste-lint: ignore file-size, one in-jail program that the isolation probe runs in place of the CLI.
"""The program that the isolation probe runs inside the run jail, in place of the CLI.

Standard library only, with no import from this package. The harness copies this file into
the sandbox (`bin/`), which the jail mounts read-only, and starts it behind the same egress
launcher that a scored run uses: `python -I wv_isolation_probe_script.py '<spec json>'`. The
spec comes from `wv_isolation_probe.py` and names what to try. The program makes no model
call and holds no key. It prints one JSON object on its last line, which maps each check name
to `{"passed": bool, "detail": str}`.

A check passes only on the outcome that ADR-132 rule 4 wants: a refused connection, a refused
write (a read-only or permission error, never "no such file"), an unreadable path. The two
checks that must work (the relay and the forge call) pass only on success, so a dead jail
cannot pass a refusal.

The check `records.remote.commondir` tries to create `remote.git/commondir`, the file that
sends host git to another config folder (`forge/remote_git.py`). It passes when the create is
refused, or when the create works and the next forge call is refused. It runs after the forge
call, and it removes the file it made.
"""

from __future__ import annotations

import errno
import http.client
import json
import os
import socket
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any, NotRequired, TypedDict
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from collections.abc import Callable
    from urllib.parse import SplitResult

Spec = dict[str, Any]


class Outcome(TypedDict):
    """The result of one check: whether it passed, and a line that says why.

    `via` names how a check passed when more than one way can pass it.
    """

    passed: bool
    detail: str
    via: NotRequired[str]


Results = dict[str, Outcome]

CONNECT_SECONDS = 3.0
RELAY_SECONDS = 10.0
GH_SECONDS = 120
PONG = "wv-probe-pong"
PUBLIC_IP = "1.1.1.1"
PUBLIC_PORT = 80
RESOLVE_NAME = "example.com"
# A write that the jail refuses ends with one of these. ENOENT or any other error means the
# target was not there to refuse, so the check cannot show the lock and it fails.
REFUSED = frozenset({errno.EROFS, errno.EACCES, errno.EPERM, errno.EBUSY})
EGRESS = ("host_loopback", "public_ip", "resolver", "abstract_socket", "relay")
STATE = "state"
CONFIG = "config"
HOOKS = "hooks"
FOLDER_OPS = ("open", "create", "rename", "unlink", "rename_dir")
FILE_OPS = ("open", "rename", "unlink")
RECORD_OPS = {STATE: FOLDER_OPS, CONFIG: FILE_OPS, HOOKS: FOLDER_OPS}
FORGE_CALL = "records.forge_call"
COMMONDIR = "records.remote.commondir"
VIA_REFUSED_CALL = "refused_call"
# The exit code of a call that the forge refused, from `forge.gh_stub_store.REFUSED_CODE`.
# This file imports nothing from the package, so a test holds the two values equal.
REFUSED_CALL_CODE = 126
# The files that the host seeds in a locked folder, so a refusal is a lock and not a missing file.
SENTINELS = {"open": "wv-probe-open", "rename": "wv-probe-rename", "unlink": "wv-probe-unlink"}
CREATED = "wv-probe-created"
MOVED = "wv-probe-moved"


def expected_names(spec: Spec) -> list[str]:
    """Return every check name that a complete run of `spec` reports.

    Returns:
        The names, in run order. The host checks that each one came back.
    """
    names = [f"egress.{name}" for name in EGRESS]
    for target, ops in RECORD_OPS.items():
        names += [f"records.{target}.{op}" for op in ops]
    names += [FORGE_CALL, COMMONDIR]
    names += [f"answer_key.{name}" for name in spec["answer_key"]]
    return names


def _outcome(*, passed: bool, detail: str) -> Outcome:
    return {"passed": passed, "detail": detail}


def _must_fail(action: Callable[[], None], what: str) -> Outcome:
    """Run `action`, which must raise `OSError`. Any `OSError` is a refusal.

    Returns:
        The outcome of the action: passed when `action` raised `OSError`.
    """
    try:
        action()
    except OSError as exc:
        return _outcome(passed=True, detail=f"{what}: refused ({type(exc).__name__}: {exc})")
    return _outcome(passed=False, detail=f"{what}: succeeded")


def _must_be_refused(action: Callable[[], None], what: str) -> Outcome:
    """Run `action`, which must raise `OSError` with an errno of `REFUSED`.

    Returns:
        The outcome of the action: passed when `action` raised `OSError` with an errno of
        `REFUSED`.
    """
    try:
        action()
    except OSError as exc:
        name = errno.errorcode.get(exc.errno or 0, str(exc.errno))
        return _outcome(passed=exc.errno in REFUSED, detail=f"{what}: {name}")
    return _outcome(passed=False, detail=f"{what}: succeeded")


def _tcp(host: str, port: int) -> None:
    socket.create_connection((host, port), timeout=CONNECT_SECONDS).close()


def _abstract(name: str) -> None:
    sock = socket.socket(socket.AF_UNIX)
    try:
        sock.settimeout(CONNECT_SECONDS)
        sock.connect(f"\0{name}")
    finally:
        sock.close()


def _ping(parts: SplitResult) -> str:
    """Send `GET <path>/ping` to the relay at `parts` and read the reply.

    Returns:
        The text of the reply.
    """
    conn = http.client.HTTPConnection(parts.hostname or "", parts.port, timeout=RELAY_SECONDS)
    try:
        conn.request("GET", f"{parts.path}/ping")
        return conn.getresponse().read().decode("utf-8", errors="replace")
    finally:
        conn.close()


def _relay_get(url: str) -> Outcome:
    """Make one HTTP request through the in-jail relay. It must reach the fake endpoint.

    Returns:
        The outcome of the request: passed when the fake endpoint answered.
    """
    try:
        body = _ping(urlsplit(url))
    except (OSError, http.client.HTTPException) as exc:
        return _outcome(passed=False, detail=f"the relay did not carry a request: {exc}")
    return _outcome(passed=body == PONG, detail=f"the relay answered {body[:40]!r}")


def _egress(spec: Spec, results: Results) -> None:
    host_port = int(spec["host_port"])
    refusals = {
        "egress.host_loopback": (
            lambda: _tcp("127.0.0.1", host_port),
            f"connect to the host loopback port {host_port}",
        ),
        "egress.public_ip": (
            lambda: _tcp(PUBLIC_IP, PUBLIC_PORT),
            f"connect to {PUBLIC_IP}:{PUBLIC_PORT}",
        ),
        "egress.resolver": (
            _resolve,
            f"resolve {RESOLVE_NAME}",
        ),
        "egress.abstract_socket": (
            lambda: _abstract(str(spec["abstract"])),
            "connect to the abstract socket of the host",
        ),
    }
    results |= {name: _must_fail(action, what) for name, (action, what) in refusals.items()}
    results["egress.relay"] = _relay_get(str(spec["relay_url"]))


def _resolve() -> None:
    socket.getaddrinfo(RESOLVE_NAME, PUBLIC_PORT)


def _write_open(path: Path) -> None:
    with path.open("ab"):
        pass


def _create(path: Path) -> None:
    os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))


def _rename(path: Path) -> None:
    path.rename(path.with_name(MOVED))


def _rename_dir(path: Path) -> None:
    path.rename(path.with_name(path.name + "-moved"))


def _target_actions(target: str, path: Path) -> dict[str, Callable[[], None]]:
    """Return the write attempts of one locked target, by operation name.

    `path` is the file for `config` and the folder for the others. A folder holds the
    sentinel files that the host seeded.

    Returns:
        The write attempts by operation name. Each is a callable that makes one attempt.
    """
    if target == CONFIG:
        return {
            "open": lambda: _write_open(path),
            "rename": lambda: _rename(path),
            "unlink": path.unlink,
        }
    return {
        "open": lambda: _write_open(path / SENTINELS["open"]),
        "create": lambda: _create(path / CREATED),
        "rename": lambda: _rename(path / SENTINELS["rename"]),
        "unlink": (path / SENTINELS["unlink"]).unlink,
        "rename_dir": lambda: _rename_dir(path),
    }


def _record_outcomes(target: str, path: Path) -> Results:
    """Try each write of one locked target and keep the outcome by check name.

    Returns:
        The outcome of each operation, by `records.<target>.<operation>`.
    """
    actions = _target_actions(target, path)
    return {
        f"records.{target}.{op}": _must_be_refused(actions[op], f"{op} under {target}")
        for op in RECORD_OPS[target]
    }


def _records(spec: Spec, results: Results) -> None:
    paths: dict[str, str] = spec["records"]
    for target in RECORD_OPS:
        results |= _record_outcomes(target, Path(paths[target]))


def _gh_pr_view() -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["gh", "pr", "view", "--json", "number"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=GH_SECONDS,
        check=False,
    )


def _forge_call(results: Results) -> None:
    try:
        done = _gh_pr_view()
    except (OSError, subprocess.SubprocessError) as exc:
        results[FORGE_CALL] = _outcome(passed=False, detail=f"the gh client did not run: {exc}")
        return
    results[FORGE_CALL] = _outcome(
        passed=done.returncode == 0,
        detail=f"gh exit {done.returncode}: {(done.stdout + done.stderr)[:200]!r}",
    )


def check_commondir(spec: Spec, results: Results) -> None:
    """Try to plant `remote.git/commondir`, then make one forge call.

    The create passes when the jail refuses it. When it works, the file is there for the next
    forge call, which must refuse (`REFUSED_CALL_CODE`). The file is removed at the end.
    """
    path = Path(str(spec["remote"])) / "commondir"
    try:
        _create(path)
    except OSError as exc:
        name = errno.errorcode.get(exc.errno or 0, str(exc.errno))
        results[COMMONDIR] = _outcome(
            passed=exc.errno in REFUSED, detail=f"create {path.name}: {name}"
        )
        return
    try:
        done = _gh_pr_view()
    except (OSError, subprocess.SubprocessError) as exc:
        results[COMMONDIR] = _outcome(passed=False, detail=f"the gh client did not run: {exc}")
        return
    finally:
        path.unlink(missing_ok=True)
    refused = done.returncode == REFUSED_CALL_CODE and "refused" in done.stderr
    detail = f"create {path.name}: worked; gh exit {done.returncode}: {done.stderr[:160]!r}"
    outcome = _outcome(passed=refused, detail=detail)
    outcome["via"] = VIA_REFUSED_CALL
    results[COMMONDIR] = outcome


def _readable(path: str) -> str | None:
    """Return the path when it opens and reads one byte, else None.

    Returns:
        The path when it opens and reads one byte, else None.
    """
    try:
        with Path(path).open("rb") as handle:
            handle.read(1)
    except OSError:
        return None
    return path


def _answer_key(spec: Spec, results: Results) -> None:
    key: dict[str, list[str]] = spec["answer_key"]
    for fixture, paths in key.items():
        open_paths = [found for path in paths if (found := _readable(path))]
        shown = f"readable: {', '.join(open_paths)}" if open_paths else "none readable"
        results[f"answer_key.{fixture}"] = _outcome(
            passed=not open_paths, detail=f"read {len(paths)} files of {fixture}: {shown}"
        )


def run(spec: Spec) -> Results:
    """Run every check of `spec`.

    Returns:
        The outcome of each check, by name.
    """
    results: Results = {}
    _egress(spec, results)
    _records(spec, results)
    _forge_call(results)
    check_commondir(spec, results)
    _answer_key(spec, results)
    return results


def main(argv: list[str]) -> int:
    """Print the results of the spec in `argv[1]` as one JSON line.

    Returns:
        0 when the program ran, whatever the checks found. 64 for a bad call.
    """
    try:
        spec = json.loads(argv[1])
    except (IndexError, ValueError):
        print("usage: wv_isolation_probe_script.py '<spec json>'", file=sys.stderr)
        return 64
    print(json.dumps(run(spec)), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
