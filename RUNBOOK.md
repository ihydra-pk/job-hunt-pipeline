# Runbook

Start Claude Code **in this folder** (`job-pipeline/`), not the parent folder. Salesforce org alias: `jobs`. Nothing is ever submitted automatically.

## Weekly session (~1.5 h)

| # | Step | Command / click path | Time |
|---|---|---|---|
| 1 | Fetch alerts and add new jobs (Status New) | `./scripts/daily_run.sh` | 2 min |
| 2 | Triage | Salesforce: App Launcher → **Job Pipeline** → **Job Postings** → list view **New** → set Status to **Shortlisted** or **Rejected** | 15 min |
| 3 | Descriptions | `/describe`. It reads the other sites in Chrome. For each LinkedIn/Indeed "Paste by hand" link: copy the ad into `output/describe/JOB-xxxx.txt`, then `.venv/bin/python pipeline/jobs.py save-description JOB-xxxx output/describe/JOB-xxxx.txt`. Or paste the ad directly into Description__c in Salesforce. | 15 min |
| 4 | Score + ranked table | `/score` | 5 min |
| 5 | Draft the top 3 | `/draft JOB-xxxx` (once per job) → status Draft Ready | 20 min |
| 6 | My review | PDF + letter in `output/`: every claim true (in `profile/facts.md`)? Location line right (Munich/remote line only if prepare allowed it)? Du/Sie matches the ad? Gaps honest, not hidden? | 15 min |
| 7 | Apply | Myself, on the company site | 15 min |
| 8 | Mark applied | `/applied JOB-xxxx` → Applied, follow-up date = today + 10 | 1 min |
| 9 | Follow up | List view **Follow-up due** (follow-up date ≤ today) | 5 min |

## Statuses (never delete records: set Rejected instead)

| Status | Meaning | Set by |
|---|---|---|
| New | Imported from an alert email | `upsert_salesforce.py` |
| Shortlisted | Worth a closer look | me |
| Draft Ready | CV + letter built and saved | `tailor.py build` (via `/draft`) |
| Applied | I submitted it | `/applied` |
| Interview / Offer / Rejected | Outcome, or I dropped it | me |

## CV routing
- `Role_Type__c` (set by `/score`): ai-automation → `profile/master_cv_ai_{lang}.tex`; crm, data, it-support, other → `profile/master_cv_{lang}.tex`.
- Language follows the job ad (`Posting_Language__c`): German ad → `_de` CV + Anschreiben, English ad → `_en`.
- `Posting_Language__c` starts as a guess from the title (`pipeline/language.py`), set when a job is imported. Order: gender tag (m/w/d) → DE, (m/f/d)/(all genders) → EN; then German words (Werkstudent, Praktikum, ä/ö/ü/ß …) → DE; then English words (Working Student, Intern, Developer …) → EN; no marker → empty. Older records were filled once by `pipeline/backfill_language.py`.
- `/score` decides the language from the description and overwrites the guess. If it changed, Fit_Reason__c says "language corrected from title guess". Known wrong guesses: English titles with (m/w/d) → DE, German titles with (all genders) → EN. `/draft` still needs `/score` first (it needs Role_Type__c), so it never uses a bare title guess.
- Tests: `.venv/bin/python -m unittest discover tests`.
- `profile/facts.md` is the only source of truth. `tailor.py build` fails if the CV is more than reordered and bolded.

## Common problems
- **Gmail token expired**: `fetch_gmail.py` opens the browser to log in again. If that fails, delete `token.json` and rerun (needs `credentials.json`). "No messages match" means no mail with label `job-alerts` in the last 14 days.
- **Missing description**: `/score` skips the job. LinkedIn/Indeed: paste by hand (step 3). Captcha/login wall: shows in the job's Notes; paste by hand too.
- **Slash commands not loading**: Claude Code was started outside `job-pipeline/`. They live in `.claude/commands/`.
- **Wrong sf org**: every script uses `--target-org jobs`. Check with `sf org display --target-org jobs`; if it fails, log in again: `sf org login web --alias jobs`.
- **New job board**: add a parser to `pipeline/parsers.py` and its sender address to `PARSERS`, then label its emails `job-alerts` in Gmail. Unknown senders are listed in the fetch output, and a sample email goes to `data/samples/`. `Source__c` is a restricted picklist: use an existing value (e.g. `Other`) or add one in `salesforce/.../fields/Source__c.field-meta.xml` and deploy.

## Open items
- After the seminar talk, change "Analysing" → "Analysed" in `profile/facts.md` and `profile/master_cv_ai_en.tex`. Decide on the German line ("Analyse aktueller Forschung…").

## Handover: first prompt for a new agent
> Read CLAUDE.md, RUNBOOK.md, .claude/commands/ and profile/facts.md. Don't change anything yet. Then run `/score` and show me the table.
