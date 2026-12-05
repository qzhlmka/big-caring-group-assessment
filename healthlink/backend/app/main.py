"""HealthLink consultation booking API."""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, List, Literal, Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

from .seed import CLINIC_UTC_OFFSET, CLOSE_HOUR, OPEN_HOUR, PATIENT, PATIENTS, SLOT_MINUTES
from .store import Store, from_iso, status_of, to_iso
from . import ai_triage, claude
from . import assistant as assistant_mod
from .ai_triage import AiCheck
from .assistant import Assistant, AssistantUnavailable, ConversationError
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


class AssistantIn(BaseModel):
    """One patient message to the booking assistant."""
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: Optional[str] = Field(None, max_length=40)


def local_label(utc: datetime) -> str:
    """'Sat 5 Dec, 9:30 PM' in clinic time, for the assistant to quote."""
    t = utc + CLINIC_UTC_OFFSET
    return f"{t:%a} {t.day} {t:%b}, {t.hour % 12 or 12}:{t:%M} {'AM' if t.hour < 12 else 'PM'}"


class ReviewIn(BaseModel):
    """A clinician's decision on a booking held by red-flag triage."""
    decision: Literal["cleared", "redirected"]
    note: str = Field("", max_length=500)


DATA_PATH = Path(os.environ.get("HEALTHLINK_DATA", Path(__file__).parent.parent / "data/db.json"))


