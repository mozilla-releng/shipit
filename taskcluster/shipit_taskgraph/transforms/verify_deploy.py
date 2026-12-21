# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.

"""
Deploy check environment variables
"""


from taskgraph.transforms.base import TransformSequence

transforms = TransformSequence()


@transforms.add
def set_deployed_environment(config, jobs):
    """Point the check at the environment this push deploys.

    Environments without a frontend-url in the deploy config are skipped.
    Production has none yet.
    """
    for job in jobs:
        if not config.params.get("deploy"):
            continue
        deploy_config = config.graph_config["deploy"][config.params["deployment_branch"]]
        if "frontend-url" not in deploy_config:
            continue
        env = job["worker"].setdefault("env", {})
        env.update({
            "FRONTEND_URL": deploy_config["frontend-url"],
            "SHIPIT_API_URL": deploy_config["shipit-api-url"],
        })
        yield job
