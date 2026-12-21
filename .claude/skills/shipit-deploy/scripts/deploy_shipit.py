#!/usr/bin/env python3
"""Plan, push, and verify a Ship It deployment to stage or production.

Run from a mozilla-releng/shipit checkout. The script finds the git remote that
points at mozilla-releng/shipit, never force-pushes, and stops at the first
failed gate.
"""

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time

UPSTREAM_SLUG = "mozilla-releng/shipit"
TC_ROOT = "https://firefox-ci-tc.services.mozilla.com/"
ENVIRONMENTS = {
    "stage": {
        "branch": "dev",
        "frontend_bucket": "relengstatic-staging-shipitfrontend-static-website",
        "frontend_url": "https://shipit.staging.mozilla-releng.net/",
        "api_url": "https://api.shipit.staging.mozilla-releng.net",
    },
    "production": {
        "branch": "production",
        "frontend_bucket": "relengstatic-prod-shipitfrontend-static-website",
        "frontend_url": "https://shipit.mozilla-releng.net/",
        "api_url": "https://shipit-api.mozilla-releng.net",
    },
}
REQUIRED_CHECKS = ("Decision Task", "pre-commit-v1", "tests-api-python-312", "tests-frontend-node-26")
TEST_TASKS = ("tests-api-python-312", "tests-frontend-node-26")
IMAGE_REPOS = {
    "push-image-shipit-public": "docker.io/mozilla/releng-shipit-public",
    "push-image-shipit-admin": "docker.io/mozilla/releng-shipit-admin",
}
DEPLOY_TASKS = ("push-js-frontend", *IMAGE_REPOS)
TERMINAL_STATES = ("completed", "failed", "exception")
DECISION_TIMEOUT_SECONDS = 600
DECISION_POLL_SECONDS = 15
GROUP_TIMEOUT_SECONDS = 5400
GROUP_POLL_SECONDS = 60
PUSH_SLACK = dt.timedelta(seconds=60)
EPOCH = dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)
RUN_RE = re.compile(r"Run #\d+: (\S+) '([^']*)'")
EXIT_RE = re.compile(r"Exit Code: (\d+)")
BUNDLE_RE = re.compile(r"upload: build/assets/(index-[\w-]+\.(?:js|css)) to s3://")

REPO_DIR = None
REMOTE = None


def fail(message):
    raise SystemExit(f"STOP: {message}")


def git(*args, cwd=None):
    result = subprocess.run(["git", *args], cwd=cwd or REPO_DIR, capture_output=True, text=True)
    if result.returncode != 0:
        fail(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def detect_remote():
    override = os.environ.get("SHIPIT_REMOTE")
    if override:
        return override
    for name in git("remote").split():
        if UPSTREAM_SLUG in git("remote", "get-url", name):
            return name
    fail(f"no remote points at {UPSTREAM_SLUG}; set SHIPIT_REMOTE to that remote's name")


def is_ancestor(ancestor, descendant):
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", ancestor, descendant], cwd=REPO_DIR
    )
    return result.returncode == 0


def gh_json(path):
    result = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    if result.returncode != 0:
        fail(f"gh api {path} failed: {result.stderr.strip()}")
    return json.loads(result.stdout)


def taskcluster(*args):
    env = {**os.environ, "TASKCLUSTER_ROOT_URL": TC_ROOT}
    result = subprocess.run(["taskcluster", *args], capture_output=True, text=True, env=env)
    if result.returncode != 0:
        fail(f"taskcluster {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def github_time(value):
    if not value:
        return EPOCH
    return dt.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)


def check_runs(sha, latest_only=False):
    suffix = "?filter=latest&per_page=100" if latest_only else "?per_page=100"
    return gh_json(f"repos/{UPSTREAM_SLUG}/commits/{sha}/check-runs{suffix}")["check_runs"]


def newest_decision(sha, since=EPOCH):
    runs = check_runs(sha) + check_runs(sha, latest_only=True)
    decisions = [
        run
        for run in runs
        if run["name"] == "Decision Task" and github_time(run.get("started_at")) >= since
    ]
    if not decisions:
        return None
    newest = max(decisions, key=lambda run: github_time(run.get("started_at")))
    return newest["external_id"]


