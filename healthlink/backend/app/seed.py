"""Seed data. Doctors are fictional."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import List

PATIENT = {"id": "p-001", "name": "John Ong", "initials": "JO", "role": "Patient"}

def _p(pid: str, name: str, age: int, sex: str) -> dict:
    return {"id": pid, "name": name, "age": age, "sex": sex}


# Other (fictional) patients, so each doctor view has its own realistic queue.
PATIENTS = {p["id"]: p for p in [
    _p("p-001", "John Ong", 34, "Male"),
    # General Practitioner
    _p("p-002", "Nur Aisyah Kamal", 28, "Female"),
    _p("p-010", "Muthu Krishnan", 52, "Male"),
    _p("p-011", "Chloe Wong", 24, "Female"),
    _p("p-012", "Hafiz Rahman", 31, "Male"),
    # Family Medicine
    _p("p-003", "Lee Wei Ming", 61, "Male"),
    _p("p-013", "Siti Hajar Osman", 36, "Female"),
    _p("p-014", "Ravi Chandran", 45, "Male"),
    # Internal Medicine
    _p("p-004", "Kavitha Raman", 45, "Female"),
    _p("p-015", "Tan Ah Kow", 68, "Male"),
    _p("p-016", "Norazlina Yusof", 50, "Female"),
    _p("p-017", "Gurpreet Kaur", 57, "Female"),
    _p("p-005", "Ahmad Faiz Zulkifli", 39, "Male"),
    # Paediatrics (booked by a parent)
    _p("p-006", "Aryan Kumar", 6, "Male"),
    _p("p-007", "Sofea Imani", 3, "Female"),
    _p("p-008", "Ethan Chong", 9, "Male"),
    # Dermatology
    _p("p-018", "Amelia Lim", 19, "Female"),
    _p("p-019", "Kumaran Pillai", 43, "Male"),
    _p("p-020", "Farhana Ismail", 33, "Female"),
]}

# Each doctor's queue: different patients, reasons that fit the specialty, and
# different lengths. ("slot", n) = the n-th open clinic slot from now (kept
# within the next ~5 hours of clinic time); ("day", d, h, m) = a fixed local time
# d days from today (negative = already happened).
QUEUES = {
    "d-sarah-lim": [
        ("p-002", "video", ("slot", 2), "Fever 38.2°C and body aches since last night."),
        ("p-010", "chat", ("slot", 5), "Sore throat and dry cough for 4 days, no fever."),
        ("p-011", "chat", ("slot", 8), "Vomiting and diarrhoea since yesterday after eating out."),
        ("p-012", "video", ("day", -1, 10, 0), "Sprained ankle playing futsal; swelling and pain on walking."),
    ],
    "d-aiman-rashid": [
        ("p-003", "chat", ("slot", 3), "Refill of blood pressure medication (amlodipine 5mg)."),
        ("p-013", "video", ("slot", 6), "Cholesterol results after 3 months of diet changes."),
        ("p-014", "video", ("day", -2, 11, 30), "Annual health screening results review."),
    ],
    "d-priya-nair": [
        ("p-004", "video", ("slot", 2), "HbA1c came back at 8.1%; review of diabetes medication."),
        ("p-015", "video", ("slot", 4), "Short of breath when climbing stairs for two weeks."),
        ("p-016", "chat", ("slot", 7), "Thyroid blood test (TSH) results follow-up."),
        ("p-017", "chat", ("slot", 9), "Home blood pressure readings around 150/95 this week."),
        ("p-005", "chat", ("day", -1, 11, 0), "Heartburn after most meals for a month."),
    ],
    "d-farah-hakim": [
        ("p-006", "video", ("slot", 2), "Fever up to 38.5°C since yesterday, eating less than usual."),
        ("p-007", "video", ("slot", 5), "Red, itchy rash on cheeks and behind the knees."),
        ("p-008", "chat", ("slot", 8), "Wheezing at night after a cold; has used an inhaler before."),
        ("p-006", "video", ("day", -1, 11, 0), "Ear pain on the left side, pulling at ear."),
    ],
    "d-daniel-tan": [
        ("p-018", "video", ("slot", 3), "Acne on cheeks and jaw, no better after 2 months of pharmacy cream."),
        ("p-019", "video", ("slot", 6), "A mole on my back has changed shape and darkened."),
        ("p-020", "video", ("day", -1, 15, 0), "Itchy rash on both forearms; follow-up on the steroid cream."),
    ],
}

# Consultation hours in clinic local time (Malaysia, UTC+8, no DST).
CLINIC_UTC_OFFSET = timedelta(hours=8)
OPEN_HOUR, CLOSE_HOUR = 9, 22
SLOT_MINUTES = 30

DOCTORS: List[dict] = [
    {"id": "d-sarah-lim", "name": "Dr. Sarah Lim", "specialty": "General Practitioner",
     "languages": ["English", "Mandarin", "Malay"], "years_experience": 9},
    {"id": "d-aiman-rashid", "name": "Dr. Aiman Rashid", "specialty": "Family Medicine",
     "languages": ["English", "Malay"], "years_experience": 12},
    {"id": "d-priya-nair", "name": "Dr. Priya Nair", "specialty": "Internal Medicine",
     "languages": ["English", "Tamil", "Malay"], "years_experience": 15},
    {"id": "d-farah-hakim", "name": "Dr. Farah Hakim", "specialty": "Paediatrics",
     "languages": ["English", "Malay"], "years_experience": 7},
    {"id": "d-daniel-tan", "name": "Dr. Daniel Tan", "specialty": "Dermatology",
     "languages": ["English", "Mandarin", "Cantonese"], "years_experience": 11},
]


def _local_to_utc(local: datetime) -> datetime:
    return local - CLINIC_UTC_OFFSET


def _next_open_slots(now_utc: datetime, n: int) -> List[datetime]:
    """Next n slot starts (UTC) after now that fall inside clinic hours."""
    local = (now_utc + CLINIC_UTC_OFFSET).replace(second=0, microsecond=0)
    t = local.replace(minute=0) + timedelta(hours=1)
    out = []
    while len(out) < n:
        if OPEN_HOUR <= t.hour and t + timedelta(minutes=SLOT_MINUTES) <= t.replace(hour=CLOSE_HOUR, minute=0):
            out.append(_local_to_utc(t))
        t += timedelta(minutes=SLOT_MINUTES)
    return out


def seed_consultations(now_utc: datetime) -> List[dict]:
    """Two past (completed) consultations and one upcoming, relative to now,
    mirroring the mockup's 'My Consultations' column."""
    local_today = (now_utc + CLINIC_UTC_OFFSET).replace(hour=0, minute=0, second=0, microsecond=0)

    def at(days: int, hour: int, minute: int = 0) -> str:
        return _local_to_utc(local_today + timedelta(days=days, hours=hour, minutes=minute)
                             ).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Upcoming slots for other patients, always inside clinic hours.
    nxt = _next_open_slots(now_utc, 12)

    others = []
    for doctor, queue in QUEUES.items():
        for n, (patient, type_, when, reason) in enumerate(queue, start=1):
            if when[0] == "slot":
                scheduled = nxt[when[1]].strftime("%Y-%m-%dT%H:%M:%SZ")
                created = at(-1, 9)
            else:
                _, days, hour, minute = when
                scheduled = at(days, hour, minute)
                created = at(days - 1, 9)
            others.append({"id": f"c-seed-{doctor[2:]}-{n}", "patient_id": patient, "doctor_id": doctor,
                           "type": type_, "scheduled_at": scheduled, "duration_minutes": 30,
                           "reason": reason, "created_at": created})

    return others + [
        {"id": "c-seed-1", "patient_id": PATIENT["id"], "doctor_id": "d-sarah-lim",
         "type": "chat", "scheduled_at": at(1, 15, 30), "duration_minutes": 30,
         "reason": "Follow-up on persistent cough.", "created_at": at(-1, 10)},
        {"id": "c-seed-2", "patient_id": PATIENT["id"], "doctor_id": "d-aiman-rashid",
         "type": "video", "scheduled_at": at(-10, 10), "duration_minutes": 30,
         "reason": "Blood pressure review.", "created_at": at(-12, 9)},
        {"id": "c-seed-3", "patient_id": PATIENT["id"], "doctor_id": "d-priya-nair",
         "type": "chat", "scheduled_at": at(-16, 14), "duration_minutes": 30,
         "reason": "Fever and sore throat for 2 days.", "created_at": at(-16, 11)},
    ]
