Ship It API and Frontend
========================

Ship It is Mozilla's internal tool for managing the releases of Firefox and other products.

Local Development
-----------------

First time setup
~~~~~~~~~~~~~~~~

1. Install ``taskcluster`` mozilla's task execution framework. Get the latest `Taskcluster shell client here <https://github.com/taskcluster/taskcluster/tree/main/clients/client-shell#readme>`__.
2.  Go to https://github.com/settings/tokens and generate a new token that has no scope at all. It will show as ``public access``. This token is just used to fetch commit and branch info. **COPY AND STORE THE TOKEN FOR LATER USE**
3. Run ``source startup.sh``. Confirm the Taskcluster client that opens in your browser, and provide your Github token when prompted. Initializing the database can take some time, the first time. You may have to ``Ctrl+C`` and ``docker-compose up`` a second time to get in a stable state.
4. Go to https://localhost:8015 (the API endpoint), https://localhost:8010 (the frontend one), and https://localhost:8016 (the public API one) and accept the TLS security warning (untrusted certificate). If you don't do so on all 3 ports, you may end up with the API that drops request to the API because of `CORS <https://developer.mozilla.org/en-US/docs/Web/HTTP/CORS>`__.

Subsequent Runs
~~~~~~~~~~~~~~~

Run: ``source startup.sh``

You should be all set to kick off some staging releases. The script will detect if your Taskcluster client has expired and automatically create a new one.

Running an Interactive Flask Shell for Development
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

This section describes how to create an interactive shell environment for the Flask applications, which is useful for development and testing purposes.

Setting up for the Admin API:

1. Define the container in which the Flask application is running

::

    export SHIPIT_API_CONTAINER="shipit-api-1"

2. Access the Docker container's interactive shell

::

    docker exec -it "$SHIPIT_API_CONTAINER" /bin/bash

3. Once inside the container, set the environment variable for the Flask application and start the interactive Flask shell using uv

::

    export FLASK_APP="shipit_api.admin.flask:flask_app"
    uv run flask shell

Setting up for the Public API:

1. Define the container in which the Flask application is running

::

    export SHIPIT_API_CONTAINER="shipit-public-1"

2. Access the Docker container's interactive shell

::

    docker exec -it "$SHIPIT_API_CONTAINER" /bin/bash

3. Once inside the container, set the environment variable for the Flask application and start the interactive Flask shell using uv

::

    export FLASK_APP="shipit_api.public.flask:flask_app"
    uv run flask shell

To provide all required sign offs on xpi releases
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

``XPI_LAX_SIGN_OFF=true`` enables a single person to provide all required sign offs on xpi releases.
It is enabled on the dev environment via the ``XPI_LAX_SIGN_OFF`` env var in `cloudops-infra <https://github.com/mozilla-services/cloudops-infra/blob/655be31ecf4db7e42d51884b2300ee296fc49dd7/projects/shipitapi/k8s/values/values.yaml#L26>`_.
When running locally, add ``XPI_LAX_SIGN_OFF=true`` to the docker-compose.yml file in ``services.api.environment``.
This setting cannot be enabled in production.

To rebuild product-details
~~~~~~~~~~~~~~~~~~~~~~~~~~

product-details rely on a `pulse queue <https://github.com/mozilla-releng/shipit/blob/df379442c32baa7931767b058840bbb293135010/api/src/shipit_api/admin/api.py#L229>`__, which makes local test tricky.
This pulse queue is then consumed by `worker.py <https://github.com/mozilla-releng/shipit/blob/df379442c32baa7931767b058840bbb293135010/api/src/shipit_api/admin/worker.py#L42>`__. Although, there's a
way to bypass the need for a pulse queue.

1. Define the container in which the api application is running

::

    export SHIPIT_API_CONTAINER="shipit-api-1"

2. Access the Docker container's interactive shell

::

    docker exec -it "$SHIPIT_API_CONTAINER" /bin/bash

3. ``uv run shipit_rebuild_product_details --database-url="postgresql://shipituser:shipitpassword@db/shipitdb" --channel local``

4. This will ask you for some GitHub credentials. You can provide them if you want to update https://github.com/mozilla-releng/product-details. That said, you can also ``Ctrl+C`` and inspect the content of `/tmp/product-details` in the docker container. Changes are done here before they pushed to the git repo.

