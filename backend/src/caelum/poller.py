import json
import time
from typing import Any

import httpx

from caelum.nws import FeedError

FEED_URL = "https://api.weather.gov/alerts/active"
FEED_PARAMS = {"region_type": "land"}
STALL_TIMEOUT_SECONDS = 10
DOWNLOAD_TIMEOUT_SECONDS = 30
MAX_FEED_BYTES = 20 * 1024 * 1024


def create_client(contact: str) -> httpx.Client:
    return httpx.Client(
        headers={
            "User-Agent": f"caelum ({contact})",
            "Accept": "application/geo+json",
        },
        timeout=STALL_TIMEOUT_SECONDS,
    )


def download_feed(client: httpx.Client) -> bytes:
    deadline = time.monotonic() + DOWNLOAD_TIMEOUT_SECONDS
    body = bytearray()
    try:
        with client.stream("GET", FEED_URL, params=FEED_PARAMS) as response:
            if response.status_code != httpx.codes.OK:
                raise FeedError(f"NWS answered with status {response.status_code}")
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > MAX_FEED_BYTES:
                    raise FeedError(f"feed is larger than {MAX_FEED_BYTES} bytes")
                if time.monotonic() > deadline:
                    raise FeedError(f"download took over {DOWNLOAD_TIMEOUT_SECONDS} seconds")
    except httpx.HTTPError as error:
        raise FeedError(f"request failed: {error!r}") from error
    return bytes(body)


def fetch_feed(client: httpx.Client) -> dict[str, Any]:
    try:
        feed = json.loads(download_feed(client))
    except (ValueError, RecursionError) as error:
        raise FeedError("feed is not valid JSON") from error

    features = feed.get("features") if isinstance(feed, dict) else None
    if not isinstance(features, list):
        raise FeedError("feed has no list of alerts")
    if not features:
        raise FeedError("feed is empty")
    return feed
