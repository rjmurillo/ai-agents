"""The saved log of a failed push holds no credential, and keeps the failed job's name."""

from __future__ import annotations

import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal
from tests.skills.ship.test_ship_push_log import _sections
from tests.skills.ship.test_ship_push_log import redactor as redactor  # autouse here too

VALUE = "hunter2z"

# Lines that the redactor must see together. Each text is one group, whole.
ONE_GROUP = [
    *('token: "a\nb""\n', "token: | #+\n  x\n"),
    *('token: "a\nb\\"\n', "token='\\u00=\n\t',", "token: |  \n  x\n"),
    *("+token:\n  x\n  y\n", "token:\n \n", "token:\n\n\nx\n", "token:\nx\n  "),
    *("a + b", "a+token:\n  x\n", "token:\n+x\n  +y\n", "token:\nx\n y\n", "token:\n\nx\n"),
    *(
        'token: "+a\n+b\nc+"',
        'token: "\na"',
        'token: "a\n\nb"',
        'token: "a\n  "',
        'token: "a\nb"+ c\n',
    ),
    "token: | #\n  x\n",
    *(f"run {name}:\n  x\n" for name in ("key", "secret", "Token", "passwd", "password")),
    *("authorization=\n  x\n", "\\u0070ass:\n  x\n", "\\u00:\n  x\n", "token=\n  x\n"),
    *(f"token: {opener}\n  x\n" for opener in ("[", "{", "(", "'", '"', "Basic", "token")),
    *("token:\nx y\n  a b\n    c d\n\n\n  e\n", "token: >\n  x\n", "token: | # a b\n  x\n"),
    *('token: "aa bb\n  cc\n  dd"', "token: 'aa bb\ncc\ndd'", 'token="a\nb"'),
    *("'token':\n  x\n", "token\t:\n  x\n", "token  :\n  x\n", 'token\\\\":\n  x\n'),
    *("token:\t\n  x\n", "token:  \n  x\n", 'token: \\"\n  x\n', "token: ({\n  x\n"),
    *("token: ( \n  x\n", "token: (\t\n  x\n", "token: (  \n  x\n"),
    *("token: Bearer \n  x\n", "token: Bearer\t\n  x\n", "token: Bearer  \n  x\n"),
    *("token: |+\n  x\n", "token: >2\n  x\n", "token: |2-\n  x\n", "token: |\t# n\n  x\n"),
    *("token:\n \n  x\n", "token:\n\t\n  x\n", "token:\n  \n  x\n"),
    *("token:\n \nx\n", "token:\n\t\nx\n", "token:\n  \nx\n"),
    *("token:\n  x\n\ty\n", "token:\n  x\n \n  y\n", "token:\n  x\n\t\n  y\n"),
    *("    token:\n      x\n  \n      y\n", "token:\n  x", "token:\n  x\n  y"),
    *('token: "a\n b\nc"', 'token: "a\n\tb\nc"', 'token: "a\n  b\nc"', 'token: "a\n\tb"'),
    *('token: "a\nb"x\n', 'token: "a\nb"x', "token: 'a\nb\\' c'\n"),
    'token: "a\n' + "b\n" * 99 + 'c"',
]
# Lines that must stay apart, so that one masked value does not take the next line.
TWO_GROUPS = [
    ("authorizationn:\n", "  x\n"),
    *((f"token{end}\n", "  x\n") for end in ("+:", " +", ":=", ": |>", ": | +")),
    *(('token: "\na"', "; c\n"), ("x\n", "\n")),
    *(("  token:\n    x\n", "  y\n"), ("token:\n  x\n", "+y\n"), ("token:\n  x\n", "+\n")),
    *(("token:\nx\n  \n", " "), ("token:\n  x\n", " "), ("token:\n", "\n"), ("token:\n+\n", "y\n")),
    *(
        (f"{line}\n", "  x\n")
        for line in ("token[:", "tokenn:", "token: + ", "token: (+", "token: ( {")
    ),
    *(
        (f"token: {word}\n", "  x\n")
        for word in ("tokenn", "BearerBasic", "Bearer Basic", "Bearer+")
    ),
    *(("token: +a\n", "b+\n"), ("token: \"'a\n", "b'\n"), ('token: "a\nb"x\n', "\n")),
    *(("check-token\n", "  x\n"), ("token]\n", "  x\n"), ("token: |[\n", "  x\n")),
    *(("\ttoken:\n\t\tx\n", "\ty\n"), ("fou00d:\n", "  x\n"), ("token: x\n", "  y\n")),
    *(('token: "a"\n', '"b"\n'), ("token: 'a'\n", "'b'\n"), ('token: "a\n', 'b c"\n')),
    *(('token: "a\n', "b'c\"\n"), ('token: "a\nb"x\n', 'c"\n'), ('token: "a\nb"', ',c" d\n')),
    *(('token: "a\nb"', f"{end}c\n") for end in " ;}])"),
    ("token = 'x'\n", f"'password':\n  {VALUE}\n"),
]
# Three groups or more: a space, a quote, or 100 lines end the search for the closing quote.
MANY_GROUPS = [
    *(('token: "a\n', "b c\n", 'd"\n'), ('token: "a\n', "b'x\n", 'c"\n')),
    ('token: "a\n', *["b\n"] * 100, 'c"\n'),
]
NAME_FORMS = [
    *(" secret", "a.token: Basic", "a.token: Bearer"),
    *("a", "-", "x" * 39, "GITHUB_TOKEN", ".key", ":secret", "/token", " passwd", " authorization"),
    *("'key", '"key', "a.b key", ".PASSWORD: ", "authorization ", "a.key = ", ".key\t"),
    *("'a.token': '", "x-y.token", "a.passwd", 'a.token":Bearer', "a.token':Bearer"),
    *("a.token=Bearer", 'a.token: Basic "', "a.token: Basic '", "a.token: Basic:"),
    *("a.token: Basic=", "a.token: Basic  ", "a." + "b" * 37 + "token"),
]
VALUE_FORMS = [
    ".b aauthorization",
    *(f"a.b token{x}" for x in ("token", "bbearer", "bbasic", "basicbasic")),
    "''key",
    "x" * 40,
    "a,key",
    "a\\key",
    ".key2",
    "key bearer a",
    "",
    "a." + "b" * 38 + "token",
    "b" * 40,
    "a.b",
    "a  key",
    "\u00e9.token",
]
SECRET_NAMES = [
    *("SOME_API_KEY", "SMTP_PASS", "MYSQL_PWD", "CI_TOKEN", "APP_SECRET", "DB_PASSWD"),
    *("SSH_PASSPHRASE", "BASIC_AUTH", "SESSION_COOKIE", "AWS_CREDENTIAL"),
    *("DB_CONNECTION", "SENTRY_DSN", "AZURE_DEVOPS_EXT_PAT", "PAT", "db_password", "TOKENS"),
]
PLAIN_NAMES = [
    "SUBCLASS",
    "PWDS",
    "BOSS",
    "PASSS",
    "PATH",
    "SOME_COMPAT",
    "PWD",
    "MY_PWD_DIR",
    "BYPASS_ALL",
    "MY_PAT_DIR",
    "HOME",
]
_BEGIN, _END = ("-----" + word + " {0}PRIVATE " + "KEY{1}-----" for word in ("BEGIN", "END"))
KEY_TEXTS = [  # each text holds "|" where the key block starts and ends
    f"|{_BEGIN}x".format("", "") + _END.format("", " BLOCK BLOCK") + "y|",
    *(f"-----|{_BEGIN}-----{_END}|-----".format("", ""), _BEGIN.format("-----", "")),
    _BEGIN.format("", " BLOCK BLOCK"),
    f"|{_BEGIN}|".format("", ""),
    *(f"a\n|{_BEGIN}\nx\n{_END}|\nb".format(kind, "") for kind in ("", "RSA ", "PKCS8 ", "EC ")),
    f"|{_BEGIN}\nx\n{_END}|\nb".format("PGP ", " BLOCK"),
    f"a |{_BEGIN}\nx\n|".format("", ""),
    f"|{_BEGIN}x{_END}||{_BEGIN}y{_END}| z".format("", ""),
]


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
            "check-tokens:\n  E   AssertionError: assert {'token': 'abcdefghijk...\n  ",
            "summary:\n  job lint ok\n  E assert {'token': 'abcd...\n  ",
            f"  token = (\n  {VALUE}\n  ",
        ],
    )
    def test_an_unclosed_value_does_not_take_the_failed_job(self, scripts, tmp_path, opener):
        log = _write(scripts, tmp_path, f"{opener}FAILED-JOB pre-push-tests\nsummary: 1 failed\n")
        verify("FAILED-JOB pre-push-tests\nsummary: 1 failed\n" in log, log)
        verify("hunter2" not in log, log)

    @pytest.mark.parametrize(
        "opener",
        [
            *("password: |", '"password":', "env:\n  password:", "token = (", "api_key = ("),
            *("token = [", "token = {", 'password: "', "password: '", "passwd:", "password: |\n"),
            *("Authorization: Basic", "Authorization: token", "token =\n\n"),
            *('"\\u0070assword":', '"passwor\\u0064" :', '{\\"password\\":'),
        ],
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
            'password: "{0}\na\nb\nc\nd{1}"\n',
            '"Authorization": "Bearer\n  {0}"\n',
            "sent Bearer\n{0}\n",
            '{{"h": "Authorization: Bearer {0}\\\\nnext"}}\n',
            "highs_x_client_secret={0}\n",
            'password: "{0}\nplain\n{1}"\n',
            "-----BEGIN PKCS8 "
            + "PRIVATE KEY-----\n{0}\n{1}\n-----END PKCS8 "
            + "PRIVATE KEY-----\n",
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

    @pytest.mark.parametrize(
        ("start", "run", "end"),
        [
            *((name, " ", "x\n") for name in ("token:", "key=", "secret: {", "auth-token: Bearer")),
            *(("", run, "x\n") for run in ("token:|#", "token:", "token", "A")),
            *((start, "\n", "x\n") for start in ("token:", 'token: "', 'token: "a\n')),
            ("", "token:|#", ""),
            ("token:", "\n", ""),
            ("", " ", "token x\n"),
        ],
    )
    def test_a_long_run_is_masked_in_linear_time(self, scripts, start, run, end):
        """A slow mask holds the push lock and can lose the STOP line."""
        text = f"{start}{run * 19_000}{end}"
        began = time.process_time()
        verify(scripts[0].mask_lines(text, _keep) == text, "the mask changed the text")
        verify(time.process_time() - began < 1, "the line pattern is not linear")

    @pytest.mark.parametrize("run", [" ", "\n", "'", "=", "a", "token"])
    def test_a_long_variable_value_is_judged_in_linear_time(self, scripts, run):
        late = scripts[3].create_mod.remote_mod.LATE_SECRET_RE
        began = time.process_time()
        verify(not late.fullmatch(f"token{run * 20_000}\u00e9"))
        verify(time.process_time() - began < 1, "the name pattern is not linear")

    def test_a_long_dash_run_after_a_key_header_is_read_in_linear_time(self, scripts):
        began = time.process_time()
        text = _BEGIN.format("", "") + "-" * 20_000
        verify_equal(scripts[3].create_mod.remote_mod.PRIVATE_KEY_RE.sub("", text), "")
        verify(time.process_time() - began < 1, "the key pattern is not linear")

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
    @pytest.mark.parametrize(("before", "end"), [("", ""), ("", "a@b.co"), ("a@b.co,", "")])
    def test_a_log_with_many_urls_on_one_line_is_written_in_linear_time(
        self, scripts, tmp_path, url, before, end
    ):
        """The URL cut can remove the sign that stops the redactor's own URL rule."""
        text = before + f'{{"u":"{url}"}},' * 3_000 + end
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
            ("https://a.b~%41:c+d-e@h/r", True, "https://h/r"),
            *((f"https://u{mark}p@h/r", True, "https://***") for mark in "?*/"),
            ("'https://h/p@q'", True, "'https://***'"),
            ('"https://h/p@q"', True, '"https://***"'),
            ("'https://h/p@q''", True, "'https://***'"),
            ("'https://h/p@q\tx", True, "'https://***\tx"),
            *((f"'https://h/p@q'{end} x", True, f"'https://***'{end} x") for end in ",;:}])"),
        ],
    )
    def test_where_a_url_ends(self, scripts, text, for_log, cut):
        strip = scripts[3].create_mod.remote_mod.strip_userinfo
        verify_equal(strip(text, for_log=for_log), cut)

    def test_a_url_password_with_a_quote_and_a_comma_is_masked(self, scripts, tmp_path):
        log = _write(scripts, tmp_path, "clone https://u:hunter2',zzq9@host/r\n")
        verify("hunter2" not in log and "zzq9" not in log and "host/r" in log, log)

    @pytest.mark.parametrize(
        ("name", "line"),
        [
            *(("password", "password=" + VALUE), ("X-API-Key", "X-API-Key: " + VALUE)),
            *(("client secret", "client secret=" + VALUE), ("passwd", '"passwd": "' + VALUE)),
            *(
                ("payments-api", f"payments-api-key={VALUE}"),
                ("OPENAI_API", f"OPENAI_API_KEY={VALUE}"),
            ),
            *(("access_token=", f"access_token={VALUE}"), ("password: ", f"password: {VALUE}")),
            ("sonar.token", f"sonar.token={VALUE}"),
            ("//r.co/:_authToken", f"//r.co/:_authToken={VALUE}"),
            ("private key", f"private key={VALUE}"),
            ("Authorization: Bearer", f"Authorization: Bearer {VALUE}"),
            ("Authorization: Basic ", f"Authorization: Basic {VALUE}"),
            ('"app_token": "', f'"app_token": "Bearer 12|{VALUE}"'),
        ],
    )
    def test_a_value_after_a_name_that_a_variable_holds_is_masked(
        self, scripts, tmp_path, monkeypatch, name, line
    ):
        monkeypatch.setenv("TOKEN_KIND", name)
        log = _write(scripts, tmp_path, f"{line}\nFAILED-JOB ruff\n")
        verify(VALUE not in log and "FAILED-JOB ruff\n" in log, log)

    @pytest.mark.parametrize("value", ["password-zzq9", "zzq9-abc"])
    def test_a_variable_value_is_masked_alone(self, scripts, tmp_path, monkeypatch, value):
        monkeypatch.setenv("DB_PASSWORD", value)
        log = _write(scripts, tmp_path, f"login failed for {value}: ruff\n")
        verify_equal(_sections(log)[1], "login failed for ***: ruff\n\n")

    @pytest.mark.parametrize(
        "value",
        [
            *(
                "zzq1 zzq2 zzq3",
                "zzq1;zzq2;zzq3",
                "zzq1\nzzq2\nzzq3",
                "open zzq1 zzq2 key",
                "zzq1\u00e9\u00e9\u00e9zzq2",
            ),
            "ghp_" + "a" * 36 + "-zzq1",
        ],
    )
    @pytest.mark.parametrize("before", ["password=", "sent ", "Authorization: Basic "])
    def test_no_part_of_a_variable_value_stays(self, scripts, tmp_path, monkeypatch, value, before):
        """The redactor masks a value only to its first space or separator."""
        monkeypatch.setenv("DB_PASSWORD", value)
        log = _write(scripts, tmp_path, f"{before}{value}\nFAILED-JOB ruff\n")
        verify("zzq" not in log and "FAILED-JOB ruff\n" in log, log)

    def test_with_no_credential_variable_the_text_stays(self, scripts, tmp_path, monkeypatch):
        """An empty pattern would match between all characters."""
        monkeypatch.setattr(scripts[3].create_mod.common, "child_env", dict)
        verify_equal(_sections(_write(scripts, tmp_path, "job ruff\n"))[1], "job ruff\n\n")

    def test_short_and_overlapping_variable_values(self, scripts, tmp_path, monkeypatch):
        monkeypatch.setenv("CC_TOKEN", "1")
        monkeypatch.setenv("D_TOKEN", "seven77")
        monkeypatch.setenv("A_TOKEN", "abcdefgh")
        monkeypatch.setenv("B_TOKEN", "abcdefgh-zzq9-tail")
        log = _write(scripts, tmp_path, "a.py:113 seven77 abcdefgh-zzq9-tail\n")
        verify("a.py:113 seven77 " in log and "zzq9" not in log, log)

    def test_a_variable_value_that_holds_an_at_sign_leaves_no_tail(
        self, scripts, tmp_path, monkeypatch
    ):
        monkeypatch.setenv("DB_PASSWORD", "p@zzq0rd-long")
        log = _write(scripts, tmp_path, "postgres://db/x?q=p@zzq0rd-long\n")
        verify("zzq0rd" not in log, log)

    @pytest.mark.parametrize("name", SECRET_NAMES)
    def test_the_value_of_a_credential_variable_is_removed(
        self, scripts, tmp_path, monkeypatch, name
    ):
        value = "0123456789abcdef" * 2  # bare hex: no pattern masks it
        monkeypatch.setenv(name, value)
        monkeypatch.setenv("PWD", "/work/plain-dir")
        monkeypatch.setenv("SOME_COMPAT", "plain-value")
        log = _write(scripts, tmp_path, f"sent {value} ok\nkept plain-value /work/plain-dir\n")
        verify(value not in log, log)
        verify("kept plain-value /work/plain-dir\n" in log, log)

    def test_an_unterminated_key_does_not_take_the_other_stream(self, scripts, tmp_path):
        key = "-----BEGIN " + "PRIVATE KEY-----\nabc\n"
        log = _write(scripts, tmp_path, key, "lefthook: ruff failed\n")
        verify("abc" not in _sections(log)[1], log)
        verify_equal(_sections(log)[2], "lefthook: ruff failed\n\n")


