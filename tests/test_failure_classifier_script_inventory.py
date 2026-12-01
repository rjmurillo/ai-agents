"""Tests for the script inventory and the friction block check."""

from __future__ import annotations

import json

from scripts.failure_classifier import inline_script_inventory, validate_friction_block
from scripts.failure_classifier import workarounds as wa
from tests.require_support import require, require_equal
from tests.test_failure_classifier_workarounds import bash, calls

# ---------------------------------------------------------------------------
# inline_script_inventory
# ---------------------------------------------------------------------------


HEREDOC = "python3 - <<'PY'\nimport json\nprint(json.dumps({'a': 1, 'b': [1, 2, 3]}))\nPY"


class TestInlineInventory:
    @staticmethod
    def test_repeated_heredoc_program_is_grouped() -> None:
        events = calls(
            ("Bash", bash(HEREDOC), "{}", False),
            ("Bash", bash("echo between"), "between", False),
            ("Bash", bash(HEREDOC), "{}", False),
        )
        inventory = inline_script_inventory(events)
        require_equal(len(inventory.inline), 1)
        group = inventory.inline[0]
        require_equal(group.count, 2)
        require_equal(group.interpreter, "python")
        require(
            len(group.sample) <= wa.SAMPLE_MAX_CHARS, "len(group.sample) <= wa.SAMPLE_MAX_CHARS"
        )

    @staticmethod
    def test_digits_do_not_split_a_group() -> None:
        first = "python3 -c \"print('item 1001 of 2000 done')\""
        second = "python3 -c \"print('item 2002 of 3000 done')\""
        inventory = inline_script_inventory(
            calls(("Bash", bash(first), "x", False), ("Bash", bash(second), "x", False))
        )
        require_equal(len(inventory.inline), 1)
        require_equal(inventory.inline[0].count, 2)

    @staticmethod
    def test_single_use_program_is_not_reported() -> None:
        inventory = inline_script_inventory(calls(("Bash", bash(HEREDOC), "{}", False)))
        require_equal(inventory.inline, ())

    @staticmethod
    def test_different_programs_are_separate_and_unreported() -> None:
        other = HEREDOC.replace("'a': 1", "'z': 99, 'y': 98")
        inventory = inline_script_inventory(
            calls(("Bash", bash(HEREDOC), "{}", False), ("Bash", bash(other), "{}", False))
        )
        require_equal(inventory.inline, ())

    @staticmethod
    def test_short_body_is_ignored() -> None:
        tiny = "python3 -c 'print(1)'"
        inventory = inline_script_inventory(
            calls(("Bash", bash(tiny), "1", False), ("Bash", bash(tiny), "1", False))
        )
        require_equal(inventory.inline, ())

    @staticmethod
    def test_node_flag_program_is_grouped() -> None:
        command = 'node -e "console.log(JSON.stringify(process.argv.slice(2)))"'
        inventory = inline_script_inventory(
            calls(("Bash", bash(command), "[]", False), ("Bash", bash(command), "[]", False))
        )
        require_equal([g.interpreter for g in inventory.inline], ["node"])

    @staticmethod
    def test_code_tool_programs_are_counted() -> None:
        code = "import pathlib\nprint(sorted(p.name for p in pathlib.Path('.').iterdir()))"
        payload = {"language": "python", "code": code}
        inventory = inline_script_inventory(
            calls(
                ("mcp__plugin_x__ctx_execute", payload, "[]", False),
                ("mcp__plugin_x__ctx_execute", payload, "[]", False),
            )
        )
        require_equal(len(inventory.inline), 1)
        require_equal(inventory.inline[0].count, 2)

    @staticmethod
    def test_secret_in_program_is_redacted_in_sample() -> None:
        token = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"
        command = f"python3 -c \"print('{token}', 'padding to pass the length floor')\""
        inventory = inline_script_inventory(
            calls(("Bash", bash(command), "x", False), ("Bash", bash(command), "x", False))
        )
        require(inventory.inline, "inventory.inline")
        require(token not in inventory.inline[0].sample, "token not in inventory.inline[0].sample")

    @staticmethod
    def test_scratch_script_write_counts_references() -> None:
        events = calls(
            (
                "Write",
                {"file_path": "/r/.project-toolkit/scratch/probe.py", "content": "x"},
                "ok",
                False,
            ),
            ("Bash", bash("python3 /r/.project-toolkit/scratch/probe.py"), "ok", False),
            ("Bash", bash("python3 /r/.project-toolkit/scratch/probe.py --again"), "ok", False),
        )
        inventory = inline_script_inventory(events)
        require_equal(len(inventory.scratch), 1)
        scratch = inventory.scratch[0]
        require(scratch.path.endswith("probe.py"), "scratch.path.endswith('probe.py')")
        require_equal(scratch.writes, 1)
        require_equal(scratch.references, 2)

    @staticmethod
    def test_script_outside_scratch_is_not_listed() -> None:
        events = calls(("Write", {"file_path": "/r/scripts/tool.py", "content": "x"}, "ok", False))
        require_equal(inline_script_inventory(events).scratch, ())

    @staticmethod
    def test_non_script_scratch_file_is_not_listed() -> None:
        events = calls(("Write", {"file_path": "/r/scratch/notes.md", "content": "x"}, "ok", False))
        require_equal(inline_script_inventory(events).scratch, ())

    @staticmethod
    def test_failed_scratch_write_is_not_listed() -> None:
        events = calls(("Write", {"file_path": "/r/scratch/p.py", "content": "x"}, "denied", True))
        require_equal(inline_script_inventory(events).scratch, ())

    @staticmethod
    def test_empty_input_gives_empty_inventory() -> None:
        inventory = inline_script_inventory([])
        require_equal(inventory.inline, ())
        require_equal(inventory.scratch, ())


