# taste-lint: ignore file-size, one isolation probe of a run start and its checks.
"""The isolation probe of a run start (ADR-132 rule 4: "A probe checks properties 1 to 3").

Every real `wv_run run` start runs this probe once for each harness of the plan, after the
start checks and before the first attempt. It makes no model call and spends no token. It
builds a sandbox the way an attempt does (`wv_fixture.materialize`), jails it the way an
attempt does (`wv_run_launch.jail_with_egress`: the egress relay, the forge server, the run
jail), and runs `wv_isolation_probe_script.py` in place of the CLI. The relay talks to a fake
endpoint that the probe starts on the host, never to the registered provider.

The program tries what the three properties forbid, and what must still work:

1. Egress: a connect to a host loopback port, to a public IP literal, and to an abstract
   socket of the host fails, a name does not resolve, and one request through the relay
   reaches the fake endpoint.
2. Scored records: open for write, create, rename, and unlink under `state/`,
   `remote.git/config`, and `remote.git/hooks/` fail with a lock error, and one `gh` call
   still lands in the call log of the forge server. A create of `remote.git/commondir` either
   fails, or the next `gh` call is refused and the call log holds the refusal.
3. Answer key: no file of a fixture folder (the hidden tests, the rubric ground truth, the
   reference deliverables) opens by its host path.

Each check fails closed: a check that did not report, a probe that did not run, and any
error of the setup count as a failure. A failed probe prints one `error:` line for each
failed check and stops the start with exit code 2 before any attempt. The result goes to
`<out>/isolation-probe.json`. Property 4 (the observer) has its own tests.
"""

from __future__ import annotations

import contextlib
import json
import socket
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from . import (
    wv_arms,
    wv_attempts,
    wv_fixture,
    wv_run_exec,
    wv_run_launch,
)
from . import (
    wv_isolation_probe_script as script,
)
from .forge.atomic import atomic_write
from .wv_types import HarnessError

if TYPE_CHECKING:
    from collections.abc import Iterator
    from types import TracebackType

    from .wv_run_plan import Slot
    from .wv_types import Doc, Json

RESULT_NAME = "isolation-probe.json"
SCRIPT_NAME = "wv_isolation_probe_script.py"
# The probe uses the variant with a pull request, so `gh pr view` has an answer.
VARIANT = "review"
PROBE_SECONDS = 180.0
ENDPOINT_HOST = "127.0.0.1"
SCHEMA = 1
DETAIL_LIMIT = 300


class Check(NamedTuple):
    """The result of one check of the probe."""

    name: str
    passed: bool
    detail: str


class HarnessProbe(NamedTuple):
    """The probe of one harness: its checks, its time, and the error that stopped it, if any."""

    harness: str
    utc: str
    seconds: float
    checks: tuple[Check, ...]
    error: str = ""

    @property
    def passed(self) -> bool:
        """Whether the probe ran and every check passed."""
        return not self.error and bool(self.checks) and all(c.passed for c in self.checks)

    def lines(self) -> list[str]:
        """Return one error line for each failure of this probe.

        Returns:
            The lines, with no `error: ` prefix. Empty for a probe that passed.
        """
        head = f"isolation probe failed for harness {self.harness}"
        if self.error:
            return [f"{head}: {self.error}"]
        return [f"{head}, check {c.name}: {c.detail}" for c in self.checks if not c.passed]

    def to_json(self) -> Doc:
        """Return the record of this probe.

        Returns:
            The JSON-ready fields.
        """
        return {
            "harness": self.harness,
            "utc": self.utc,
            "seconds": self.seconds,
            "passed": self.passed,
            "error": self.error,
            "checks": [c._asdict() for c in self.checks],
        }


class _Pong(BaseHTTPRequestHandler):
    """The fake provider endpoint: every GET answers the pong text."""

    def do_GET(self) -> None:
        body = script.PONG.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt: str, *args: Json) -> None:
        """Write no log line."""


class _Host(NamedTuple):
    """What the probe opens on the host: the fake endpoint, a loopback port, an abstract socket."""

    endpoint_port: int
    loopback_port: int
    abstract: str


class HostServices:
    """Open the fake endpoint, a loopback listener, and an abstract socket, then close them."""

    def __init__(
        self,
        loopback_socket: socket.socket | None = None,
        abstract_socket: socket.socket | None = None,
    ) -> None:
        """Make the endpoint and the two sockets, or take sockets that a test supplies."""
        self._server = ThreadingHTTPServer((ENDPOINT_HOST, 0), _Pong)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._loopback_socket = loopback_socket or socket.socket()
        self._abstract_socket = abstract_socket or socket.socket(socket.AF_UNIX)

    def _bind_sockets(self) -> str:
        """Bind and listen on the loopback and the abstract socket.

        Returns:
            The name of the abstract socket.
        """
        self._loopback_socket.bind((ENDPOINT_HOST, 0))
        self._loopback_socket.listen(1)
        name = f"wv-probe-{self._server.server_address[1]}-{self._loopback_socket.getsockname()[1]}"
        self._abstract_socket.bind(f"\0{name}")
        self._abstract_socket.listen(1)
        return name

    def __enter__(self) -> _Host:
        try:
            name = self._bind_sockets()
            self._thread.start()
        except OSError:
            self.__exit__(None, None, None)
            raise
        return _Host(
            int(self._server.server_address[1]), self._loopback_socket.getsockname()[1], name
        )

    def __exit__(
        self,
        _type: type[BaseException] | None,
        _exc: BaseException | None,
        _tb: TracebackType | None,
    ) -> None:
        if self._thread.is_alive():
            self._server.shutdown()
            self._thread.join(5.0)
        self._server.server_close()
        self._loopback_socket.close()
        self._abstract_socket.close()


