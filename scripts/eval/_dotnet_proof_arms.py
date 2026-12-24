"""Arms and frozen-corpus helpers for eval_dotnet_declaration_proof.py (ADR-124 trial).

``ScannerArm`` runs the shipped doc-accuracy scanner. ``ProofArm`` binds the same fences with
Roslyn against one pinned reference pack.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
TRIAL = REPO_ROOT / "evals" / "adr-124-dotnet-proof"
sys.path.insert(0, str(REPO_ROOT / "src" / "claude" / "skills" / "test" / "scripts"))

import doc_accuracy  # noqa: E402

SDK_VERSION = "10.0.404"
PACK_VERSION = "10.0.15"
TIMEOUT_SECONDS = 120
CSHARP = frozenset({"csharp", "cs", "c#"})
OBJECT_ID = re.compile(r"[0-9a-f]{40}")

Findings = dict[str, set[str]]


class CorpusError(Exception):
    """The frozen corpus or a case does not match the repository."""


class ToolError(Exception):
    """A pinned external tool is missing or failed."""


def read_blob(object_id: str) -> str:
    """Return one Git blob as text."""
    if not OBJECT_ID.fullmatch(object_id):
        raise CorpusError(f"not a Git object ID: {object_id!r}")
    try:
        done = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "cat-file", "blob", object_id],
            capture_output=True,
            timeout=TIMEOUT_SECONDS,
            check=True,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ToolError(f"cannot read blob {object_id}: {exc}") from exc
    return done.stdout.decode("utf-8")


def csharp_fences(text: str) -> dict[int, str]:
    """Map the line of each opening C# fence to its code, as the scanner splits fences."""
    fences: dict[int, str] = {}
    body: list[str] = []
    opened, language = 0, ""
    for number, line in enumerate(text.splitlines(), 1):
        if not opened:
            match = re.match(r"^```(\S*)", line)
            if match:
                opened, language, body = number, match[1].lower(), []
        elif line.startswith("```"):
            if language in CSHARP:
                fences[opened] = "\n".join(body)
            opened = 0
        else:
            body.append(line)
    return fences


def edit_fence(text: str, fence: int, find: str, replace: str) -> str:
    """Replace the first ``find`` inside one fence, keeping every line number."""
    code = csharp_fences(text).get(fence)
    if code is None or find not in code:
        raise CorpusError(f"fence {fence} does not contain {find!r}")
    lines = text.splitlines()
    end = fence + code.count("\n") + 1
    lines[fence:end] = code.replace(find, replace, 1).split("\n")
    return "\n".join(lines) + "\n"


def fence_key(doc: str, fence: int) -> str:
    """Name a fence. `#L` keeps the citation gate from reading a report as prose."""
    return f"{doc}#L{fence}"


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_digest(folder: Path) -> str:
    """Hash the assembly names and contents of a folder in name order."""
    whole = hashlib.sha256()
    for path in sorted(folder.glob("*.dll")):
        whole.update(f"{path.name}:{file_digest(path)}\n".encode())
    return whole.hexdigest()


