"""Fixture files for the violation ledger tests: one module per shape.

Each key is a path inside a temporary checkout and each value is its text.
The test modules cover what the ledger accepts as enforcement and what it
refuses. A manual pytest run matched each collection shape: a module refused
for its tests collects none or skips every one it collects.
"""

from __future__ import annotations

GATE = "tests/test_gate.py"

FILES: dict[str, str] = {
    "rules.md": (
        "# Rules\n\n## Lights-out escalation\n\nLights-out escalation\n---------------------\n"
    ),
    "notes.md": "prose\n",
    "data.yaml": "a: 1\n",
    "check.py": "RULE = 'V001'\n",
    "lefthook.yml": "pre-push:\n  commands:\n    v001:\n      run: python check.py V001\n",
    ".pre-commit-config.yaml": "repos: []  # V001\n",
    ".github/workflows/gate.yml": "name: V001 gate\non: push\n",
    GATE: "RULE = 'V001'\n\n\ndef test_gate():\n    assert RULE\n",
    "tests/factory/test_named.py": "def test_v001_rule():\n    assert True\n",
    "tests/test_fstring.py": "def test_x():\n    assert f'{1} V001'\n",
    "tests/test_class.py": "class TestGate:\n    def test_x(self):\n        assert 'V001'\n",
    "tests/test_untied.py": "def test_x():\n    assert True\n",
    "tests/test_comment.py": "def test_x():\n    pass  # V001\n",
    "tests/test_docstring.py": 'def test_x():\n    """Covers V001."""\n    assert True\n',
    "tests/test_broken.py": "RULE = ('V001'\n",
    "tests/test_prefix.py": "def test_v0010():\n    assert True\n",
    "tests/test_no_underscore.py": "def testgate():\n    assert 'V001'\n",
    "tests/test_no_test.py": "RULE = 'V001'\n",
    "tests/test_bare_class.py": "class TestGate:\n    X = 'V001'\n",
    "tests/test_plain_class.py": "class Gate:\n    def test_x(self):\n        assert 'V001'\n",
    "tests/test_init_class.py": (
        "class TestGate:\n    def __init__(self):\n        pass\n\n    def test_v001(self):\n"
        "        pass\n"
    ),
    "tests/test_dev.py": "def test_x():\n    assert 'DEV001'\n",
    "tests/test_fixture.py": "import pytest\n\n\n@pytest.fixture\ndef test_v001():\n    return 1\n",
    "tests/test_off.py": "__test__ = False\n\n\ndef test_v001():\n    pass\n",
    "tests/test_off_class.py": (
        "class TestGate:\n    __test__ = False\n\n    def test_v001(self):\n        pass\n"
    ),
    "tests/test_fixture_call.py": (
        "import pytest\n\n\n@pytest.fixture(scope='module')\ndef test_v001():\n    return 1\n"
    ),
    "tests/test_off_base.py": (
        "class TestBase:\n    __test__ = False\n\n\nclass TestGate(TestBase):\n"
        "    def test_v001(self):\n        pass\n"
    ),
    "tests/test_off_none.py": "__test__ = None\n\n\ndef test_v001():\n    pass\n",
    "tests/test_off_annotated.py": "__test__: bool = False\n\n\ndef test_v001():\n    pass\n",
    "tests/test_fake_testcase.py": (
        "class BaseTestCase:\n    pass\n\n\nclass Gate(BaseTestCase):\n"
        "    def test_v001(self):\n        pass\n"
    ),
    "tests/test_unittest_no_test.py": (
        "import unittest\n\n\nclass Gate(unittest.TestCase):\n    def check_v001(self):\n"
        "        pass\n"
    ),
    "tests/test_unittest_off.py": (
        "import unittest\n\n\nclass Gate(unittest.TestCase):\n    __test__ = False\n\n"
        "    def test_v001(self):\n        pass\n"
    ),
    "tests/test_unittest_local_base.py": (
        "import unittest\n\n\nclass Base(unittest.TestCase):\n    pass\n\n\n"
        "class Gate(Base):\n    def test_v001(self):\n        pass\n"
    ),
    "tests/test_prose_string.py": (
        'from __future__ import annotations\n\n"""Covers V001."""\n\n\ndef test_x():\n'
        "    assert True\n"
    ),
    "tests/test_skip.py": (
        "import pytest\n\n\n@pytest.mark.skip(reason='later')\ndef test_v001():\n    pass\n"
    ),
    "tests/test_skip_module.py": (
        "import pytest\n\npytestmark = [pytest.mark.skip]\n\n\ndef test_v001():\n    pass\n"
    ),
    "tests/test_skip_class.py": (
        "import pytest\n\n\n@pytest.mark.skip\nclass TestGate:\n    def test_v001(self):\n"
        "        pass\n"
    ),
    "tests/test_skip_single.py": (
        "import pytest\n\npytestmark = pytest.mark.skip\n\n\ndef test_v001():\n    pass\n"
    ),
    "tests/test_skip_annotated.py": (
        "import pytest\n\npytestmark: list = [pytest.mark.skip]\n\n\ndef test_v001():\n    pass\n"
    ),
    "tests/test_skip_class_mark.py": (
        "import pytest\n\n\nclass TestGate:\n    pytestmark = [pytest.mark.skip]\n\n"
        "    def test_v001(self):\n        pass\n"
    ),
    "tests/test_skip_unittest.py": (
        "import unittest\n\n\nclass Gate(unittest.TestCase):\n    @unittest.skip('later')\n"
        "    def test_v001(self):\n        pass\n"
    ),
    "tests/test_init_base.py": (
        "class Base:\n    def __init__(self):\n        pass\n\n\n"
        "class TestGate(Base):\n    def test_v001(self):\n        pass\n"
    ),
    "tests/test_new_base.py": (
        "class Base:\n    def __new__(cls):\n        return super().__new__(cls)\n\n\n"
        "class Middle(Base):\n    pass\n\n\n"
        "class TestGate(Middle):\n    def test_v001(self):\n        pass\n"
    ),
    "tests/test_off_function.py": "def test_v001():\n    pass\n\n\ntest_v001.__test__ = False\n",
    "tests/test_off_method.py": (
        "class TestGate:\n    def test_v001(self):\n        pass\n\n"
        "    test_v001.__test__ = False\n"
    ),
    "tests/test_on_function.py": (
        "def test_v001():\n    pass\n\n\ntest_v001.__test__ = False\ntest_v001.__test__ = True\n"
    ),
    "tests/test_skip_then_clear.py": (
        "import pytest\n\npytestmark = pytest.mark.skip\npytestmark = []\n\n\n"
        "def test_v001():\n    pass\n"
    ),
    "tests/test_skip_carried.py": (
        "import pytest\n\npytestmark = [pytest.mark.skip]\n"
        "pytestmark = [*pytestmark, pytest.mark.slow]\n\n\ndef test_v001():\n    pass\n"
    ),
    "tests/test_off_class_outside.py": (
        "class TestGate:\n    def test_v001(self):\n        pass\n\n\nTestGate.__test__ = False\n"
    ),
    "tests/test_xfail_norun.py": (
        "import pytest\n\n\n@pytest.mark.xfail(run=False, reason='off')\ndef test_v001():\n"
        "    pass\n"
    ),
    "tests/test_xfail.py": (
        "import pytest\n\npytestmark = pytest.mark.xfail\n\n\ndef test_v001():\n    assert False\n"
    ),
    "tests/test_expected_failure.py": (
        "import unittest\n\n\nclass Gate(unittest.TestCase):\n    @unittest.expectedFailure\n"
        "    def test_v001(self):\n        self.fail()\n"
    ),
    "tests/test_skip_base.py": (
        "import pytest\n\n\nclass Base:\n    pytestmark = pytest.mark.skip(reason='off')\n\n\n"
        "class TestGate(Base):\n    def test_v001(self):\n        pass\n"
    ),
    "tests/test_skip_base_decorator.py": (
        "import pytest\n\n\n@pytest.mark.skip\nclass Base:\n    pass\n\n\n"
        "class TestGate(Base):\n    def test_v001(self):\n        pass\n"
    ),
    "tests/test_off_annotated_function.py": (
        "def test_v001():\n    pass\n\n\ntest_v001.__test__: bool = False\n"
    ),
    "tests/test_skip_augmented.py": (
        "import pytest\n\npytestmark = []\npytestmark += [pytest.mark.skip(reason='off')]\n\n\n"
        "def test_v001():\n    pass\n"
    ),
    "tests/test_skip_concat.py": (
        "import pytest\n\npytestmark = [] + [pytest.mark.skip]\n\n\ndef test_v001():\n    pass\n"
    ),
    "tests/test_skip_append.py": (
        "import pytest\n\npytestmark = []\npytestmark.append(pytest.mark.skip)\n\n\n"
        "def test_v001():\n    pass\n"
    ),
    "tests/test_off_annotated_class.py": (
        "class TestGate:\n    def test_v001(self):\n        pass\n\n\n"
        "TestGate.__test__: bool = False\n"
    ),
    "tests/test_off_annotated_method.py": (
        "class TestGate:\n    def test_v001(self):\n        pass\n\n"
        "    test_v001.__test__: bool = False\n"
    ),
    "tests/test_skipif.py": (
        "import sys\n\nimport pytest\n\n\n@pytest.mark.skipif(sys.platform == 'x', reason='y')\n"
        "def test_v001():\n    pass\n"
    ),
    "tests/test_on.py": "__test__ = True\n\n\ndef test_v001():\n    pass\n",
    "tests/test_on_annotated.py": "__test__: bool = True\n\n\ndef test_v001():\n    pass\n",
    "tests/test_on_bare.py": "__test__: bool\n\n\ndef test_v001():\n    pass\n",
    "tests/test_on_bare_class.py": (
        "class TestGate:\n    __test__: bool\n\n    def test_v001(self):\n        pass\n"
    ),
    "tests/test_on_again.py": (
        "class Base:\n    __test__ = False\n\n\nclass TestGate(Base):\n    __test__ = True\n\n"
        "    def test_v001(self):\n        pass\n"
    ),
    "tests/test_unittest.py": (
        "import unittest\n\n\nclass Gate(unittest.TestCase):\n    def test_v001(self):\n"
        "        pass\n"
    ),
    "tests/test_new_class.py": (
        "class TestGate:\n    def __new__(cls):\n        pass\n\n    def test_v001(self):\n"
        "        pass\n"
    ),
    "tests/test_.py": "def test_x():\n    assert 'V001'\n",
    "tests/test_gate.ps1": "$id = 'V001'\n",
    "tests/helper.py": "RULE = 'V001'\n",
}