def required_check_problems(sha):
    newest = {}
    for run in check_runs(sha):
        name = run["name"]
        if name not in newest or github_time(run.get("started_at")) > github_time(
            newest[name].get("started_at")
        ):
            newest[name] = run
    problems = []
    for name in REQUIRED_CHECKS:
        run = newest.get(name)
        if run is None:
            problems.append(f"{name} missing")
        elif run["status"] != "completed" or run["conclusion"] != "success":
            problems.append(f"{name} is {run['status']}/{run['conclusion']}")
    return problems


def resolve_target(branch, explicit_target):
    git(
        "fetch",
        REMOTE,
        f"+refs/heads/main:refs/remotes/{REMOTE}/main",
        f"+refs/heads/{branch}:refs/remotes/{REMOTE}/{branch}",
    )
    main_sha = git("rev-parse", f"{REMOTE}/main")
    deploy_sha = git("rev-parse", f"{REMOTE}/{branch}")
    target = git("rev-parse", "--verify", f"{explicit_target or main_sha}^{{commit}}")
    if not is_ancestor(target, main_sha):
        fail(f"{target} is not on {REMOTE}/main; refusing to deploy it")
    if not is_ancestor(deploy_sha, target):
        fail(
            f"{REMOTE}/{branch} ({deploy_sha[:9]}) has commits that {target[:9]} lacks, "
            "so the push would not be a fast-forward. Stop and ask the user."
        )
    return target, deploy_sha


def plan(env_name, explicit_target):
    branch = ENVIRONMENTS[env_name]["branch"]
    target, deploy_sha = resolve_target(branch, explicit_target)
    print(f"environment: {env_name} (branch {branch})")
    print(f"target: {target} (on {REMOTE}/main)")
    print(f"{REMOTE}/{branch} is at: {deploy_sha}")
    if target == deploy_sha:
        decision = newest_decision(target)
        print(f"ALREADY DEPLOYED: {REMOTE}/{branch} is at the target. Nothing to push.")
        print(f"Latest Decision Task for this commit: {decision or 'none found'}")
        return target, False
    commits = git("-c", "log.showSignature=false", "log", "--oneline", f"{deploy_sha}..{target}")
    print(f"Commits that would deploy:\n{commits}")
    problems = required_check_problems(target)
    if problems:
        fail("required checks are not green on the target: " + "; ".join(problems))
    print("CI gate: all required checks are success.")
    return target, True


def wait_for_decision(target, pushed_at):
    since = pushed_at - PUSH_SLACK
    deadline = time.monotonic() + DECISION_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        decision = newest_decision(target, since)
        if decision:
            return decision
        time.sleep(DECISION_POLL_SECONDS)
    fail(f"no Decision Task started after the push within {DECISION_TIMEOUT_SECONDS // 60} minutes")


def push(env_name, explicit_target, dry_run, confirm_sha):
    branch = ENVIRONMENTS[env_name]["branch"]
    target, needs_push = plan(env_name, explicit_target)
    if not needs_push:
        return
    refspec = f"{target}:refs/heads/{branch}"
    dry = subprocess.run(
        ["git", "push", "--dry-run", REMOTE, refspec], cwd=REPO_DIR, capture_output=True, text=True
    )
    if dry.returncode != 0:
        fail(f"dry-run push failed: {dry.stderr.strip()}")
    print(f"dry run ok: {dry.stderr.strip()}")
    if dry_run:
        print("Dry run only; nothing pushed.")
        return
    if env_name == "production" and confirm_sha != target:
        fail(f"a production push needs --confirm-sha {target}, the exact commit the user approved")
    pushed_at = dt.datetime.now(dt.timezone.utc)
    real = subprocess.run(["git", "push", REMOTE, refspec], cwd=REPO_DIR, capture_output=True, text=True)
    if real.returncode != 0:
        fail(f"push failed: {real.stderr.strip()}")
    print(f"pushed: {real.stderr.strip()}")
    decision = wait_for_decision(target, pushed_at)
    print(f"DECISION_TASK_ID={decision}")
    print(f"Next: python3 .claude/skills/shipit-deploy/scripts/deploy_shipit.py verify {decision} --environment {env_name}")


def group_tasks(decision_task_id):
    rows = []
    for line in taskcluster("group", "list", decision_task_id, "--all").splitlines():
        parts = line.split()
        if len(parts) >= 3:
            rows.append({"id": parts[0], "name": " ".join(parts[1:-1]), "state": parts[-1]})
    return rows