⚠️ If you decide to provide GitHub credentials, remember that GitHub accounts that enabled 2-factor-authentication have to provide a GitHub token
instead of their regular password. Instructions to generate a token are found above. This time tough, grant the ``public_repo`` scope.

Troubleshooting
~~~~~~~~~~~~~~~

**"Are you connected to the VPN?"**

You may see the error message ``Error contacting Shipit backend: Error: Network Error. Are you connected to the VPN?``. Be warned this is just a generic message and you don't have to
be connected to the VPN when locally running the instance. This error message can be misleading. Always look at the Firefox developer console, on the "network" tab to check what error
message the API actually returned. If you end up getting a CORS error, then redo the "first setup"

**docker-compose up just doesn't manage to start properly**

The easiest way is to purge docker and the local repository.

1. Stop any shipit docker container displayed by ``docker container ls``
1. Remove any shipit volume displayed by ``docker volume ls``
1. Purge the local repository of any file not tracked by git: ``git clean -fdx``

Deployed Environments
---------------------

We have a number of deployed Ship It environments. Each one is deployed as part of CI on a particular branch. The backend is two Docker images, `docker.io/mozilla/releng-shipit-admin <https://hub.docker.com/r/mozilla/releng-shipit-admin>`_ and `docker.io/mozilla/releng-shipit-public <https://hub.docker.com/r/mozilla/releng-shipit-public>`_. Each push tags them with the branch name (for example ``dev`` or ``production``), and also adds an archive tag ``<branch>-<YYYYmmddHHMMSS>``. Each frontend has its own S3 bucket. Below are further details about each:


Production
----------
Deploys in response to pushes to the ``production`` branch, if the ``CloudOps Stage`` deployment in successful (see below).

- Backend URL: https://shipit-api.mozilla-releng.net
- Backend Docker images, tag ``production``: `docker.io/mozilla/releng-shipit-admin <https://hub.docker.com/r/mozilla/releng-shipit-admin?tag=production>`_ and `docker.io/mozilla/releng-shipit-public <https://hub.docker.com/r/mozilla/releng-shipit-public?tag=production>`_
- Taskcluster Secret: project/releng/shipit/deploy
- Taskcluster Client ID: project/releng/shipit/production
- Frontend URL: https://shipit.mozilla-releng.net/
- Frontend S3 bucket: ``relengstatic-prod-shipitfrontend-static-website``
- Product Details URL: https://product-details.mozilla.org
- Logs: https://console.cloud.google.com/logs/query?project=moz-fx-shipitapi-prod-5cb2 (ask CloudOps for access)

When a production deployment begins, Jenkins first deploys to the canary environment. If that deployment succeeds, the deployment proceeds. If it fails, the deployment is aborted.

Dev
-------
Deploys in response to pushes to the ``dev`` branch.

- Backend URL: https://api.shipit.staging.mozilla-releng.net
- Backend Docker images, tag ``dev``: `docker.io/mozilla/releng-shipit-admin <https://hub.docker.com/r/mozilla/releng-shipit-admin?tag=dev>`_ and `docker.io/mozilla/releng-shipit-public <https://hub.docker.com/r/mozilla/releng-shipit-public?tag=dev>`_
- Taskcluster Secret: project/releng/shipit/deploy
- Taskcluster Client ID: project/releng/shipit/production (yes, the same as production)
- Frontend URL: https://shipit.staging.mozilla-releng.net/
- Frontend S3 bucket: ``relengstatic-staging-shipitfrontend-static-website``
- Product Details URL: https://product-details.staging.mozilla-releng.net
- Public API URL: https://public-dev.shipitapi.nonprod.cloudops.mozgcp.net
- Logs: https://console.cloud.google.com/logs/query?project=moz-fx-shipitapi-nonprod-2690 (ask CloudOps for access)


FAQ
---

How to deploy `main` branch to `production`?
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
::

    # clone the repo, if not already
    $ git clone https://github.com/mozilla-releng/shipit.git
    # (optional) one can run dry-run to check changes beforehand
    $ git push --dry-run origin main:production
    # in git, the upstream remote defaults to `origin`
    $ git push origin main:production
