from __future__ import annotations

import json
import subprocess

REPO = "repos/TuckerBrewer12/BirdieEyeView"
PAGE_SIZE = 100


def get(path: str) -> dict | list:
    reply = subprocess.run(["gh", "api", f"{REPO}/{path}"], check=True, capture_output=True, text=True)
    return json.loads(reply.stdout)


def get_all(path: str, key: str | None = None) -> list[dict]:
    items: list[dict] = []
    page = 1
    while True:
        reply = get(f"{path}{'&' if '?' in path else '?'}per_page={PAGE_SIZE}&page={page}")
        batch = reply[key] if key else reply
        items += batch
        if len(batch) < PAGE_SIZE:
            return items
        page += 1
