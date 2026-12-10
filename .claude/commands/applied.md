---
description: Mark a job as applied and set the follow-up date
argument-hint: JOB-0000
---
Only after the user has submitted the application themselves. Run from the repo root:

`.venv/bin/python pipeline/jobs.py applied $ARGUMENTS`

It sets Status__c = Applied, Applied_Date__c = today (Europe/Berlin) and Follow_Up_Date__c = today + 10. Report the result.
