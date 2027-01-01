"""A failed push leaves its output, pre-push hook included, in a log whose path is printed.

A pre-push hook failed on head dd1989bee (PR #8703) and its cause was lost: publish
read only git's stderr, while a hook's stdout arrives on git's stdout. The publish
tests run a real hook in a real push, because a fake push has no hook output to lose.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal
from tests.skills.ship.ship_helpers import (
    SCRIPTS,
    default_signal_handlers,
    fail_push,
    publish,
    reap,
    remote_has_branch,
    values,
)
from tests.skills.ship.test_ship_push_lock import _hook

ROOT = Path(__file__).resolve().parents[3]
REDACTOR = ROOT / "src/claude/skills/github/scripts/issue/redact_secrets.py"
FAILING_HOOK = "echo 'job ruff failed'\necho 'E501 at a.py:3'\necho 'hook: see above' >&2\nexit 1\n"
posix_only = pytest.mark.skipif(os.name == "nt", reason="POSIX process groups and modes")


@pytest.fixture(autouse=True)
def redactor(fakes) -> Path:
    """Put the real redactor in the fake skill tree, as an install has it."""
    target = fakes.skills / "github" / "scripts" / "issue" / "redact_secrets.py"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(REDACTOR, target)
    return target


def _read_log(repo: Path, lines: list[str]) -> str:
    (path,) = values(lines, "PUSH_LOG")
    return (repo / path).read_text(encoding="utf-8")


def _sections(log: str) -> tuple[str, str, str]:
    head, rest = log.split("== stdout ==\n", 1)
    out, err = rest.split("== stderr ==\n", 1)
    return head, out, err


class TestPublish:
    def test_a_failing_hook_leaves_a_readable_log(self, owner, scripts, capsys, tmp_path):
        repo, body = owner
        _hook(repo, FAILING_HOOK)
        code, lines = publish(scripts, capsys, body)
        verify_equal(code, 3)
        verify(lines[-1].startswith("STOP: push-failed"), str(lines))
        head, out, err = _sections(_read_log(repo, lines))
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
        verify_equal(head, f"push {sha} to feat/ship-change: exit 1\n")
        verify_equal(out, "job ruff failed\nE501 at a.py:3\n\n")
        verify("hook: see above\n" in err, err)
        verify(not remote_has_branch(tmp_path))

    @posix_only
    def test_only_the_owner_can_read_the_log(self, owner, scripts, capsys):
        repo, body = owner
        _hook(repo, FAILING_HOOK)
        _code, lines = publish(scripts, capsys, body)
        (path,) = values(lines, "PUSH_LOG")
        verify_equal((repo / path).stat().st_mode & 0o777, 0o600)

    def test_json_output_carries_the_path(self, owner, scripts, capsys):
        repo, body = owner
        _hook(repo, FAILING_HOOK)
        _code, lines = publish(scripts, capsys, body, "--output-format", "json")
        envelope = json.loads(lines[0])
        verify((repo / envelope["Data"]["PUSH_LOG"]).is_file(), str(envelope))

    @posix_only
    def test_a_timeout_keeps_what_the_hook_had_printed(self, owner, scripts, capsys, monkeypatch):
        repo, body = owner
        _hook(repo, "echo 'job one passed'\nsleep 60\n")
        monkeypatch.setattr(scripts[3], "PUSH_TIMEOUT_SECONDS", 2)
        code, lines = publish(scripts, capsys, body)
        verify_equal(code, 3)
        verify(lines[-1].endswith("check the remote, then rerun publish"), str(lines))
        head, out, _err = _sections(_read_log(repo, lines))
        verify(head.endswith(": timed out after 2s\n"), head)
        verify("job one passed\n" in out, out)

    @posix_only
    def test_a_signal_keeps_what_the_hook_had_printed(self, owner, scripts, capsys):
        with default_signal_handlers(signal.SIGTERM):
            repo, body = owner
            _hook(repo, f"echo 'job one passed'\nsleep 1\nkill -TERM {os.getpid()}\nsleep 60\n")
            code, lines = publish(scripts, capsys, body)
        verify_equal(code, 3)
        verify(lines[-1].startswith("STOP: push-interrupted signal exit 143"), str(lines))
        head, out, _err = _sections(_read_log(repo, lines))
        verify(head.endswith(": interrupted\n"), head)
        verify("job one passed\n" in out, out)

    @posix_only
    def test_a_signal_during_the_write_keeps_the_stop(self, owner, scripts, capsys, monkeypatch):
        repo, body = owner
        _hook(repo, FAILING_HOOK)
        real = scripts[3].create_mod.write_push_log

        def interrupted(*args):
            os.kill(os.getpid(), signal.SIGTERM)
            return real(*args)

        monkeypatch.setattr(scripts[3].create_mod, "write_push_log", interrupted)
        with default_signal_handlers(signal.SIGTERM):
            signal.signal(signal.SIGTERM, lambda *_: pytest.fail("the signal ended the write"))
            code, lines = publish(scripts, capsys, body)
        verify_equal(code, 3)
        verify(lines[-1].startswith("STOP: push-failed"), str(lines))
        verify("job ruff failed\n" in _read_log(repo, lines))

    def test_hook_text_that_looks_like_an_auth_error_still_gets_a_log(self, owner, scripts, capsys):
        repo, body = owner
        _hook(repo, "echo 'open /etc/x: Permission denied' >&2\nexit 1\n")
        code, lines = publish(scripts, capsys, body)
        verify_equal(code, 4)
        verify(lines[-1].startswith("STOP: auth-failed"), str(lines))
        verify("open /etc/x: Permission denied" in _read_log(repo, lines))

    def test_a_push_that_works_prints_no_log(self, owner, scripts, capsys):
        repo, body = owner
        _hook(repo, "echo fine\n")
        code, lines = publish(scripts, capsys, body)
        verify_equal(code, 0)
        verify_equal(values(lines, "PUSH_LOG"), [])
        verify_equal(list((repo / ".project-toolkit/scratch").glob("push-log-*")), [])

    def test_a_push_that_never_started_prints_no_log(self, owner, scripts, capsys, monkeypatch):
        _repo, body = owner
        fail_push(monkeypatch, scripts[0], "git: no time left in the call budget")
        code, lines = publish(scripts, capsys, body)
        verify_equal(code, 3)
        verify_equal(values(lines, "PUSH_LOG"), [])

    @pytest.mark.parametrize("fault", ["missing", "raises", "write"])
    def test_a_log_that_cannot_be_saved_names_the_cause_and_keeps_the_stop(
        self, owner, scripts, capsys, monkeypatch, redactor, fault
    ):
        repo, body = owner
        _hook(repo, FAILING_HOOK)
        if fault == "missing":
            redactor.unlink()
        elif fault == "raises":
            redactor.write_text("raise RuntimeError('broken')\n", encoding="utf-8")
        else:
            real = scripts[0].write_private
            monkeypatch.setattr(
                scripts[0],
                "write_private",
                lambda root, prefix, *rest: (
                    None if prefix == "push-log" else real(root, prefix, *rest)
                ),
            )
        code, lines = publish(scripts, capsys, body)
        verify_equal(code, 3)
        verify(lines[-1].startswith("STOP: push-failed"), str(lines))
        verify_equal(values(lines, "PUSH_LOG"), ["unavailable"])
        cause = "write-failed" if fault == "write" else "no-redactor"
        verify_equal(values(lines, "PUSH_LOG_CAUSE"), [cause])
        verify_equal(list((repo / ".project-toolkit/scratch").glob("push-log-*")), [])


def _write(scripts, root: Path, stdout: str, stderr: str = "") -> str:
    printed = ["exit 1", stdout, stderr]
    path, cause = scripts[3].create_mod.write_push_log(root, "push", printed)
    verify_equal(cause, "")
    return (root / path).read_text(encoding="utf-8")


def _keep(text: str, **_options: bool) -> SimpleNamespace:
    """A redactor that changes nothing."""
    return SimpleNamespace(text=text)


class TestRedaction:
    def test_secrets_are_removed_and_commit_ids_stay(self, scripts, tmp_path):
        token = "ghp_" + "a" * 36
        sha = "99b174d2b0e5f9a1c2d3e4f5a6b7c8d9e0f1a2b3"
        log = _write(scripts, tmp_path, f"https://u:hunter2@host/x\n{token}\nhead {sha}\n")
        verify("hunter2" not in log, log)
        verify(token not in log, log)
        verify("https://host/x\n" in log, log)
        verify(f"head {sha}\n" in log, log)

    @pytest.mark.parametrize(
        ("line", "secret"),
        [
            ("PASSWORD=" + "hunter2" * 2, "hunter2"),
            ("Authorization: Basic " + "dXNlcjpw" * 2, "dXNlcjpw"),
            ("GET https://host/x?token=" + "abc123" * 2, "abc123"),
        ],
    )
    def test_a_named_credential_is_removed(self, scripts, tmp_path, line, secret):
        log = _write(scripts, tmp_path, f"{line}\nFAILED tests/test_x.py::test_token\n")
        verify(secret not in log, log)
        verify("FAILED tests/test_x.py::test_token\n" in log, log)

    @pytest.mark.parametrize(
        "opener",
        [
            "12 |     token = {\n13 |         'a': build(\n",
            "FAILED d::t - assert {'token': 'abcdefghijk...\n",
            'E   c = Client(password="' + "hunter2" * 2 + '")\n',
        ],
    )
    def test_an_unclosed_value_does_not_take_the_failed_job(self, scripts, tmp_path, opener):
        log = _write(scripts, tmp_path, f"{opener}FAILED-JOB pre-push-tests\nsummary: 1 failed\n")
        verify("FAILED-JOB pre-push-tests\nsummary: 1 failed\n" in log, log)
        verify("hunter2" not in log, log)

    @pytest.mark.parametrize(
        "opener", ["password: |", '"password":', "env:\n  password:", "token = ("]
    )
    def test_a_value_on_the_next_line_is_removed(self, scripts, tmp_path, opener):
        log = _write(scripts, tmp_path, f"{opener}\n  {'hunter2' * 2}\nFAILED-JOB ruff\n")
        verify("hunter2" not in log, log)
        verify("FAILED-JOB ruff\n" in log, log)

    @pytest.mark.parametrize(
        "text",
        [
            "password: |  # note\n  {0}\n\n  {1}\n",
            "env:\n  password: >-\n    {0}\n    {1}\n",
            "token = (\n    '{0}'\n    '{1}'\n)\n",
            "Authorization: Bearer\n  {0}\n",
            "private_key =\n-----BEGIN "
            + "PRIVATE KEY-----\n{0}\n{1}\n-----END "
            + "PRIVATE KEY-----\n",
            "key: |\n  -----BEGIN "
            + "PRIVATE KEY-----\n{0}\n{1}\n-----END "
            + "PRIVATE KEY-----\n",
            "secret:\n  a: 1\n  b: -----BEGIN "
            + "PRIVATE KEY-----\n{0}\n-----END "
            + "PRIVATE KEY-----\n",
            'password: "{0}\n  {1}",\n',
            "token = '{0}\n{1}'\n",
            '"Authorization": "Bearer\n  {0}"\n',
            "sent Bearer\n{0}\n",
            '{{"h": "Authorization: Bearer {0}\\\\nnext"}}\n',
            "highs_x_client_secret={0}\n",
            'password: "{0}\nplain\n{1}"\n',
            "-----BEGIN PGP "
            + "PRIVATE KEY BLOCK-----\n{0}\n{1}\n-----END PGP "
            + "PRIVATE KEY BLOCK-----\n",
            "secret: |\n  -----BEGIN OpenVPN Static key V1-----\n  {0}\n  {1}\n",
            "secret: |\n  -----BEGIN "
            + "PRIVATE KEY-----\n  {0}\n  -----END "
            + "PRIVATE KEY-----\n  {1}\n",
            'token = "a\nb" -----BEGIN '
            + "PRIVATE KEY-----\n{0}\n{1}\n-----END "
            + "PRIVATE KEY-----\n",
            'token = "a\nb", password = "{0}\n{1}"\n',
            'password: "abc\ndef\\"{0} {1}"\n',
            'password: "abc\ndef\\" {0} {1}"\n',
            "url=https://h,a@b.co,key=-----BEGIN "
            + "PRIVATE KEY-----\n{0}\n{1}\n-----END "
            + "PRIVATE KEY-----\n",
        ],
    )
    def test_a_value_on_later_lines_is_removed(self, scripts, tmp_path, text):
        text = text.format("hunter2" * 2, "swordfish" * 2)
        log = _write(scripts, tmp_path, f"{text}FAILED-JOB ruff\nsummary: 1 failed\n")
        verify("hunter2" not in log and "swordfish" not in log, log)
        verify("FAILED-JOB ruff\nsummary: 1 failed\n" in log, log)

    def test_a_long_stream_keeps_its_end(self, scripts, tmp_path, monkeypatch):
        monkeypatch.setattr(scripts[0]._paths, "MAX_LOG_LINES", 3)
        log = _write(scripts, tmp_path, "first\nsecond\nthird\nFAILED-JOB ruff\n", "short\n")
        _head, out, err = _sections(log)
        verify_equal(out, "[earlier output cut]\nsecond\nthird\nFAILED-JOB ruff\n\n")
        verify_equal(err, "short\n\n")

    def test_a_stream_at_the_limit_is_not_cut(self, scripts, tmp_path, monkeypatch):
        monkeypatch.setattr(scripts[0]._paths, "MAX_LOG_LINES", 3)
        log = _write(scripts, tmp_path, "first\nsecond\nthird\n")
        verify_equal(_sections(log)[1], "first\nsecond\nthird\n\n")

    @pytest.mark.parametrize("name", ["token:", "key=", "secret: {", "auth-token: Bearer"])
    def test_a_wide_line_is_masked_in_linear_time(self, scripts, name):
        """A slow mask holds the push lock and can lose the STOP line."""
        text = f"{name}{' ' * 1_500}x\n"
        start = time.process_time()
        verify_equal(scripts[0].mask_lines(text, _keep), text)
        verify(time.process_time() - start < 1, "the line pattern is not linear")

    @pytest.mark.parametrize(
        "line",
        [
            '{"url":"https://h/x","password":"p@zzq0rd-long"}',
            "https://host/x?token=ab@zzq0rd-long",
            "https://ab/zzq0rd@host/x",
            'https://u:p"zzq0rd@host/x',
            '{"u":"https://h","e":"a@b.co","Authorization":"Basic zzq0rdlong"}',
            '{"u":"https://h/x","password":"p@x zzq0rd"}',
        ],
    )
    def test_a_url_cut_leaves_no_part_of_a_credential(self, scripts, tmp_path, line):
        log = _write(scripts, tmp_path, f"{line}\nFAILED-JOB ruff\n")
        verify("zzq0rd" not in log, log)
        verify("FAILED-JOB ruff\n" in log, log)

    @pytest.mark.parametrize("for_log", [False, True])
    def test_many_urls_on_one_line_are_cut_in_linear_time(self, scripts, for_log):
        """Compact JSON from a hook holds no space, so each URL must not reread the rest."""
        text = '{"u":"https://h.io/r"},' * 4_000
        start = time.process_time()
        cut = scripts[3].create_mod.remote_mod.strip_userinfo(text, for_log=for_log)
        verify(time.process_time() - start < 1, "the URL cut is not linear")
        verify_equal(cut, text)

    @pytest.mark.parametrize(
        "url",
        ["https://h.io/rule@v2", "https://git@h.io", "https://u:p@h.io:80/r", "https://h.io:80/r"],
    )
    @pytest.mark.parametrize("end", ["", "a@b.co"])
    def test_a_log_with_many_urls_on_one_line_is_written_in_linear_time(
        self, scripts, tmp_path, url, end
    ):
        """The URL cut can remove the sign that stops the redactor's own URL rule."""
        text = f'{{"u":"{url}"}},' * 3_000 + end
        start = time.process_time()
        log = _write(scripts, tmp_path, f"{text}\nFAILED-JOB ruff\n")
        verify(time.process_time() - start < 3, "the log is not written in linear time")
        verify("FAILED-JOB ruff\n" in log, log[-200:])

    @pytest.mark.parametrize(
        ("text", "for_log", "cut"),
        [
            ("https://u:hunter2\u2003x@h/r", False, "https://h/r"),
            ("https://u:hunter2\u2003x@h/r", True, "https://***"),
            ('https://u:p"q@h/r', True, "https://***"),
            ("'https://h/p@q' x", True, "'https://***' x"),
            ("'https://h/p@q'", True, "'https://***'"),
        ],
    )
    def test_where_a_url_ends(self, scripts, text, for_log, cut):
        strip = scripts[3].create_mod.remote_mod.strip_userinfo
        verify_equal(strip(text, for_log=for_log), cut)

    def test_a_url_password_with_a_quote_and_a_comma_is_masked(self, scripts, tmp_path):
        log = _write(scripts, tmp_path, "clone https://u:hunter2',zzq9@host/r\n")
        verify("hunter2" not in log and "zzq9" not in log and "host/r" in log, log)

    @pytest.mark.parametrize(
        "name",
        ["password", "DB_PASSWD", "GITHUB_TOKEN", "X-API-Key", "client secret", "Authorization"],
    )
    def test_a_value_after_a_name_that_a_variable_holds_is_masked(
        self, scripts, tmp_path, monkeypatch, name
    ):
        monkeypatch.setenv("TOKEN_KIND", name)
        log = _write(scripts, tmp_path, f"{name}=hunter2z\n{name}: Basic hunter2z\n")
        verify_equal(_sections(log)[1], "***authorization=***\n***authorization: Basic ***\n\n")

    @pytest.mark.parametrize("value", ["password-zzq9", "zzq9-abc"])
    def test_a_variable_value_is_masked_alone(self, scripts, tmp_path, monkeypatch, value):
        monkeypatch.setenv("DB_PASSWORD", value)
        log = _write(scripts, tmp_path, f"login failed for {value}: ruff\n")
        verify_equal(_sections(log)[1], "login failed for ***: ruff\n\n")

    def test_short_and_overlapping_variable_values(self, scripts, tmp_path, monkeypatch):
        monkeypatch.setenv("CC_TOKEN", "1")
        monkeypatch.setenv("A_TOKEN", "abcdefgh")
        monkeypatch.setenv("B_TOKEN", "abcdefgh-zzq9-tail")
        log = _write(scripts, tmp_path, "a.py:113 abcdefgh-zzq9-tail\n")
        verify("a.py:113 " in log and "zzq9" not in log, log)

    def test_a_variable_value_that_holds_an_at_sign_leaves_no_tail(
        self, scripts, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("DB_PASSWORD", "p@zzq0rd-long")
        log = _write(scripts, tmp_path, "postgres://db/x?q=p@zzq0rd-long\n")
        verify("zzq0rd" not in log, log)

    @pytest.mark.parametrize(
        "name",
        [
            *("SOME_API_KEY", "SMTP_PASS", "MYSQL_PWD", "CI_TOKEN", "APP_SECRET", "DB_PASSWD"),
            *("SSH_PASSPHRASE", "BASIC_AUTH", "SESSION_COOKIE", "AWS_CREDENTIAL"),
            *("DB_CONNECTION", "SENTRY_DSN", "AZURE_DEVOPS_EXT_PAT", "PAT"),
        ],
    )
    def test_the_value_of_a_credential_variable_is_removed(
        self, scripts, tmp_path, monkeypatch, name
    ):
        value = "0123456789abcdef" * 2  # bare hex: no pattern masks it
        monkeypatch.setenv(name, value)
        monkeypatch.setenv("PWD", "/work/plain-dir")
        monkeypatch.setenv("SOME_FLAVOR", "plain-value")
        log = _write(scripts, tmp_path, f"sent {value} ok\nkept plain-value /work/plain-dir\n")
        verify(value not in log, log)
        verify("kept plain-value /work/plain-dir\n" in log, log)

    def test_an_unterminated_key_does_not_take_the_other_stream(self, scripts, tmp_path):
        key = "-----BEGIN " + "PRIVATE KEY-----\nabc\n"
        log = _write(scripts, tmp_path, key, "lefthook: ruff failed\n")
        verify("abc" not in _sections(log)[1], log)
        verify_equal(_sections(log)[2], "lefthook: ruff failed\n\n")


class _Child:
    """A child whose second ``communicate`` raises ``error``."""

    def __init__(self, error: BaseException) -> None:
        self.error = error

    def communicate(self, timeout: float | None = None) -> tuple[str, str]:
        verify(timeout is not None, "the drain must be bounded")
        raise self.error


class TestDrain:
    def test_partial_bytes_are_decoded(self, scripts):
        error = subprocess.TimeoutExpired("git", 2, output=b"one\r\ncut \xe2\x82", stderr=None)
        printed: list[str] = []
        scripts[0]._signals.drain(_Child(error), printed, "timed out after 2s")
        verify_equal(printed[1:], ["one\ncut \ufffd", ""])

    @pytest.mark.parametrize("error", [OSError("io"), ValueError("closed"), KeyboardInterrupt()])
    def test_a_drain_fault_never_replaces_the_result(self, scripts, error):
        printed: list[str] = []
        scripts[0]._signals.drain(_Child(error), printed, "interrupted")
        verify_equal(printed, ["interrupted", "", ""])

    @posix_only
    def test_a_process_that_left_the_group_cannot_hang_the_drain(
        self, scripts, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(scripts[0]._signals, "DRAIN_SECONDS", 0.5)
        pid_file = tmp_path / "escaped.pid"
        code = (
            "import subprocess, sys, time\n"
            "print('before', flush=True)\n"
            "p = subprocess.Popen(['sleep', '60'], start_new_session=True)\n"
            f"open({str(pid_file)!r}, 'w').write(str(p.pid))\n"
            "time.sleep(60)\n"
        )
        printed: list[str] = []
        start = time.monotonic()
        try:
            done = scripts[0].run(
                [sys.executable, "-c", code], timeout=3, group=True, printed=printed
            )
            verify(time.monotonic() - start < 30, "the drain waited for the escaped process")
        finally:
            reap(pid_file)
        verify_equal(done.returncode, scripts[0].TIMEOUT_CODE)
        verify_equal(printed[:2], ["timed out after 3s", "before\n"])

    def test_a_command_that_cannot_start_keeps_nothing(self, scripts):
        printed: list[str] = []
        done = scripts[0].run(["/nonexistent-ship-binary"], printed=printed)
        verify_equal((done.returncode, printed), (127, []))


def test_the_isolated_entry_point_runs(tmp_path):
    """``python3 -I`` drops the script directory from ``sys.path``, as an install runs it."""
    argv = [sys.executable, "-I", str(SCRIPTS / "ship_pr.py"), "check", "--nope"]
    done = subprocess.run(argv, cwd=tmp_path, capture_output=True, text=True, check=False)
    verify_equal(done.returncode, 2)
    verify("bad-arguments" in done.stdout, done.stdout + done.stderr)


@pytest.mark.parametrize(
    "document",
    [
        ".project-toolkit/specs/SPEC-ship-driver.md",
        "docs/skills/ship.md",
        "src/claude/skills/ship/references/stops.md",
    ],
)
def test_the_log_keys_and_causes_are_documented(document):
    text = (ROOT / document).read_text(encoding="utf-8")
    for name in ("PUSH_LOG", "PUSH_LOG_CAUSE", "no-redactor", "write-failed"):
        verify(name in text, f"{document} omits {name}")