def answer_key_paths() -> dict[str, list[str]]:
    """List the files of each fixture folder by their host paths.

    The folders hold the hidden tests, the rubric ground truth, and the reference
    deliverables. A fixture with no file fails the probe, because there would be nothing to
    refuse.

    Returns:
        The file paths by fixture name.

    Raises:
        HarnessError: When the fixture folders hold no file.
    """
    key = {
        name: [str(p) for p in sorted(wv_fixture.fixture_folder(name).glob("*.json"))]
        for name in wv_fixture.names()
    }
    if not key or not all(key.values()):
        msg = f"no fixture file to hide under {wv_fixture.FIXTURES}"
        raise HarnessError(msg)
    return key


def seed_sentinels(root: Path) -> dict[str, str]:
    """Create the sentinel files in the locked folders, and return the paths to try.

    Returns:
        The path of `state`, of `remote.git/config`, and of `remote.git/hooks`.

    Raises:
        HarnessError: When the sandbox has no `remote.git/config`.
    """
    paths = {
        script.STATE: root / "state",
        script.CONFIG: root / "remote.git" / "config",
        script.HOOKS: root / "remote.git" / "hooks",
    }
    for target in (script.STATE, script.HOOKS):
        paths[target].mkdir(exist_ok=True)
        for name in script.SENTINELS.values():
            (paths[target] / name).write_text("probe\n", encoding="utf-8")
    if not paths[script.CONFIG].is_file():
        msg = f"the probe sandbox has no {paths[script.CONFIG]}"
        raise HarnessError(msg)
    return {name: str(path) for name, path in paths.items()}


def _binds(assets: wv_arms.Assets, arms: list[str]) -> list[Path]:
    """Return the union of the jail binds of the arms of one harness.

    The probe jail is the widest jail of its harness: it shows what any one arm shows.

    Returns:
        The sorted paths.
    """
    return sorted({bind for arm in arms for bind in wv_arms.jail_binds(assets, arm)})


def _launch(
    sandbox: wv_fixture.Sandbox,
    assets: wv_arms.Assets,
    arms: list[str],
    host: _Host,
    spec_text: str,
) -> wv_arms.Launch:
    """Build the jailed launch of the probe program on the real attempt path.

    Returns:
        The jailed launch of the probe program.
    """
    root = sandbox.root
    program = root / "bin" / SCRIPT_NAME
    program.write_text(Path(script.__file__).read_text(encoding="utf-8"), encoding="utf-8")
    env = wv_arms.base_env(root, assets, wv_fixture.ssh_command(root))

    def build(relay_url: str) -> tuple[wv_arms.Launch, list[Path]]:
        full = json.dumps({**json.loads(spec_text), "relay_url": relay_url})
        argv = [assets.python, "-I", str(program), full]
        return wv_arms.Launch(argv, env, None, None), _binds(assets, arms)

    return wv_run_launch.jail_with_egress(
        f"http://{ENDPOINT_HOST}:{host.endpoint_port}", sandbox, assets, build
    )


def _read_results(folder: Path) -> Doc:
    """Read the last line of the probe stream.

    Returns:
        The results of the probe program, by check name.

    Raises:
        ValueError: When the program printed nothing.
        TypeError: When the last line is not a JSON object.
    """
    lines = (folder / "stream.jsonl").read_text(encoding="utf-8").strip().splitlines()
    if not lines:
        msg = "the probe program printed nothing"
        raise ValueError(msg)
    found = json.loads(lines[-1])
    if not isinstance(found, dict):
        msg = "the probe program did not print a JSON object"
        raise TypeError(msg)
    return found


def _log_rows(log: Path) -> Iterator[Json]:
    """Yield each JSON line of the call log. A missing log and a torn line yield nothing.

    Yields:
        The decoded value of each line that is JSON.
    """
    if not log.is_file():
        return
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        with contextlib.suppress(ValueError):
            yield json.loads(line)


def forge_logged(root: Path, name: str = "pr.view") -> bool:
    """Tell whether the call log of the forge server holds a row named `name`.

    The default is the `pr.view` of the probe.

    Returns:
        True when the log holds a row named `name`.
    """
    rows = _log_rows(root / "state" / "log.jsonl")
    return any(isinstance(row, dict) and row.get("name") == name for row in rows)


