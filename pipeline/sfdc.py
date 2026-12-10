"""Small Salesforce helper. Every call passes --target-org jobs."""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ORG = ["--target-org", "jobs"]
API = "/services/data/v68.0"
FIELDS = ["Id", "Name", "Job_Title__c", "Company__c", "Location__c", "Remote__c", "Source__c",
          "URL__c", "Status__c", "Description__c", "Notes__c", "Posting_Language__c",
          "German_Required__c", "Role_Type__c", "Fit_Score__c", "Fit_Reason__c",
          "Cover_Letter__c", "Tailored_CV_Path__c", "Applied_Date__c", "Follow_Up_Date__c"]


def _sf(*args):
    run = subprocess.run(["sf", *args, *ORG], cwd=ROOT / "salesforce", capture_output=True, text=True)
    if run.returncode != 0:
        sys.exit(f"sf {' '.join(args[:3])} failed:\n{run.stdout}\n{run.stderr}")
    return run.stdout


def query(where=""):
    """Return job records with all fields. Long text fields cannot be filtered in SOQL."""
    soql = f"SELECT {', '.join(FIELDS)} FROM Job_Posting__c {where} ORDER BY Name"
    return json.loads(_sf("data", "query", "--query", soql, "--json"))["result"]["records"]


def get(name):
    if not re.fullmatch(r"JOB-\d{4,}", name):
        sys.exit(f"Not a job number: {name!r} (expected e.g. JOB-0004)")
    records = query(f"WHERE Name = '{name}'")
    if not records:
        sys.exit(f"{name} not found")
    return records[0]


def update(record_id, values):
    """PATCH one record. None clears a field; newlines and quotes are safe."""
    with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8") as body:
        json.dump(values, body, ensure_ascii=False)
        body.flush()
        _sf("api", "request", "rest", f"{API}/sobjects/Job_Posting__c/{record_id}",
            "--method", "PATCH", "--body", f"@{body.name}")
