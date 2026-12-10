#!/usr/bin/env python3
"""Job record operations used by the /describe, /score and /applied commands."""
import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import sfdc

NOTE = "PASTE DESCRIPTION MANUALLY"
MANUAL_SOURCES = ["LinkedIn", "Indeed"]
LANGUAGES = ["DE", "EN"]
GERMAN = ["None", "B1", "B2", "C1+"]
ROLES = ["crm", "it-support", "data", "ai-automation", "other"]


def today():
    return datetime.now(ZoneInfo("Europe/Berlin")).date()


def shortlisted():
    return sfdc.query("WHERE Status__c = 'Shortlisted'")


def show(records, fields):
    print(json.dumps([{f: r[f] for f in fields} for r in records], ensure_ascii=False, indent=2))


def describe_queue(args):
    # LinkedIn and Indeed are never opened automatically: the user pastes those descriptions.
    missing = [r for r in shortlisted() if not r["Description__c"]]
    manual = [r for r in missing if r["Source__c"] in MANUAL_SOURCES
              or any(f"{s.lower()}.com" in (r["URL__c"] or "") for s in MANUAL_SOURCES)]
    queue = [r for r in missing if r not in manual]
    show(queue[:10], ["Name", "Job_Title__c", "Company__c", "URL__c"])
    print(f"{len(queue)} waiting, showing at most 10", file=sys.stderr)
    print(f"Paste by hand ({len(manual)}):", file=sys.stderr)
    for r in manual:
        print(f"  {r['Name']}  {r['Company__c']}  {r['URL__c']}", file=sys.stderr)


def save_description(args):
    record = sfdc.get(args.job)
    text = Path(args.file).read_text(encoding="utf-8").strip()
    if len(text) < 300:
        sys.exit(f"Only {len(text)} characters: that is not a job description. Nothing saved.")
    if record["Description__c"]:
        sys.exit(f"{args.job} already has a description. Nothing saved.")
    notes = "\n".join(line for line in (record["Notes__c"] or "").splitlines() if line.strip() != NOTE)
    sfdc.update(record["Id"], {"Description__c": text[:32768], "Notes__c": notes or None})
    print(f"{args.job}: saved {min(len(text), 32768)} characters")


def note(args):
    record = sfdc.get(args.job)
    notes = "\n".join(filter(None, [record["Notes__c"], f"{today()}: {args.text}"]))
    sfdc.update(record["Id"], {"Notes__c": notes[:32768]})
    print(f"{args.job}: note added")


def for_scoring(args):
    records = shortlisted()
    show([r for r in records if r["Description__c"]],
         ["Name", "Job_Title__c", "Company__c", "Location__c", "Remote__c", "Fit_Reason__c", "Description__c"])
    missing = [r["Name"] for r in records if not r["Description__c"]]
    print(f"Shortlisted without a description (not scored): {', '.join(missing) or 'none'}", file=sys.stderr)


def save_scores(args):
    scores = json.loads(Path(args.file).read_text(encoding="utf-8"))
    by_name = {r["Name"]: r for r in shortlisted() if r["Description__c"]}
    updates = []
    for s in scores:  # validate everything before writing anything
        record = by_name.get(s["name"]) or sys.exit(f"{s['name']} is not Shortlisted with a description")
        for key, allowed in [("language", LANGUAGES), ("german_required", GERMAN), ("role_type", ROLES)]:
            if s[key] not in allowed:
                sys.exit(f"{s['name']}: {key}={s[key]!r}, allowed: {allowed}")
        if not (isinstance(s["score"], int) and 0 <= s["score"] <= 100):
            sys.exit(f"{s['name']}: score must be a whole number from 0 to 100")
        # The description decides the language; the title guess from import is only a default.
        guess = record["Posting_Language__c"]
        corrected = (f"Note: language corrected from title guess ({guess} -> {s['language']})\n"
                     if guess and guess != s["language"] else "")
        # Keep Verdict last: table() shows everything after "Verdict:".
        reason = (f"Location: {s['location_note']}\nMatches: {s['matches']}\n"
                  f"Gaps: {s['gaps']}\n{corrected}Verdict: {s['verdict']}")
        updates.append((record, {"Posting_Language__c": s["language"], "German_Required__c": s["german_required"],
                                 "Role_Type__c": s["role_type"], "Fit_Score__c": s["score"],
                                 "Fit_Reason__c": reason[:32768]}))
    for record, values in updates:
        sfdc.update(record["Id"], values)
    print(f"Scored {len(updates)} job(s)")


def table(args):
    scored = sorted((r for r in shortlisted() if r["Fit_Score__c"] is not None),
                    key=lambda r: -r["Fit_Score__c"])
    print("| Rank | Job | Score | Title | Company | Location | Lang | German | Type | Verdict |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for rank, r in enumerate(scored, 1):
        verdict = (r["Fit_Reason__c"] or "").partition("Verdict:")[2].strip()
        cells = [rank, r["Name"], int(r["Fit_Score__c"]), r["Job_Title__c"], r["Company__c"], r["Location__c"],
                 r["Posting_Language__c"], r["German_Required__c"], r["Role_Type__c"], verdict]
        print("| " + " | ".join(str(c or "").replace("|", "/").replace("\n", " ") for c in cells) + " |")


def applied(args):
    record = sfdc.get(args.job)
    if record["Status__c"] != "Draft Ready":
        print(f"Warning: status was {record['Status__c']!r}, not 'Draft Ready'", file=sys.stderr)
    date = today()
    follow_up = date + timedelta(days=10)
    sfdc.update(record["Id"], {"Status__c": "Applied", "Applied_Date__c": str(date),
                               "Follow_Up_Date__c": str(follow_up)})
    print(f"{args.job}: Applied on {date}, follow up on {follow_up}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    for name, function, params in [
        ("describe-queue", describe_queue, []), ("save-description", save_description, ["job", "file"]),
        ("note", note, ["job", "text"]), ("for-scoring", for_scoring, []),
        ("save-scores", save_scores, ["file"]), ("table", table, []), ("applied", applied, ["job"]),
    ]:
        sub = commands.add_parser(name)
        for param in params:
            sub.add_argument(param)
        sub.set_defaults(function=function)
    args = parser.parse_args()
    args.function(args)


if __name__ == "__main__":
    main()