# ---------------------------------------------------------------------------
# validate_friction_block
# ---------------------------------------------------------------------------


GOOD_BLOCK = (
    "Hit: post_reply.py rejected --body-file for a dot directory\n"
    "Did instead: passed --body with the text\n"
    "Permanent fix: allow dot directories under the repo root in post_reply.py"
)


class TestValidateFrictionBlock:
    @staticmethod
    def test_valid_block_has_no_problems() -> None:
        require_equal(validate_friction_block(GOOD_BLOCK), [])

    @staticmethod
    def test_two_valid_blocks_have_no_problems() -> None:
        require_equal(validate_friction_block(GOOD_BLOCK + "\n\n" + GOOD_BLOCK), [])

    @staticmethod
    def test_text_with_no_friction_lines_has_no_problems() -> None:
        require_equal(validate_friction_block("Nothing to report.\n"), [])

    @staticmethod
    def test_empty_text_has_no_problems() -> None:
        require_equal(validate_friction_block(""), [])

    @staticmethod
    def test_bullets_and_bold_labels_are_accepted() -> None:
        text = (
            "- **Hit:** a tool failed\n"
            "- **Did instead:** ran another\n"
            "- **Permanent fix:** change the tool"
        )
        require_equal(validate_friction_block(text), [])

    @staticmethod
    def test_continuation_lines_are_accepted() -> None:
        text = "Hit: a tool failed\n  and said why\nDid instead: ran another\nPermanent fix: fix it"
        require_equal(validate_friction_block(text), [])

    @staticmethod
    def test_hit_without_did_instead_is_reported() -> None:
        problems = validate_friction_block("Hit: x failed\nPermanent fix: fix x")
        require(problems, "problems")
        require(
            all(p.startswith("line ") for p in problems),
            "all((p.startswith('line ') for p in problems))",
        )

    @staticmethod
    def test_hit_alone_is_reported() -> None:
        require(
            validate_friction_block("Hit: x failed"), "validate_friction_block('Hit: x failed')"
        )

    @staticmethod
    def test_hit_followed_by_next_hit_is_reported() -> None:
        require(
            validate_friction_block("Hit: a\nHit: b\nDid instead: c\nPermanent fix: d"),
            "validate_friction_block('Hit: a\\nHit: b\\nDid instead: c\\nPermanent fix: d')",
        )

    @staticmethod
    def test_permanent_fix_before_did_instead_is_reported() -> None:
        require(
            validate_friction_block("Hit: a\nPermanent fix: d\nDid instead: c"),
            "validate_friction_block('Hit: a\\nPermanent fix: d\\nDid instead: c')",
        )

    @staticmethod
    def test_duplicate_did_instead_is_reported() -> None:
        require(
            validate_friction_block("Hit: a\nDid instead: b\nDid instead: c\nPermanent fix: d"),
            "validate_friction_block('Hit: a\\nDid instead: b\\nDid instead: c\\nPermanent fix: d')",
        )

    @staticmethod
    def test_did_instead_with_no_hit_is_reported() -> None:
        require(
            validate_friction_block("Did instead: b\nPermanent fix: d"),
            "validate_friction_block('Did instead: b\\nPermanent fix: d')",
        )

    @staticmethod
    def test_permanent_fix_with_no_hit_is_reported() -> None:
        require(
            validate_friction_block("Permanent fix: d"),
            "validate_friction_block('Permanent fix: d')",
        )

    @staticmethod
    def test_empty_value_is_reported() -> None:
        require(
            validate_friction_block("Hit: a\nDid instead: b\nPermanent fix:   "),
            "validate_friction_block('Hit: a\\nDid instead: b\\nPermanent fix: ')",
        )

    @staticmethod
    def test_placeholder_value_is_reported() -> None:
        text = "Hit: a\nDid instead: b\nPermanent fix: <model writes this>"
        problems = validate_friction_block(text)
        require(problems, "problems")
        require("line 3" in problems[0], "'line 3' in problems[0]")

    @staticmethod
    def test_angle_brackets_inside_real_text_are_allowed() -> None:
        text = "Hit: a\nDid instead: b\nPermanent fix: accept <dir>/<file> paths in the tool"
        require_equal(validate_friction_block(text), [])

    @staticmethod
    def test_problems_are_json_serializable_text() -> None:
        problems = validate_friction_block("Hit: a")
        require_equal(json.loads(json.dumps(problems)), problems)


