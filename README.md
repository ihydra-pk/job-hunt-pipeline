# Job Hunt Pipeline

Collects student job ads from email alerts, tracks them in Salesforce, scores how well each one fits you, and drafts a tailored one-page CV and cover letter. You review and submit every application yourself; nothing is sent automatically.

```
Job alert emails ──► Gmail label "job-alerts" ──► fetch_gmail.py ──► Salesforce (Job_Posting__c, Status New)
                                                                          │
            you triage in Salesforce (Shortlisted / Rejected) ◄───────────┘
                                │
   /describe (fetch ad text) ► /score (fit score + ranked table) ► /draft JOB-xxxx (CV PDF + letter)
                                                                          │
                              you review, apply on the company site, then /applied JOB-xxxx
```

## Why I built it

As an M.Sc. student looking for a working-student job in Germany, I was getting a steady stream of job-alert emails from LinkedIn, Indeed and StepStone, in German and English. Tracking them by hand meant losing good ads and writing every CV from scratch. So I built the workflow I wanted: one list of jobs in Salesforce, a fit score for each, and a first draft of the application that I check and send myself.

**Stack:** Python, Gmail API (read-only OAuth), Salesforce DX (custom object, list views, upserts through the `sf` CLI), LaTeX, AI coding agents (Claude Code / opencode)

**Design choices**

- **The AI can't invent experience.** A tailored CV may only reorder lines from the master CV and bold words. `tailor.py build` compares the two and stops with an error if anything else changed. Cover letters may only use facts from one facts file.
- **A person sends every application.** The pipeline drafts, I review and apply. Nothing is submitted automatically.
- **No duplicate jobs.** The job URL, with tracking parameters stripped, is the external ID for Salesforce upserts, so the same ad from two alert emails becomes one record.
- **German or English.** The posting language decides whether the German or the English CV and letter are drafted.

The rest of this README is a setup guide, so another student can run the pipeline with their own profile.

---

