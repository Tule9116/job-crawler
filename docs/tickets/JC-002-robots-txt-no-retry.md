# JC-002: TopDev is marked BLOCKED when robots.txt has a short network error

- **From:** daily run (`crawl exit=1` on 2026-12-14 and 2026-12-15)
- **Type:** bug
- **Opened:** 2026-12-15

## Request
Two mornings in a row the TopDev crawl ended as `BLOCKED` with 0 pages:

```
topdev: BLOCKED, 0 pages, 0 jobs (BlockedError: cannot read https://topdev.vn/robots.txt:
... SSLError(SSLEOFError(8, '[SSL: UNEXPECTED_EOF_WHILE_READING] ...')))
```

A manual rerun a few minutes later worked both days (63 jobs on 2026-12-14). On 2026-12-15, 3 test
requests to `https://topdev.vn/robots.txt` gave: timeout, 200, timeout. So the site is slow or
unstable at times; it is not refusing us.

**2026-12-21, a second path:** the daily run and a manual rerun both ended with

```
topdev: BLOCKED, 0 pages, 0 jobs (BlockedError: https://topdev.vn/robots.txt returned 503)
```

Here the request got an answer, but a 5xx one (`else:` branch at the end of the status checks in
`_robots_for`). 503 means "server overloaded / temporarily down". Page requests retry 5xx with a wait;
robots.txt does not. (RFC 9309 says a crawler must not crawl while robots.txt gives 5xx, so skipping
the source is right; the label and the missing retry are the problem.)

Two problems in `crawler/http.py` (`_robots_for`):
1. robots.txt is requested once. Page requests (`request`) are retried with a growing wait, but a
   network error on robots.txt ends the source at once.
2. A network error is reported as `BLOCKED`. `BLOCKED` should mean the site refuses us (403, 429,
   captcha page). "The site did not answer" is a failure, not a block.

## Acceptance criteria
- [ ] A network error **or a 5xx answer** on robots.txt is retried the same way as page requests.
- [ ] If robots.txt still cannot be read after the retries, the run is `FAILED`, not `BLOCKED`.
- [ ] A unit test in `tests/` covers both cases without real network calls.
- [ ] `pytest` passes and the next `run_daily.sh` works without a manual rerun (or, if TopDev is
      down for longer, `ops.pipeline_runs` shows `FAILED`).

## Plan
<fill in: which function changes, how the retry is shared with `request`, which exception gives
FAILED, what the test fakes>

## Done
<what changed, how it was checked>
