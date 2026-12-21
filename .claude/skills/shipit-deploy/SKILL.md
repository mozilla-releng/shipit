---
name: shipit-deploy
description: >-
  Deploy Ship It (mozilla-releng/shipit) to stage or production by pushing
  upstream main to the environment's deployment branch, then verify the
  Taskcluster deploy tasks and the live site. TRIGGER when the user asks to
  deploy shipit to stage, staging, dev, or production, or to push main to dev or
  production. Do NOT use for PR or CI-only work, or for other repositories.
allowed-tools: Bash, ToolSearch
argument-hint: "[stage|production] [--target <sha on upstream main>]"
---

# Deploy Ship It

Taskcluster deploys Ship It when a commit lands on an environment's branch of
`mozilla-releng/shipit`. Each push runs the CI graph, and at level 3 the deploy
tasks publish the backend images and the frontend build.

| Environment | Branch | Frontend | API |
| --- | --- | --- | --- |
| `stage` | `dev` | https://shipit.staging.mozilla-releng.net/ | https://api.shipit.staging.mozilla-releng.net |
| `production` | `production` | https://shipit.mozilla-releng.net/ | https://shipit-api.mozilla-releng.net |

The helper is `scripts/deploy_shipit.py` in this skill's directory. It needs
`python3`, `git`, `gh` (authenticated), and the `taskcluster` CLI. Run it from
inside a checkout of `mozilla-releng/shipit`. It finds the remote whose URL
contains `mozilla-releng/shipit`. Set `SHIPIT_REMOTE` to name that remote if
detection fails.

The helper never force-pushes, pushes only to the chosen environment's branch,
and stops at the first failed gate. Commands below use
`$SKILL=.claude/skills/shipit-deploy/scripts/deploy_shipit.py`.

## 1. Plan and check the gates

```bash
python3 $SKILL plan --environment <stage|production>
```

It fetches the remote and checks:

- The target (default: head of `main` on the upstream remote) is on that `main`.
- The environment branch is an ancestor of the target, so the push is a fast-forward.
- Required checks on the target are `success`: `Decision Task`, `pre-commit-v1`,
  `tests-api-python-312`, `tests-frontend-node-26`.

If the branch is already at the target, it prints `ALREADY DEPLOYED` and the latest
Decision Task. Show the commit list that would deploy in your reply.

## 2. Push

```bash
python3 $SKILL push --environment stage
```

For `stage`, the request to deploy is the approval to push. Do not ask again.

For `production`, ask the user to confirm the exact target SHA from step 1 first,
then run:

```bash
python3 $SKILL push --environment production --confirm-sha <target-sha>
```

The helper refuses a production push unless `--confirm-sha` matches the target.
`--dry-run` stops after the dry-run push.

The helper runs a dry-run push, then the real push, then waits up to 10 minutes
for the new Decision Task. It prints `DECISION_TASK_ID=<id>`.

If the push fails with an SSH or key-authentication error, stop and report the
failed command and its error. Do not switch remotes or protocols to get around it.

## 3. Verify

```bash
python3 $SKILL verify <DECISION_TASK_ID> --environment <stage|production>
```

The helper waits for every task in the group to finish, up to 90 minutes. Then it
checks that:

- The two test tasks and the three deploy tasks (`push-js-frontend`,
  `push-image-shipit-public`, `push-image-shipit-admin`) have a last run of
  `completed` for both the run status and the resolution.
- `push-js-frontend` uploads `index.html` to the environment's frontend bucket.
- The image tasks push `docker.io/mozilla/releng-shipit-{public,admin}`.
- The last `Exit Code` in each deploy log is 0.

It prints the `index-*.js` and `index-*.css` bundles the live site should serve,
and the URLs to check in step 4. A group that reports `completed` is not enough on
its own, so use `verify`'s result. Exit code 1 with `NOT VERIFIED` means stop and
report.

## 4. Check the live site

Use a browser tool if one is available. Load the frontend URL and check:

- The browser console shows no errors.
- No network request returns 4xx or 5xx.
- The `index-*.js` and `index-*.css` bundles from step 3 return 200.
- `<API>/__heartbeat__` returns 200.
- The page renders its main content.

Logging in is not needed for this read-only check. If no browser tool is
available, report that and check the bundles and the heartbeat with the CLI or
`curl` instead.

## 5. Report

Include the environment, the target SHA, the commit range, the Decision Task ID,
each task's final state, the verified bundle names, and the live-check result.
Name anything you did not verify.

## Stop conditions

Stop and report, without trying a different approach, when:

- A gate fails: the target is not on upstream `main`, the push would not be a
  fast-forward, or a required check is not `success`.
- The push is rejected or fails authentication.
- No Decision Task appears within 10 minutes.
- `verify` prints `NOT VERIFIED`.
- The live site shows console errors, 4xx or 5xx responses, or missing bundles.

Never force-push. Never edit files as part of a deploy.

## Known gaps

- The production path has not been run through this skill. The production bucket
  and branch come from `taskcluster/config.yml`. If production's task names differ
  from stage's, `verify` reports them as missing. Check the group by hand before
  trusting a pass.
- The README's Production section describes a Jenkins canary and a "CloudOps
  Stage" gate. This repo has no config for either, and the skill does not check
  them.
- The Dev section of the README lists a Product Details URL and log links. The
  skill does not check those.
