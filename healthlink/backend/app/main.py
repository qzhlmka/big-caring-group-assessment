"""HealthLink consultation booking API."""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Literal, Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

from .seed import CLINIC_UTC_OFFSET, CLOSE_HOUR, OPEN_HOUR, PATIENT, PATIENTS, SLOT_MINUTES
from .store import Store, from_iso, status_of, to_iso
from .triage import EMERGENCY_ADVICE, red_flags

BOOKING_WINDOW_DAYS = 3


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


class BookingIn(BaseModel):
    doctor_id: str
    type: Literal["chat", "video"]
    scheduled_at: datetime
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def reason_not_blank(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 5:
            raise ValueError("Please describe your reason in a few words.")
        return v

    @field_validator("scheduled_at")
    @classmethod
    def to_naive_utc(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("scheduled_at must include a timezone, e.g. 2026-12-05T07:30:00Z")
        return v.astimezone(timezone.utc).replace(tzinfo=None)


class ReviewIn(BaseModel):
    """A clinician's decision on a booking held by red-flag triage."""
    decision: Literal["cleared", "redirected"]
    note: str = Field("", max_length=500)


DATA_PATH = Path(os.environ.get("HEALTHLINK_DATA", Path(__file__).parent.parent / "data/db.json"))


def create_app(data_path: Path = DATA_PATH, now=utcnow) -> FastAPI:
    app = FastAPI(title="HealthLink API", version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:4200"],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Requested-With"],
    )
    store = Store(data_path, now)

    # ---- availability -------------------------------------------------------
    def slots_for(doctor_id: str) -> List[datetime]:
        """Open 30-minute slots (UTC) in clinic hours over the next few days."""
        current = now()
        taken = store.booked_starts(doctor_id)
        local_now = current + CLINIC_UTC_OFFSET
        day0 = local_now.replace(hour=0, minute=0, second=0)
        out = []
        for d in range(BOOKING_WINDOW_DAYS):
            t = day0 + timedelta(days=d, hours=OPEN_HOUR)
            end = day0 + timedelta(days=d, hours=CLOSE_HOUR)
            while t + timedelta(minutes=SLOT_MINUTES) <= end:
                utc = t - CLINIC_UTC_OFFSET
                if utc > current and to_iso(utc) not in taken:
                    out.append(utc)
                t += timedelta(minutes=SLOT_MINUTES)
        return out

    def validate_slot(start: datetime, taken: set) -> Optional[str]:
        local = start + CLINIC_UTC_OFFSET
        if start <= now():
            return "That time has already passed. Please choose a later slot."
        if local.minute % SLOT_MINUTES or local.second:
            return "Consultations start on the hour or half hour."
        if not (OPEN_HOUR <= local.hour and local + timedelta(minutes=SLOT_MINUTES)
                <= local.replace(hour=CLOSE_HOUR, minute=0)):
            return "Please choose a time within the doctor's hours (9:00 AM to 10:00 PM)."
        if start - now() > timedelta(days=BOOKING_WINDOW_DAYS):
            return f"Bookings open up to {BOOKING_WINDOW_DAYS} days ahead."
        if to_iso(start) in taken:
            return "That slot was just taken. Please pick another time."
        return None

    def doctor_out(d: dict) -> dict:
        open_slots = slots_for(d["id"])
        nxt = open_slots[0] if open_slots else None
        # "Available now" = the doctor can take a consultation starting in the
        # next 30 minutes; otherwise show when they next can.
        available_now = bool(nxt and nxt - now() <= timedelta(minutes=SLOT_MINUTES))
        return {**d, "available_now": available_now,
                "next_available_at": to_iso(nxt) if nxt else None}

    def consultation_out(c: dict) -> dict:
        doc = store.doctor(c["doctor_id"]) or {}
        return {
            "id": c["id"], "type": c["type"], "scheduled_at": c["scheduled_at"],
            "duration_minutes": c["duration_minutes"], "reason": c["reason"],
            "created_at": c["created_at"], "status": status_of(c, now()),
            "doctor": {"id": c["doctor_id"], "name": doc.get("name"),
                       "specialty": doc.get("specialty")},
            "triage": ({"flags": c.get("red_flags", []), "review": c.get("review"),
                        "note": c.get("review_note"), "reviewed_at": c.get("reviewed_at"),
                        "advice": EMERGENCY_ADVICE}
                       if c.get("red_flags") else None),
        }

    # ---- routes -------------------------------------------------------------
    @app.get("/api/me")
    def me():
        return PATIENT

    @app.get("/api/doctors")
    def list_doctors():
        return [doctor_out(d) for d in store.doctors()]

    @app.get("/api/doctors/{doctor_id}/availability")
    def availability(doctor_id: str):
        if not store.doctor(doctor_id):
            raise HTTPException(404, "Doctor not found")
        return {"doctor_id": doctor_id, "slot_minutes": SLOT_MINUTES,
                "timezone": "Asia/Kuala_Lumpur",
                "slots": [to_iso(s) for s in slots_for(doctor_id)]}

    @app.get("/api/doctors/{doctor_id}/consultations")
    def doctor_consultations(doctor_id: str):
        """Doctor-side view: every patient's bookings with this doctor.
        (Demo only: a real system would require the doctor to be signed in.)"""
        if not store.doctor(doctor_id):
            raise HTTPException(404, "Doctor not found")
        rows = []
        for c in store.all_consultations():
            if c["doctor_id"] != doctor_id:
                continue
            out = consultation_out(c)
            out["patient"] = PATIENTS.get(c["patient_id"], {"id": c["patient_id"], "name": "Unknown"})
            rows.append(out)
        return order(rows)

    def order(rows: list) -> list:
        """Held for review first, then upcoming (soonest first), then past and
        referred-elsewhere (most recent first)."""
        held = sorted((r for r in rows if r["status"] == "needs_review"), key=lambda r: r["scheduled_at"])
        upcoming = sorted((r for r in rows if r["status"] == "scheduled"), key=lambda r: r["scheduled_at"])
        past = sorted((r for r in rows if r["status"] in ("completed", "redirected")),
                      key=lambda r: r["scheduled_at"], reverse=True)
        return held + upcoming + past

    @app.get("/api/consultations")
    def list_consultations():
        """Held for review, then upcoming (soonest at top), then past (most recent at top)."""
        return order([consultation_out(c) for c in store.consultations()])

    @app.post("/api/consultations", status_code=201)
    def create_consultation(body: BookingIn):
        if not store.doctor(body.doctor_id):
            raise HTTPException(404, "Doctor not found")
        # Red-flag symptoms: hold the booking for a nurse instead of confirming it.
        flags = red_flags(body.reason)
        extra = {"red_flags": flags, "review": "held"} if flags else None
        row, error = store.create_consultation(
            doctor_id=body.doctor_id, type_=body.type, scheduled_at=body.scheduled_at,
            reason=body.reason, validate_slot=validate_slot, extra=extra)
        if error:
            raise HTTPException(409, error)
        return consultation_out(row)

    @app.post("/api/consultations/{consultation_id}/review")
    def review_consultation(consultation_id: str, body: ReviewIn,
                            x_requested_with: Optional[str] = Header(None)):
        """A nurse's decision on a held booking: clear it for the online
        consultation, or refer the patient to emergency care (frees the slot).
        Demo: no clinician sign-in; a real system would require one."""
        if x_requested_with != "healthlink":
            raise HTTPException(403, "Missing X-Requested-With: healthlink header.")
        row, error = store.review_consultation(consultation_id, body.decision, body.note.strip())
        if error:
            raise HTTPException(*error)
        return consultation_out(row)

    return app


app = create_app()
