"""Arms and frozen-corpus helpers for eval_dotnet_declaration_proof.py (ADR-124 trial).

``ScannerArm`` runs the shipped doc-accuracy scanner. ``ProofArm`` binds the same fences with
Roslyn against one pinned reference pack.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
import time
from importlib import import_module
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "eval"))
SCANNER = REPO_ROOT / "src/claude/skills/test/scripts/doc_accuracy.py"
sys.path.insert(0, str(SCANNER.parent))

doc_accuracy = import_module("doc_accuracy")
run_process = import_module("_durable_process").run_process
# The scanner has no public name for these rules, and both arms must read a document alike.
example_definitions = vars(doc_accuracy)["_doc_example_definitions"]
detect_language = vars(doc_accuracy)["_detect_language"]

TRIAL = REPO_ROOT / "evals" / "adr-124-dotnet-proof"
SDK_VERSION = "10.0.404"
PACK_VERSION = "10.0.15"
TIMEOUT_SECONDS = 120
# ``timeout`` ends the whole process group first, so a hung adapter leaves no orphan.
ADAPTER_SECONDS = 100
# A tool sees only these. An inherited GIT_DIR or DOTNET_ROOT could swap a pinned input.
PASSED_ENVIRONMENT = ("HOME", "PATH", "TMPDIR", "SYSTEMROOT")
CSHARP = "csharp"
OBJECT_ID = re.compile(r"[0-9a-f]{40}")

Record = dict[str, Any]
Findings = dict[str, set[str]]
BoundNames = dict[str, list[Record]]


class CorpusError(Exception):
    """The frozen corpus or a case does not match the repository."""

    def __init__(self, detail: str) -> None:
        super().__init__(f"bad corpus: {detail}")


class ToolError(Exception):
    """A pinned external tool is missing or failed."""

    def __init__(self, detail: str) -> None:
        super().__init__(f"tool unavailable: {detail}")


class MissingInputError(ToolError):
    """The pinned SDK or reference pack is not installed."""

    def __init__(self, path: Path) -> None:
        super().__init__(f"missing pinned input: {path}")


def run_tool(command: list[str], label: str = "") -> str:
    """Run one external tool. ``label`` names it in an error when the command is a wrapper.

    Returns:
        Its standard output.

    Raises:
        ToolError: The tool is absent, timed out, or exited with an error.
    """
    env = {name: os.environ[name] for name in PASSED_ENVIRONMENT if name in os.environ}
    env |= {"DOTNET_CLI_TELEMETRY_OPTOUT": "1", "DOTNET_NOLOGO": "1"}
    code, stdout, stderr, detail = run_process(command, REPO_ROOT, env, timeout=TIMEOUT_SECONDS)
    if code != 0:
        message = f"{label or command[0]}: {detail}: {(stderr or stdout)[-2000:]}"
        raise ToolError(message)
    return str(stdout)


def read_blob(object_id: str) -> str:
    """Read one Git blob as text.

    Returns:
        The blob content.

    Raises:
        CorpusError: The value is not a full object ID.
    """
    if not OBJECT_ID.fullmatch(object_id):
        message = f"not a Git object ID: {object_id!r}"
        raise CorpusError(message)
    return run_tool(["git", "cat-file", "blob", object_id])


def csharp_fences(text: str) -> dict[int, str]:
    """Find the C# fences, split the way the scanner splits them.

    An unclosed fence runs to the end of the document.

    Returns:
        The code of each fence, by the line of its opening mark.
    """
    fences: dict[int, str] = {}
    body: list[str] = []
    opened, language = 0, ""
    for number, line in enumerate(text.split("\n"), 1):
        if not opened:
            match = re.match(r"^```(\S*)", line)
            if match:
                opened, language, body = number, detect_language(match[1]), []
        elif line.startswith("```"):
            if language == CSHARP:
                fences[opened] = "\n".join(body)
            opened = 0
        else:
            body.append(line)
    if opened and language == CSHARP:
        fences[opened] = "\n".join(body)
    return fences


def edit_fence(text: str, case: Record) -> str:
    """Make the one change a case asks for, inside its fence.

    Returns:
        The document text, with every line number kept.

    Raises:
        CorpusError: The fence no longer contains the text to replace.
    """
    fence, find = case["fence"], case["find"]
    code = csharp_fences(text).get(fence)
    if code is None or find not in code:
        message = f"{case['id']}: fence {fence} of {case['doc']} does not contain {find!r}"
        raise CorpusError(message)
    lines = text.split("\n")
    end = fence + code.count("\n") + 1
    lines[fence:end] = code.replace(find, case["replace"], 1).split("\n")
    return "\n".join(lines)


def fence_key(doc: str, fence: int) -> str:
    """Name a fence. ``#L`` keeps the citation gate from reading a report as prose.

    Returns:
        The document path and the line of the opening mark.
    """
    return f"{doc}#L{fence}"


def all_fences(docs: dict[str, str]) -> dict[str, str]:
    """Collect the C# fences of every document.

    Returns:
        The code of each fence, by fence key.
    """
    return {
        fence_key(doc, line): code
        for doc, text in docs.items()
        for line, code in csharp_fences(text).items()
    }


def file_digest(path: Path) -> str:
    """Hash one file.

    Returns:
        The SHA-256 digest in hexadecimal.
    """
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_digest(folder: Path) -> str:
    """Hash the assembly names and contents of a folder in name order.

    Returns:
        The SHA-256 digest in hexadecimal.
    """
    whole = hashlib.sha256()
    for path in sorted(folder.glob("*.dll")):
        whole.update(f"{path.name}:{file_digest(path)}\n".encode())
    return whole.hexdigest()


class ScannerArm:
    """The shipped scanner, run on document text against this repository's symbol index."""

    def __init__(self, symbols: list[Record], *, honor_markers: bool) -> None:
        self._honor_markers = honor_markers
        self._symbols = symbols

    def __call__(self, docs: dict[str, str]) -> Findings:
        found: Findings = {}
        for claim, symbol in self.scan(docs)[0]:
            if claim["language"] == CSHARP:
                found.setdefault(fence_key(claim["file"], claim["line"]), set()).add(symbol)
        return found

    def scan(self, docs: dict[str, str]) -> tuple[list[tuple[Record, str]], dict[str, str]]:
        """Scan the documents in every language.

        Returns:
            Each claim with its unresolved symbol, and the SDK that each marked document names.

        Raises:
            CorpusError: A document path leaves the scan folder, or the scanner did not run.
        """
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            for path, text in docs.items():
                target = (root / path).resolve()
                if not target.is_relative_to(root):
                    message = f"document path leaves the scan folder: {path!r}"
                    raise CorpusError(message)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(text, encoding="utf-8")
            assessment = {
                "source_symbols": self._symbols,
                "documentation_files": [{"path": path} for path in docs],
            }
            claims = doc_accuracy.run_claim_extraction(root, assessment)
        markers = {path: entry["sdk"] for path, entry in claims["external_sdk_files"].items()}
        if not self._honor_markers:
            claims["external_sdk_files"] = {}
        result = doc_accuracy.run_compilability_check(assessment, claims)
        if result.get("status") == "DID_NOT_RUN":
            message = f"the scanner did not run, so it has no score: {result.get('reason')}"
            raise CorpusError(message)
        by_id = {claim["id"]: claim for claim in claims["claims"]}
        unresolved = [
            (by_id[finding["claim_id"]], finding["evidence"]["symbol"])
            for finding in result["findings"]
            if "symbol" in finding["evidence"]
        ]
        return unresolved, markers


