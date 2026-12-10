#!/usr/bin/env python3
"""Tests for cluster_threads.py fetch and library-path resolution."""

from __future__ import annotations

import os
from pathlib import Path

from tests.require_support import require
from tests.skills.cluster_threads_support import load_cluster_module as _load_module


class TestFetchUnresolvedThreads:
    def test_fetch_uses_fields_needed_for_clustering(self):
        mod = _load_module()
        queries = []

        def fake_graphql(query, variables):
            queries.append((query, variables))
            return {
                "repository": {
                    "pullRequest": {
                        "reviewThreads": {
                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                            "nodes": [
                                {
                                    "id": "thread-1",
                                    "isResolved": False,
                                    "path": "a.py",
                                    "comments": {
                                        "totalCount": 1,
                                        "nodes": [
                                            {
                                                "databaseId": 1,
                                                "body": "modelTier contradicts docs",
                                                "createdAt": "2026-01-01T00:00:00Z",
                                                "author": {"login": "bot"},
                                            },
                                        ],
                                    },
                                },
                            ],
                        },
                    },
                },
            }

        def fake_filter(nodes):
            return [node for node in nodes if node.get("isResolved") is False]

        def fake_transform(node):
            return {
                "thread_id": node.get("id"),
                "path": node.get("path"),
                "first_comment_body": node["comments"]["nodes"][0]["body"],
            }

        threads = mod._fetch_unresolved_threads_with_clients(
            "owner",
            "repo",
            1,
            fake_graphql,
            fake_filter,
            fake_transform,
        )

        query = queries[0][0]
        assert "path" in query
        assert "body" in query
        assert threads == [
            {
                "thread_id": "thread-1",
                "path": "a.py",
                "first_comment_body": "modelTier contradicts docs",
            },
        ]

    def test_fetch_failure_exits_3(self):
        mod = _load_module()

        def fake_graphql(query, variables):
            raise RuntimeError("network down")

        try:
            mod._fetch_unresolved_threads_with_clients(
                "owner",
                "repo",
                1,
                fake_graphql,
                lambda nodes: nodes,
                lambda node: node,
            )
        except SystemExit as exc:
            assert exc.code == 3
        else:
            raise AssertionError("expected SystemExit")

    def test_malformed_payload_exits_3(self):
        mod = _load_module()

        def fake_graphql(query, variables):
            return {"repository": {"pullRequest": {"reviewThreads": {"nodes": None}}}}

        try:
            mod._fetch_unresolved_threads_with_clients(
                "owner",
                "repo",
                1,
                fake_graphql,
                lambda nodes: nodes,
                lambda node: node,
            )
        except SystemExit as exc:
            assert exc.code == 3
        else:
            raise AssertionError("expected SystemExit")