class TestPatterns:
    @pytest.mark.parametrize(
        "groups", [*((text,) for text in ONE_GROUP), *TWO_GROUPS, *MANY_GROUPS]
    )
    def test_which_lines_the_redactor_sees_together(self, scripts, groups):
        seen: list[str] = []

        def see(text: str, *, redact_assignments: bool = True) -> SimpleNamespace:
            if redact_assignments:
                seen.append(text)
            return SimpleNamespace(text=text)

        text = "".join(groups)
        verify_equal(scripts[0].mask_lines(text, see), text)
        verify_equal(tuple(seen), groups)

    @pytest.mark.parametrize(
        ("text", "shown"),
        [("see https://h/x y", False), ("https://h/x", False), ("https://h/x@y", True)],
    )
    def test_the_redactor_sees_a_url_only_with_an_at_sign_after_it(self, scripts, text, shown):
        """It reads on for that sign from each URL, which would take quadratic time."""
        seen: list[str] = []

        def see(text: str, **_options: bool) -> SimpleNamespace:
            seen.append(text)
            return SimpleNamespace(text=text)

        verify_equal(scripts[0].mask_lines(text, see), text)
        verify_equal(["://" in part for part in seen], [shown, shown])

    @pytest.mark.parametrize(
        ("value", "is_name"),
        [*((value, True) for value in NAME_FORMS), *((value, False) for value in VALUE_FORMS)],
    )
    def test_which_variable_values_can_be_a_name(self, scripts, value, is_name):
        late = scripts[3].create_mod.remote_mod.LATE_SECRET_RE
        verify_equal(late.fullmatch(value) is not None, is_name)

    @pytest.mark.parametrize(
        ("name", "is_secret"),
        [*((name, True) for name in SECRET_NAMES), *((name, False) for name in PLAIN_NAMES)],
    )
    def test_which_variables_hold_a_secret(self, scripts, name, is_secret):
        secret_name = scripts[3].create_mod.remote_mod.SECRET_NAME_RE
        verify_equal(secret_name.search(name) is not None, is_secret)

    @pytest.mark.parametrize("marked", KEY_TEXTS)
    def test_where_a_private_key_starts_and_ends(self, scripts, marked):
        private_key = scripts[3].create_mod.remote_mod.PRIVATE_KEY_RE
        text = marked.replace("|", "")
        verify_equal(private_key.sub(lambda block: f"|{block[0]}|", text), marked)