class ProofArm:
    """Roslyn binding against one pinned reference pack."""

    def __init__(self, dotnet_root: Path, build_dir: Path) -> None:
        home = dotnet_root.resolve()
        host = home / "dotnet"
        self._dotnet = str(host)
        roslyn = home / "sdk" / SDK_VERSION / "Roslyn" / "bincore"
        packs = home / "packs" / "Microsoft.NETCore.App.Ref"
        self._references = packs / PACK_VERSION / "ref" / "net10.0"
        libraries = [roslyn / f"Microsoft.CodeAnalysis{part}.dll" for part in ("", ".CSharp")]
        tools = [host, roslyn / "csc.dll", *libraries]
        for needed in (*tools, self._references):
            if not needed.exists():
                raise MissingInputError(needed)
        self._pins = {path.name: file_digest(path) for path in tools}
        self._pins["reference_pack"] = tree_digest(self._references)
        self._adapter = build_dir / "BindFences.dll"
        self._build(libraries, build_dir)
        self._wall_seconds = 0.0
        self._peak_rss_kib = 0

    def _build(self, libraries: list[Path], build_dir: Path) -> None:
        compiler = libraries[0].with_name("csc.dll")
        references = [*sorted(self._references.glob("*.dll")), *libraries]
        options = ["-nologo", "-nullable:enable", "-langversion:latest", "-optimize+"]
        run_tool(
            [
                *(self._dotnet, "exec", str(compiler), *options),
                *(f"-out:{self._adapter}", str(TRIAL / "adapter" / "BindFences.cs")),
                *(f"-r:{path}" for path in references),
            ]
        )
        for library in libraries:
            (build_dir / library.name).write_bytes(library.read_bytes())
        framework = {"name": "Microsoft.NETCore.App", "version": "10.0.0"}
        config = {"runtimeOptions": {"tfm": "net10.0", "framework": framework}}
        (build_dir / "BindFences.runtimeconfig.json").write_text(
            json.dumps(config), encoding="utf-8"
        )

    @property
    def cost(self) -> dict[str, float]:
        """Wall time and peak memory of the last adapter run."""
        return {"wall_seconds": round(self._wall_seconds, 2), "peak_rss_kib": self._peak_rss_kib}

    @property
    def tool_digests(self) -> dict[str, str]:
        """SHA-256 of each tool and of the reference pack."""
        return dict(self._pins)

    def bind(self, fences: dict[str, str], imports: tuple[str, ...] = ()) -> BoundNames:
        """Run the adapter once over every fence.

        Returns:
            The adapter's record for every name in every fence.

        Raises:
            ToolError: The adapter left out a fence, or its output is not what it promises.
        """
        peak = self._adapter.with_name("peak.txt")
        source = self._adapter.with_name("fences.json")
        source.write_text(json.dumps(fences), encoding="utf-8")
        adapter = [self._dotnet, "exec", str(self._adapter), str(self._references), str(source)]
        started = time.monotonic()
        limit = ["timeout", "--signal=KILL", str(ADAPTER_SECONDS)]
        label = f"BindFences (limit {ADAPTER_SECONDS} s)"
        measure = ["/usr/bin/time", "-f", "%M", "-o", str(peak)]
        output = run_tool([*limit, *measure, *adapter, *imports], label)
        self._wall_seconds = time.monotonic() - started
        try:
            self._peak_rss_kib = int(peak.read_text(encoding="utf-8").split()[-1])
            names: BoundNames = json.loads(output)
        except (OSError, ValueError, IndexError) as exc:
            message = f"BindFences output is unreadable: {exc!r}"
            raise ToolError(message) from exc
        if not isinstance(names, dict) or names.keys() != fences.keys():
            message = "adapter output is incomplete"
            raise ToolError(message)
        return names

    def __call__(self, docs: dict[str, str], imports: tuple[str, ...] = ()) -> Findings:
        return self.judge(docs, self.bind(all_fences(docs), imports))

    @staticmethod
    def judge(docs: dict[str, str], names: BoundNames) -> Findings:
        """Turn the adapter's records into findings.

        Returns:
            The unproven names of each fence that has any.
        """
        found: Findings = {}
        for doc, text in docs.items():
            declared = example_definitions(text.split("\n")).get(CSHARP, set())
            for line in csharp_fences(text):
                key = fence_key(doc, line)
                unproven = unproven_names(names[key], declared)
                if unproven:
                    found[key] = unproven
        return found


def unproven_names(rows: list[Record], declared: set[str]) -> set[str]:
    """Pick the names that need a finding, given the types the whole document declares.

    A bare name that another fence declares is local to the document. A bare lowercase name is
    a variable the fragment left out. The shipped scanner drops both. A member that a bound
    receiver lacks is always a finding.

    Returns:
        The names with no proof.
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
