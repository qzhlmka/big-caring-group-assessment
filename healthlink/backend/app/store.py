"""File-backed JSON store. One lock guards read-modify-write so two requests
cannot book the same slot."""
from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, List, Optional

from .seed import DOCTORS, PATIENT, seed_consultations

UTC_FMT = "%Y-%m-%dT%H:%M:%SZ"


def to_iso(dt: datetime) -> str:
    return dt.strftime(UTC_FMT)


def from_iso(s: str) -> datetime:
    return datetime.strptime(s, UTC_FMT)


class Store:
    def __init__(self, path: Path, now: Callable[[], datetime]):
        self.path = path
        self.now = now  # naive UTC; injectable for tests
        self._lock = threading.Lock()
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            self._write({"consultations": seed_consultations(now())})

    # -- low level ---------------------------------------------------------
    def _read(self) -> dict:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _write(self, data: dict) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)  # atomic on POSIX: no half-written file

    # -- queries -----------------------------------------------------------
    def doctors(self) -> List[dict]:
        return DOCTORS

    def doctor(self, doctor_id: str) -> Optional[dict]:
        return next((d for d in DOCTORS if d["id"] == doctor_id), None)

    def consultations(self, patient_id: str = PATIENT["id"]) -> List[dict]:
        rows = [c for c in self._read()["consultations"] if c["patient_id"] == patient_id]
        return sorted(rows, key=lambda c: c["scheduled_at"], reverse=True)

    def all_consultations(self) -> List[dict]:
        return self._read()["consultations"]

    def booked_starts(self, doctor_id: str) -> set:
        return _taken(self._read()["consultations"], doctor_id)

    # -- commands ----------------------------------------------------------
    def create_consultation(self, *, doctor_id: str, type_: str, scheduled_at: datetime,
                            reason: str, validate_slot: Callable[[datetime, set], Optional[str]],
                            extra: Optional[dict] = None) -> tuple:
        """Returns (consultation, None) or (None, error_message)."""
        with self._lock:
            data = self._read()
            error = validate_slot(scheduled_at, _taken(data["consultations"], doctor_id))
            if error:
                return None, error
            row = {
                "id": "c-" + uuid.uuid4().hex[:10],
                "patient_id": PATIENT["id"],
                "doctor_id": doctor_id,
                "type": type_,
                "scheduled_at": to_iso(scheduled_at),
                "duration_minutes": 30,
                "reason": reason,
                "created_at": to_iso(self.now()),
                **(extra or {}),
            }
            data["consultations"].append(row)
            self._write(data)
            return row, None


    def review_consultation(self, consultation_id: str, decision: str, note: str) -> tuple:
        """Record a clinician's decision on a held booking.
        Returns (row, None) or (None, (http_status, message))."""
        with self._lock:
            data = self._read()
            row = next((c for c in data["consultations"] if c["id"] == consultation_id), None)
            if row is None:
                return None, (404, "Consultation not found")
            if row.get("review") != "held":
                return None, (409, "This booking isn't waiting for review.")
            row.update({"review": decision, "review_note": note, "reviewed_at": to_iso(self.now())})
            self._write(data)
            return row, None


def _taken(consultations: List[dict], doctor_id: str) -> set:
    """Slot starts that are booked. A booking referred to emergency care frees its slot."""
    return {c["scheduled_at"] for c in consultations
            if c["doctor_id"] == doctor_id and c.get("review") != "redirected"}


def status_of(row: dict, now: datetime) -> str:
    """Derived, never stored. Held for review / referred elsewhere win; otherwise a
    booking is Completed once its slot has ended."""
    if row.get("review") == "held":
        return "needs_review"
    if row.get("review") == "redirected":
        return "redirected"
    end = from_iso(row["scheduled_at"]) + timedelta(minutes=row["duration_minutes"])
    return "completed" if end <= now else "scheduled"
