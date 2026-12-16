# Job Hunt Pipeline

Collects working-student job ads from email alerts into Salesforce, scores how well each one fits me, and drafts a tailored one-page CV and cover letter. I review and send every application myself.

```
Gmail job alerts ──► fetch_gmail.py ──► Salesforce (Job_Posting__c) ──► I shortlist
                                                                          │
   /describe (ad text) ──► /score (fit score + gaps) ──► /draft (CV PDF + letter) ──► I review and apply
```

**Stack:** Python, Gmail API (read-only OAuth), Salesforce DX, LaTeX, AI coding agents (Claude Code / opencode)

## What I built

- **Gmail → Salesforce import.** Parsers for LinkedIn, Indeed, StepStone and Greenhouse alerts. The job URL, without tracking parameters, is the external ID for upserts, so an ad that arrives twice becomes one record.
- **Salesforce data model.** A custom object, list views (New, Draft Ready, Applied, Follow-up due) and an app, deployed with the `sf` CLI.
- **Fit scoring and drafting** as agent commands. German ads get a German CV and letter, English ads an English one.
- **A guard against invented experience.** A tailored CV may only reorder lines from the master CV and bold words. `tailor.py build` compares the two and fails if anything else changed. Letters may only use facts from one facts file.
- **Nothing is sent automatically.** A person reviews and submits every application.

## Quick start

```bash
git clone https://github.com/ihydra-pk/job-hunt-pipeline.git && cd job-hunt-pipeline
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover tests

# needs credentials.json (Gmail OAuth) and a Salesforce org logged in as "jobs"
cd salesforce && sf project deploy start --source-dir force-app --target-org jobs
sf org assign permset --name Job_Pipeline_Access --target-org jobs && cd ..
./scripts/daily_run.sh        # fetch alerts and import new jobs
```

The full setup (Gmail OAuth, Salesforce org, your own CV and facts file, the AI agent, the weekly routine and troubleshooting) is in **[SETUP.md](SETUP.md)**.