class ScannerArm:
    """The shipped scanner, run on document text against this repository's symbol index."""

    def __init__(self, symbols: list[dict[str, Any]], *, honor_markers: bool) -> None:
        self._honor_markers = honor_markers
        self._symbols = symbols

    def __call__(self, docs: dict[str, str]) -> Findings:
        found: Findings = {}
        for finding, claim in self.scan(docs):
            if claim["language"] == "csharp":
                key = fence_key(claim["file"], claim["line"])
                found.setdefault(key, set()).add(finding["evidence"]["symbol"])
        return found

    def scan(self, docs: dict[str, str]) -> list[tuple[dict[str, Any], dict[str, Any]]]:
        """Return each unresolved-symbol finding with its claim, in every language."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            for path, text in docs.items():
                target = (root / path).resolve()
                if not target.is_relative_to(root):
                    raise CorpusError(f"document path leaves the scan folder: {path!r}")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8")
            assessment = {
                "source_symbols": self._symbols,
                "documentation_files": [{"path": path} for path in docs],
            }
            claims = doc_accuracy.run_claim_extraction(root, assessment)
        if not self._honor_markers:
            claims["external_sdk_files"] = {}
        result = doc_accuracy.run_compilability_check(assessment, claims)
        by_id = {claim["id"]: claim for claim in claims["claims"]}
        return [
            (finding, by_id[finding["claim_id"]])
            for finding in result["findings"]
            if "symbol" in finding["evidence"]
        ]


class ProofArm:
    """Roslyn binding against one pinned reference pack."""

    def __init__(self, dotnet_root: Path, build_dir: Path) -> None:
        self._dotnet = dotnet_root / "dotnet"
        roslyn = dotnet_root / "sdk" / SDK_VERSION / "Roslyn" / "bincore"
        packs = dotnet_root / "packs" / "Microsoft.NETCore.App.Ref"
        self._references = packs / PACK_VERSION / "ref" / "net10.0"
        for needed in (self._dotnet, roslyn / "csc.dll", self._references):
            if not needed.exists():
                raise ToolError(f"missing pinned input: {needed}")
        self._pins = {
            "csc.dll": file_digest(roslyn / "csc.dll"),
            "Microsoft.CodeAnalysis.CSharp.dll": file_digest(
                roslyn / "Microsoft.CodeAnalysis.CSharp.dll"
            ),
            "reference_pack": tree_digest(self._references),
        }
        self._adapter = build_dir / "BindFences.dll"
        self._build(roslyn, build_dir)
        self._wall_seconds = 0.0
        self._peak_rss_kib = 0

    def _build(self, roslyn: Path, build_dir: Path) -> None:
        libraries = [
            roslyn / "Microsoft.CodeAnalysis.dll",
            roslyn / "Microsoft.CodeAnalysis.CSharp.dll",
        ]
        references = [*sorted(self._references.glob("*.dll")), *libraries]
        source = TRIAL / "adapter" / "BindFences.cs"
        self._run(
            [str(self._dotnet), "exec", str(roslyn / "csc.dll"), "-nologo", "-nullable:enable"]
            + ["-langversion:latest", "-optimize+", f"-out:{self._adapter}", str(source)]
            + [f"-r:{path}" for path in references]
        )
        for library in libraries:
            (build_dir / library.name).write_bytes(library.read_bytes())
        framework = {"name": "Microsoft.NETCore.App", "version": "10.0.0"}
        config = {"runtimeOptions": {"tfm": "net10.0", "framework": framework}}
        (build_dir / "BindFences.runtimeconfig.json").write_text(
            json.dumps(config), encoding="utf-8"
        )

    @staticmethod
    def _run(command: list[str], stdin: str | None = None) -> str:
        env = {**os.environ, "DOTNET_CLI_TELEMETRY_OPTOUT": "1", "DOTNET_NOLOGO": "1"}
        try:
            done = subprocess.run(
                command,
                input=stdin,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=TIMEOUT_SECONDS,
                env=env,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise ToolError(f"{command[0]} did not finish: {exc}") from exc
        if done.returncode:
            raise ToolError(f"exit {done.returncode}: {(done.stderr or done.stdout)[-2000:]}")
        return done.stdout

    @property
    def cost(self) -> dict[str, float]:
        """Wall time and peak memory of the last adapter run."""
        return {"wall_seconds": round(self._wall_seconds, 2), "peak_rss_kib": self._peak_rss_kib}

    @property
    def tool_digests(self) -> dict[str, str]:
        """SHA-256 of each tool and of the reference pack."""
        return dict(self._pins)

    def bind(
        self, fences: dict[str, str], imports: tuple[str, ...] = ()
    ) -> dict[str, list[dict[str, Any]]]:
        """Return the adapter's record for every name in every fence."""
        peak = self._adapter.with_name("peak.txt")
        command = [str(self._dotnet), "exec", str(self._adapter), str(self._references)]
        command += imports
        started = time.monotonic()
        output = self._run(
            ["/usr/bin/time", "-f", "%M", "-o", str(peak), *command], json.dumps(fences)
        )
        self._wall_seconds = time.monotonic() - started
        self._peak_rss_kib = int(peak.read_text(encoding="utf-8").split()[-1])
        names = json.loads(output)
        if set(names) != set(fences):
            raise ToolError("adapter output is incomplete")
        return dict(names)

    def __call__(self, docs: dict[str, str], imports: tuple[str, ...] = ()) -> Findings:
        names = self.bind(all_fences(docs), imports)
        found: Findings = {}
        for doc, text in docs.items():
            declared = doc_accuracy._doc_example_definitions(text.splitlines()).get("csharp", set())
            for line in csharp_fences(text):
                key = fence_key(doc, line)
                unproven = unproven_names(names[key], declared)
                if unproven:
                    found[key] = unproven
        return found


def all_fences(docs: dict[str, str]) -> dict[str, str]:
    return {
        fence_key(doc, line): code
        for doc, text in docs.items()
        for line, code in csharp_fences(text).items()
    }


def unproven_names(rows: list[dict[str, Any]], declared: set[str]) -> set[str]:
    """Return the names that need a finding, given the types the whole document declares.

    A bare name that another fence declares is local to the document. A bare lowercase name is
    a variable the fragment left out. The shipped scanner drops both. A member that a bound
    receiver lacks is always a finding.
    """
    return {
        row["name"]
        for row in rows
        if row["kind"] == "missing"
        or (
            row["kind"] == "unresolved"
            and row["name"][:1].isupper()
            and row["name"] not in declared
        )
    }
