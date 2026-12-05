# HealthLink: Book a Doctor Consultation

Part 1 of the AI/Automation Engineer assessment. Patients browse doctors, book a
chat or video consultation, and see upcoming and past consultations.

**Extra: doctor workspace mockup** at `/doctor` (use the "Demo view" switch in the
header). A doctor sees their queue of upcoming consultations grouped by day, with
"starts in" times, the selected patient's age/sex and reason for visit, and their
previous consultations with that patient. The queue is real API data, so a
booking made in the patient view shows up there (it refreshes every 30 s).
Starting the chat/video room and saving notes are deliberately mocked and
labelled as such. "Signed in as" is a demo picker; there is no doctor auth.

- `frontend/`: Angular 21 (standalone components, signals, zoneless)
- `backend/`: FastAPI, file-based JSON storage

## Run it

Requires Python 3.9+ and Node 20.19+ / 22.12+ / 24+.

```bash
# API on :8000
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --port 8000
```

```bash
# Web on :4200 (proxies /api to :8000)
cd frontend
npm install
npm start
```

Open http://localhost:4200. API docs: http://localhost:8000/docs.

Tests:

```bash
cd backend && .venv/bin/python -m pytest -q      # 43 API tests
cd frontend && npx ng test --watch=false         # time-formatting tests
```

Reset demo data: stop the API, delete `backend/data/db.json`, start it again.
It re-seeds relative to the current date: John has one upcoming and two past
consultations, and each doctor gets a few bookings from other fictional patients
(child patients for the paediatrician), always inside clinic hours.

## API

| Method | Path | Notes |
|---|---|---|
| GET | `/api/doctors` | includes `available_now` and `next_available_at`, computed from bookings |
| GET | `/api/doctors/{id}/availability` | open 30-min slots, 9:00–22:00 Malaysia time, next 3 days |
| POST | `/api/consultations` | `{doctor_id, type: chat\|video, scheduled_at (ISO, with tz), reason}` |
| GET | `/api/consultations` | current patient's bookings, upcoming (soonest first) then past |
| GET | `/api/doctors/{id}/consultations` | doctor view: all patients' bookings with that doctor, with patient summary |
| GET | `/api/nurse/queue` | nurse view: `{held, reviewed}`; held bookings for every doctor (soonest first) and the last 10 decisions |
| POST | `/api/consultations/{id}/review` | clinician decision on a held booking: `{decision: cleared\|redirected, note}`; needs header `X-Requested-With: healthlink` |
| GET | `/api/me` | demo patient |

Errors: `422` for malformed input (bad type, empty or 500+ char reason, time
without timezone), `404` for unknown doctor, `409` for a time that is past,
outside clinic hours, not on a half-hour, beyond 3 days, or already taken.

## Red-flag triage (human review)

A video or chat consultation is the wrong place for an emergency. When a patient books,
the reason for visit is checked for red-flag symptoms in English and Malay
([`backend/app/triage.py`](backend/app/triage.py)): chest pain, severe breathing
difficulty, stroke signs, fainting or seizures, severe bleeding, severe allergic
reactions, thoughts of suicide or self-harm, overdose or poisoning, a fever in a young
baby, and head injury.

- **The patient** sees "this may need urgent care", a **Call 999** button and an
  explanation, instead of a booking confirmation. The booking shows as
  *Awaiting nurse review*.
- **The booking is held, not confirmed.** It keeps its slot and appears in a
  review queue in the **Nurse view** (all doctors' held bookings, soonest
  first). The doctor sees it in their workspace as *Waiting for nurse review*,
  read-only.
- **The triage nurse decides** (Nurse view): *Clear for online consultation*, which confirms it, or
  *Refer to emergency care*, which frees the slot. Either way, with a note the patient
  can see.

The matching is deliberately simple and errs towards flagging: a false alarm costs a
nurse a minute, while a miss could cost far more. It is a starting list for clinicians
to own, not a diagnosis. Ordinary reasons ("short of breath on stairs", a child's
fever) are tested not to trigger it.

## Decisions

- **Status is derived, not stored.** A consultation is `completed` once its
  30-minute slot has ended. There is no status field that can drift from reality.
- **Clinic time everywhere.** Doctor hours are defined in Malaysia time (UTC+8),
  so the server validates in that zone and the UI formats in `Asia/Kuala_Lumpur`
  regardless of the device's timezone. Stored times are UTC.
- **Double booking is prevented server-side**, under a lock around the
  read-check-write of the JSON file (written atomically via rename).
- **Slot conflicts never silently change the patient's time.** If someone else
  takes the chosen slot between loading and submitting, the API returns 409, the
  panel refreshes availability, clears the time to "Choose a new time", keeps the
  typed reason, and moves focus to the time field.
- **Auth is out of scope.** A single demo patient (John) is assumed; the API
  shape (`/api/me`, consultations scoped by patient id) leaves room for it.
- **Doctor photos are initials avatars.** The mockup uses photos; I had none to
  use legitimately.
- **Mockup deviation:** the "Scheduled" badge is brand blue rather than lavender,
  to keep one accent colour.

## Verified by hand (in the browser)

- Desktop 1440px and mobile 375px; no horizontal scroll; booking panel is a
  right-side drawer on desktop and full-screen on mobile.
- Empty submit shows inline errors; Escape and the close button dismiss the panel
  and return focus to the button that opened it.
- A real booking appears at the top of My Consultations with a confirmation toast,
  and its slot disappears from that doctor's availability.
- Race condition: slot taken via the API while the panel was open → 409 handled
  as described above.
