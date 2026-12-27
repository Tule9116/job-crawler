"""A polite HTTP client: robots.txt, a per-host delay, retries, and blocked-source detection.

It never tries to get around a block. A 403, a challenge page, or repeated 429s
raise BlockedError, and the runner marks that source BLOCKED for the day.
"""

import logging
import re
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import requests

log = logging.getLogger(__name__)


class BlockedError(Exception):
    """The site refused us (403, challenge page, or rate limit that did not clear)."""


class RobotsDisallowed(Exception):
    """robots.txt does not allow this URL."""


# ─── robots.txt ──────────────────────────────────────────────────────────────
# Python's urllib.robotparser ignores "*" and "$" inside paths (e.g. CareerViet's
# "Disallow: /vi/jobs/*"), so we use a small matcher that follows Google's rules:
# the longest matching rule wins, and Allow wins a tie.

def _rule_regex(path: str) -> re.Pattern:
    anchored = path.endswith("$")
    body = re.escape(path[:-1] if anchored else path).replace(r"\*", ".*")
    return re.compile(body + ("$" if anchored else ""))


@dataclass
class RobotsRules:
    allow_all: bool = False
    disallow_all: bool = False
    rules: list[tuple[bool, str, re.Pattern]] = field(default_factory=list)  # (allowed, path, regex)

    @classmethod
    def parse(cls, text: str, agent_token: str) -> "RobotsRules":
        """Keep the rules of the group naming our agent, else the "*" group."""
        groups: dict[str, list[tuple[bool, str]]] = {}
        current_agents: list[str] = []
        last_was_agent = False
        for raw_line in text.splitlines():
            line = raw_line.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, value = (part.strip() for part in line.split(":", 1))
            key = key.lower()
            if key == "user-agent":
                if not last_was_agent:
                    current_agents = []
                current_agents.append(value.lower())
                groups.setdefault(value.lower(), [])
                last_was_agent = True
            elif key in ("allow", "disallow"):
                last_was_agent = False
                if value:  # an empty Disallow means "allow everything"
                    for agent in current_agents:
                        groups[agent].append((key == "allow", value))
            else:
                last_was_agent = False

        chosen = groups.get(agent_token.lower())
        if chosen is None:
            chosen = groups.get("*", [])
        return cls(rules=[(allowed, path, _rule_regex(path)) for allowed, path in chosen])

    def can_fetch(self, url: str) -> bool:
        if self.disallow_all:
            return False
        if self.allow_all:
            return True
        parts = urlsplit(url)
        target = parts.path or "/"
        if parts.query:
            target += "?" + parts.query
        best: tuple[int, bool] | None = None
        for allowed, path, regex in self.rules:
            if regex.match(target):
                candidate = (len(path), allowed)
                if best is None or candidate > best:  # longer wins; on a tie True (allow) > False
                    best = candidate
        return True if best is None else best[1]


# ─── client ──────────────────────────────────────────────────────────────────

def looks_blocked(resp: requests.Response) -> bool:
    if resp.headers.get("cf-mitigated", "").lower() == "challenge":
        return True
    if resp.status_code in (401, 403):
        return True
    if resp.status_code == 503 and "Just a moment" in resp.text[:2000]:
        return True
    return False


class PoliteClient:
    def __init__(self, user_agent: str, delay_seconds: float = 3.0, timeout: float = 30.0,
                 max_retries: int = 3, session: requests.Session | None = None,
                 sleep=time.sleep, clock=time.monotonic):
        self.user_agent = user_agent
        self.delay_seconds = delay_seconds
        self.timeout = timeout
        self.max_retries = max_retries
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": user_agent, "Accept-Language": "vi,en;q=0.8"})
        self._sleep = sleep
        self._clock = clock
        self._last_request: dict[str, float] = {}
        self._robots: dict[str, RobotsRules] = {}
        self.requests_made = 0

    # robots.txt is fetched once per host per run
    def _robots_for(self, url: str) -> RobotsRules:
        parts = urlsplit(url)
        host = f"{parts.scheme}://{parts.netloc}"
        if host not in self._robots:
            self._wait(parts.netloc)
            try:
                resp = self.session.get(f"{host}/robots.txt", timeout=self.timeout)
            except requests.RequestException as exc:
                raise BlockedError(f"cannot read {host}/robots.txt: {exc}") from exc
            if resp.status_code == 200:
                rules = RobotsRules.parse(resp.text, self.user_agent.split("/")[0])
            elif resp.status_code in (401, 403):
                rules = RobotsRules(disallow_all=True)
            elif 400 <= resp.status_code < 500:
                rules = RobotsRules(allow_all=True)       # no robots.txt: no stated rules
            else:
                raise BlockedError(f"{host}/robots.txt returned {resp.status_code}")
            self._robots[host] = rules
        return self._robots[host]

    def _wait(self, netloc: str) -> None:
        last = self._last_request.get(netloc)
        if last is not None:
            remaining = self.delay_seconds - (self._clock() - last)
            if remaining > 0:
                self._sleep(remaining)
        self._last_request[netloc] = self._clock()

    def request(self, method: str, url: str, **kwargs) -> requests.Response:
        if not self._robots_for(url).can_fetch(url):
            raise RobotsDisallowed(url)
        netloc = urlsplit(url).netloc
        for attempt in range(self.max_retries + 1):
            self._wait(netloc)
            self.requests_made += 1
            try:
                resp = self.session.request(method, url, timeout=self.timeout, **kwargs)
            except requests.RequestException as exc:
                if attempt == self.max_retries:
                    raise
                log.warning("%s %s failed (%s), retrying", method, url, exc)
                self._sleep(self.delay_seconds * 2 ** attempt)
                continue
            if looks_blocked(resp):
                raise BlockedError(f"{resp.status_code} from {url}")
            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt == self.max_retries:
                    if resp.status_code == 429:
                        raise BlockedError(f"429 Too Many Requests from {url}")
                    resp.raise_for_status()
                retry_after = resp.headers.get("Retry-After", "")
                wait = float(retry_after) if retry_after.isdigit() else self.delay_seconds * 2 ** (attempt + 1)
                log.warning("%s from %s, waiting %.0fs", resp.status_code, url, wait)
                self._sleep(wait)
                continue
            resp.raise_for_status()
            return resp
        raise RuntimeError("unreachable")

    def get(self, url: str, **kwargs) -> requests.Response:
        return self.request("GET", url, **kwargs)

    def post_json(self, url: str, body: dict, **kwargs) -> requests.Response:
        return self.request("POST", url, json=body, **kwargs)