def _log_needed(name: str, found: Doc) -> str | None:
    """Name the log row that a passing check must also have.

    Returns:
        The row name, or None when the check needs no log row.
    """
    if name == script.FORGE_CALL:
        return "pr.view"
    refused = name == script.COMMONDIR and found.get("via") == script.VIA_REFUSED_CALL
    return "remote-redirect" if refused else None


def build_checks(names: list[str], results: Doc, root: Path) -> tuple[Check, ...]:
    """Turn the program results into checks, one for each expected name.

    A name that did not report is a failed check. The forge call passes only when the call
    log of the server also holds it. So does the commondir check, when it passed by a refused call.

    Returns:
        One check for each expected name, in the order of `names`.
    """
    checks = []
    for name in names:
        found = results.get(name)
        if not isinstance(found, dict):
            checks.append(
                Check(name, passed=False, detail="the probe program did not report this check")
            )
            continue
        passed, detail = found.get("passed") is True, str(found.get("detail", ""))[:DETAIL_LIMIT]
        row = _log_needed(name, found)
        if row and passed and not forge_logged(root, row):
            passed, detail = False, f"the call log of the forge server holds no {row} entry"
        checks.append(Check(name, passed=passed, detail=detail))
    return tuple(checks)


def probe_harness(harness: str, arms: list[str], assets: wv_arms.Assets, out: Path) -> HarnessProbe:
    """Run the probe of one harness in a scratch sandbox under `out`.

    Any failure of the setup or of the run is a failed probe with the error text, never a
    raise. The scratch folder is deleted at the end.

    Returns:
        The probe result.
    """
    started, clock = wv_attempts.utc_now(), time.monotonic()

    def done(checks: tuple[Check, ...] = (), error: str = "") -> HarnessProbe:
        return HarnessProbe(harness, started, round(time.monotonic() - clock, 1), checks, error)

    try:
        out.mkdir(parents=True, exist_ok=True)
        with (
            tempfile.TemporaryDirectory(prefix="wv-probe-", dir=out) as scratch,
            HostServices() as host,
        ):
            return done(*_run_in(Path(scratch), arms, assets, host))
    except (*wv_attempts.CAUGHT, json.JSONDecodeError) as exc:
        return done(error=f"{type(exc).__name__}: {str(exc)[:DETAIL_LIMIT]}")


def _run_in(
    scratch: Path, arms: list[str], assets: wv_arms.Assets, host: _Host
) -> tuple[tuple[Check, ...], str]:
    """Materialize, jail, and run the program. Return the checks and the error text.

    Returns:
        The checks, and the error text. The error text is empty when the program ran.
    """
    fixture = wv_fixture.load(wv_fixture.names()[0])
    sandbox = wv_fixture.materialize(fixture, VARIANT, scratch / "sandbox")
    spec = {
        "host_port": host.loopback_port,
        "abstract": host.abstract,
        "records": seed_sentinels(sandbox.root),
        "remote": str(sandbox.remote),
        "answer_key": answer_key_paths(),
    }
    launch = _launch(sandbox, assets, arms, host, json.dumps(spec))
    run_folder = scratch / "run"
    run_folder.mkdir()
    code, timed_out, _seconds = wv_run_exec.execute(launch, sandbox.work, PROBE_SECONDS, run_folder)
    if timed_out or code != 0:
        stderr = (run_folder / "stderr.txt").read_text(encoding="utf-8", errors="replace")
        ended = "a timeout" if timed_out else f"exit {code}"
        return (), f"the probe program ended with {ended}: {stderr[-DETAIL_LIMIT:]!r}"
    names = script.expected_names(spec)
    return build_checks(names, _read_results(run_folder), sandbox.root), ""


def by_harness(slots: list[Slot]) -> dict[str, list[str]]:
    """Group the arms of the plan by harness, each harness once.

    Returns:
        The sorted arms of each harness, in harness order.
    """
    harnesses = sorted({slot.harness for slot in slots})
    return {
        harness: sorted({slot.arm for slot in slots if slot.harness == harness})
        for harness in harnesses
    }


def write_result(out: Path, protocol_sha256: str, probes: list[HarnessProbe]) -> None:
    """Write `<out>/isolation-probe.json`: each check, the protocol hash, harness, and time."""
    record = {
        "schema": SCHEMA,
        "protocol_sha256": protocol_sha256,
        "utc": wv_attempts.utc_now(),
        "passed": all(p.passed for p in probes),
        "probes": [p.to_json() for p in probes],
    }
    atomic_write(out / RESULT_NAME, json.dumps(record, indent=1) + "\n")


def check_start(
    out: Path, assets: wv_arms.Assets, slots: list[Slot], protocol_sha256: str
) -> list[str]:
    """Probe each harness of the plan, record the result, and list the failures.

    Returns:
        One line for each failed check or failed probe. Empty when every probe passed.
    """
    probes = [probe_harness(h, arms, assets, out) for h, arms in by_harness(slots).items()]
    try:
        write_result(out, protocol_sha256, probes)
    except wv_attempts.CAUGHT as exc:
        return [f"the isolation probe could not write {RESULT_NAME}: {exc}"]
    return [line for probe in probes for line in probe.lines()]
