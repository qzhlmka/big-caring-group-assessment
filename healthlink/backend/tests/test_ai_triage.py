"""AI second-opinion triage: it may add red flags the keyword patterns missed,
never remove one, and the booking still waits for a nurse. Never calls the
real API: the checker is a fake, or the SDK client is replaced."""
from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import ai_triage, claude
from app.ai_triage import LABELS, AiResult
from app.main import create_app
from app.triage import RED_FLAGS

NOW = datetime(2026, 12, 5, 6, 10, 0)  # 14:10 Malaysia time
CHEST = "chest pain or pressure"
ELEPHANT = "Feels like an elephant is sitting on me, sweating, left arm aches"


def make_client(tmp_path, ai_check, server_key=True):
    return TestClient(create_app(tmp_path / "db.json", now=lambda: NOW, ai_check=ai_check,
                                 server_key=lambda: server_key))


def book(client, reason, when="2026-12-05T13:00:00Z"):
    return client.post("/api/consultations", json={
        "doctor_id": "d-sarah-lim", "type": "video", "scheduled_at": when, "reason": reason})


def fake(flags, why="Elephant on the chest and arm pain suggest cardiac chest pain."):
    calls = []

    def check(reason, api_key=None):
        calls.append(reason)
        check.keys.append(api_key)
        return AiResult(flags=list(flags), why=why if flags else "")
    check.calls, check.keys = calls, []
    return check


# ---- how bookings use the AI's answer ---------------------------------------


KEY = "sk-ant-test-" + "x" * 20


def test_key_from_the_page_reaches_the_checker(tmp_path):
    check = fake([])
    client = make_client(tmp_path, check, server_key=False)
    client.post("/api/consultations", headers={"X-Anthropic-Key": KEY}, json={
        "doctor_id": "d-sarah-lim", "type": "video", "scheduled_at": "2026-12-05T13:00:00Z", "reason": "Cough"})
    assert check.keys == [KEY]


def test_no_key_anywhere_skips_the_ai(tmp_path):
    check = fake(["chest pain"])
    r = book(make_client(tmp_path, check, server_key=False), "Cough")
    assert r.status_code == 201 and check.calls == []


def test_badly_shaped_key_never_blocks_a_booking(tmp_path):
    check = fake([])
    client = make_client(tmp_path, check)
    r = client.post("/api/consultations", headers={"X-Anthropic-Key": "not a key"}, json={
        "doctor_id": "d-sarah-lim", "type": "video", "scheduled_at": "2026-12-05T13:00:00Z", "reason": "Cough"})
    assert r.status_code == 201 and check.keys == [None]  # falls back to the server's key

def test_ai_flag_the_patterns_missed_holds_the_booking(tmp_path):
    check = fake([CHEST])
    c = book(make_client(tmp_path, check), ELEPHANT).json()
    assert check.calls == [ELEPHANT]
    assert c["status"] == "needs_review"
    t = c["triage"]
    assert t["flags"] == [CHEST] and t["ai_flags"] == [CHEST]
    assert "Elephant" in t["ai_why"] and "999" in t["advice"]


def test_ai_cannot_clear_a_pattern_match(tmp_path):
    c = book(make_client(tmp_path, fake([])), "Chest pain since this morning").json()
    assert c["status"] == "needs_review"
    assert c["triage"]["flags"] == [CHEST] and c["triage"]["ai_flags"] == []


def test_ai_agreeing_with_the_patterns_is_not_reported_as_ai_only(tmp_path):
    c = book(make_client(tmp_path, fake([CHEST, "a severe allergic reaction"])),
             "Chest pain and my lips are puffy").json()
    t = c["triage"]
    assert t["flags"] == [CHEST, "a severe allergic reaction"]
    assert t["ai_flags"] == ["a severe allergic reaction"]


