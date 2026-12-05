from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

# Fixed clock: 2026-12-05 06:10 UTC = 14:10 Malaysia time.
NOW = datetime(2026, 12, 5, 6, 10, 0)


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(tmp_path / "db.json", now=lambda: NOW))


def book(client, **over):
    body = {"doctor_id": "d-aiman-rashid", "type": "chat",
            "scheduled_at": "2026-12-05T07:30:00Z",  # 15:30 MYT today
            "reason": "Fever and sore throat for 2 days."}
    body.update(over)
    return client.post("/api/consultations", json=body)


def test_list_doctors(client):
    docs = client.get("/api/doctors").json()
    assert len(docs) == 5
    d = docs[0]
    assert {"id", "name", "specialty", "available_now", "next_available_at"} <= d.keys()
    # 14:10 MYT, next slot 14:30 is within 30 min -> available now
    assert d["available_now"] is True
    assert d["next_available_at"] == "2026-12-05T06:30:00Z"


def test_seeded_consultations_have_derived_status(client):
    rows = client.get("/api/consultations").json()
    assert [r["status"] for r in rows] == ["scheduled", "completed", "completed"]
    assert rows[0]["doctor"]["name"] == "Dr. Sarah Lim"


def test_availability_is_inside_clinic_hours_and_future(client):
    slots = client.get("/api/doctors/d-priya-nair/availability").json()["slots"]
    assert slots[0] == "2026-12-05T06:30:00Z"  # 14:30 MYT
    for s in slots:
        local_hour = (int(s[11:13]) + 8) % 24
        assert 9 <= local_hour < 22


def test_book_then_listed_first(client):
    r = book(client)
    assert r.status_code == 201, r.text
    created = r.json()
    assert created["status"] == "scheduled"
    assert created["doctor"]["name"] == "Dr. Aiman Rashid"
    assert client.get("/api/consultations").json()[0]["id"] == created["id"]


def test_booked_slot_disappears_and_cannot_be_double_booked(client):
    assert book(client).status_code == 201
    slots = client.get("/api/doctors/d-aiman-rashid/availability").json()["slots"]
    assert "2026-12-05T07:30:00Z" not in slots
    r = book(client)
    assert r.status_code == 409
    assert "taken" in r.json()["detail"]


def test_same_slot_other_doctor_is_fine(client):
    late = "2026-12-05T13:00:00Z"  # 21:00 MYT, after all seeded bookings
    assert book(client, scheduled_at=late).status_code == 201
    assert book(client, scheduled_at=late, doctor_id="d-priya-nair").status_code == 201


@pytest.mark.parametrize("when, msg", [
    ("2026-12-05T05:00:00Z", "passed"),         # 13:00 MYT, earlier today
    ("2026-12-05T14:30:00Z", "hours"),          # 22:30 MYT
    ("2026-12-05T00:30:00Z", "passed"),         # 08:30 MYT (also past)
    ("2026-12-06T00:30:00Z", "hours"),          # 08:30 MYT tomorrow
    ("2026-12-05T07:45:00Z", "half hour"),      # 15:45 MYT
    ("2026-12-20T02:00:00Z", "days ahead"),
])
def test_rejects_bad_times(client, when, msg):
    r = book(client, scheduled_at=when)
    assert r.status_code == 409
    assert msg in r.json()["detail"]


def test_last_slot_of_day_allowed(client):
    assert book(client, scheduled_at="2026-12-05T13:30:00Z").status_code == 201  # 21:30 MYT


@pytest.mark.parametrize("over", [
    {"type": "phone"},
    {"reason": ""},
    {"reason": "   hi  "},
    {"reason": "x" * 501},
    {"scheduled_at": "2026-12-05T15:30:00"},  # no timezone
])
def test_validation_errors(client, over):
    assert book(client, **over).status_code == 422


def test_doctor_view_includes_other_patients_and_new_bookings(client):
    rows = client.get("/api/doctors/d-aiman-rashid/consultations").json()
    patients = {r["patient"]["name"] for r in rows}
    assert {"John Ong", "Lee Wei Ming", "Siti Hajar Osman"} <= patients
    assert all(r["doctor"]["id"] == "d-aiman-rashid" for r in rows)
    # every seeded upcoming slot is inside clinic hours
    for r in rows:
        if r["status"] == "scheduled":
            assert 9 <= (int(r["scheduled_at"][11:13]) + 8) % 24 < 22
    created = book(client).json()
    rows = client.get("/api/doctors/d-aiman-rashid/consultations").json()
    assert created["id"] in [r["id"] for r in rows]


def test_each_doctor_has_their_own_patients(client):
    """Demo queues: no other patient appears under two doctors, and the
    paediatrician only sees children."""
    seen = {}
    for d in client.get("/api/doctors").json():
        rows = client.get(f"/api/doctors/{d['id']}/consultations").json()
        others = {r["patient"]["id"] for r in rows if r["patient"]["id"] != "p-001"}
        assert others, f"{d['name']} has no seeded patients"
        for pid in others:
            assert pid not in seen, f"{pid} seeded for both {seen[pid]} and {d['name']}"
            seen[pid] = d["name"]
        if d["specialty"] == "Paediatrics":
            assert all(r["patient"]["age"] < 18 for r in rows)
    counts = {len([1 for v in seen.values() if v == n]) for n in set(seen.values())}
    assert len(counts) > 1  # queues are not all the same length


def test_patient_view_still_only_shows_own_bookings(client):
    rows = client.get("/api/consultations").json()
    assert len(rows) == 3


def test_unknown_doctor(client):
    assert book(client, doctor_id="d-nobody").status_code == 404


def test_persists_across_restart(tmp_path):
    path = tmp_path / "db.json"
    c1 = TestClient(create_app(path, now=lambda: NOW))
    created = book(c1).json()
    c2 = TestClient(create_app(path, now=lambda: NOW))
    assert created["id"] in [r["id"] for r in c2.get("/api/consultations").json()]
