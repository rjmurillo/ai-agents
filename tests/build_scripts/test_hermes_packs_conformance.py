"""The committed Hermes tree against the real repository (ADR-115 Decision 6).

The committed ``src/hermes/`` tree must equal what the generator renders from
``templates/platforms/hermes.yaml``, and the per-pack lib copy must equal the
committed ``src/claude/lib/`` tree. Each rule has a negative control further up
in ``test_hermes_packs.py``.
"""

from __future__ import annotations

import json
import stat
import sys
from pathlib import Path

import pytest
import yaml

_TEST_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _TEST_DIR.parent.parent
for _extra_path in (_TEST_DIR, _REPO_ROOT / "build" / "scripts"):
    if str(_extra_path) not in sys.path:
        sys.path.insert(0, str(_extra_path))

import hermes_pack_checks as checks  # noqa: E402
import hermes_pack_config as cfg  # noqa: E402
import hermes_packs  # noqa: E402
import lib_render  # noqa: E402
from _hermes_pack_helpers import EM_DASH, EN_DASH, HERMES_YAML  # noqa: E402

# --- conformance against the real repository -----------------------------------------


@pytest.fixture(scope="module")
def real_config() -> cfg.HermesConfig:
    data = yaml.safe_load(HERMES_YAML.read_text(encoding="utf-8"))
    return cfg.parse_stanza(data["artifacts"]["skills"])


def test_lib_render_equals_the_committed_claude_lib_tree() -> None:
    rendered = lib_render.render_lib_files(_REPO_ROOT)
    committed_root = _REPO_ROOT / "src" / "claude" / "lib"
    committed = {
        p.relative_to(committed_root).as_posix(): p.read_bytes()
        for p in committed_root.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    }

    claude_only = set(lib_render.CLAUDE_ONLY_LIB_FILES)
    assert claude_only <= committed.keys(), "a Claude-only lib file is missing from the plugin"
    assert not claude_only & rendered.keys(), "Claude-only lib files must not be rendered"
    excluded_packages = tuple(f"{package}/" for package in lib_render.HERMES_EXCLUDED_PACKAGES)
    assert excluded_packages, "the exclusion is the subject of the assertions below"
    assert not [k for k in rendered if k.startswith(excluded_packages)], (
        "Claude-only packages must not be rendered into a Hermes pack"
    )
    assert rendered == {
        k: v
        for k, v in committed.items()
        if k not in claude_only and not k.startswith(excluded_packages)
    }


def test_committed_hermes_tree_equals_the_render(real_config: cfg.HermesConfig) -> None:
    tree = hermes_packs.plan_tree(_REPO_ROOT, real_config)
    out = _REPO_ROOT / real_config.output_dir

    # The generator's own listing, so this test and ``--check`` skip the same
    # bytecode (``binplace_manifest.is_bytecode_artifact``), a bare ``.pyc`` too.
    on_disk = hermes_packs._existing_files(out)

    assert on_disk == set(tree)
    for rel, packed in tree.items():
        assert (out / rel).read_bytes() == packed.data, rel
        executable = bool((out / rel).stat().st_mode & stat.S_IXUSR)
        assert executable == bool(packed.mode & stat.S_IXUSR), rel


def test_every_shipped_skill_is_packed_or_excluded(real_config: cfg.HermesConfig) -> None:
    shipped = checks.discover_skills(_REPO_ROOT / real_config.source_dir)

    assert checks.check_assignment(shipped, real_config) == []


def test_the_guard_dangerous_skills_are_excluded(real_config: cfg.HermesConfig) -> None:
    dangerous = {
        "adr-review",
        "cva-analysis",
        "memory-maintenance",
        "memory-search",
        "planner",
        "stuck-detection",
    }

    assert dangerous <= set(real_config.excluded)


def test_the_guard_dangerous_cwe78_scanner_stays_out_of_hermes(
    real_config: cfg.HermesConfig,
) -> None:
    """The seventh dangerous skill, the CWE-78 scanner, now lives in security-review.

    ADR-131 folded it there on 2026-12-08. Hermes still never ships the scanner:
    its procedure, its pattern reference (the line the pinned guard rates
    dangerous, ADR-115), and every scanner script are `excludedFiles` entries.
    """
    scanner = {
        "security-review/references/security-scan.md",
        "security-review/references/vulnerability-patterns.md",
        "security-review/scripts/scan_vulnerabilities.py",
        "security-review/scripts/scan_patterns.py",
        "security-review/scripts/scan_bash_heredoc.py",
        "security-review/scripts/scan_bash_lexer.py",
        "security-review/scripts/scan_constants.py",
        "security-review/scripts/scan_format.py",
    }
    shipped_scripts = {
        f"security-review/scripts/{path.name}"
        for path in (_REPO_ROOT / real_config.source_dir / "security-review" / "scripts").glob(
            "scan_*.py"
        )
    }

    assert shipped_scripts <= scanner
    assert scanner <= set(real_config.excluded_files)
    assert "security-scan" not in real_config.excluded


