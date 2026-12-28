"""Replay GitHub Mac queue outcomes without making API requests."""

import unittest
from unittest.mock import patch

from tools import retry_macos as policy
from tools.package import VERSION


class RetryTests(unittest.TestCase):
    def setUp(self):
        self.repo = "owner/repo"
        tag = f"v{VERSION}"
        self.run = {
            "id": 42,
            "path": ".github/workflows/release.yml",
            "event": "push",
            "head_branch": tag,
            "head_repository": {"full_name": self.repo},
            "head_sha": "tagged",
            "run_attempt": 1,
            "conclusion": "failure",
        }
        self.job = {
            "id": 17,
            "name": "build (macos-26)",
            "conclusion": "cancelled",
            "runner_id": 0,
            "runner_name": "",
            "steps": [],
        }
        self.responses = {
            "actions/runs/42/attempts/1/jobs?per_page=100": {
                "total_count": 3,
                "jobs": [
                    self.job,
                    {"conclusion": "success"},
                    {"conclusion": "skipped"},
                ],
            },
            "check-runs/17/annotations": [{"message": policy.NO_RUNNER}],
            f"commits/{tag}": {"sha": "tagged"},
            "actions/runs/42": self.run.copy(),
        }
        self.enterContext(
            patch.object(policy, "api", self.responses.__getitem__)
        )
        self.command = self.enterContext(
            patch.object(policy.subprocess, "run")
        )

    def test_retries_failed_jobs_of_original_run(self):
        policy.retry(self.run, self.repo)
        self.command.assert_called_once_with(
            ["gh", "run", "rerun", "42", "--repo", self.repo, "--failed"],
            check=True,
        )

    def test_requires_confirmed_unassigned_mac(self):
        for change in (
            {"runner_id": 2},
            {"runner_name": "Mac"},
            {"steps": [{"conclusion": "failure"}]},
            {"name": "build (windows-2025)"},
            {"conclusion": "success"},
        ):
            with self.subTest(change=change):
                self.assertFalse(policy.only_timeouts([self.job | change]))
        self.responses["check-runs/17/annotations"] = []
        policy.retry(self.run, self.repo)
        self.command.assert_not_called()

    def test_mixed_failure_blocks_retry(self):
        failed = self.job | {"name": "validate", "conclusion": "failure"}
        self.assertFalse(policy.only_timeouts([self.job, failed]))

    def test_skips_other_runs_and_stops_at_cap(self):
        for change in (
            {"path": ".github/workflows/other.yml"},
            {"event": "pull_request"},
            {"conclusion": "cancelled"},
            {"head_repository": {"full_name": "fork/repo"}},
            {"head_branch": "main"},
            {"run_attempt": policy.MAX_ATTEMPTS},
        ):
            with self.subTest(change=change):
                policy.retry(self.run | change, self.repo)
        self.command.assert_not_called()

    def test_skips_moved_tag_or_new_attempt(self):
        policy.retry(self.run | {"head_sha": "old"}, self.repo)
        self.responses["actions/runs/42"]["run_attempt"] += 1
        policy.retry(self.run, self.repo)
        self.command.assert_not_called()

    def test_manual_main_build(self):
        self.run.update(event="workflow_dispatch", head_branch="main")
        policy.retry(self.run, self.repo)
        self.command.assert_called_once()
