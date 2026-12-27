"""robots.txt matching and the polite client, with a fake HTTP session (no network)."""

import pytest
import requests
from requests.structures import CaseInsensitiveDict

from crawler.http import BlockedError, PoliteClient, RobotsDisallowed, RobotsRules


def response(status: int, body: str = "", headers: dict | None = None) -> requests.Response:
    resp = requests.Response()
    resp.status_code = status
    resp._content = body.encode()
    resp.headers = CaseInsensitiveDict(headers or {})
    resp.url = "https://example.test/"
    return resp


class FakeSession:
    """Returns queued responses per URL; records every request."""

    def __init__(self, routes: dict[str, list[requests.Response]]):
        self.routes = routes
        self.headers: dict = {}
        self.calls: list[str] = []

    def request(self, method, url, **kwargs):
        self.calls.append(url)
        queue = self.routes[url]
        return queue.pop(0) if len(queue) > 1 else queue[0]

    def get(self, url, **kwargs):
        return self.request("GET", url, **kwargs)


def client(routes) -> tuple[PoliteClient, list[float]]:
    sleeps: list[float] = []
    c = PoliteClient("job-crawler-study/0.1", delay_seconds=3, session=FakeSession(routes),
                     sleep=sleeps.append, clock=lambda: 0.0)
    return c, sleeps


# ─── robots.txt ──────────────────────────────────────────────────────────────

CAREERVIET_LIKE = """
User-agent: CCBot
Disallow: /

User-agent: *
Allow: /api/keyword-display
Disallow: /api/*
Disallow: /vi/jobs/*
Disallow: /print?id=*
"""


def test_robots_wildcards_and_longest_match():
    rules = RobotsRules.parse(CAREERVIET_LIKE, "job-crawler-study")
    assert not rules.can_fetch("https://x.vn/vi/jobs/data-engineer-123")
    assert not rules.can_fetch("https://x.vn/api/search")
    assert rules.can_fetch("https://x.vn/api/keyword-display")      # longer Allow wins
    assert not rules.can_fetch("https://x.vn/print?id=5")
    assert rules.can_fetch("https://x.vn/vi/companies")


def test_robots_uses_own_group_when_named():
    rules = RobotsRules.parse("User-agent: job-crawler-study\nDisallow: /\n\nUser-agent: *\nAllow: /", "job-crawler-study")
    assert not rules.can_fetch("https://x.vn/anything")


# ─── client ──────────────────────────────────────────────────────────────────

def test_missing_robots_means_allowed_and_delay_is_applied():
    c, sleeps = client({
        "https://x.vn/robots.txt": [response(404)],
        "https://x.vn/a": [response(200, "ok")],
    })
    assert c.get("https://x.vn/a").text == "ok"
    assert sleeps == [3.0]          # robots.txt and the page were 3s apart (fake clock stays at 0)


def test_disallowed_url_is_never_requested():
    c, _ = client({"https://x.vn/robots.txt": [response(200, "User-agent: *\nDisallow: /private")]})
    with pytest.raises(RobotsDisallowed):
        c.get("https://x.vn/private/page")
    assert c.session.calls == ["https://x.vn/robots.txt"]


@pytest.mark.parametrize("blocked", [
    response(403, "Forbidden"),
    response(503, "<title>Just a moment...</title>"),
    response(200, "", {"cf-mitigated": "challenge"}),
])
def test_block_pages_raise_blocked_error(blocked):
    c, _ = client({"https://x.vn/robots.txt": [response(404)], "https://x.vn/a": [blocked]})
    with pytest.raises(BlockedError):
        c.get("https://x.vn/a")


def test_429_is_retried_then_succeeds():
    c, sleeps = client({
        "https://x.vn/robots.txt": [response(404)],
        "https://x.vn/a": [response(429, headers={"Retry-After": "10"}), response(200, "ok")],
    })
    assert c.get("https://x.vn/a").text == "ok"
    assert 10.0 in sleeps


def test_429_that_never_clears_is_blocked():
    c, _ = client({"https://x.vn/robots.txt": [response(404)], "https://x.vn/a": [response(429)]})
    with pytest.raises(BlockedError):
        c.get("https://x.vn/a")
