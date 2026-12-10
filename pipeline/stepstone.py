"""Turn StepStone tracking links into job URLs by following redirect headers only.

Only the job-title links found by parsers.stepstone are ever passed in. No page
body is read, and the job page itself is not requested: the walk stops as soon as
a redirect names it. The redirect usually points at a one-click login ("magiclink")
with the job path in returnUrl; that login address is never requested.
"""
import re
import time
import urllib.error
import urllib.request
from urllib.parse import parse_qs, urljoin, urlsplit

AGENT = "job-pipeline/1.0"
DELAY = 2  # seconds between two links
MAX_HOPS = 3
LOGIN = re.compile(r"log[_-]?in|sign[_-]?in|authwall|unsubscribe", re.IGNORECASE)

JOB_PATH = re.compile(r"/stellenangebote--[^/]*--\d+-inline\.html")

_last_request = 0.0


class Unresolved(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def next_location(url):
    """Request url and return where it redirects to. The body is never read."""
    try:
        with OPENER.open(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=20) as response:
            raise Unresolved(f"{urlsplit(url).netloc} answered {response.status} without a redirect")
    except urllib.error.HTTPError as error:
        location = error.headers.get("Location")
        if 300 <= error.code < 400 and location:
            return urljoin(url, location)
        raise Unresolved(f"{urlsplit(url).netloc} answered HTTP {error.code}")
    except OSError as error:
        raise Unresolved(f"request failed: {error}")


def on_stepstone(parts):
    return parts.scheme == "https" and (parts.hostname == "stepstone.de" or (parts.hostname or "").endswith(".stepstone.de"))


def job_url(url):
    """The job URL that url is, or names in returnUrl; None if neither. No query or fragment."""
    parts = urlsplit(url)
    path = parts.path
    if path.startswith("/v2/magiclink/"):
        path = urlsplit(parse_qs(parts.query).get("returnUrl", [""])[0]).path
    return f"https://www.stepstone.de{path}" if JOB_PATH.fullmatch(path) else None


def resolve(tracking_url):
    """Return the job URL, or raise Unresolved."""
    global _last_request
    time.sleep(max(0.0, _last_request + DELAY - time.monotonic()))
    url = tracking_url
    try:
        for _ in range(MAX_HOPS):
            url = next_location(url)
            parts = urlsplit(url)
            if not on_stepstone(parts):
                raise Unresolved(f"redirect leaves StepStone ({parts.hostname})")
            found = job_url(url)
            if found:
                return found
            if "magiclink" in parts.path or LOGIN.search(parts.path):
                raise Unresolved("redirect needs a login and names no job page")
        raise Unresolved("too many redirects")
    finally:
        _last_request = time.monotonic()
