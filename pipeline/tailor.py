#!/usr/bin/env python3
"""Prepare, check, compile and save a tailored CV and cover letter for one job.

prepare JOB  copies the master CV and letter template to output/
build JOB    checks that the CV only reorders/bolds master lines, compiles it,
             checks one page, and saves the draft to Salesforce
"""
import argparse
import re
import shutil
import subprocess
import sys
import unicodedata
import zlib
from collections import Counter
from datetime import date
from pathlib import Path

import sfdc

ROOT = sfdc.ROOT
OUTPUT = ROOT / "output"
RELOCATION = {"en": " \\textbullet{} Open to relocation to Munich or remote",
              "de": " \\textbullet{} Offen für Umzug nach München oder remote"}


def slug(text, length):
    for a, b in {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue"}.items():
        text = text.replace(a, b)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"\([mwfdx/ ]+\)|all genders", "", text, flags=re.IGNORECASE)
    return re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-")[:length].strip("-") or "job"


def job_info(name):
    record = sfdc.get(name)
    if not record["Posting_Language__c"] or not record["Role_Type__c"]:
        sys.exit(f"{name} has no language or role type yet. Run /score first.")
    lang = record["Posting_Language__c"].lower()
    stem = f"{slug(record['Company__c'] or '', 30)}_{slug(record['Job_Title__c'] or '', 40)}_{lang}"
    relocation = bool(record["Remote__c"]) or bool(re.search(r"München|Munich", record["Location__c"] or ""))
    return record, lang, stem, relocation


def master_cv(record, lang):
    variant = "ai_" if record["Role_Type__c"] == "ai-automation" else ""
    return ROOT / "profile" / f"master_cv_{variant}{lang}.tex"


def cv_lines(tex, lang, relocation):
    """(section, content) pairs, ignoring comments, bolding and the order of skill lists."""
    pairs, section = Counter(), ""
    for line in tex.splitlines():
        line = line.strip()
        if relocation:
            line = line.replace(RELOCATION[lang], "")
        if not line or line.startswith("%"):
            continue
        while True:
            line, count = re.subn(r"\\textbf\{([^{}]*)\}", r"\1", line)
            if not count:
                break
        if line.startswith(("\\section", "\\subsection{")):
            section = line
        skills = re.match(r"(\\item\[[^\]]*\])\s*(.*)", line)
        if skills:
            line = skills[1] + " " + ", ".join(sorted(p.strip() for p in re.split(r"[,;]", skills[2])))
        pairs[(section, line)] += 1
    return pairs


def page_count(pdf):
    data = pdf.read_bytes()
    blobs = [data]
    for match in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.DOTALL):
        try:
            blobs.append(zlib.decompressobj().decompress(match[1]))
        except zlib.error:
            pass
    return sum(len(re.findall(rb"/Type\s*/Page(?![s\w])", blob)) for blob in blobs)


def prepare(args):
    record, lang, stem, relocation = job_info(args.job)
    OUTPUT.mkdir(exist_ok=True)
    cv, letter = OUTPUT / f"{stem}.tex", OUTPUT / f"{stem}_letter.md"
    shutil.copy(master_cv(record, lang), cv)
    template = (ROOT / "templates" / f"cover_letter_{lang}.md").read_text(encoding="utf-8")
    letter.write_text(re.sub(r"<!--.*?-->\s*", "", template, flags=re.DOTALL), encoding="utf-8")
    print(f"Language: {lang.upper()} | CV variant: {record['Role_Type__c']} | Munich/remote line allowed: {relocation}")
    print(f"Edit: {cv.relative_to(ROOT)}\nFill: {letter.relative_to(ROOT)}\nToday: {date.today()}")


def build(args):
    record, lang, stem, relocation = job_info(args.job)
    cv, letter = OUTPUT / f"{stem}.tex", OUTPUT / f"{stem}_letter.md"
    if not cv.exists() or not letter.exists():
        sys.exit(f"Run 'prepare {args.job}' first")

    master = cv_lines(master_cv(record, lang).read_text(encoding="utf-8"), lang, relocation)
    tailored = cv_lines(cv.read_text(encoding="utf-8"), lang, relocation)
    if master != tailored:
        added = "\n".join(f"  + {line}" for _, line in (tailored - master))
        removed = "\n".join(f"  - {line}" for _, line in (master - tailored))
        sys.exit(f"Fact check failed: only reordering and \\textbf are allowed.\n{added}\n{removed}")

    text = letter.read_text(encoding="utf-8").strip()
    leftover = re.findall(r"\{[a-z_0-9]+\}|<!--", text)
    if leftover:
        sys.exit(f"Cover letter still has placeholders: {leftover}")

    shutil.copy(ROOT / "profile" / "profile.png", OUTPUT / "profile.png")
    run = subprocess.run(["tectonic", cv.name, "--outdir", "."], cwd=OUTPUT, capture_output=True, text=True)
    pdf = cv.with_suffix(".pdf")
    if run.returncode != 0:
        sys.exit(f"LaTeX failed:\n{run.stderr[-2000:]}")
    pages = page_count(pdf)
    if pages != 1:
        sys.exit(f"CV has {pages} pages, expected 1")

    print(f"Fact check passed, 1 page: {pdf.relative_to(ROOT)}")
    if args.check_only:
        return
    sfdc.update(record["Id"], {"Cover_Letter__c": text.replace("**", ""), "Tailored_CV_Path__c": str(pdf.relative_to(ROOT)),
                               "Status__c": "Draft Ready"})
    print(f"{args.job}: cover letter and CV path saved, status Draft Ready")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["prepare", "build"])
    parser.add_argument("job")
    parser.add_argument("--check-only", action="store_true", help="build without writing to Salesforce")
    args = parser.parse_args()
    {"prepare": prepare, "build": build}[args.action](args)


if __name__ == "__main__":
    main()
