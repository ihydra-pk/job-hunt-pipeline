#!/usr/bin/env python3
"""Read job-alert emails (read-only) and write data/jobs_raw.json.

Never modifies Gmail: the only scope is gmail.readonly.
"""
import argparse
import base64
import json
import os
import re
import sys
from collections import Counter
from email import message_from_bytes, policy
from email.utils import parseaddr
from pathlib import Path

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

import stepstone
from parsers import PARSERS, STEPSTONE
from parsers import stepstone as parse_stepstone

ROOT = Path(__file__).resolve().parent.parent
CREDENTIALS = ROOT / "credentials.json"
TOKEN = ROOT / "token.json"
SAMPLES = ROOT / "data" / "samples"
PROCESSED = ROOT / "data" / "processed_ids.json"
JOBS = ROOT / "data" / "jobs_raw.json"
RESOLVED = ROOT / "data" / "stepstone_resolved.json"
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
QUERY = "label:job-alerts newer_than:14d"


def gmail_service():
    creds = None
    if TOKEN.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError:
            print("Saved login expired or was revoked; opening the browser again.")
            creds = None
    if not creds or not creds.valid:
        flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS), SCOPES)
        creds = flow.run_local_server(port=0, timeout_seconds=600)
    with os.fdopen(os.open(TOKEN, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(creds.to_json())
    return build("gmail", "v1", credentials=creds, cache_discovery=False)


def list_ids(service, query):
    ids, page = [], None
    while True:
        res = service.users().messages().list(userId="me", q=query, pageToken=page).execute()
        ids += [m["id"] for m in res.get("messages", [])]
        page = res.get("nextPageToken")
        if not page:
            return ids


def load_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def save_sample(sender, raw):
    path = SAMPLES / (re.sub(r"[^a-z0-9@._-]", "_", sender) + ".eml")
    if not path.exists():
        SAMPLES.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)


def resolve_cards(cards, cache, failures):
    """Replace tracking links with job URLs. Each job is requested once, however often it is mailed."""
    found = []
    for card in cards:
        key = "|".join((card["title"], card["company"], card["location"]))
        if key not in cache and key not in failures:
            try:
                cache[key] = stepstone.resolve(card["url"])
            except stepstone.Unresolved as error:
                failures[key] = str(error)
        if key in cache:
            found.append({**card, "url": cache[key]})
    return found, len(found) == len(cards)


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--sender", help="only read emails from this address")
    sender_filter = args.parse_args().sender
    query = f"{QUERY} from:{sender_filter}" if sender_filter else QUERY
    service = gmail_service()
    ids = list_ids(service, query)
    if not ids:
        labels = service.users().labels().list(userId="me").execute().get("labels", [])
        names = sorted(label["name"] for label in labels if label["type"] == "user")
        sys.exit(f"No messages match '{query}'. Your labels: {names or 'none'}")

    processed = set(load_json(PROCESSED, []))
    jobs = {job["url"]: job for job in load_json(JOBS, [])}
    known_before = set(jobs)
    senders, unknown, per_source = Counter(), Counter(), Counter()
    done, failed, new_urls = [], [], set()
    cache, failures, unfollowed = load_json(RESOLVED, {}), {}, {}
    no_url = 0
    repeats_in_run = already_known = 0

    for msg_id in ids:
        if msg_id in processed:
            continue
        res = service.users().messages().get(userId="me", id=msg_id, format="raw").execute()
        raw = base64.urlsafe_b64decode(res["raw"])
        msg = message_from_bytes(raw, policy=policy.default)
        sender = parseaddr(str(msg["From"]))[1].lower()
        senders[sender] += 1
        save_sample(sender, raw)

        parser = parse_stepstone if sender == STEPSTONE else PARSERS.get(sender)
        if parser is None:
            unknown[sender] += 1
            continue
        try:
            found, skipped = parser(msg)
        except Exception as error:  # one bad email must not stop the run
            found, skipped = [], 0
            print(f"Parser error for {sender}, message {msg_id}: {error!r}")
        if not found and not skipped:
            failed.append((sender, msg_id))
            continue
        complete = True
        if sender == STEPSTONE:
            for item in skipped:
                unfollowed[(item["title"], item["company"], item["location"])] = item
            found, complete = resolve_cards(found, cache, failures)
            save_json(RESOLVED, cache)
        else:
            no_url += skipped
        for job in found:
            url = job["url"]
            if len(url) > 255:
                print(f"Skipped, URL over 255 characters ({job['source']}): {url[:80]}...")
                continue
            per_source[job["source"]] += 1
            if url in new_urls:
                repeats_in_run += 1
            elif url in known_before:
                already_known += 1
            else:
                new_urls.add(url)
                jobs[url] = job
        if complete:  # an email with a link that failed is read again next time
            done.append(msg_id)

    # Jobs are saved before message IDs, so a crash in between only causes a re-read.
    if jobs:
        save_json(JOBS, list(jobs.values()))
    if done:
        save_json(PROCESSED, sorted(processed | set(done)))

    print(f"Emails matching '{query}': {len(ids)}")
    print(f"  skipped, already processed: {len(set(ids) & processed)}")
    print(f"  read now: {sum(senders.values())}")
    print(f"  parsed: {len(done)}")
    print(f"  unknown sender, skipped: {sum(unknown.values())}")
    print(f"  known sender but no jobs found: {len(failed)}")
    print(f"Senders: {dict(senders)}")
    if unknown:
        print(f"Unknown senders: {dict(unknown)}")
    for sender, msg_id in failed:
        print(f"No jobs found: {sender}, message {msg_id}")
    print(f"Jobs found per source: {dict(per_source)}")
    print(f"Listings skipped, no job ID (sponsored): {no_url}")
    print(f"Duplicates removed: {repeats_in_run} within this run, {already_known} already in jobs_raw.json")
    print(f"New jobs: {len(new_urls)} | total in jobs_raw.json: {len(jobs)}")
    if failures:
        print(f"StepStone links not resolved: {len(failures)}")
        for key, reason in failures.items():
            print(f"  {key}: {reason}")
    if unfollowed:
        print(f"StepStone jobs with no safe link, not imported unless listed in a digest ({len(unfollowed)}):")
        for item in unfollowed.values():
            print(f"  {item['title']} | {item['company']} | {item['location']}")


if __name__ == "__main__":
    main()
