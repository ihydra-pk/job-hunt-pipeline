#!/usr/bin/env python3
"""Send new jobs from data/jobs_raw.json to Job_Posting__c, keyed on URL__c.

Only URLs that are not in Salesforce yet are sent (with Status__c = New), so
existing records, including manual corrections, are never touched. New jobs get
a Posting_Language__c guess from the title (empty if unclear); /score corrects it.
Name is an auto-number and is never written.
"""
import csv
import json
import subprocess
import sys
from pathlib import Path

from language import detect_language

ROOT = Path(__file__).resolve().parent.parent
JOBS = ROOT / "data" / "jobs_raw.json"
OUTPUT = ROOT / "output"
ORG = ["--target-org", "jobs"]
FIELDS = {
    "title": "Job_Title__c",
    "company": "Company__c",
    "location": "Location__c",
    "source": "Source__c",
    "url": "URL__c",
}


def sf(*args):
    run = subprocess.run(["sf", *args, *ORG, "--json"], cwd=ROOT / "salesforce",
                         capture_output=True, text=True)
    try:
        result = json.loads(run.stdout)
    except json.JSONDecodeError:
        sys.exit(f"sf {' '.join(args[:3])} failed:\n{run.stderr or run.stdout}")
    if run.returncode != 0:
        sys.exit(f"sf {' '.join(args[:3])} failed: {result.get('message')}\n{json.dumps(result.get('data'))}")
    return result["result"]


def existing_urls():
    records = sf("data", "query", "--query", "SELECT URL__c FROM Job_Posting__c")["records"]
    return {record["URL__c"] for record in records}


def upsert(rows):
    OUTPUT.mkdir(exist_ok=True)
    path = OUTPUT / "upsert_new.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    sf("data", "upsert", "bulk", "--sobject", "Job_Posting__c", "--external-id", "URL__c",
       "--file", str(path), "--line-ending", "LF", "--wait", "10")


def main():
    if not JOBS.exists():
        sys.exit("data/jobs_raw.json does not exist. Run pipeline/fetch_gmail.py first.")
    jobs = json.loads(JOBS.read_text(encoding="utf-8"))
    before = existing_urls()
    new = []
    for job in jobs:
        row = {field: (job.get(key) or "").strip()[:255] for key, field in FIELDS.items()}
        if row["URL__c"] not in before:
            new.append({**row, "Remote__c": "true" if job.get("remote") else "false", "Status__c": "New",
                        "Posting_Language__c": detect_language(row["Job_Title__c"]) or ""})

    if new:
        upsert(new)

    after = existing_urls()
    missing = [row["URL__c"] for row in new if row["URL__c"] not in after]
    print(f"Jobs in jobs_raw.json: {len(jobs)}")
    print(f"  already in Salesforce, left untouched: {len(jobs) - len(new)}")
    print(f"  inserted: {len(new) - len(missing)}")
    print(f"  missing after upsert: {len(missing)}")
    print(f"Records in Job_Posting__c: {len(after)}")
    if missing:
        sys.exit("\n".join(["Not found in Salesforce:", *missing]))


if __name__ == "__main__":
    main()
