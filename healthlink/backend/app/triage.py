"""Red-flag triage on the patient's "reason for visit".

A telehealth chat or video call is the wrong place for an emergency. If the
reason mentions a red-flag symptom, the booking is held for a nurse to review
instead of being confirmed, and the patient is shown emergency guidance.

This is deliberately simple keyword matching, in English and Malay. It errs on
the side of flagging: a false alarm costs a nurse a minute, a miss could cost
much more. The list is a starting point for clinicians to own and extend, not a
diagnosis.
"""
from __future__ import annotations

import re
from typing import List, Tuple

RED_FLAGS: List[Tuple[str, str]] = [
    ("chest pain or pressure",
     r"chest (pain|tightness|pressure)|pain in (my|the) chest|sakit dada|dada (sakit|sesak|ketat)"),
    ("severe difficulty breathing",
     r"(can'?t|cannot|unable to|struggling to|hard to) breathe|difficulty breathing|"
     r"short(ness)? of breath at rest|gasping|sesak nafas|susah (nak )?bernafas|tak boleh bernafas"),
    ("signs of a stroke",
     r"face (is )?(droop|drooping)|slurred speech|sudden (weakness|numbness)|one[- ]sided (weakness|numbness)|"
     r"\bstroke\b|angin ahmar"),
    ("fainting, unconsciousness or a seizure",
     r"unconscious|passed out|faint(ed|ing)|seizure|convulsion|pengsan|sawan|tidak sedarkan diri"),
    ("severe bleeding",
     r"(heavy|severe|uncontrolled) bleeding|bleeding (heavily|won'?t stop|that won'?t stop)|"
     r"vomiting blood|cough(ing)? (up )?blood|pendarahan (teruk|banyak)|muntah darah"),
    ("a severe allergic reaction",
     r"anaphyla|throat (is )?(closing|swelling|swollen)|swollen (tongue|lips|throat)|bengkak (tekak|lidah|bibir)"),
    ("thoughts of suicide or self-harm",
     r"suicid|kill myself|end my life|self[- ]harm|hurt(ing)? myself|bunuh diri"),
    ("a possible overdose or poisoning",
     r"overdose|took too many|poison(ed|ing)|keracunan|termakan racun"),
    ("a fever in a young baby",
     r"\b(baby|infant|newborn|bayi)\b.{0,40}\b(fever|demam)|\b(fever|demam)\b.{0,40}\b(baby|infant|newborn|bayi)\b"),
    ("a head injury",
     r"head injury|hit (my|his|her|their) head|kepala terhantuk"),
]

_COMPILED = [(label, re.compile(pattern, re.IGNORECASE)) for label, pattern in RED_FLAGS]

EMERGENCY_ADVICE = ("If this is an emergency, call 999 now or go to the nearest emergency department. "
                    "Don't wait for an online consultation.")


def red_flags(reason: str) -> List[str]:
    """Labels of the red flags mentioned in the reason, in list order."""
    return [label for label, rx in _COMPILED if rx.search(reason or "")]
