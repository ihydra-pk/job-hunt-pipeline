#!/usr/bin/env python3
"""Fetch job descriptions for Shortlisted jobs that have none.

Respects robots.txt (Indeed and LinkedIn disallow job pages), never logs in,
and marks anything it cannot fetch with "PASTE DESCRIPTION MANUALLY".
"""
import argparse
import re
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

import sfdc

AGENT = "job-pipeline/1.0"
NOTE = "PASTE DESCRIPTION MANUALLY"
MAX_PER_RUN = 15
DELAY = 10
MIN_CHARS = 300
MAX_CHARS = 32768
LOGIN = re.compile(r"sign[_-]?in|log[_-]?in|authwall", re.IGNORECASE)

_last_request = 0.0
_robots = {}


class Skip(Exception):
    pass


def open_url(request):
    """Open a request, keeping at least DELAY seconds between any two requests."""
    global _last_request
    time.sleep(max(0.0, _last_request + DELAY - time.monotonic()))
    try:
        return OPENER.open(request, timeout=20)
    finally:
        _last_request = time.monotonic()


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if LOGIN.search(urlsplit(newurl).path):
            raise Skip("page needs a login")
        if urlsplit(newurl).netloc != urlsplit(req.full_url).netloc:
            raise Skip("page redirects to another site")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


OPENER = urllib.request.build_opener(SafeRedirect)


def allowed(url):
    parts = urlsplit(url)
    if parts.netloc not in _robots:
        robots = urllib.robotparser.RobotFileParser()
        try:
            request = urllib.request.Request(f"https://{parts.netloc}/robots.txt", headers={"User-Agent": AGENT})
            with open_url(request) as response:
                robots.parse(response.read().decode("utf-8", "replace").splitlines())
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise Skip(f"robots.txt returned HTTP {error.code}")
            robots.parse([])
        _robots[parts.netloc] = robots
    return _robots[parts.netloc].can_fetch(AGENT, url)


def page_text(html):
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer", "form", "noscript"]):
        tag.decompose()
    node = next((n for n in map(soup.select_one, [".jobDisplay", "main", "article", "#content"]) if n), soup)
    lines = (re.sub(r"\s+", " ", s).strip() for s in node.get_text("\n").split("\n"))
    return "\n".join(line for line in lines if line)[:MAX_CHARS]


def fetch(url):
    if urlsplit(url).scheme != "https":
        raise Skip("not an https URL")
    try:
        if not allowed(url):
            raise Skip("the site's robots.txt disallows automated fetching")
        with open_url(urllib.request.Request(url, headers={"User-Agent": AGENT})) as response:
            html = response.read().decode(response.headers.get_content_charset() or "utf-8", "replace")
    except urllib.error.HTTPError as error:
        raise Skip(f"HTTP {error.code}")
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise Skip(f"request failed: {error}")
    text = page_text(html)
    if len(text) < MIN_CHARS:
        raise Skip("page has almost no text (login wall or script-only page)")
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", metavar="URL", help="fetch one URL and print it; Salesforce is not touched")
    args = parser.parse_args()
    if args.dry_run:
        try:
            text = fetch(args.dry_run)
        except Skip as why:
            sys.exit(f"Skipped: {why}")
        print(f"{len(text)} characters\n{text[:600]}")
        return

    todo = [r for r in sfdc.query("WHERE Status__c = 'Shortlisted'")
            if not r["Description__c"] and NOTE not in (r["Notes__c"] or "")]
    attempts = done = marked = 0
    for record in todo:
        if attempts >= MAX_PER_RUN:
            break
        before = _last_request
        try:
            text = fetch(record["URL__c"])
            sfdc.update(record["Id"], {"Description__c": text})
            done += 1
            print(f"{record['Name']}: saved {len(text)} characters")
        except Skip as why:
            notes = "\n".join(filter(None, [record["Notes__c"], NOTE]))
            sfdc.update(record["Id"], {"Notes__c": notes[:MAX_CHARS]})
            marked += 1
            print(f"{record['Name']}: {NOTE} ({why})")
        # Only jobs that caused a request count against the per-run limit.
        attempts += _last_request != before
    print(f"Shortlisted without description: {len(todo)} | saved: {done} | marked for manual paste: {marked}")


if __name__ == "__main__":
    main()