# Enforcement modules the ledger accepts, then the ones it refuses.
ACCEPTED = (
    GATE,
    "tests/factory/test_named.py",
    "tests/test_fstring.py",
    "tests/test_class.py",
    "tests/test_.py",
    "tests/test_unittest.py",
    "tests/test_unittest_local_base.py",
    "tests/test_on.py",
    "tests/test_on_annotated.py",
    "tests/test_on_again.py",
    "tests/test_on_bare.py",
    "tests/test_on_bare_class.py",
    "tests/test_skipif.py",
    "tests/test_on_function.py",
    "tests/test_skip_then_clear.py",
)
REFUSED = (
    "tests/test_untied.py",
    "tests/test_comment.py",
    "tests/test_docstring.py",
    "tests/test_broken.py",
    "tests/test_prefix.py",
    "tests/test_no_underscore.py",
    "tests/test_no_test.py",
    "tests/test_bare_class.py",
    "tests/test_plain_class.py",
    "tests/test_init_class.py",
    "tests/test_dev.py",
    "tests/test_new_class.py",
    "tests/test_fixture.py",
    "tests/test_off.py",
    "tests/test_off_class.py",
    "tests/test_fixture_call.py",
    "tests/test_off_base.py",
    "tests/test_off_none.py",
    "tests/test_off_annotated.py",
    "tests/test_fake_testcase.py",
    "tests/test_unittest_no_test.py",
    "tests/test_unittest_off.py",
    "tests/test_prose_string.py",
    "tests/test_skip.py",
    "tests/test_skip_module.py",
    "tests/test_skip_class.py",
    "tests/test_skip_single.py",
    "tests/test_skip_annotated.py",
    "tests/test_skip_class_mark.py",
    "tests/test_skip_unittest.py",
    "tests/test_init_base.py",
    "tests/test_new_base.py",
    "tests/test_off_function.py",
    "tests/test_off_method.py",
    "tests/test_skip_carried.py",
    "tests/test_xfail_norun.py",
    "tests/test_xfail.py",
    "tests/test_expected_failure.py",
    "tests/test_skip_base.py",
    "tests/test_skip_base_decorator.py",
    "tests/test_off_annotated_function.py",
    "tests/test_off_annotated_class.py",
    "tests/test_off_annotated_method.py",
    "tests/test_skip_augmented.py",
    "tests/test_skip_concat.py",
    "tests/test_skip_append.py",
    "tests/test_off_class_outside.py",
)
