#!/usr/bin/env bash
# Daily run: read new job-alert emails, then add new jobs to Salesforce.
# Stops at the first failing step.
#
# Usage: ./scripts/daily_run.sh [--descriptions]
#   --descriptions  also fetch descriptions for Shortlisted jobs (optional step)
set -euo pipefail

cd "$(dirname "$0")/.."

descriptions=0
for arg in "$@"; do
    case "$arg" in
        --descriptions) descriptions=1 ;;
        *) echo "Unknown option: $arg" >&2; exit 2 ;;
    esac
done

if [ ! -x .venv/bin/python ]; then
    echo "Missing .venv. Create it with:" >&2
    echo "  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2
    exit 1
fi

echo "== 1/2 Fetching job alerts"
.venv/bin/python pipeline/fetch_gmail.py

echo "== 2/2 Adding new jobs to Salesforce"
.venv/bin/python pipeline/upsert_salesforce.py

if [ "$descriptions" = 1 ]; then
    echo "== Optional: fetching descriptions for Shortlisted jobs"
    .venv/bin/python pipeline/fetch_description.py
fi
