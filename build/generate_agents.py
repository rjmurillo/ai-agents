#!/usr/bin/env python3
"""Generate platform-specific agent files from shared sources.

Reads shared agent source files from templates/agents/*.shared.md and generates
platform-specific outputs for VS Code and Copilot CLI. This enables maintaining
a single source of truth for agents that differ only in frontmatter.

The script transforms:
- YAML frontmatter (model field, name field, tools array)
- Handoff syntax (#runSubagent vs /agent)
- Memory prefix placeholders

EXIT CODES:
  0  - Success (or validation passed)
  1  - Logic error (drift detected, validation failed, generation errors)
  2  - Configuration error (missing paths, no platform configs)

See: ADR-035 Exit Code Standardization

This is a Python port of Generate-Agents.ps1 following ADR-042 migration.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence

# Add build directory to path for imports
_SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_SCRIPT_DIR))
sys.path.insert(0, str(_SCRIPT_DIR / "scripts"))

from agent_tree_copy import uses_agent_tree_copy  # noqa: E402
from drift_allowlist import (  # noqa: E402
    AllowedDivergence,
    AllowlistError,
    load_allowlist,
    split_differences,
)
from generate_agents_common import (  # noqa: E402
    COPILOT_ROOT,
    convert_frontmatter_for_platform,
    convert_handoff_syntax,
    convert_memory_prefix,
    convert_reference_roots,
    expand_toolset_references,
    format_frontmatter_yaml,
    is_path_within_root,
    parse_simple_frontmatter,
    read_toolset_definitions,
    read_yaml_frontmatter,
)
from model_pin_manifest import load_pin_manifest  # noqa: E402
from regen_guard import detect_reason as regen_detect_reason  # noqa: E402
from skill_template_grammar import RENDER_ERRORS, read_shared_source  # noqa: E402
from yaml_loader import ConfigError, load_platform_config  # noqa: E402


def read_artifacts_stanza(config_path: Path, artifact: str) -> dict[str, object] | None:
    """Read a single ``artifacts.<artifact>`` stanza via the shared loader.

    The custom regex parser used by ``read_platform_config`` flattens nested
    keys into the parent section. That works for one-level legacy blocks but
    cannot represent the deeper ``artifacts.<artifact>.{key}`` shape REQ-003
    introduces. This helper uses ``yaml_loader.load_platform_config`` to read
    the YAML correctly under the same safety contract (safe_load, no anchors,
    schemaVersion check).

    Returns ``None`` if the file or stanza is absent, so the generator can
    fall back to the legacy block.
    """
    if not config_path.exists():
        return None
    try:
        cfg = load_platform_config(config_path)
    except ConfigError as exc:
        print(f"Warning: artifacts read failed for {config_path}: {exc}", file=sys.stderr)
        return None
    artifacts = cfg.get("artifacts")
    if not isinstance(artifacts, dict):
        return None
    stanza = artifacts.get(artifact)
    return stanza if isinstance(stanza, dict) else None


def read_platform_config(config_path: Path) -> dict[str, object] | None:
    """Read platform configuration from a YAML file.

    Parses simple YAML with top-level keys, nested sections, and two-level nesting.
    Supports structures like:
        legacy:
          frontmatter:
            model: "..."
            includeNameField: true
    """
    if not config_path.exists():
        print(f"Error: Platform config not found: {config_path}", file=sys.stderr)
        return None

    content = config_path.read_text(encoding="utf-8")
    config: dict[str, object] = {}
    current_section: str | None = None
    current_subsection: str | None = None

    for line in re.split(r"\r?\n", content):
        if re.match(r"^\s*#", line) or not line.strip():
            continue

        # Section header (key with no value, no indent)
        section_match = re.match(r"^(\w+):\s*$", line)
        if section_match:
            current_section = section_match.group(1)
            current_subsection = None
            config[current_section] = {}
            continue

        # Subsection header (2-space indent, key with no value) - two-level nesting
        subsection_match = re.match(r"^  (\w+):\s*$", line)
        if subsection_match and current_section:
            current_subsection = subsection_match.group(1)
            section_value = config.get(current_section)
            if isinstance(section_value, dict):
                section_value[current_subsection] = {}
            continue

        # Deeply nested key-value (4-space indent) - belongs to subsection
        deep_nested_match = re.match(r"^    (\w+):\s*(.+)$", line)
        if deep_nested_match and current_section and current_subsection:
            key = deep_nested_match.group(1)
            value = _parse_yaml_value(deep_nested_match.group(2).strip())
            section_value = config.get(current_section)
            if isinstance(section_value, dict):
                subsection_value = section_value.get(current_subsection)
                if isinstance(subsection_value, dict):
                    subsection_value[key] = value
            continue

        # Nested key-value (2-space indent with value) - belongs to section
        nested_match = re.match(r"^  (\w+):\s*(.+)$", line)
        if nested_match and current_section:
            current_subsection = None
            key = nested_match.group(1)
            value = _parse_yaml_value(nested_match.group(2).strip())
            section_value = config.get(current_section)
            if isinstance(section_value, dict):
                section_value[key] = value
            continue

        # Top-level key-value
        top_match = re.match(r"^(\w+):\s*(.+)$", line)
        if top_match:
            key = top_match.group(1)
            value = _parse_yaml_value(top_match.group(2).strip())
            config[key] = value
            current_section = None
            current_subsection = None

    return config


def _parse_yaml_value(raw: str) -> object:
    """Parse a simple YAML scalar value."""
    if raw == "true":
        return True
    if raw == "false":
        return False
    if raw in ("null", ""):
        return None
    if raw.startswith('"') and raw.endswith('"'):
        return raw[1:-1]
    return raw


# Platforms that render from the Copilot template variant (ADR-109 B1).
_COPILOT_FAMILY = frozenset({"copilot-cli", "github"})


def _rewrite_copilot_reference_roots(text: str) -> str:
    """Render split-agent skill reference paths to bare ${COPILOT_PLUGIN_ROOT} for Copilot CLI."""
    rendered: str = convert_reference_roots(text, COPILOT_ROOT)
    return rendered


def _platform_source(
    platform_name: str,
    agent_name: str,
    frontmatter: dict[str, str | None],
    body: str,
    copilot_sources: dict[str, str] | None,
) -> tuple[dict[str, str | None], str]:
    """Return the (frontmatter, body) the platform renders from.

    ADR-109 B1: the Copilot-family platforms (``copilot-cli`` and
    ``github``) read the expanded ``.copilot.md.tmpl`` text when
    ``copilot_sources`` carries the stem; everything else keeps
    the shared file's parse. A copilot override that fails to parse is a
    template defect, not a fallback case: raise so the build surfaces it.
    """
    if platform_name not in _COPILOT_FAMILY or not copilot_sources:
        return frontmatter, body
    override = copilot_sources.get(agent_name)
    if override is None:
        return frontmatter, body
    parsed = read_yaml_frontmatter(override)
    if not parsed:
        raise ValueError(f"copilot template for {agent_name} has no parseable frontmatter")
    return parse_simple_frontmatter(parsed["frontmatter_raw"]), parsed["body"]


def generate_agents(
    templates_path: Path,
    output_root: Path,
    repo_root: Path,
    validate: bool = False,
    what_if: bool = False,
    copilot_sources: dict[str, str] | None = None,
) -> int:
    """Main generation logic. Returns exit code.

    ``copilot_sources`` (ADR-109 B1) maps an agent stem to the expanded
    text of ``templates/agents/<stem>.copilot.md.tmpl``, as rendered by
    ``build/scripts/agent_templates.py``. When the ``copilot-cli`` platform
    processes a stem present in that map, it parses that text instead of
    ``<stem>.shared.md``; every other platform, and every stem absent from
    the map, keeps reading the shared file. The platform transform that
    follows (frontmatter conversion, handoff syntax, memory prefix) is the
    same for both sources, so an identical template yields identical bytes.
    """
    mode = "Validate" if validate else ("WhatIf" if what_if else "Generate")
    print()
    print("=== Agent Generation ===")
    print(f"Templates Path: {templates_path}")
    print(f"Output Root: {output_root}")
    print(f"Mode: {mode}")
    print()

    start_time = time.monotonic()

    # The symlink-ancestor walk a few lines into the per-platform loop below
    # climbs output_dir's parents looking for repo_root
    # (`while current != repo_root: current = current.parent`) and never
    # terminates if output_root does not resolve to a descendant of
    # repo_root: the walk reaches filesystem root, whose parent is itself,
    # and repo_root is never found. main() resolving both paths to absolute
    # (see its own comment on this) protects the CLI entry point, but a
    # direct call to this function (generate_agents(Path("templates"),
    # Path("src"), Path.cwd()), as the tests in this file do) bypasses
    # main() entirely. Resolve all three parameters here, at the top of
    # this function, and reassign them: checking resolved COPIES while the
    # rest of the function keeps reading the original possibly-relative
    # values would pass this guard and then hang anyway, on both the loop
    # below and the shared_file.relative_to(repo_root) unit computation a
    # few lines further down (which needs templates_path resolved too: a
    # relative templates_path produces a relative shared_file, and
    # shared_file.relative_to(repo_root) raises ValueError once repo_root
    # is absolute, silently dropping every manifest pin via the except
    # clause down there rather than erroring).
    #
    # output_root specifically is resolved TWICE, into two different
    # variables, for a reason the other two don't share: os.path.abspath
    # makes a path absolute by collapsing "."/".." lexically, without
    # touching the filesystem or following symlinks, unlike Path.resolve(),
    # which additionally dereferences every symlink component. Reassigning
    # output_root to its FULLY resolved form here, before the
    # symlink-ancestor walk below ever runs, would fold away a symlink
    # placed at or above output_root itself before that walk gets a chance
    # to see it -- current.is_symlink() only ever sees the walk's OWN
    # starting point and its ancestors, and if output_root's own resolution
    # already dereferenced a symlink, that symlink is invisible to the walk
    # no matter how carefully the walk itself is written. output_root_lexical
    # keeps the absolute-but-not-dereferenced form specifically for that
    # walk; output_root itself stays the fully resolved form for the
    # containment check directly below and for every other downstream path
    # built from it (mkdir, output file writes, the escape check a few
    # lines past the walk). This is a narrow gap in practice: the only
    # caller that ever passes --output-root is build/scripts/build_all.py,
    # always as a plain `repo_root / "src"` string with no symlink
    # involved, so this only bites a maintainer who deliberately points
    # --output-root through a symlink by hand. It is still worth closing:
    # main() already unconditionally resolved output_root before this
    # function gained its own resolution, so the gap existed on the CLI
    # path even before this fix; extending resolution to the direct-call
    # path without also splitting lexical from resolved would have widened
    # that same gap rather than just achieving parity.
    output_root_lexical = Path(os.path.abspath(output_root))
    output_root = output_root.resolve()
    repo_root = repo_root.resolve()
    templates_path = templates_path.resolve()
    if not output_root.is_relative_to(repo_root):
        print(
            f"Error: --output-root must resolve inside the repository root "
            f"({repo_root}); got {output_root}.",
            file=sys.stderr,
        )
        return 2

    # Load platform configurations
    platforms_path = templates_path / "platforms"
    platforms: list[dict[str, object]] = []

    if platforms_path.is_dir():
        for config_file in sorted(platforms_path.glob("*.yaml")):
            config = read_platform_config(config_file)
            # ADR-109: binplace.yaml lives beside the platform configs and
            # carries no provider; it is a manifest, not a platform.
            if config and ("provider" in config or "platform" in config):
                # REQ-003-001: Read the artifacts.agents stanza via the
                # shared yaml_loader (proper YAML, anchor rejection, schema
                # version check). Stash it under a private key for the loop
                # below; legacy block still wins for output paths today to
                # preserve current on-disk layout (REQ-003-010 no-regress).
                stanza = read_artifacts_stanza(config_file, "agents")
                if stanza is not None:
                    config["__agents_stanza__"] = stanza
                # ADR-115 Decision 7: a platform that ships no agents declares an
                # `artifacts` mapping with no `agents` stanza and
                # no legacy output. Skip only that shape; any other config with no
                # agents output still reaches the allowlist check below and fails loud.
                artifacts = config.get("artifacts")
                declares_no_agents = (
                    isinstance(artifacts, dict)
                    and "agents" not in artifacts
                    and not config.get("legacy")
                    and not config.get("outputDir")
                )
                if declares_no_agents:
                    continue
                platforms.append(config)

    if not platforms:
        print(f"Error: No platform configurations found in {platforms_path}", file=sys.stderr)
        return 2

    print(f"Loaded {len(platforms)} platform configuration(s)")

    # Load toolset definitions
    toolsets_file = templates_path / "toolsets.yaml"
    toolsets: dict[str, dict[str, object]] = {}
    if toolsets_file.exists():
        toolsets = read_toolset_definitions(toolsets_file)
        print(f"Loaded {len(toolsets)} toolset definition(s)")

    # Find shared source files
    agents_path = templates_path / "agents"
    shared_files = sorted(agents_path.glob("*.shared.md"))

    if not shared_files:
        print(f"Error: No shared source files found in {agents_path}", file=sys.stderr)
        return 1

    print(f"Found {len(shared_files)} shared source file(s)")
    print()

    # ADR-080 sidecar manifest of KEEP_PIN evidence, loaded once per run.
    # Empty (or absent) manifest is the common case today: resolve_manifest_model
    # then returns None for every unit and generation is unaffected. See
    # build/model_pin_manifest.py for the resolution and formatting logic.
    pin_manifest = load_pin_manifest(
        repo_root / ".agents" / "governance" / "model-pin-evidence.json"
    )

    allowlist: list[AllowedDivergence] = []
    if validate:
        try:
            allowlist = load_allowlist(repo_root)
        except AllowlistError as exc:
            print(f"Error: drift allowlist invalid: {exc}", file=sys.stderr)
            return 2

    generated = 0
    errors = 0
    differences: list[str] = []

    for shared_file in shared_files:
        agent_name = shared_file.stem.replace(".shared", "")
        print(f"Processing: {agent_name}")
        # The manifest keys pins by repo-relative unit path
        # (templates/agents/<name>.shared.md; matches check_model_pins.py's
        # own _UNIT_GLOBS for this unit kind). A caller-supplied
        # templates_path outside repo_root can't be expressed that way; fall
        # back to None rather than fail generation, which just means no
        # manifest-justified pin resolves for this run (ADR-080 rule 5's
        # fail-closed default).
        try:
            source_unit = shared_file.relative_to(repo_root).as_posix()
        except ValueError:
            source_unit = None

        content = _expand_shared(shared_file)
        if content is None:
            # Return now: validate mode reports differences only, so a counted
            # error would pass the check.
            return 2
        parsed = read_yaml_frontmatter(content)
        if not parsed:
            print(f"  Error: Failed to parse frontmatter for {agent_name}", file=sys.stderr)
            errors += 1
            continue

        frontmatter = parse_simple_frontmatter(parsed["frontmatter_raw"])
        body = parsed["body"]

        for platform in platforms:
            # Support new schema (artifacts.agents stanza), legacy block, and old schema.
            # Resolution order for output path/extension:
            #   1. legacy.{outputDir,fileExtension}  (preserves on-disk layout)
            #   2. artifacts.agents.{outputDir,outputSuffix} (REQ-003-001 schema)
            #   3. platform top-level (oldest fallback)
            platform_name = str(platform.get("provider", platform.get("platform", "")))
            frontmatter, body = _platform_source(
                platform_name, agent_name, frontmatter, body, copilot_sources
            )
            _legacy_raw = platform.get("legacy")
            legacy: dict[str, object] = _legacy_raw if isinstance(_legacy_raw, dict) else {}
            _stanza_raw = platform.get("__agents_stanza__")
            agents_stanza: dict[str, object] = _stanza_raw if isinstance(_stanza_raw, dict) else {}
            if uses_agent_tree_copy(agents_stanza):
                # ADR-115 Decision 2: this platform copies src/claude/agents with a
                # frontmatter allow-list (build/scripts/agent_tree_copy.py).
                continue
            configured_output_dir = str(
                legacy.get(
                    "outputDir",
                    agents_stanza.get("outputDir", platform.get("outputDir", "")),
                )
            )
            allowed_output_dirs = {
                "src/copilot-cli/agents",
                "src/vs-code-agents",
            }
            if configured_output_dir not in allowed_output_dirs:
                print(
                    f"  Error: Agent output directory is not allowlisted: {configured_output_dir}",
                    file=sys.stderr,
                )
                errors += 1
                continue
            output_dir_relative = configured_output_dir

            # Remove src/ prefix if present since output_root is already src/
            prefix_match = re.match(r"^src/(.*)$", output_dir_relative)
            if prefix_match:
                output_dir_relative = prefix_match.group(1)

            # ADR-119: .github/agents links to src/copilot-cli/agents, so no
            # platform renders outside src/; writing there would go through
            # the links into the shipped tree.
            output_dir = output_root / output_dir_relative
            # Walk the LEXICAL (unresolved) ancestor chain, not the
            # resolved output_dir built from the already-dereferenced
            # output_root above: is_symlink() on a path built from a
            # pre-resolved output_root can never see a symlink that
            # resolution already folded away before this loop started (see
            # the output_root_lexical comment near the top of this
            # function). Bounded by filesystem depth via the
            # parent-equals-self fixed point at the root ("/".parent == "/"
            # on POSIX, a drive root on Windows), not by matching
            # repo_root: a symlink anywhere in this chain diverts the
            # lexical walk away from repo_root's resolved form, and a bound
            # tied to reaching repo_root would spin forever on exactly the
            # adversarial input this check exists to catch.
            current = output_root_lexical / output_dir_relative
            has_symlink_ancestor = False
            while True:
                if current.is_symlink():
                    has_symlink_ancestor = True
                    break
                parent = current.parent
                if parent == current:
                    break
                current = parent
            if has_symlink_ancestor:
                print(
                    f"  Error: Agent output path cannot contain symlinks: {output_dir}",
                    file=sys.stderr,
                )
                errors += 1
                continue
            file_ext = str(
                legacy.get(
                    "fileExtension",
                    agents_stanza.get("outputSuffix", platform.get("fileExtension", ".md")),
                )
            )
            if file_ext not in {".agent.md", ".md"}:
                print(
                    f"  Error: Agent output suffix is not allowlisted: {file_ext}",
                    file=sys.stderr,
                )
                errors += 1
                continue
            output_file = output_dir / f"{agent_name}{file_ext}"
            resolved_output_dir = output_dir.resolve(strict=False)
            resolved_output_file = output_file.resolve(strict=False)
            if (
                not resolved_output_file.is_relative_to(resolved_output_dir)
                or output_file.is_symlink()
            ):
                print(
                    f"  Error: Agent output file escapes its allowlisted directory: {output_file}",
                    file=sys.stderr,
                )
                errors += 1
                continue

            # Security check
            if not is_path_within_root(str(output_file), str(repo_root)):
                print(
                    f"  Error: Output path escapes repository root: {output_file}",
                    file=sys.stderr,
                )
                errors += 1
                continue

            transformed_fm = convert_frontmatter_for_platform(
                frontmatter,
                platform,
                agent_name,
                manifest=pin_manifest,
                source_unit=source_unit,
                repo_root=repo_root,
            )

            # Expand toolset references
            # Use toolsFrom alias if set (e.g., visual-studio reuses vscode tools)
            tools_value = transformed_fm.get("tools")
            tools_from_val = (
                legacy.get("toolsFrom") if legacy.get("toolsFrom") else platform.get("toolsFrom")
            )
            toolset_platform = str(tools_from_val) if tools_from_val else platform_name
            if toolsets and isinstance(tools_value, str) and "$toolset:" in tools_value:
                transformed_fm["tools"] = expand_toolset_references(
                    tools_value, toolsets, toolset_platform
                )

            # Transform body
            handoff_syntax = str(legacy.get("handoffSyntax", platform.get("handoffSyntax", "")))
            memory_prefix = str(
                legacy.get("memoryPrefix", platform.get("memoryPrefix", "cloudmcp-manager/"))
            )

            transformed_body = convert_handoff_syntax(body, handoff_syntax)
            transformed_body = convert_memory_prefix(transformed_body, memory_prefix)
            if platform_name in _COPILOT_FAMILY:
                transformed_body = _rewrite_copilot_reference_roots(transformed_body)

            # Build output content with LF line endings (per .gitattributes eol=lf)
            fm_yaml = format_frontmatter_yaml(transformed_fm)
            output_content = f"---\n{fm_yaml}\n---\n{transformed_body}"
            output_content = output_content.replace("\r\n", "\n")

            if validate:
                _handle_validate(output_file, output_content, platform_name, differences)
            elif what_if:
                print(f"  Would generate: {output_file}")
            else:
                # REQ-003-008: respect NO-REGEN sentinel (in-file marker or
                # .noregen sidecar). Skip the write and emit NOTICE so the
                # operator sees the protection happened.
                reason = regen_detect_reason(output_file)
                if reason is not None:
                    print(f"  NOTICE: skipped {output_file} (NO-REGEN: {reason})")
                    continue
                output_dir.mkdir(parents=True, exist_ok=True)
                _atomic_write_bytes(output_file, output_content.encode("utf-8"))
                print(f"  Generated: {platform_name}")
                generated += 1

    duration = time.monotonic() - start_time
    print()
    print("=== Summary ===")
    print(f"Duration: {duration:.2f}s")

    if validate:
        return _report_validation(differences, allowlist, repo_root)

    if what_if:
        print("Dry run complete. No files were written.")
        return 0

    print(f"Generated: {generated} file(s)")
    if errors > 0:
        print(f"Errors: {errors}")
        return 1

    print()
    return 0


def _expand_shared(shared_file: Path) -> str | None:
    """Expand a shared source, or print why a partial in it cannot be expanded.

    Returns:
        The text with its partials expanded, or None after a printed error.
    """
    try:
        return str(read_shared_source(shared_file))
    except RENDER_ERRORS as exc:
        print(f"  Error: {exc}", file=sys.stderr)
        return None


def _atomic_write_bytes(path: Path, content: bytes) -> None:
    """Publish ``content`` at ``path`` atomically via a temp file plus ``os.replace``.

    Follows ``build/scripts/generate_adr_index.py``, function
    ``_atomic_write_text`` (lines 876 to 957 as of this commit; the name is the
    durable handle). Its docstring reads verbatim:

        Write ``content`` to ``path`` atomically via a temp file plus ``os.replace``.

        ``Path.write_text`` opens ``path`` for writing, which follows a symlink and
        writes through to whatever it targets. A contributor who committed
        ``path`` as a symlink (or a CI runner checking out such a commit) would
        then have this generator overwrite an arbitrary file the process can
        write, not the intended destination (CWE-59/CWE-22; Copilot review,
        originally found on the standalone extraction PR #5285). ``os.replace``
        does not follow a symlink destination: it replaces the directory entry
        itself, so a symlink at ``path`` is unlinked and swapped for a regular
        file rather than written through. Verified empirically: replacing a
        symlink this way leaves its former target byte-for-byte unchanged and
        leaves ``path`` a regular file.

    That is the security half. This generator needs the concurrency half of the
    same property, which issue #5502 measured. ``Path.write_bytes`` opens the
    destination ``"wb"``, so the file is 0 bytes from the truncate until the
    buffer flushes, and every intermediate flush size is observable in between.
    Polling ``src/copilot-cli/agents/analyst.agent.md`` on this branch while
    running ``build/scripts/build_all.py --check`` recorded
    ``13110 -> 0 -> 8192 -> 12288 -> 13110`` with 376 zero-size samples. A
    reader in another process inside that window gets an empty file that passes
    ``Path.is_file()``, which is how ``tests/test_pr_identity_gate.py`` failed
    on ``assert ('merge' in '')`` against a file git reported as clean.
    ``os.replace`` swaps one directory entry, so a concurrent reader opens
    either the old inode or the new one and never a partial destination.

    Stricter/looser/different than canonical:

    - Different: writes bytes (``"wb"``, no ``encoding``) because the caller
      has already encoded to UTF-8 and normalized line endings. The canonical
      writes text. The defensive ``os.close`` below is kept anyway: the
      canonical documents it as required for an ``os.fdopen`` that fails
      argument validation before touching the descriptor, and that half does
      not depend on the mode string.
    - Same as canonical, deliberately: a symlink destination and a
      first-ever generation are both left at ``mkstemp``'s own 0600 rather
      than given a world-readable literal, per the canonical comment naming
      CodeQL ``py/overly-permissive-mask`` (PR #5321). Every destination this
      generator writes in the committed tree already exists as a regular file,
      so the preserve branch is the one that runs in practice.
    """
    existing_mode: int | None
    if path.is_symlink() or not path.is_file():
        existing_mode = None
    else:
        try:
            existing_mode = path.stat().st_mode & 0o777
        except OSError:
            existing_mode = None
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        try:
            handle = os.fdopen(fd, "wb")
        except BaseException:
            try:
                os.close(fd)
            except OSError:
                pass
            raise
        with handle:
            handle.write(content)
            # Widened only after the write, so the file spends its writable
            # life at mkstemp's restrictive default.
            if existing_mode is not None:
                os.chmod(tmp_name, existing_mode)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _handle_validate(
    output_file: Path,
    output_content: str,
    platform_name: str,
    differences: list[str],
) -> None:
    """Compare generated content with existing committed file."""
    if output_file.exists():
        existing = output_file.read_text(encoding="utf-8")
        normalized_existing = existing.replace("\r\n", "\n")
        normalized_generated = output_content.replace("\r\n", "\n")

        if normalized_existing != normalized_generated:
            print(f"  DIFF: {platform_name} output differs from committed file")
            differences.append(str(output_file))
        else:
            print(f"  OK: {platform_name}")
    else:
        print(f"  MISSING: {output_file}")
        differences.append(str(output_file))


def _report_validation(
    differences: list[str],
    allowlist: list[AllowedDivergence],
    repo_root: Path,
) -> int:
    """Report validation results and return exit code.

    A difference listed in the drift allowlist is reported with its reason and
    does not fail validation. Every other difference fails it.
    """
    blocking, allowed, unused = split_differences(differences, allowlist, repo_root)
    for diff, reason in allowed:
        print(f"  ALLOWED DIVERGENCE: {diff} ({reason})")
    for entry_path in unused:
        print(f"  [WARNING] Allowlist entry matched no drift, remove it: {entry_path}")
    if blocking:
        print()
        print(f"VALIDATION FAILED: {len(blocking)} file(s) differ from generated output")
        print()
        print("Files with differences:")
        for diff in blocking:
            print(f"  - {diff}")
        print()
        print("To fix: Run 'uv run python build/generate_agents.py' and commit the changes")
        print("Intentional divergence: add the file and a reason to")
        print("  .agents/governance/drift-allowlist.json")
        return 1

    print(
        f"VALIDATION PASSED: All generated files match committed files "
        f"({len(allowed)} allowed divergence(s))"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(
        description="Generate platform-specific agent files from shared sources.",
    )
    parser.add_argument(
        "--templates-path",
        type=Path,
        default=None,
        help="Path to templates directory. Defaults to templates/ in repo root.",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=None,
        help="Root directory for generated output. Defaults to src/ in repo root.",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="CI mode: regenerate and compare to committed files.",
    )
    parser.add_argument(
        "--what-if",
        action="store_true",
        help="Dry-run mode: show what would be generated without writing.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for agent generation."""
    parser = build_parser()
    args = parser.parse_args(argv)

    # Resolve repo root: script is in build/, go up one level
    # When paths are explicitly provided, derive repo root from templates path.
    # templates_path itself must also be resolved to absolute here: generate_agents()
    # computes each shared file's manifest unit key via
    # shared_file.relative_to(repo_root), which raises ValueError (silently
    # caught, source_unit=None) when templates_path stays relative while
    # repo_root is absolute -- the common case for an invocation like
    # `--templates-path templates`. A relative templates_path with no
    # manifest wiring active would work by accident; with it active every
    # valid KEEP_PIN entry would silently fail to resolve.
    if args.templates_path:
        templates_path = args.templates_path.resolve()
        repo_root = templates_path.parent
    else:
        repo_root = _SCRIPT_DIR.parent
        templates_path = repo_root / "templates"

    # output_root must also be absolute for the same reason: generate_agents()
    # walks current = output_dir up via .parent comparing to the absolute
    # repo_root (the symlink-ancestor check a few lines into the per-platform
    # loop) until current == repo_root. A relative output_root never equals
    # repo_root at any ancestor, including "." (Path(".").parent == Path(".")),
    # so that walk never terminates: a relative --output-root, e.g.
    # `--output-root src`, hangs the CLI rather than erroring. Discovered
    # while adding the manifest-wiring regression test above; not something
    # the manifest wiring itself introduced, but adjacent code this same fix
    # already has to touch to resolve the sibling relative-path bug correctly.
    output_root = (args.output_root.resolve() if args.output_root else None) or (repo_root / "src")

    if not templates_path.is_dir():
        print(f"Error: Templates path not found: {templates_path}", file=sys.stderr)
        return 2

    return generate_agents(
        templates_path=templates_path,
        output_root=output_root,
        repo_root=repo_root,
        validate=args.validate,
        what_if=args.what_if,
    )


if __name__ == "__main__":
    sys.exit(main())
