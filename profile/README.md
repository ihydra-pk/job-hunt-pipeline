# profile/

Your personal files live here. They are git-ignored (except this README), so they are never pushed.

The pipeline expects:

| File | Used by | Purpose |
|---|---|---|
| `facts.md` | `/score`, `/draft` | The only source of facts about you. Letters and CVs may only state what is here. |
| `master_cv_en.tex`, `master_cv_de.tex` | `tailor.py` | Master CV (LaTeX) for crm, data and it-support roles. |
| `master_cv_ai_en.tex`, `master_cv_ai_de.tex` | `tailor.py` | Master CV for ai-automation roles. |
| `profile.png` | tectonic | Photo included by the CVs. |
| `cover_letter_en_*.md` | `/draft` | Optional tone references for cover letters. |

`tailor.py build` fails if a tailored CV does more than reorder lines and add `\textbf{}` compared with its master, so keep the masters accurate.

Also fill in the `[YOUR ...]` markers in `templates/cover_letter_en.md` and `templates/cover_letter_de.md` once. The bullet headings and project names in `.claude/commands/draft.md` describe the original author's CVs, so adapt them to your own.
