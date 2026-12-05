"""Red-flag triage: emergency reasons are held for a nurse, not confirmed."""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.triage import red_flags

NOW = datetime(2026, 12, 5, 6, 10, 0)  # 14:10 Malaysia time
HDR = {"X-Requested-With": "healthlink"}


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(tmp_path / "db.json", now=lambda: NOW))


def book(client, reason, when="2026-12-05T13:00:00Z", doctor="d-sarah-lim"):
    return client.post("/api/consultations", json={
        "doctor_id": doctor, "type": "video", "scheduled_at": when, "reason": reason})


@pytest.mark.parametrize("reason, flag", [
    ("Crushing chest pain going down my left arm", "chest pain or pressure"),
    ("Sakit dada sejak pagi", "chest pain or pressure"),
    ("I can't breathe properly when lying down", "severe difficulty breathing"),
    ("Sesak nafas teruk", "severe difficulty breathing"),
    ("My father's face is drooping and his speech is slurred speech", "signs of a stroke"),
    ("Fainted twice this morning", "fainting, unconsciousness or a seizure"),
    ("I keep thinking about suicide", "thoughts of suicide or self-harm"),
    ("Swollen tongue after eating prawns", "a severe allergic reaction"),
    ("My baby is 2 months old and has a fever", "a fever in a young baby"),
])
def test_red_flags_detected(reason, flag):
    assert flag in red_flags(reason)


@pytest.mark.parametrize("reason", [
    "Sore throat and dry cough for 4 days, no fever.",
    "Short of breath when climbing stairs for two weeks.",  # needs a doctor, not 999
    "Fever up to 38.5°C since yesterday, eating less than usual.",
    "Refill of blood pressure medication (amlodipine 5mg).",
    "Acne on cheeks and jaw.",
])
def test_ordinary_reasons_not_flagged(reason):
    assert red_flags(reason) == []


def test_seed_reasons_are_not_flagged(client):
    for d in client.get("/api/doctors").json():
        for r in client.get(f"/api/doctors/{d['id']}/consultations").json():
            assert r["status"] != "needs_review", r["reason"]


def test_flagged_booking_is_held_with_advice(client):
    r = book(client, "Chest pain and sweating for an hour")
    assert r.status_code == 201
    c = r.json()
    assert c["status"] == "needs_review"
    assert c["triage"]["flags"] == ["chest pain or pressure"]
    assert "999" in c["triage"]["advice"]
    # Shows first in both the patient's list and the doctor's queue.
    assert client.get("/api/consultations").json()[0]["id"] == c["id"]
    assert client.get("/api/doctors/d-sarah-lim/consultations").json()[0]["id"] == c["id"]


def test_ordinary_booking_is_confirmed(client):
    c = book(client, "Sore throat for 3 days").json()
    assert c["status"] == "scheduled" and c["triage"] is None


def test_nurse_clears_booking(client):
    c = book(client, "Chest tightness when anxious, checked at clinic last week").json()
    r = client.post(f"/api/consultations/{c['id']}/review", headers=HDR,
                    json={"decision": "cleared", "note": "Spoke to patient; known anxiety, stable."})
    assert r.status_code == 200
    out = r.json()
    assert out["status"] == "scheduled" and out["triage"]["review"] == "cleared"
    assert out["triage"]["note"].startswith("Spoke to patient")


def test_referral_to_emergency_frees_the_slot(client):
    when = "2026-12-05T13:00:00Z"
    c = book(client, "Sudden weakness on one side and slurred speech", when=when).json()
    slots = client.get("/api/doctors/d-sarah-lim/availability").json()["slots"]
    assert when not in slots  # held bookings keep their slot
    r = client.post(f"/api/consultations/{c['id']}/review", headers=HDR, json={"decision": "redirected"})
    assert r.json()["status"] == "redirected"
    assert when in client.get("/api/doctors/d-sarah-lim/availability").json()["slots"]


def test_review_guards(client):
    c = book(client, "Chest pain").json()
    assert client.post(f"/api/consultations/{c['id']}/review", json={"decision": "cleared"}).status_code == 403
    assert client.post("/api/consultations/nope/review", headers=HDR, json={"decision": "cleared"}).status_code == 404
    assert client.post(f"/api/consultations/{c['id']}/review", headers=HDR, json={"decision": "maybe"}).status_code == 422
    client.post(f"/api/consultations/{c['id']}/review", headers=HDR, json={"decision": "cleared"})
    again = client.post(f"/api/consultations/{c['id']}/review", headers=HDR, json={"decision": "redirected"})
    assert again.status_code == 409  # already decided
    ok = book(client, "Sore throat", when="2026-12-05T12:30:00Z").json()
    assert client.post(f"/api/consultations/{ok['id']}/review", headers=HDR, json={"decision": "cleared"}).status_code == 409


def test_nurse_queue_covers_every_doctor(client):
    before = client.get("/api/nurse/queue").json()
    late = book(client, "Chest pain since lunch", when="2026-12-05T13:30:00Z").json()
    early = book(client, "Sesak nafas teruk", when="2026-12-05T13:00:00Z", doctor="d-farah-hakim").json()
    book(client, "Sore throat", when="2026-12-05T12:30:00Z")  # not flagged: not in the queue
    q = client.get("/api/nurse/queue").json()
    new = [r for r in q["held"] if r["id"] in (late["id"], early["id"])]
    assert [r["id"] for r in new] == [early["id"], late["id"]]  # soonest appointment first
    assert len(q["held"]) == len(before["held"]) + 2
    assert new[0]["doctor"]["name"] and new[0]["patient"]["name"] and new[0]["triage"]["flags"]
    assert [r["scheduled_at"] for r in q["held"]] == sorted(r["scheduled_at"] for r in q["held"])

    client.post(f"/api/consultations/{early['id']}/review", headers=HDR,
                json={"decision": "redirected", "note": "Called; sent to A&E."})
    q = client.get("/api/nurse/queue").json()
    assert early["id"] not in [r["id"] for r in q["held"]]
    assert q["reviewed"][0]["id"] == early["id"]
    assert q["reviewed"][0]["triage"]["note"] == "Called; sent to A&E."