def create_app(data_path: Path = DATA_PATH, now=utcnow, ai_check: Optional[AiCheck] = None,
               assistant: Optional[Assistant] = None,
               key_tester: Optional[Callable[[Optional[str]], Optional[str]]] = None,
               server_key: Callable[[], bool] = lambda: False) -> FastAPI:
    """ai_check: optional second-opinion triage (see ai_triage.py). None means
    keyword patterns only, which is what tests get unless they pass a fake.
    assistant: optional booking assistant agent (see assistant.py); None turns
    the assistant endpoint off.
    key_tester: checks a Claude key for the AI settings (claude.test_key);
    None when the SDK isn't installed. server_key: whether the server has its
    own credentials. Tests pass fakes for all of these."""
    app = FastAPI(title="HealthLink API", version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:4200"],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Requested-With", claude.KEY_HEADER],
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
            "triage": ({"flags": c.get("red_flags", []), "ai_flags": c.get("ai_flags", []),
                        "ai_why": c.get("ai_why") or None, "review": c.get("review"),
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

    @app.get("/api/nurse/queue")
    def nurse_queue():
        """Triage nurse's view: bookings held by red-flag triage for every
        doctor, soonest appointment first (it needs deciding before then),
        plus the last decisions made. (Demo: a real system would require a
        nurse to be signed in.)"""
        held, reviewed = [], []
        for c in store.all_consultations():
            if not c.get("review"):
                continue
            out = consultation_out(c)
            out["patient"] = PATIENTS.get(c["patient_id"], {"id": c["patient_id"], "name": "Unknown"})
            (held if out["status"] == "needs_review" else reviewed).append(out)
        held.sort(key=lambda r: r["scheduled_at"])
        reviewed.sort(key=lambda r: r["triage"]["reviewed_at"] or "", reverse=True)
        return {"held": held, "reviewed": reviewed[:10]}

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
    def create_consultation(body: BookingIn, x_anthropic_key: Optional[str] = Header(None)):
        if not store.doctor(body.doctor_id):
            raise HTTPException(404, "Doctor not found")
        # Red-flag symptoms: hold the booking for a nurse instead of confirming it.
        # Keyword patterns first; then the AI may add flags the patterns missed,
        # never remove one. Either way a flag only holds the booking for a nurse.
        flags = red_flags(body.reason)
        extra = None
        try:
            key = claude.clean_key(x_anthropic_key)
        except claude.BadKey:
            key = None  # a bad key never blocks a booking; the keywords still run
        try:
            # No key from the page and none on the server: the call can't succeed, so skip it.
            ai = ai_check(body.reason, api_key=key) if ai_check and (key or server_key()) else None
        except Exception:  # noqa: BLE001  a broken checker must never block a booking
            ai = None
        ai_only = [f for f in ai.flags if f not in flags] if ai else []
        if flags or ai_only:
            extra = {"red_flags": flags + ai_only, "review": "held"}
            if ai_only:
                extra.update({"ai_flags": ai_only, "ai_why": ai.why})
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

    # ---- booking assistant (agent) -----------------------------------------
    class AgentTools:
        """What the assistant can look at. Read-only: it proposes, the patient books."""

        def list_doctors(self) -> list:
            out = []
            for d in store.doctors():
                slots = slots_for(d["id"])
                out.append({k: d[k] for k in ("id", "name", "specialty", "languages", "years_experience")}
                           | {"next_open_slot": local_label(slots[0]) if slots else None})
            return out

        def open_slots(self, doctor_id: str):
            if not store.doctor(doctor_id):
                return None
            return [{"start": to_iso(s), "label": local_label(s)} for s in slots_for(doctor_id)[:24]]

        def check_booking(self, doctor_id: str, type_: str, scheduled_at: str, reason: str):
            if not store.doctor(doctor_id):
                return "unknown doctor_id."
            if type_ not in ("chat", "video"):
                return "type must be chat or video."
            if not 5 <= len(reason) <= 500:
                return "the reason must be 5-500 characters."
            try:
                start = from_iso(scheduled_at)
            except ValueError:
                return "scheduled_at must be a slot `start` value from get_open_slots."
            return validate_slot(start, store.booked_starts(doctor_id))

        def doctor(self, doctor_id: str):
            return store.doctor(doctor_id)

        def now_label(self) -> str:
            return local_label(now())

    agent_tools = AgentTools()

    # ---- AI settings ---------------------------------------------------------
    @app.get("/api/ai")
    def ai_status():
        """What the page's AI settings show: which AI features are on, and
        whether the server has its own key (otherwise testers paste theirs)."""
        return {"model": claude.MODEL, "sdk": key_tester is not None,
                "server_key": server_key(), "assistant": assistant is not None,
                "triage": ai_check is not None}

    @app.post("/api/ai/test")
    def ai_test(x_requested_with: Optional[str] = Header(None),
                x_anthropic_key: Optional[str] = Header(None)):
        """Check the key the page sent (or the server's, if none) works, without
        spending tokens. The key isn't stored."""
        if x_requested_with != "healthlink":
            raise HTTPException(403, "Missing X-Requested-With: healthlink header.")
        if key_tester is None:
            raise HTTPException(503, "AI needs the anthropic package (Python 3.10+) on the server.")
        try:
            key = claude.clean_key(x_anthropic_key)
        except claude.BadKey as e:
            raise HTTPException(400, str(e))
        error = key_tester(key)
        if error:
            raise HTTPException(400, error)
        return {"ok": True, "using": "your key" if key else "the server's key"}

    @app.post("/api/assistant")
    def assistant_message(body: AssistantIn, x_requested_with: Optional[str] = Header(None),
                          x_anthropic_key: Optional[str] = Header(None)):
        """One patient message in, the assistant's reply out, plus a booking for
        the patient to confirm (if it proposed one) and emergency guidance (if
        the message mentions a red flag). It never books by itself."""
        # Each message costs an API call: only this site's page may send them.
        if x_requested_with != "healthlink":
            raise HTTPException(403, "Missing X-Requested-With: healthlink header.")
        if assistant is None:
            raise HTTPException(503, assistant_mod.UNAVAILABLE)
        try:
            key = claude.clean_key(x_anthropic_key)
        except claude.BadKey as e:
            raise HTTPException(400, str(e))
        if key is None and not server_key():
            raise HTTPException(503, assistant_mod.NO_KEY)
        try:
            return assistant.send(agent_tools, body.message, body.conversation_id, api_key=key).to_json()
        except ConversationError as e:
            raise HTTPException(400, str(e))
        except AssistantUnavailable as e:
            rejected = type(e.__cause__).__name__ == "AuthenticationError"
            raise HTTPException(503, assistant_mod.KEY_REJECTED if rejected else assistant_mod.UNAVAILABLE)

    return app


def create_live_app(data_path: Path = DATA_PATH) -> FastAPI:
    """The app with its AI features wired to the real Claude API (if installed)."""
    return create_app(data_path, ai_check=ai_triage.from_env(), assistant=assistant_mod.from_env(),
                      key_tester=claude.test_key if claude.sdk_available() else None,
                      server_key=claude.server_has_key)


app = create_live_app()