def wait_for_group(decision_task_id):
    deadline = time.monotonic() + GROUP_TIMEOUT_SECONDS
    while True:
        tasks = group_tasks(decision_task_id)
        decision = [task for task in tasks if task["name"] == "Decision Task"]
        settled = decision and decision[0]["state"] in TERMINAL_STATES
        if settled and all(task["state"] in TERMINAL_STATES for task in tasks):
            return tasks
        if time.monotonic() > deadline:
            fail(f"group {decision_task_id} did not finish within {GROUP_TIMEOUT_SECONDS // 60} minutes")
        unfinished = sum(task["state"] not in TERMINAL_STATES for task in tasks)
        print(f"waiting: {unfinished} of {len(tasks)} tasks not finished", flush=True)
        time.sleep(GROUP_POLL_SECONDS)


def log_problems(expected_marker, log):
    problems = []
    if expected_marker not in log:
        problems.append(f"log lacks {expected_marker}")
    exits = EXIT_RE.findall(log)
    if not exits or exits[-1] != "0":
        problems.append(f"last exit code is {exits[-1] if exits else 'missing'}")
    return problems


def verify(env_name, decision_task_id):
    config = ENVIRONMENTS[env_name]
    tasks = wait_for_group(decision_task_id)
    ids = {task["name"]: task["id"] for task in tasks}
    problems = [
        f"{task['name']} group state is {task['state']}"
        for task in tasks
        if task["state"] != "completed"
    ]
    frontend_log = ""
    for name in (*TEST_TASKS, *DEPLOY_TASKS):
        if name not in ids:
            problems.append(f"{name} is not in the group")
            continue
        runs = RUN_RE.findall(taskcluster("task", "status", ids[name], "--all-runs"))
        last_run = runs[-1] if runs else None
        print(f"{name} ({ids[name]}): last run {last_run}")
        if last_run != ("completed", "completed"):
            problems.append(f"{name} last run is {last_run}")
        if name not in DEPLOY_TASKS:
            continue
        log = taskcluster("task", "log", ids[name])
        if name == "push-js-frontend":
            frontend_log = log
            expected = f"s3://{config['frontend_bucket']}/index.html"
        else:
            expected = IMAGE_REPOS[name]
        problems.extend(f"{name}: {problem}" for problem in log_problems(expected, log))
    if frontend_log:
        bundles = sorted(set(BUNDLE_RE.findall(frontend_log)))
        print("Expected live bundles: " + ", ".join(bundles))
    print(f"Live site to check: {config['frontend_url']} (API {config['api_url']}/__heartbeat__)")
    if problems:
        print("NOT VERIFIED:")
        for problem in problems:
            print(f"  - {problem}")
        raise SystemExit(1)
    print(f"VERIFIED: group {decision_task_id} completed and the deploy logs show the expected uploads.")


def main():
    global REPO_DIR, REMOTE
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    environments = sorted(ENVIRONMENTS)
    plan_parser = commands.add_parser("plan", help="check the gates and show what a push would deploy")
    plan_parser.add_argument("--environment", choices=environments, default="stage")
    plan_parser.add_argument("--target", help="commit on upstream main to deploy (default: its head)")
    push_parser = commands.add_parser("push", help="check the gates, push, and find the Decision Task")
    push_parser.add_argument("--environment", choices=environments, default="stage")
    push_parser.add_argument("--target", help="commit on upstream main to deploy (default: its head)")
    push_parser.add_argument("--dry-run", action="store_true", help="stop after the dry-run push")
    push_parser.add_argument("--confirm-sha", help="required for production: the exact target SHA")
    verify_parser = commands.add_parser("verify", help="wait for a deploy group and check its results")
    verify_parser.add_argument("decision_task_id")
    verify_parser.add_argument("--environment", choices=environments, default="stage")
    args = parser.parse_args()

    REPO_DIR = os.environ.get("SHIPIT_REPO_DIR") or git("rev-parse", "--show-toplevel", cwd=os.getcwd())
    REMOTE = detect_remote()
    if args.command == "plan":
        plan(args.environment, args.target)
    elif args.command == "push":
        push(args.environment, args.target, args.dry_run, args.confirm_sha)
    else:
        verify(args.environment, args.decision_task_id)


if __name__ == "__main__":
    sys.exit(main())
