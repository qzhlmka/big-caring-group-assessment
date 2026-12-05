"""Seed data. Doctors are fictional."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import List

PATIENT = {"id": "p-001", "name": "John Ong", "initials": "JO", "role": "Patient"}

# Other (fictional) patients, so the doctor view has a realistic queue.
PATIENTS = {
    "p-001": {"id": "p-001", "name": "John Ong", "age": 34, "sex": "Male"},
    "p-002": {"id": "p-002", "name": "Nur Aisyah Kamal", "age": 28, "sex": "Female"},
    "p-003": {"id": "p-003", "name": "Lee Wei Ming", "age": 61, "sex": "Male"},
    "p-004": {"id": "p-004", "name": "Kavitha Raman", "age": 45, "sex": "Female"},
    "p-005": {"id": "p-005", "name": "Ahmad Faiz Zulkifli", "age": 39, "sex": "Male"},
    # Children, for the paediatrician (booked by a parent).
    "p-006": {"id": "p-006", "name": "Aryan Kumar", "age": 6, "sex": "Male"},
    "p-007": {"id": "p-007", "name": "Sofea Imani", "age": 3, "sex": "Female"},
    "p-008": {"id": "p-008", "name": "Ethan Chong", "age": 9, "sex": "Male"},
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

    def other(i: int, patient: str, doctor: str, type_: str, slot_idx: int, reason: str) -> dict:
        return {"id": f"c-seed-o{i}", "patient_id": patient, "doctor_id": doctor, "type": type_,
                "scheduled_at": nxt[slot_idx].strftime("%Y-%m-%dT%H:%M:%SZ"),
                "duration_minutes": 30, "reason": reason, "created_at": at(-1, 9)}

    others = []
    for doc_n, doctor in enumerate(d["id"] for d in DOCTORS):
        if doctor == "d-farah-hakim":  # paediatrics: child patients only
            others += [
                other(doc_n * 10 + 1, "p-006", doctor, "video", 1 + doc_n % 2,
                      "Fever up to 38.5°C since yesterday, eating less than usual."),
                other(doc_n * 10 + 2, "p-007", doctor, "video", 3 + doc_n % 3,
                      "Red, itchy rash on cheeks and behind the knees."),
                other(doc_n * 10 + 3, "p-008", doctor, "chat", 6 + doc_n % 4,
                      "Wheezing at night after a cold; has used an inhaler before."),
            ]
            others.append({"id": f"c-seed-o{doc_n * 10 + 4}", "patient_id": "p-006", "doctor_id": doctor,
                           "type": "video", "scheduled_at": at(-1, 11), "duration_minutes": 30,
                           "reason": "Ear pain on the left side, pulling at ear.", "created_at": at(-2, 9)})
            continue
        others += [
            other(doc_n * 10 + 1, "p-002", doctor, "video", 1 + doc_n % 2,
                  "Rash on both forearms for a week, itchy at night."),
            other(doc_n * 10 + 2, "p-003", doctor, "chat", 3 + doc_n % 3,
                  "Need refill of blood pressure medication (amlodipine 5mg)."),
            other(doc_n * 10 + 3, "p-004", doctor, "video", 6 + doc_n % 4,
                  "Follow-up on HbA1c results from last month."),
        ]
        others.append({"id": f"c-seed-o{doc_n * 10 + 4}", "patient_id": "p-005", "doctor_id": doctor,
                       "type": "chat", "scheduled_at": at(-1, 11), "duration_minutes": 30,
                       "reason": "Lower back pain after lifting, 3 days.", "created_at": at(-2, 9)})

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