The `/describe`, `/score`, `/draft` and `/applied` commands run in an AI coding agent. This guide uses **opencode** with an OpenAI-compatible API (for example your university's). The plain scripts work without any agent.

---

## 1. Install the tools

You need macOS or Linux with:

| Tool | Install | Used for |
|---|---|---|
| git, Python 3.10+ | usually preinstalled; otherwise `brew install python` | the pipeline scripts |
| Node.js | `brew install node` | needed by the Salesforce CLI |
| Salesforce CLI (`sf`) | `npm install --global @salesforce/cli` | talking to your Salesforce org |
| tectonic | `brew install tectonic` | compiling the LaTeX CVs |
| opencode | `curl -fsSL https://opencode.ai/v2/install \| bash` (see [opencode.ai/docs](https://opencode.ai/docs/)) | the AI commands |

Then clone the repo and set up Python:

```bash
git clone https://github.com/ihydra-pk/job-hunt-pipeline.git
cd job-hunt-pipeline
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover tests     # should pass
```

Run every command from this folder.

## 2. Set up job alert emails

1. Use a **Gmail** account. The pipeline reads mail through the Gmail API.
2. Create job alerts that send email to that address. These senders have parsers (`pipeline/parsers.py`):
   - LinkedIn: `jobalerts-noreply@linkedin.com`
   - Indeed: `donotreply@jobalert.indeed.com`
   - StepStone: `info@jobagent.stepstone.de`
   - Greenhouse: `notifications@us.greenhouse-jobs.com`

   Good search terms: Werkstudent, Working Student, Studentische Hilfskraft, SHK, HiWi, plus your field (Data, IT Support, AI, ...) and your city.
3. In Gmail, create a label named exactly **`job-alerts`**.
4. Create a Gmail filter (Settings → Filters and blocked addresses → Create a new filter). In **From**, enter:
   ```
   jobalerts-noreply@linkedin.com OR donotreply@jobalert.indeed.com OR info@jobagent.stepstone.de OR notifications@us.greenhouse-jobs.com
   ```
   Choose **Apply the label: job-alerts**, and tick **Also apply filter to matching conversations**.

The fetcher reads mail with that label from the **last 14 days** and remembers which emails it has already processed.

> Other job boards: alerts from unknown senders are listed in the fetch output, and a sample email is saved to `data/samples/`. Add a parser in `pipeline/parsers.py` and its sender to `PARSERS`.

## 3. Connect Gmail (Google Cloud OAuth)

The script only asks for **read-only** Gmail access (`gmail.readonly`).

1. Go to [console.cloud.google.com](https://console.cloud.google.com/) → create a new project (e.g. "job-pipeline").
2. **APIs & Services → Library** → search **Gmail API** → **Enable**.
3. **APIs & Services → OAuth consent screen** (also called "Google Auth Platform"):
   - User type **External**, app name of your choice, your email as the support and developer contact.
   - Under **Test users** (Audience), add **your own Gmail address**.
   - Leave it in **Testing**. You don't need to publish or verify it.
4. **APIs & Services → Credentials → Create credentials → OAuth client ID** → application type **Desktop app** → Create → **Download JSON**.
5. Rename the file to **`credentials.json`** and put it in the repo root. It is git-ignored; never commit it.
6. Test it:
   ```bash
   .venv/bin/python pipeline/fetch_gmail.py
   ```
   A browser opens. Log in, click **Continue** on "Google hasn't verified this app", and allow read access. A `token.json` is saved, also git-ignored.

In Testing mode Google expires the login after about 7 days. When that happens, the script just opens the browser again.

## 4. Set up Salesforce

1. Sign up for a free **Developer Edition** org: [developer.salesforce.com/signup](https://developer.salesforce.com/signup). Verify the email and set a password.
2. Log the CLI in with the alias **`jobs`**. Every script uses `--target-org jobs`.
   ```bash
   cd salesforce
   sf org login web --alias jobs
   ```
3. Deploy the data model (object `Job_Posting__c`, fields, list views, the **Job Pipeline** app) and give yourself access:
   ```bash
   sf project deploy start --source-dir force-app --target-org jobs
   sf org assign permset --name Job_Pipeline_Access --target-org jobs
   sf org display --target-org jobs      # check that the alias works
   cd ..
   ```
4. In the browser: **App Launcher (9 dots) → Job Pipeline → Job Postings**. List views: New, Draft Ready, Applied, Follow-up due.

Now the first import should work:

```bash
./scripts/daily_run.sh        # fetch alerts, then insert new jobs with Status "New"
```

## 5. Add your profile (stays private)

Everything in `profile/` is git-ignored except its README. The AI may only state facts written there. Create:

| File | What to put in it |
|---|---|
| `profile/facts.md` | Every fact about you: studies, work experience, projects, skills, certificates, languages with levels, hours per week, enrolment period. This is the **only** source the AI may use. |
| `profile/master_cv_en.tex`, `profile/master_cv_de.tex` | Your full CV in LaTeX, English and German. It must compile with `tectonic` to **exactly one page**. |
| `profile/master_cv_ai_en.tex`, `profile/master_cv_ai_de.tex` | A second CV version for AI/automation roles. It can be a copy of the one above if you don't need two. |
| `profile/profile.png` | Your CV photo. The build copies this file, so it must exist, even if your `.tex` doesn't use it. |
| `profile/cover_letter_en_*.md` | Optional: one or two letters you wrote, as a tone reference. |

Check a CV compiles: `cd profile && tectonic master_cv_en.tex && cd ..`

Rules the build enforces (`pipeline/tailor.py build`):
- A tailored CV may only **reorder** lines and add `\textbf{...}` compared with its master. Any other change fails the fact check, so keep the masters accurate and complete.
- Section headings use `\section` / `\subsection{...}`, and skill lines use `\item[Label] a, b, c`.

## 6. Make it yours

Edit these files once:

1. **`templates/cover_letter_en.md`** and **`templates/cover_letter_de.md`**: replace every `[YOUR ...]` / `[LEVEL]` marker. Leave the `{curly}` placeholders; the AI fills those for each job.
2. **`.opencode/commands/score.md`**:
   - Replace "distance from Paderborn" with your city.
   - Replace "(the candidate has B1)" with your German level, and adjust the German points if needed.
   - Change the scoring weights if you like.
3. **`.opencode/commands/draft.md`**: the "CV variants" section lists the original author's section names, bullet headings and project names. Rewrite it with **your** CV's headings and the order you want for each role type (ai-automation, crm, data).
4. **`CLAUDE.md`**: opencode reads this as the project rules because there is no `AGENTS.md`. Update the goal line (city, radius) and the "Scoring" location line.
5. Optional: `RELOCATION` in `pipeline/tailor.py` is an optional "open to relocation to Munich or remote" line. It does nothing unless your CV contains that exact line.

## 7. Connect opencode to your university API

Your university should give you an **API key**, a **base URL** (OpenAI-compatible, usually ending in `/v1`), and a list of **model names**. Pick a large model that supports **tool/function calling**; small models struggle with `/score` and `/draft`.

Create `opencode.json` in the repo root:

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "providers": {
    "uni": {
      "name": "University API",
      "env": ["UNI_API_KEY"],
      "package": "@opencode/ai/providers/openai-compatible",
      "settings": {
        "baseURL": "https://YOUR-UNI-ENDPOINT/v1"
      },
      "models": {
        "MODEL-NAME": { "name": "MODEL-NAME" }
      }
    }
  },
  "model": "uni/MODEL-NAME"
}
```

Then set the key and start opencode **in the repo folder**:

```bash
export UNI_API_KEY="your-key"     # add it to ~/.zshrc to keep it
opencode
```

Never commit your API key. If the config format above is rejected, compare it with the current [opencode providers docs](https://opencode.ai/docs/providers/). You can also add the provider interactively with `/connect` and choose the model with `/models`.

Check that it works: type `/` in opencode. You should see `describe`, `score`, `draft` and `applied` (from `.opencode/commands/`). Keep opencode's approval prompts for shell commands **on**. The AI reads job ads written by strangers, and the commands tell it to treat them as untrusted data.

## 8. Weekly routine (~1.5 h)

| # | Step | How |
|---|---|---|
| 1 | Import new jobs | `./scripts/daily_run.sh` |
| 2 | Triage | Salesforce → Job Pipeline → Job Postings → list view **New** → set Status to **Shortlisted** or **Rejected** |
| 3 | Get descriptions | In opencode: `/describe`. LinkedIn and Indeed block automated reading, so for those copy the ad text into `output/describe/JOB-xxxx.txt` and run `.venv/bin/python pipeline/jobs.py save-description JOB-xxxx output/describe/JOB-xxxx.txt`, or paste it into the **Description** field in Salesforce. |
| 4 | Score | `/score` → ranked table with fit score, gaps and verdict |
| 5 | Draft the best ones | `/draft JOB-xxxx` for each → PDF + letter in `output/`, Status **Draft Ready** |
| 6 | Review | Is every claim true? Are the gaps honest? Does Du/Sie match the ad? |
| 7 | Apply | Yourself, on the company site |
| 8 | Mark applied | `/applied JOB-xxxx` → Status Applied, follow-up date in 10 days |
| 9 | Follow up | List view **Follow-up due** |

Never delete records; set them to **Rejected**. See `RUNBOOK.md` for status meanings and more detail. It was written for Claude Code, but the steps are the same.

## Troubleshooting

| Problem | Fix |
|---|---|
| `No messages match 'label:job-alerts newer_than:14d'` | The label name is wrong, the filter isn't applied, or no alerts arrived in 14 days. |
| Gmail login fails | Delete `token.json` and rerun. Check that your address is a **Test user** on the consent screen. |
| `sf ... failed` / wrong org | `sf org display --target-org jobs`; if that fails, `sf org login web --alias jobs` again. |
| `/score` skips a job | It has no description. Do step 3. |
| `Fact check failed` on `/draft` | The tailored CV changed wording. Only reordering and `\textbf` are allowed. |
| `CV has 2 pages` | Shorten your master CV so it fits on one page. |
| `Cover letter still has placeholders` | A `{...}` placeholder wasn't filled. Edit the letter in `output/` and rerun `.venv/bin/python pipeline/tailor.py build JOB-xxxx`. |
| Slash commands missing in opencode | Start opencode from the repo root. Commands live in `.opencode/commands/`. |
