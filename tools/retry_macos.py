"""Retry a release run only when GitHub failed to assign Mac hosts."""

import json
import os
import re
import subprocess
from pathlib import Path

MAX_ATTEMPTS = 5
NO_RUNNER = "The job was not acquired by Runner of type hosted"


def api(path):
    repo = os.environ["GITHUB_REPOSITORY"]
    return json.loads(
        subprocess.check_output(["gh", "api", f"repos/{repo}/{path}"])
    )


def eligible(run, repo):
    if (
        run["path"] != ".github/workflows/release.yml"
        or run["head_repository"]["full_name"] != repo
        or run["conclusion"] != "failure"
        or run["run_attempt"] >= MAX_ATTEMPTS
    ):
        return False
    ref = run["head_branch"]
    if run["event"] == "workflow_dispatch":
        return ref == "main"
    return run["event"] == "push" and bool(
        re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", ref)
    )


def only_timeouts(jobs):
    lost = False
    for job in jobs:
        if job["conclusion"] in ("success", "skipped"):
            continue
        if (
            job["conclusion"] not in ("cancelled", "failure")
            or not job["name"].startswith("build (macos-")
            or job.get("runner_id")
            or job.get("runner_name")
            or job.get("steps")
        ):
            return False
        notes = api(f"check-runs/{job['id']}/annotations")
        if not any(NO_RUNNER in note["message"] for note in notes):
            return False
        lost = True
    return lost


def retry(run, repo):
    if not eligible(run, repo):
        return "Run is outside the retry policy or reached the attempt limit."
    run_id = int(run["id"])
    path = f"actions/runs/{run_id}"
    jobs = api(f"{path}/attempts/{run['run_attempt']}/jobs?per_page=100")
    if jobs["total_count"] != len(jobs["jobs"]) or not only_timeouts(
        jobs["jobs"]
    ):
        return "No isolated Mac runner timeout."
    if run["event"] == "push":
        if api(f"commits/{run['head_branch']}")["sha"] != run["head_sha"]:
            return "The tag moved."
    latest = api(path)
    if (
        latest["run_attempt"] != run["run_attempt"]
        or latest["conclusion"] != "failure"
    ):
        return "Another attempt already started."
    subprocess.run(
        ["gh", "run", "rerun", str(run_id), "--repo", repo, "--failed"],
        check=True,
    )
    return f"Requested attempt {run['run_attempt'] + 1} of {MAX_ATTEMPTS}."


if __name__ == "__main__":
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    print(retry(event["workflow_run"], os.environ["GITHUB_REPOSITORY"]))