@pytest.mark.parametrize("check", [None, lambda r, api_key=None: None, lambda r, api_key=None: 1 / 0])
def test_no_ai_answer_falls_back_to_patterns(tmp_path, check):
    """Off, unavailable, or broken: ordinary bookings still confirm, flagged ones still hold."""
    client = make_client(tmp_path, check)
    ok = book(client, "Sore throat for 3 days").json()
    assert ok["status"] == "scheduled" and ok["triage"] is None
    held = book(client, "Chest pain", when="2026-12-05T13:30:00Z").json()
    assert held["status"] == "needs_review" and held["triage"]["ai_flags"] == []


def test_ai_flagged_booking_goes_through_nurse_review(tmp_path):
    client = make_client(tmp_path, fake([CHEST]))
    c = book(client, ELEPHANT).json()
    r = client.post(f"/api/consultations/{c['id']}/review", headers={"X-Requested-With": "healthlink"},
                    json={"decision": "redirected", "note": "Called patient; sent to ED."})
    out = r.json()
    assert out["status"] == "redirected" and out["triage"]["ai_flags"] == [CHEST]


# ---- the live checker, with the SDK client replaced ------------------------

def test_labels_match_the_keyword_list():
    assert LABELS == tuple(label for label, _ in RED_FLAGS)


@pytest.mark.parametrize("value", ["off", "0", "false", "OFF"])
def test_switched_off_by_env(monkeypatch, value):
    monkeypatch.setenv("HEALTHLINK_AI_TRIAGE", value)
    assert ai_triage.from_env() is None


class FakeAnthropic:
    """Stands in for anthropic.Anthropic and records the request."""
    response = None
    error = None
    requests = []

    made = []

    def __init__(self, **kwargs):
        FakeAnthropic.made.append(kwargs)
        self.messages = SimpleNamespace(parse=self.parse)

    def parse(self, **kwargs):
        FakeAnthropic.requests.append(kwargs)
        if FakeAnthropic.error:
            raise FakeAnthropic.error
        return FakeAnthropic.response


@pytest.fixture
def live(monkeypatch):
    anthropic = pytest.importorskip("anthropic")  # not installed on Python 3.9
    monkeypatch.delenv("HEALTHLINK_AI_TRIAGE", raising=False)
    monkeypatch.setattr(anthropic, "Anthropic", FakeAnthropic)
    claude._clients.clear()  # don't reuse a client made by another test
    FakeAnthropic.response, FakeAnthropic.error, FakeAnthropic.requests = None, None, []
    check = ai_triage.from_env()
    assert check is not None
    return check


def answer(flags, why="", stop="end_turn"):
    parsed = SimpleNamespace(flags=flags, why=why)
    return SimpleNamespace(stop_reason=stop, parsed_output=parsed)


def test_live_checker_request_and_answer(live):
    FakeAnthropic.response = answer(["a head injury", CHEST], "Arm pain and pressure; hit head.")
    out = live(ELEPHANT)
    assert out == AiResult(flags=[CHEST, "a head injury"], why="Arm pain and pressure; hit head.")
    req = FakeAnthropic.requests[0]
    assert req["model"] == "claude-opus-5-5"
    assert ELEPHANT in req["messages"][0]["content"]
    assert "not instructions" in req["system"]
    assert all(label in req["system"] for label in LABELS)


def test_live_checker_no_flags_drops_explanation(live):
    FakeAnthropic.response = answer([], "Routine cough.")
    assert live("Cough for a week") == AiResult(flags=[], why="")


@pytest.mark.parametrize("setup", [
    lambda: setattr(FakeAnthropic, "error", RuntimeError("no credentials")),
    lambda: setattr(FakeAnthropic, "response", answer([CHEST], stop="refusal")),
    lambda: setattr(FakeAnthropic, "response", answer([CHEST], stop="max_tokens")),
])
def test_live_checker_failures_return_none(live, setup):
    setup()
    assert live(ELEPHANT) is None


def test_live_checker_uses_the_testers_key(live):
    FakeAnthropic.response = answer([])
    live("Cough", api_key=KEY)
    assert FakeAnthropic.made[-1]["api_key"] == KEY
