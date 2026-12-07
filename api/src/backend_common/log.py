# -*- coding: utf-8 -*-
# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at http://mozilla.org/MPL/2.0/.

import logging
import os
import sys

import sentry_sdk
from dockerflow.logging import MozlogFormatter
from sentry_sdk.integrations.logging import LoggingIntegration, ignore_logger_for_events
from sentry_sdk.integrations.starlette import StarletteIntegration


def init_app(app):
    """
    Init logger from a Flask Application
    """
    configure_logging()
    # Log to sentry
    environment = app.app.config.get("APP_CHANNEL")
    sentry_dsn = app.app.config.get("SENTRY_DSN")
    if environment and sentry_dsn:
        configure_sentry(environment, sentry_dsn)


HEARTBEAT_PATHS = ("/__heartbeat__", "/__lbheartbeat__")


class HeartbeatFilter(logging.Filter):
    """Drop uvicorn access log entries for the dockerflow heartbeat endpoints"""

    def filter(self, record):
        # uvicorn.access records have args (client_addr, method, path, http_version, status)
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            return args[2].split("?", 1)[0] not in HEARTBEAT_PATHS
        return True


def configure_logging():
    if os.environ.get("APP_CHANNEL") == "local":
        # The docker-compose healthcheck hits the heartbeat every few seconds
        logging.getLogger("uvicorn.access").addFilter(HeartbeatFilter())
    handler = logging.StreamHandler(sys.stdout)
    level = logging.DEBUG if os.environ.get("DEBUG") else logging.INFO
    if os.environ.get("LOG_FORMAT") == "plain":
        handler.setFormatter(logging.Formatter(fmt="%(asctime)s - %(levelname)s: %(message)s"))
        # The request.summary logger heavily uses the `extra` dict. As a result
        # the default formatter prints only empty messages.
        summary_logger = logging.getLogger("request.summary")
        summary_logger.setLevel(logging.ERROR)
    else:
        handler.setFormatter(MozlogFormatter())
    logging.root.addHandler(handler)
    logging.root.setLevel(level)


def configure_sentry(environment, sentry_dsn):
    # dockerflow logs exceptions as error, including those that turn into a 4xx
    # Tell sentry to not create alert from those, we'll get one for actual errors
    ignore_logger_for_events("request.summary")
    # connexion logs at error level when a request carries a query parameter or
    # body property that matches a function argument but isn't in the spec for
    # that operation (e.g. `GET /releases/foo?name=bar`).  That's client input,
    # not a server bug, and the request is still handled normally.
    ignore_logger_for_events("connexion.decorators.parameter")
    sentry_sdk.init(
        dsn=sentry_dsn,
        environment=environment,
        integrations=[
            # Turn error logs into sentry events, and don't send log records
            # to sentry as Sentry Logs.
            LoggingIntegration(level=None, event_level=logging.ERROR),
            StarletteIntegration(),
        ],
        auto_enabling_integrations=False,
    )
