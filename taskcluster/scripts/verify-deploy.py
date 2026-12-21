#!/usr/bin/env python3
"""Check a Ship It deployment: the frontend, the assets it references, and the API heartbeat."""

import os
import re
import sys
import time
import urllib.error
import urllib.request

ASSET_RE = re.compile(r"/assets/(index-[\w-]+\.(?:js|css))")
ATTEMPTS = 6
RETRY_SECONDS = 20


def get(url):
    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, ""
    except urllib.error.URLError as error:
        return None, str(error.reason)


def get_with_retries(url):
    for attempt in range(1, ATTEMPTS + 1):
        status, body = get(url)
        if status == 200:
            return status, body
        print(f"{url}: status {status} (attempt {attempt}/{ATTEMPTS})", flush=True)
        if attempt < ATTEMPTS:
            time.sleep(RETRY_SECONDS)
    return status, body


def check_frontend(frontend_url):
    status, html = get_with_retries(frontend_url)
    if status != 200:
        return [f"{frontend_url} returned {status}"]
    assets = sorted(set(ASSET_RE.findall(html)))
    problems = []
    if not any(asset.endswith(".js") for asset in assets) or not any(
        asset.endswith(".css") for asset in assets
    ):
        problems.append("index.html does not reference both an index-*.js and an index-*.css bundle")
    for asset in assets:
        asset_url = f"{frontend_url.rstrip('/')}/assets/{asset}"
        asset_status, _ = get_with_retries(asset_url)
        if asset_status == 200:
            print(f"ok {asset_url}")
        else:
            problems.append(f"{asset_url} returned {asset_status}")
    return problems


def check_api(api_url):
    heartbeat_url = f"{api_url.rstrip('/')}/__heartbeat__"
    status, _ = get_with_retries(heartbeat_url)
    if status == 200:
        return []
    return [f"{heartbeat_url} returned {status}"]


def main():
    frontend_url = os.environ["FRONTEND_URL"]
    api_url = os.environ["SHIPIT_API_URL"]
    problems = check_frontend(frontend_url) + check_api(api_url)
    if problems:
        print("NOT VERIFIED:")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print(f"VERIFIED: {frontend_url} references only assets that return 200, and the API heartbeat returns 200.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
