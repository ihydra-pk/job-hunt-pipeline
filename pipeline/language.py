"""Guess the posting language (DE/EN) from a job title.

This is only a first guess for new records. /score decides the language from the
description and overwrites it.
"""
import re
import unicodedata

DE_TAGS = ["(m/w/d)", "(w/m/d)", "(d/m/w)"]
EN_TAGS = ["(m/f/d)", "(f/m/d)", "(all genders)"]
# German words also match inside compounds (Softwareentwickler, Lagermitarbeiter).
DE_WORDS = re.compile(
    r"werkstudent|studentische hilfskraft|praktikum|praktikant|mitarbeiter|aushilfe"
    r"|entwickler|berater|sachbearbeiter|[äöüß]|\b(?:shk|whk|hiwi)\b")
# English words match whole words only, so "Intern" does not hit "Interne" or "International".
EN_WORDS = re.compile(
    r"\b(?:working student|student assistant|intern|internship|developer|engineer|consultant|analyst)\b")


def detect_language(title):
    """Return "DE", "EN" or None. Gender tag first; a German word beats an English one."""
    text = unicodedata.normalize("NFC", title or "").lower()  # not casefold: it turns ß into ss
    if any(tag in text for tag in DE_TAGS):
        return "DE"
    if any(tag in text for tag in EN_TAGS):
        return "EN"
    if DE_WORDS.search(text):
        return "DE"
    if EN_WORDS.search(text):
        return "EN"
    return None