def test_sample_redacts_a_value_on_the_next_line() -> None:
    from scripts.failure_classifier import script_inventory as si

    require(
        "hunter2" not in si._sample("password:\nhunter2"),
        "'hunter2' not in si._sample('password:\\nhunter2')",
    )


def test_quoted_example_is_not_an_inline_program() -> None:
    from scripts.failure_classifier import script_inventory as si

    command = "printf '%s\\n' 'python -c \"print(1234567890123456789012)\"'"
    require_equal(si._flag_programs(command), [])
    require(
        si._flag_programs('python -c "print(1234567890123456789012)"') != [],
        "si._flag_programs('python -c \"print(1234567890123456789012)\"') != []",
    )


def test_interpreter_argument_does_not_read_the_heredoc() -> None:
    from scripts.failure_classifier import script_inventory as si

    require(
        si._line_interpreter("printf '%s' python ", "") is None,
        "si._line_interpreter(\"printf '%s' python \", '') is None",
    )
    require_equal(si._line_interpreter("python3 - ", ""), "python")


def test_backup_name_is_not_a_script_reference() -> None:
    from scripts.failure_classifier import command_shape as cs

    require_equal(cs.action_heads("git -C /repo status"), cs.action_heads("git status"))
    require_equal(cs.shell_write_targets("printf '%s' 'cat > config.json'"), [])
    require_equal(cs.shell_write_targets("cat > config.json"), ["config.json"])


def test_quoted_separator_does_not_start_a_command() -> None:
    from scripts.failure_classifier import script_inventory as si

    body = "print(1234567890123456789012)"
    require_equal(si._flag_programs(f"printf '%s' 'example; python -c \"{body}\"'"), [])
    require(
        si._flag_programs(f'/usr/bin/python3 -c "{body}"') != [],
        "si._flag_programs(f'/usr/bin/python3 -c \"{body}\"') != []",
    )


def test_quoted_write_target_with_space_is_one_operand() -> None:
    from scripts.failure_classifier import command_shape as cs

    require_equal(
        cs.shell_write_targets('cat > "/tmp/report script.py"'), ["/tmp/report script.py"]
    )