class TestResolveLibDir:
    def test_resolve_lib_dir_prefers_copilot_plugin_root(self, monkeypatch):
        mod = _load_module()
        monkeypatch.setenv("COPILOT_PLUGIN_ROOT", "copilot-root")
        monkeypatch.delenv("CLAUDE_PLUGIN_ROOT", raising=False)
        monkeypatch.delenv("GITHUB_WORKSPACE", raising=False)
        monkeypatch.setattr(os.path, "isdir", lambda path: path == "copilot-root/lib")
        require(
            mod._resolve_lib_dir() == "copilot-root/lib",
            "Copilot plugin root lib did not win",
        )

    def test_resolve_lib_dir_failure_names_every_candidate(self, monkeypatch, capsys):
        mod = _load_module()
        monkeypatch.setenv("COPILOT_PLUGIN_ROOT", "copilot-root")
        monkeypatch.setenv("CLAUDE_PLUGIN_ROOT", "claude-root")
        monkeypatch.setenv("GITHUB_WORKSPACE", "workspace-root")
        monkeypatch.setattr(os.path, "isdir", lambda path: False)

        try:
            mod._resolve_lib_dir()
        except SystemExit as exc:
            assert exc.code == 2
        else:
            raise AssertionError("expected SystemExit")

        stderr = capsys.readouterr().err
        workspace_lib = os.path.join("workspace-root", "." + "claude", "lib")
        assert "copilot-root/lib" in stderr
        assert "claude-root/lib" in stderr
        assert workspace_lib in stderr

    def test_non_runtime_fetch_failure_exits_3(self):
        mod = _load_module()

        def fake_graphql(query, variables):
            raise TimeoutError("slow graphql")

        try:
            mod._fetch_unresolved_threads_with_clients(
                "owner",
                "repo",
                1,
                fake_graphql,
                lambda nodes: nodes,
                lambda node: node,
            )
        except SystemExit as exc:
            assert exc.code == 3
        else:
            raise AssertionError("expected SystemExit")

    def test_non_dict_graphql_response_exits_3(self):
        mod = _load_module()

        def fake_graphql(query, variables):
            return []

        try:
            mod._fetch_unresolved_threads_with_clients(
                "owner",
                "repo",
                1,
                fake_graphql,
                lambda nodes: nodes,
                lambda node: node,
            )
        except SystemExit as exc:
            assert exc.code == 3
        else:
            raise AssertionError("expected SystemExit")

    def test_malformed_page_info_exits_3(self):
        mod = _load_module()

        def fake_graphql(query, variables):
            return {
                "repository": {
                    "pullRequest": {
                        "reviewThreads": {"pageInfo": [], "nodes": []},
                    },
                },
            }

        try:
            mod._fetch_unresolved_threads_with_clients(
                "owner",
                "repo",
                1,
                fake_graphql,
                lambda nodes: nodes,
                lambda node: node,
            )
        except SystemExit as exc:
            assert exc.code == 3
        else:
            raise AssertionError("expected SystemExit")

    def test_falls_through_when_copilot_plugin_root_lib_missing(self, monkeypatch):
        """When COPILOT_PLUGIN_ROOT/lib does not exist, fall through to next candidate.

        Regression guard for issue #4270: when the Copilot CLI host sets
        COPILOT_PLUGIN_ROOT to the context-mode plugin path, its lib/ does not
        exist. The function must not exit 2 at that point; it must continue to
        CLAUDE_PLUGIN_ROOT or the relative-path fallback.
        """
        mod = _load_module()
        monkeypatch.setenv("COPILOT_PLUGIN_ROOT", "/wrong/context-mode/plugin")
        monkeypatch.setenv("CLAUDE_PLUGIN_ROOT", "claude-root")
        monkeypatch.delenv("GITHUB_WORKSPACE", raising=False)
        monkeypatch.setattr(
            os.path,
            "isdir",
            lambda path: path == "claude-root/lib",
        )
        assert mod._resolve_lib_dir() == "claude-root/lib"

    def test_falls_through_to_relative_path_when_all_env_vars_missing(self, monkeypatch, tmp_path):
        """Falls through to relative-path candidate when no env vars are set."""
        mod = _load_module()
        monkeypatch.delenv("COPILOT_PLUGIN_ROOT", raising=False)
        monkeypatch.delenv("CLAUDE_PLUGIN_ROOT", raising=False)
        monkeypatch.delenv("GITHUB_WORKSPACE", raising=False)
        monkeypatch.setattr(os.path, "isdir", lambda path: path == str(tmp_path))
        import importlib.util as ilu

        script_path = (
            Path(__file__).resolve().parents[3]
            / ".claude"
            / "skills"
            / "pr"
            / "scripts"
            / "cluster_threads.py"
        )
        spec = ilu.spec_from_file_location("_ct_fresh", script_path)
        _unused_mod = ilu.module_from_spec(spec)
        expected = os.path.abspath(os.path.join(str(script_path.parent), "..", "..", "..", "lib"))
        monkeypatch.setattr(os.path, "isdir", lambda path: path == expected)
        assert mod._resolve_lib_dir() == expected

    def test_exits_2_when_no_candidate_exists(self, monkeypatch):
        """Exits 2 when every candidate lib directory is absent."""
        mod = _load_module()
        monkeypatch.delenv("COPILOT_PLUGIN_ROOT", raising=False)
        monkeypatch.delenv("CLAUDE_PLUGIN_ROOT", raising=False)
        monkeypatch.delenv("GITHUB_WORKSPACE", raising=False)
        monkeypatch.setattr(os.path, "isdir", lambda path: False)
        try:
            mod._resolve_lib_dir()
        except SystemExit as exc:
            assert exc.code == 2
        else:
            raise AssertionError("expected SystemExit(2)")