def test_the_exclusion_table_is_closed_over_references(real_config: cfg.HermesConfig) -> None:
    source = _REPO_ROOT / real_config.source_dir
    refs = checks.find_references(
        source, checks.discover_skills(source), real_config.excluded_files
    )

    assert checks.exclusion_closure(refs, set(real_config.excluded)) == set(real_config.excluded)
    assert checks.check_references(real_config, refs) == []


def test_every_real_pack_fits_the_budget_with_lib(real_config: cfg.HermesConfig) -> None:
    tree = hermes_packs.plan_tree(_REPO_ROOT, real_config)

    for pack in real_config.packs:
        prefix = f"{pack.dir_name}/"
        files = {rel[len(prefix) :]: f for rel, f in tree.items() if rel.startswith(prefix)}
        assert len(files) <= real_config.pack_max_files, pack.key
        assert sum(len(f.data) for f in files.values()) < cfg.HERMES_MAX_PACK_BYTES
        assert sum(1 for rel in files if rel.startswith("lib/")) == len(
            lib_render.render_lib_files(_REPO_ROOT)
        )


def _flat_string_map(value: object) -> bool:
    return isinstance(value, dict) and all(
        isinstance(k, str) and isinstance(v, str) for k, v in value.items()
    )


def test_every_packed_skill_md_passes_the_portable_frontmatter_rules(
    real_config: cfg.HermesConfig,
) -> None:
    # citation-freshness: ignore -- upstream hermes-agent file at the commit pinned in hermes.yaml
    # Rules copied from hermes_cli/agent_plugins.py:209-229 at the pinned commit:
    # name equals the folder, description 1..1024 chars, metadata a flat string map,
    # and allowed-tools, license, and compatibility strings.
    out = _REPO_ROOT / real_config.output_dir
    for pack in real_config.packs:
        for skill in pack.skills:
            text = (out / pack.dir_name / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
            front = yaml.safe_load(text.split("---\n")[1])
            assert front["name"] == skill
            assert 1 <= len(front["description"]) <= 1024, skill
            assert "metadata" not in front or _flat_string_map(front["metadata"]), skill
            for key in ("allowed-tools", "license", "compatibility"):
                assert key not in front or isinstance(front[key], str), (skill, key)
            assert "model" not in front and "model-rationale" not in front, skill


def test_real_plugin_json_matches_the_pack_table(real_config: cfg.HermesConfig) -> None:
    out = _REPO_ROOT / real_config.output_dir
    for pack in real_config.packs:
        manifest = json.loads((out / pack.dir_name / "plugin.json").read_text(encoding="utf-8"))
        assert manifest["name"] == pack.dir_name
        assert manifest["description"] == pack.description
        assert "version" not in manifest


def test_the_real_index_lists_every_skill_and_every_exclusion(
    real_config: cfg.HermesConfig,
) -> None:
    text = (_REPO_ROOT / real_config.output_dir / "README.md").read_text(encoding="utf-8")

    for pack in real_config.packs:
        for skill in pack.skills:
            assert f"- `{skill}`" in text
    for name, reason in real_config.excluded.items():
        assert f"- `{name}`: {reason}" in text


def test_a_skill_without_a_pack_fails_the_real_config(real_config: cfg.HermesConfig) -> None:
    # Negative control for the two tests above: dropping one packed skill must fail.
    first = real_config.packs[0]
    trimmed = cfg.PackSpec(first.key, first.description, first.skills[1:])
    broken = cfg.HermesConfig(
        source_dir=real_config.source_dir,
        output_dir=real_config.output_dir,
        pack_max_files=real_config.pack_max_files,
        hermes_commit=real_config.hermes_commit,
        frontmatter_drop=real_config.frontmatter_drop,
        packs=(trimmed, *real_config.packs[1:]),
        excluded=real_config.excluded,
    )

    with pytest.raises(cfg.HermesPackError, match=first.skills[0]):
        hermes_packs.plan_tree(_REPO_ROOT, broken)


def test_the_real_tree_has_no_dash_characters() -> None:
    out = _REPO_ROOT / "src" / "hermes"
    for name in (
        "README.md",
        "project-toolkit-delivery/plugin.json",
        "project-toolkit-knowledge/plugin.json",
        "project-toolkit-quality/plugin.json",
        "project-toolkit-authoring/plugin.json",
        "project-toolkit-azure-devops/plugin.json",
    ):
        text = (out / name).read_text(encoding="utf-8")
        assert EM_DASH not in text and EN_DASH not in text, name
    assert HERMES_YAML.is_file()
