#!/usr/bin/env python3
"""Tests for the rule that names the type of a pipeline."""

from __future__ import annotations

import pv_pipelines as pp
import pytest

from tests.lib.expectations import expect_equal


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("Svc-PR", "PR"),
        ("Svc.PullRequest", "PR"),
        ("Svc Pull Request build", "PR"),
        ("Svc-Buddy", "BUDDY_BUILD"),
        ("svc buddy PR", "BUDDY_BUILD"),
        ("Svc.Buddy.Release", "BUDDY_RELEASE"),
        ("Svc-Release", None),
        ("Svc-Product", None),
        ("Svc-Express", None),
        ("SvcPR", "PR"),
        ("Svc.PRBuild", "PR"),
        ("SVC-EXPRESS", None),
        ("SVC PRODUCT", None),
        (None, None),
    ],
)
def test_classify_pipeline(name: str | None, kind: str | None) -> None:
    expect_equal(pp.classify_pipeline(name, "Svc"), kind)


@pytest.mark.parametrize(
    ("name", "repo", "kind"),
    [
        ("PR-Tools-Official", "PR-Tools", None),
        ("PR-Tools-PR", "pr-tools", "PR"),
        ("Contoso.ReleaseService-Buddy", "Contoso.ReleaseService", "BUDDY_BUILD"),
        ("Buddy.Api-Official", "Buddy.Api", None),
        ("A+B-PR", "A+B", "PR"),
    ],
)
def test_the_repository_name_is_no_type(name: str, repo: str, kind: str | None) -> None:
    expect_equal(pp.classify_pipeline(name, repo), kind)
