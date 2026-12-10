#!/usr/bin/env python3
"""One-off: fill an empty Posting_Language__c from the job title.

Records that already have a language are never touched. Titles with no clear
marker stay empty. Prints the counts DE / EN / still empty afterwards.
"""
import csv
import json
import subprocess
import sys
from pathlib import Path

from language import detect_language

ROOT = Path(__file__).resolve().parent.parent
ORG = ["--target-org", "jobs"]


def sf(*args):
    run = subprocess.run(["sf", *args, *ORG, "--json"], cwd=ROOT / "salesforce", capture_output=True, text=True)
    try:
        result = json.loads(run.stdout)
    except json.JSONDecodeError:
        sys.exit(f"sf {' '.join(args[:3])} failed:\n{run.stderr or run.stdout}")
    if run.returncode != 0:
        sys.exit(f"sf {' '.join(args[:3])} failed: {result.get('message')}\n{json.dumps(result.get('data'))}")
    return result["result"]


def query(soql):
    return sf("data", "query", "--query", soql)["records"]


def main():
    empty = query("SELECT Id, Name, Job_Title__c FROM Job_Posting__c WHERE Posting_Language__c = null")
    rows = [{"Id": r["Id"], "Posting_Language__c": lang}
            for r in empty if (lang := detect_language(r["Job_Title__c"]))]
    print(f"Empty before: {len(empty)}, guessed from title: {len(rows)}")
    if rows:
        (ROOT / "output").mkdir(exist_ok=True)
        path = ROOT / "output" / "backfill_language.csv"
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, ["Id", "Posting_Language__c"], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        sf("data", "update", "bulk", "--sobject", "Job_Posting__c", "--file", str(path),
           "--line-ending", "LF", "--wait", "10")

    counts = {"DE": 0, "EN": 0, None: 0}
    for r in query("SELECT Posting_Language__c FROM Job_Posting__c"):
        counts[r["Posting_Language__c"]] += 1
    print(f"DE: {counts['DE']}  EN: {counts['EN']}  still empty: {counts[None]}")


if __name__ == "__main__":
    main()
