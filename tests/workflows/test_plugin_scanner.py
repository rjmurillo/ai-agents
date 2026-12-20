"""Regression coverage for the plugin scanner's outbound network policy."""

from pathlib import Path

import pytest
import yaml

WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/plugin-scanner.yml"


def test_scanner_sets_the_audited_egress_allowlist_in_block_mode() -> None:
    document = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    jobs = document["jobs"]
    scanner = jobs["scan"]
    first_step = scanner["steps"][0]
    settings = first_step["with"]
    audited_endpoints = {
        "files.pythonhosted.org:443",
        "github.com:443",
        "pypi.org:443",
        "tuf-repo-cdn.sigstore.dev:443",
    }

    if not first_step["uses"].startswith("step-security/harden-runner@"):
        pytest.fail("Harden Runner must be the scanner job's first step")
    if settings.get("egress-policy") != "block":
        pytest.fail(f"Expected block mode, got {settings.get('egress-policy')!r}")
    configured_endpoints = set(settings.get("allowed-endpoints", "").split())
    if configured_endpoints != audited_endpoints:
        pytest.fail(f"Expected {sorted(audited_endpoints)}, got {sorted(configured_endpoints)}")
