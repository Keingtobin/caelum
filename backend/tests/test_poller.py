import gzip
import json
from collections.abc import Callable

import httpx
import pytest

from caelum import poller
from caelum.nws import FeedError
from caelum.poller import create_client, fetch_feed


def client_answering(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def client_returning(**response) -> httpx.Client:
    return client_answering(lambda request: httpx.Response(**response))


def test_create_client_identifies_itself():
    client = create_client("someone@example.com")

    assert client.headers["User-Agent"] == "caelum (someone@example.com)"


def test_fetch_feed_returns_the_feed(sample_feed):
    client = client_returning(status_code=200, json=sample_feed)

    assert fetch_feed(client) == sample_feed


def test_fetch_feed_requests_active_land_alerts(sample_feed):
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json=sample_feed)

    fetch_feed(client_answering(handler))

    assert [str(request.url) for request in requests] == [
        "https://api.weather.gov/alerts/active?region_type=land"
    ]


@pytest.mark.parametrize("status_code", [301, 403, 404, 429, 500, 503])
def test_fetch_feed_rejects_error_statuses(sample_feed, status_code):
    client = client_returning(status_code=status_code, json=sample_feed)

    with pytest.raises(FeedError, match=str(status_code)):
        fetch_feed(client)


@pytest.mark.parametrize("content, message", [
    (b"<html>Down for maintenance</html>", "not valid JSON"),
    (b'{"features": [', "not valid JSON"),
    (b"\xff\xfe\xfa", "not valid JSON"),
    (b"", "not valid JSON"),
    (b"[]", "no list of alerts"),
    (b"null", "no list of alerts"),
    (b"{}", "no list of alerts"),
    (b'{"features": null}', "no list of alerts"),
    (b'{"features": []}', "empty"),
])
def test_fetch_feed_rejects_unusable_content(content, message):
    client = client_returning(status_code=200, content=content)

    with pytest.raises(FeedError, match=message):
        fetch_feed(client)


@pytest.mark.parametrize("error", [
    httpx.ConnectError("no route"),
    httpx.ReadTimeout("silent"),
    httpx.RemoteProtocolError("cut off"),
])
def test_fetch_feed_turns_network_failures_into_feed_errors(error):
    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    with pytest.raises(FeedError, match="request failed"):
        fetch_feed(client_answering(handler))


def test_fetch_feed_limits_size_after_decompression(monkeypatch):
    monkeypatch.setattr(poller, "MAX_FEED_BYTES", 10_000)
    compressed = gzip.compress(json.dumps({"features": ["x" * 50_000]}).encode())
    assert len(compressed) < 10_000

    client = client_returning(
        status_code=200, content=compressed, headers={"Content-Encoding": "gzip"}
    )

    with pytest.raises(FeedError, match="larger than"):
        fetch_feed(client)


def test_fetch_feed_stops_a_download_that_takes_too_long(monkeypatch, sample_feed):
    monkeypatch.setattr(poller, "DOWNLOAD_TIMEOUT_SECONDS", -1)
    client = client_returning(status_code=200, json=sample_feed)

    with pytest.raises(FeedError, match="took over"):
        fetch_feed(client)
