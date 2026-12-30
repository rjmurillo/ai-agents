"""Check native Copilot recall and PowerShell memory hook registrations.

Issue #4727: Copilot CLI drops output from config-file userPromptSubmitted
hooks. The registration must use Copilot's native schema, the documented
userPromptTransformed event, and run the recall invoker from the repo root.
"""

from __future__ import annotations

import json
import shlex
import shutil
import sys
import venv
from pathlib import Path

import pytest

from evals.workflow_value.forge.runner import CommandResult, run_command

REPO_ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads(
    (REPO_ROOT / ".github" / "hooks" / "memory-recall.json").read_text(encoding="utf-8")
)
INVOKER = ".claude/hooks/UserPromptSubmit/invoke_memory_recall.py"
REFLECTION_INVOKER = ".claude/hooks/SessionEnd/invoke_memory_reflection.py"
MEMORY_EVENTS = [("UserPromptSubmit", INVOKER), ("SessionEnd", REFLECTION_INVOKER)]
HAS_WINDOWS_HOOK_TOOLS = (
    sys.platform == "win32"
    and shutil.which("pwsh") is not None
    and shutil.which("python") is not None
)


def _settings_command(event: str, invoker: str) -> str:
    settings = json.loads((REPO_ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
    (command,) = [
        hook["powershell"]
        for group in settings["hooks"][event]
        for hook in group["hooks"]
        if invoker in hook["command"]
    ]
    return command


def _run_powershell(command: str, cwd: Path, payload: str) -> CommandResult:
    return run_command(
        ["pwsh", "-NoProfile", "-NonInteractive", "-Command", command],
        cwd=cwd,
        stdin_text=payload,
        timeout=15,
    )


def _entries(event: str) -> list[dict]:
    return MANIFEST["hooks"].get(event, [])


@pytest.mark.unit
def test_registers_one_user_prompt_transformed_entry():
    version_and_events = MANIFEST["version"], list(MANIFEST["hooks"])
    assert (version_and_events, len(_entries("userPromptTransformed"))) == (
        (1, ["userPromptTransformed"]),
        1,
    )


@pytest.mark.unit
@pytest.mark.parametrize("shell", ["bash", "powershell"])
def test_entry_runs_the_recall_invoker_from_repo_root(shell):
    (entry,) = _entries("userPromptTransformed")

    assert (entry["type"], entry["cwd"]) == ("command", ".")
    assert shlex.split(entry[shell])[-2:] == [INVOKER, "--copilot-transformed"]
    assert (REPO_ROOT / INVOKER).is_file()


@pytest.mark.unit
def test_timeout_matches_the_claude_registration():
    (entry,) = _entries("userPromptTransformed")

    assert entry["timeoutSec"] == 10


@pytest.mark.unit
@pytest.mark.parametrize("event", ["userPromptSubmitted", "UserPromptSubmit"])
def test_no_registration_on_the_dropped_output_event(event):
    assert _entries(event) == []


def _install_venv_probe(project: Path, invoker: str, monkeypatch, *, transformed=False) -> None:
    script = project / invoker
    script.parent.mkdir(parents=True)
    shutil.copyfile(REPO_ROOT / invoker, script)
    if invoker == INVOKER:
        source = REPO_ROOT / "src/claude/lib/memory_enhancement"
        package = project / ".claude/lib/memory_enhancement"
        handler = "user_prompt_submit_memory.py"
    else:
        source = REPO_ROOT / "scripts/memory_enhancement"
        package = project / "scripts/memory_enhancement"
        handler = "session_end_memory.py"
    hooks = package / "hooks"
    hooks.mkdir(parents=True)
    (package / "__init__.py").touch()
    shutil.copyfile(source / "interpreter.py", package / "interpreter.py")
    if transformed:
        adapter = "user_prompt_transformed_memory.py"
        shutil.copyfile(source / "hooks" / adapter, hooks / adapter)
        signature = "recall_block(prompt)"
        body = "    return f'<memory-context>{prompt}</memory-context>'\n"
    else:
        signature = "main()"
        body = (
            "    payload = sys.stdin.read()\n"
            "    print(payload)\n"
            "    print('venv hook stderr', file=sys.stderr)\n"
            "    return json.loads(payload)['status']\n"
        )
    (hooks / handler).write_text(
        "import json, os, sys\n"
        "from pathlib import Path\n"
        f"def {signature}:\n"
        "    assert Path(sys.prefix) == Path.cwd() / '.venv'\n"
        "    assert os.environ['MEMORY_HOOK_VENV_REEXEC'] == '1'\n"
        f"{body}",
        encoding="utf-8",
    )
    # Force the fallback even when the registered interpreter already has frontmatter.
    (project.parent / "frontmatter.py").write_text("raise ImportError\n", encoding="utf-8")
    venv.EnvBuilder().create(project / ".venv")
    monkeypatch.setenv("PYTHONPATH", str(project.parent))
    monkeypatch.delenv("MEMORY_HOOK_VENV_REEXEC", raising=False)
    monkeypatch.delenv("AI_AGENTS_MEMORY_RECALL", raising=False)


@pytest.mark.unit
@pytest.mark.windows_path
@pytest.mark.skipif(
    not HAS_WINDOWS_HOOK_TOOLS,
    reason="This test runs the Windows Copilot hook command",
)
@pytest.mark.parametrize(("event", "invoker"), MEMORY_EVENTS)
@pytest.mark.parametrize("venv_status", [0, 7, 0xC0000005 - (1 << 32)])
def test_repo_settings_memory_hook_preserves_venv_result(
    event, invoker, venv_status, tmp_path, monkeypatch
):
    project = tmp_path / "project memory"
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(project))
    monkeypatch.setenv("COPILOT_PROJECT_DIR", str(project))
    _install_venv_probe(project, invoker, monkeypatch)

    payload = json.dumps({"status": venv_status})
    # Keep PowerShell from normalizing a nonzero Python exit status to 1.
    command = _settings_command(event, invoker) + "; exit $LASTEXITCODE"
    result = _run_powershell(command, tmp_path, payload)
    assert (result.returncode, result.stdout.strip(), result.stderr.strip()) == (
        venv_status & 0xFFFFFFFF,
        payload,
        "venv hook stderr",
    )


@pytest.mark.unit
@pytest.mark.windows_path
@pytest.mark.skipif(
    not HAS_WINDOWS_HOOK_TOOLS,
    reason="This test runs the Windows Copilot hook command",
)
def test_native_copilot_recall_transforms_prompt_after_venv_handoff(tmp_path, monkeypatch):
    project = tmp_path / "project [memory]"
    _install_venv_probe(project, INVOKER, monkeypatch, transformed=True)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(project))
    for key in ("COPILOT_AGENT_PROMPT", "GITHUB_COPILOT_API_TOKEN"):
        monkeypatch.delenv(key, raising=False)

    (entry,) = _entries("userPromptTransformed")
    payload = json.dumps({"prompt": "remember me", "transformedPrompt": "agent prompt"})
    result = _run_powershell(entry["powershell"], project / entry["cwd"], payload)

    assert (result.returncode, result.stderr) == (0, "")
    assert json.loads(result.stdout) == {
        "modifiedTransformedPrompt": "agent prompt\n\n<memory-context>remember me</memory-context>"
    }
