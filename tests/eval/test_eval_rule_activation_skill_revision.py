"""Historical skill targets for the rule-activation eval (#7841)."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from scripts.ci.merge_tree_materialization import run_git
from tests.build_scripts.orphan_test_helpers import symlink_or_skip
from tests.eval import _skill_case_tree_test_support as support
from tests.eval.test_eval_rule_activation import eval_mod
from tests.eval.test_eval_rule_activation_selection import (
    HARNESS,
    _judge,
    _run_main,
)
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from pathlib import Path


class TestSkillRevision:
    @pytest.fixture(autouse=True)
    def skill_history(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self._repo = tmp_path / "repo"
        self._tmp_path = tmp_path
        self._patch = monkeypatch
        skill = self._repo / "src/claude/skills/spec"
        reference = skill / "references/gate.md"
        reference.parent.mkdir(parents=True)
        (skill / ".gitattributes").write_text(
            "references/gate.md export-ignore\n", encoding="utf-8"
        )
        shipped = self._repo / ".claude/skills/spec"
        shipped.parent.mkdir(parents=True)
        symlink_or_skip(shipped, "../../src/claude/skills/spec", target_is_directory=True)
        (self._repo / "outside.md").write_text("outside skill tree", encoding="utf-8")
        symlink_or_skip(skill / "references/link.md", "../../../../../outside.md")

        self._git("init")
        for version in ("old", "new"):
            (skill / "SKILL.md").write_text(
                f"---\nname: spec\ndescription: {version} description\n---\n{version} skill\n",
                encoding="utf-8",
            )
            reference.write_text(f"{version} reference", encoding="utf-8")
            self._commit(version)
        monkeypatch.setattr(eval_mod, "REPO_ROOT", self._repo)
        monkeypatch.setattr(eval_mod, "_load_api_key", lambda: "")
        monkeypatch.setattr(eval_mod, "verify_model_available", lambda *_: None)
        monkeypatch.setattr(eval_mod, "score_response", _judge)
        monkeypatch.setattr(eval_mod, "RATE_LIMIT_SLEEP_SEC", 0)

    def _git(self, *args: str) -> str:
        result = run_git(self._repo, *args)
        expect(result.returncode == 0, result.stderr)
        return result.stdout.strip()

    def _commit(self, message: str) -> None:
        self._git("add", ".")
        self._git(
            "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-m", message
        )

    def test_historical_skill_arm_grades_the_pinned_revision(self) -> None:
        self._patch.setenv("EVAL_PROVIDER", "claude-cli")
        installed: list[Path] = []
        head = self._git("rev-parse", "HEAD")

        def inspect_install(
            _text: str,
            *,
            model: str,
            skill_dir: Path | None,
            skill_name: str | None,
            **_transport: str | float,
        ) -> SimpleNamespace:
            if skill_dir:
                installed.append(skill_dir)
                expect(
                    not skill_dir.is_relative_to(self._repo),
                    "skill source was staged in the checkout",
                )
                skill = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
                expect(skill.endswith(f"{version} skill\n"), f"wrong skill body for {version}")
                refs = skill_dir / "references"
                expect_equal((refs / "gate.md").read_text(encoding="utf-8"), f"{version} reference")
                expect_equal({entry.name for entry in refs.iterdir()}, {"gate.md"})
            return SimpleNamespace(
                text="Fixture response",
                model=model,
                input_tokens_total=100,
                output_tokens=20,
                cli_version="test",
                tool_calls=(),
                invocation=f"/{skill_name}" if skill_name else None,
                credential_step="fixture",
            )

        self._patch.setattr(HARNESS, "run_harness", inspect_install)
        revisions = (("HEAD^", "old"), ("HEAD", "new"))
        for ref, version in revisions:
            out = self._tmp_path / f"{version}.json"
            code = _run_main(
                self._patch,
                "--scenarios",
                str(support.scenario_file("spec")),
                "--scenario-id",
                "S1",
                "--arms",
                "harness-baseline",
                "skill-routed",
                "--judge-repeats",
                "1",
                "--skill-ref",
                ref,
                "--output",
                str(out),
            )
            expect_equal(code, 0)
            result = json.loads(out.read_text(encoding="utf-8"))
            expect_equal(result["run"]["git_commit"], head)
            target = result["rules"]["spec"]
            expect_equal(target["target_path"], ".claude/skills/spec/SKILL.md")
            expect_equal(
                target["skill_revision_by_arm"],
                {"harness-baseline": None, "skill-routed": self._git("rev-parse", ref)},
            )
            arms = target["summary"]["per_arm"]
            expect_equal(arms["skill-routed"]["graded_count"], 1)
            expect(not installed[-1].exists(), "historical staging was not cleaned up")
        expect_equal(len(installed), len(revisions))
        expect_equal({p.name for p in (self._repo / ".claude/skills").iterdir()}, {"spec"})

    @pytest.fixture(autouse=True)
    def capture_stderr(self, capsys: pytest.CaptureFixture[str]) -> None:
        self._capsys = capsys

    def test_skill_ref_refuses_outside_paths(self) -> None:
        scenarios = json.loads(support.scenario_file("spec").read_text(encoding="utf-8"))
        skill = ".claude/skills/spec/SKILL.md"
        cases = (
            ("outside.md", None, "skill_path must be spelled under .claude/skills/"),
            (skill, "outside.md", "must be under the skill's references/"),
            (skill, ".claude/skills/spec/references/link.md", "skill file not found"),
            (skill, ".claude/skills/spec/references/GATE.md", "skill file not found"),
        )
        for skill_path, reference_path, error in cases:
            scenarios.update(skill_path=skill_path, reference_path=reference_path)
            case = self._tmp_path / "case.json"
            case.write_text(json.dumps(scenarios), encoding="utf-8")
            code = _run_main(
                self._patch, "--scenarios", str(case), "--dry-run", "--skill-ref", "HEAD^"
            )
            expect_equal(code, 2)
            expect(
                error in self._capsys.readouterr().err,
                f"wrong error for {skill_path}, {reference_path}",
            )

    def test_skill_ref_refuses_an_outside_directory_alias(self) -> None:
        shipped = self._repo / ".claude/skills/spec"
        outside = self._repo / "outside-skill"
        outside.mkdir()
        (outside / "SKILL.md").write_text("outside the skills roots", encoding="utf-8")
        shipped.unlink()
        symlink_or_skip(shipped, "../../outside-skill", target_is_directory=True)
        self._commit("alias")
        code = _run_main(
            self._patch,
            "--scenarios",
            str(support.scenario_file("spec")),
            "--dry-run",
            "--skill-ref",
            "HEAD",
        )
        expect_equal(code, 2)
        expect(
            "skill directory not found under a skills root" in self._capsys.readouterr().err,
            "historical directory alias was not rejected",
        )

    def test_skill_ref_stages_child_then_parent_independently(self) -> None:
        scenarios = json.loads(support.scenario_file("spec").read_text(encoding="utf-8"))
        cases = []
        for name in ("outer/inner", "outer"):
            skill = f".claude/skills/{name}/SKILL.md"
            path = self._repo / skill
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"Skill body for {name}\n", encoding="utf-8")
            scenarios.update(skill_path=skill, skill_id=name)
            case = self._tmp_path / f"{path.parent.name}.json"
            case.write_text(json.dumps(scenarios), encoding="utf-8")
            cases.append(str(case))
        self._commit("nested skills")
        expect_equal(
            _run_main(self._patch, "--scenarios", *cases, "--dry-run", "--skill-ref", "HEAD"), 0
        )

    def test_refuses_a_temporary_root_inside_the_checkout_skills(self) -> None:
        skills = self._repo / ".claude/skills"
        self._patch.setenv("TMPDIR", str(skills))
        self._patch.setattr("tempfile.tempdir", None)
        self._patch.setattr("tempfile.gettempdir", lambda: pytest.fail("temp root would be probed"))
        code = _run_main(
            self._patch,
            "--scenarios",
            str(support.scenario_file("spec")),
            "--dry-run",
            "--skill-ref",
            "HEAD",
        )
        expect_equal(code, 2)
        expect("set TMPDIR outside" in self._capsys.readouterr().err, "staging was not refused")
        expect_equal({p.name for p in skills.iterdir()}, {"spec"})

    def test_unloaded_arms_have_no_skill_revision(self) -> None:
        skill = self._repo / "src/claude/skills/spec/SKILL.md"
        skill.write_text("Body with no frontmatter description.\n", encoding="utf-8")
        self._commit("no description")
        self._patch.setattr(
            eval_mod, "_call_api", lambda *_a, **_kw: pytest.fail("arm was invoked")
        )
        self._patch.setenv("EVAL_PROVIDER", "claude-cli")

        def refused(*_args: str, **_kwargs: str | float | Path | None) -> None:
            message = "unsupported CLI version"
            raise RuntimeError(message)

        self._patch.setattr(HARNESS, "run_harness", refused)
        out = self._tmp_path / "declined.json"
        code = _run_main(
            self._patch,
            "--scenarios",
            str(support.scenario_file("spec")),
            "--scenario-id",
            "S1",
            "--arms",
            "description",
            "skill-routed",
            "--skill-ref",
            "HEAD",
            "--output",
            str(out),
        )
        expect_equal(code, 3)
        result = json.loads(out.read_text(encoding="utf-8"))
        expect_equal(result["run"]["skill_ref"], self._git("rev-parse", "HEAD"))
        expect_equal(
            result["rules"]["spec"]["skill_revision_by_arm"],
            {"description": None, "skill-routed": None},
        )

    def test_historical_reference_reaches_the_full_arm(self) -> None:
        scenarios = json.loads(support.scenario_file("spec").read_text(encoding="utf-8"))
        scenarios["reference_path"] = ".claude/skills/spec/references/gate.md"
        case = self._tmp_path / "reference.json"
        case.write_text(json.dumps(scenarios), encoding="utf-8")

        def text_reply(*_args: str, system: str, **_kwargs: str | int | None) -> str:
            expect("old skill" in system, "historical skill body is missing")
            expect("old reference" in system, "historical reference body is missing")
            return "Fixture response"

        self._patch.setattr(eval_mod, "_call_api", text_reply)
        out = self._tmp_path / "reference-result.json"
        code = _run_main(
            self._patch,
            "--scenarios",
            str(case),
            "--scenario-id",
            "S1",
            "--arms",
            "full",
            "--judge-repeats",
            "1",
            "--skill-ref",
            "HEAD^",
            "--output",
            str(out),
        )
        expect_equal(code, 0)
        result = json.loads(out.read_text(encoding="utf-8"))
        expect_equal(
            result["rules"]["spec"]["skill_revision_by_arm"],
            {"full": self._git("rev-parse", "HEAD^")},
        )

    @pytest.mark.parametrize(
        ("routing_reply", "distractors"),
        [
            (None, 0),
            ("not JSON", 0),
            ('{"selected_skill":"spec","selected_reference":"references/gate.md"}', 0),
            ('{"selected_skill":"spec"}', 1),
        ],
    )
    def test_text_attribution_preserves_only_answered_skill_prompts(
        self, routing_reply: str | None, distractors: int
    ) -> None:
        scenarios = json.loads(support.scenario_file("spec").read_text(encoding="utf-8"))
        scenarios["reference_path"] = ".claude/skills/spec/references/gate.md"
        case = self._tmp_path / "reference.json"
        case.write_text(json.dumps(scenarios), encoding="utf-8")
        replies = iter((routing_reply,))

        def reply_or_fail(*_args: str, **_kwargs: str | int | None) -> str:
            if reply := next(replies, None):
                return reply
            message = "process launch failed"
            raise RuntimeError(message)

        self._patch.setattr(eval_mod, "_call_api", reply_or_fail)
        self._patch.setattr(eval_mod, "_competing_skills", lambda *_: [("other", "other skill")])
        out = self._tmp_path / "text-failure.json"
        options = [
            "--scenarios",
            str(case),
            "--scenario-id",
            "S1",
            "--arms",
            "description",
            "full",
            "--skill-ref",
            "HEAD^",
            "--distractors",
            str(distractors),
            "--output",
            str(out),
        ]
        expect_equal(_run_main(self._patch, *options), 3)
        result = json.loads(out.read_text(encoding="utf-8"))
        revision = self._git("rev-parse", "HEAD^")
        expect_equal(result["run"]["skill_ref"], revision)
        expect_equal(
            result["rules"]["spec"]["skill_revision_by_arm"],
            {"description": revision if routing_reply else None, "full": None},
        )
