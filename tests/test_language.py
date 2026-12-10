"""Run: .venv/bin/python -m unittest discover tests"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
from language import detect_language  # noqa: E402

# Real titles from Job_Posting__c, copied verbatim.
CASES = [
    # English titles with (m/w/d): the gender tag wins, so the guess is DE. /score corrects it.
    ("JOB-0108", "Working Student Founders Associate (m/w/d)", "DE"),
    ("JOB-0079", "Marketing Assistant (m/w/d)", "DE"),
    ("JOB-0121", "First Level Support (m/w/d)", "DE"),
    # No marker at all.
    ("JOB-0020", "Padel City Bocholt sucht Allrounder", None),
    ("JOB-0118", "Workingstudent R&D", None),
    ("JOB-0054", "2026, Student / Research Assistant, Dusseldorf", None),
    # German and English words together: DE.
    ("JOB-0115", "Working Student / Werkstudent — Applied AI - Software Engineering", "DE"),
    ("JOB-0003", "IT Working Student (Werkstudent, all genders)", "DE"),
    # (all genders) beats German words and umlauts.
    ("JOB-0091", "Werkstudent KI & Datenanalyse Firmenkundengeschäft (all genders) - Düsseldorf", "EN"),
    ("JOB-0057", "Working Student (m/f/d) Digital Adoption", "EN"),
    ("JOB-0067", "Student Assistant (HiWi) (f/m/d)", "EN"),
    # Case-insensitive, and German words match inside compounds.
    ("JOB-0103", "WERKSTUDENT IM IT-SUPPORT", "DE"),
    ("JOB-0026", "IT-Werkstudent*in", "DE"),
    # Tag not in the list, so the English words decide.
    ("JOB-0039", "Working Student (f/d/m) Finance Solutions", "EN"),
    ("JOB-0139", "Consultant – AI & Automation / Micros...", "EN"),
]


class DetectLanguageTest(unittest.TestCase):
    def test_real_titles(self):
        for name, title, expected in CASES:
            with self.subTest(name=name, title=title):
                self.assertEqual(detect_language(title), expected)

    def test_intern_is_a_whole_word(self):
        self.assertIsNone(detect_language("Interne Kommunikation"))
        self.assertEqual(detect_language("Data Intern"), "EN")

    def test_empty_title(self):
        self.assertIsNone(detect_language(""))
        self.assertIsNone(detect_language(None))


if __name__ == "__main__":
    unittest.main()
