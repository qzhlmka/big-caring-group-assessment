"""Booking assistant agent: tools, the loop, and the limits enforced in code.
Never calls the real API: Claude is replaced by a scripted fake."""
from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import assistant as assistant_mod
from app.assistant import MAX_STEPS, Assistant
from app.main import create_app

NOW = datetime(2026, 12, 5, 6, 10, 0)  # 14:10 Malaysia time
HDR = {"X-Requested-With": "healthlink"}
SLOT = "2026-12-05T13:00:00Z"          # 21:00 Malaysia time, open in the seed data


def text(t):
    return SimpleNamespace(type="text", text=t)


def tool(name, args, id_="t1"):
    return SimpleNamespace(type="tool_use", id=id_, name=name, input=args)


def resp(*blocks, stop=None):
    stop = stop or ("tool_use" if any(b.type == "tool_use" for b in blocks) else "end_turn")
    return SimpleNamespace(content=list(blocks), stop_reason=stop)


class FakeClaude:
    """Plays back scripted responses and records each request."""

    def __init__(self, *responses, error=None):
        self.responses, self.error, self.requests = list(responses), error, []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})
        if self.error:
            raise self.error
        return self.responses.pop(0)


def make(tmp_path, fake, server_key=True, **kw):
    agent = Assistant(lambda key=None: fake)
    return TestClient(create_app(tmp_path / "db.json", now=lambda: NOW, assistant=agent,
                                 server_key=lambda: server_key, **kw))


def ask(client, message, conversation_id=None, headers=HDR):
    return client.post("/api/assistant", headers=headers,
                       json={"message": message, "conversation_id": conversation_id})


def tool_results(fake, call):
    """The tool_result blocks sent back to Claude in request number `call`."""
    return fake.requests[call]["messages"][-1]["content"]


# ---- the happy path: look up, propose, patient confirms ---------------------

def test_agent_looks_up_and_proposes_but_does_not_book(tmp_path):
    fake = FakeClaude(
        resp(tool("list_doctors", {})),
        resp(tool("get_open_slots", {"doctor_id": "d-sarah-lim"})),
        resp(tool("propose_booking", {"doctor_id": "d-sarah-lim", "type": "video", "scheduled_at": SLOT,
                                      "reason": "Sore throat and cough for 4 days"})),
        resp(text("Here's a video call with Dr. Sarah Lim at 9:00 PM. Press Confirm if it looks right.")),
    )
    client = make(tmp_path, fake)
    r = ask(client, "Sore throat for 4 days, video tonight please")
    assert r.status_code == 200
    out = r.json()
    assert out["reply"].startswith("Here's a video call")
    assert out["proposal"] == {"doctor": {"id": "d-sarah-lim", "name": "Dr. Sarah Lim",
                                          "specialty": "General Practitioner"},
                               "type": "video", "scheduled_at": SLOT,
                               "reason": "Sore throat and cough for 4 days"}
    assert out["emergency"] is None
    # The tools returned real data from the app.
    doctors = tool_results(fake, 1)[0]["content"]
    assert "Dr. Sarah Lim" in doctors and "next_open_slot" in doctors
    assert SLOT in tool_results(fake, 2)[0]["content"]
    # It proposed, it did not book.
    before = len(client.get("/api/consultations").json())
    assert all(c["scheduled_at"] != SLOT or c["doctor"]["id"] != "d-sarah-lim"
               for c in client.get("/api/consultations").json())
    # The patient confirms through the normal booking API.
    p = out["proposal"]
    c = client.post("/api/consultations", json={"doctor_id": p["doctor"]["id"], "type": p["type"],
                                                "scheduled_at": p["scheduled_at"], "reason": p["reason"]})
    assert c.status_code == 201 and c.json()["status"] == "scheduled"
    assert len(client.get("/api/consultations").json()) == before + 1


def test_request_shape(tmp_path):
    fake = FakeClaude(resp(text("Hello! What's bothering you?")))
    ask(make(tmp_path, fake), "hi")
    req = fake.requests[0]
    assert req["model"] == "claude-opus-5-5"
    assert req["fallbacks"] == "default" and req["betas"] == [assistant_mod.FALLBACK_BETA]
    assert {t["name"] for t in req["tools"]} == {"list_doctors", "get_open_slots", "propose_booking"}
    assert all(t["strict"] for t in req["tools"])
    assert "not a doctor" in req["system"] and "Sat 5 Dec, 2:10 PM" in req["system"]


def test_conversation_continues_with_history(tmp_path):
    fake = FakeClaude(resp(text("Since when?")), resp(text("Thanks. Chat or video?")))
    client = make(tmp_path, fake)
    first = ask(client, "My skin is itchy").json()
    second = ask(client, "Since Monday", first["conversation_id"]).json()
    assert second["conversation_id"] == first["conversation_id"]
    msgs = fake.requests[1]["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    assert msgs[0]["content"] == "My skin is itchy" and msgs[2]["content"] == "Since Monday"


# ---- limits enforced in code ------------------------------------------------

def test_emergency_banner_comes_from_code_not_the_model(tmp_path):
    fake = FakeClaude(resp(text("Which doctor would you like?")))  # model ignores the danger
    out = ask(make(tmp_path, fake), "Crushing chest pain since an hour ago").json()
    assert out["emergency"]["flags"] == ["chest pain or pressure"]
    assert "999" in out["emergency"]["advice"]


def test_proposal_with_bad_slot_is_rejected_back_to_the_model(tmp_path):
    fake = FakeClaude(
        resp(tool("propose_booking", {"doctor_id": "d-sarah-lim", "type": "chat",
                                      "scheduled_at": "2026-12-05T13:10:00Z", "reason": "Rash on arms"})),
        resp(text("Sorry, that time isn't available. How about 9:00 PM?")),
    )
    out = ask(make(tmp_path, fake), "Rash, chat at 9:10pm").json()
    assert out["proposal"] is None
    result = tool_results(fake, 1)[0]
    assert result["is_error"] and "hour or half hour" in result["content"]


@pytest.mark.parametrize("name, args, expect", [
    ("get_open_slots", {"doctor_id": "d-nobody"}, "Unknown doctor_id"),
    ("propose_booking", {"doctor_id": "d-sarah-lim", "type": "phone", "scheduled_at": SLOT,
                         "reason": "Rash on arms"}, "chat or video"),
    ("propose_booking", {"doctor_id": "d-sarah-lim", "type": "chat", "scheduled_at": "tonight",
                         "reason": "Rash on arms"}, "get_open_slots"),
    ("propose_booking", {"doctor_id": "d-sarah-lim", "type": "chat", "scheduled_at": SLOT,
                         "reason": "x"}, "5-500"),
    ("book_consultation", {}, "Unknown tool"),
])
def test_invalid_tool_calls_become_error_results(tmp_path, name, args, expect):
    fake = FakeClaude(resp(tool(name, args)), resp(text("Let me fix that.")))
    out = ask(make(tmp_path, fake), "help me book").json()
    result = tool_results(fake, 1)[0]
    assert result["is_error"] and expect in result["content"]
    assert out["proposal"] is None


def test_loop_stops_after_max_steps(tmp_path):
    fake = FakeClaude(*[resp(tool("list_doctors", {}, id_=f"t{i}")) for i in range(MAX_STEPS)])
    client = make(tmp_path, fake)
    out = ask(client, "find me a doctor").json()
    assert len(fake.requests) == MAX_STEPS
    assert "couldn't finish" in out["reply"]
    # The conversation is still usable afterwards.
    fake.responses.append(resp(text("Sure.")))
    assert ask(client, "GP please", out["conversation_id"]).status_code == 200


def test_unavailable_or_failing_claude(tmp_path):
    off = TestClient(create_app(tmp_path / "a.json", now=lambda: NOW))
    assert off.get("/api/ai").json()["assistant"] is False
    assert ask(off, "hi").status_code == 503
    failing = make(tmp_path, FakeClaude(error=RuntimeError("no credentials")))
    assert failing.get("/api/ai").json()["assistant"] is True
    r = ask(failing, "hi")
    assert r.status_code == 503 and "doctor from the list" in r.json()["detail"]
    empty = make(tmp_path, FakeClaude(resp(stop="refusal")))
    assert ask(empty, "hi").status_code == 503


def test_failed_turn_is_not_kept(tmp_path):
    fake = FakeClaude(resp(text("Hi!")))
    client = make(tmp_path, fake)
    cid = ask(client, "hello").json()["conversation_id"]
    fake.error = RuntimeError("network")
    assert ask(client, "lost message", cid).status_code == 503
    fake.error = None
    fake.responses.append(resp(text("Go on.")))
    ask(client, "second try", cid)
    assert [m["content"] for m in fake.requests[-1]["messages"] if m["role"] == "user"] == ["hello", "second try"]


def test_request_guards(tmp_path):
    client = make(tmp_path, FakeClaude())
    assert ask(client, "hi", headers={}).status_code == 403
    assert ask(client, "hi", "a-unknown").status_code == 400
    assert ask(client, "x" * 1001).status_code == 400
    assert ask(client, "   ").status_code == 400


# ---- a key pasted in the page's AI settings ---------------------------------

KEY = "sk-ant-test-" + "x" * 20


def test_ai_status(tmp_path):
    client = make(tmp_path, FakeClaude(), server_key=False, key_tester=lambda k: None)
    assert client.get("/api/ai").json() == {
        "model": "claude-opus-5-5", "sdk": True, "server_key": False, "assistant": True, "triage": False}


def test_key_from_the_page_is_used_for_that_request(tmp_path):
    keys = []
    fake = FakeClaude(resp(text("Hi!")))
    agent = Assistant(lambda key=None: keys.append(key) or fake)
    client = TestClient(create_app(tmp_path / "db.json", now=lambda: NOW, assistant=agent))
    assert ask(client, "hi", headers={**HDR, "X-Anthropic-Key": KEY}).status_code == 200
    assert keys == [KEY]


def test_no_key_anywhere_points_to_ai_settings(tmp_path):
    fake = FakeClaude()
    r = ask(make(tmp_path, fake, server_key=False), "hi")
    assert r.status_code == 503 and "AI settings" in r.json()["detail"]
    assert fake.requests == []


def test_badly_shaped_key_is_rejected_before_calling_claude(tmp_path):
    fake = FakeClaude()
    r = ask(make(tmp_path, fake), "hi", headers={**HDR, "X-Anthropic-Key": "my password"})
    assert r.status_code == 400 and "sk-ant-" in r.json()["detail"]
    assert fake.requests == []


def test_key_claude_rejects_says_so(tmp_path):
    AuthenticationError = type("AuthenticationError", (Exception,), {})
    client = make(tmp_path, FakeClaude(error=AuthenticationError("invalid x-api-key")))
    r = ask(client, "hi", headers={**HDR, "X-Anthropic-Key": KEY})
    assert r.status_code == 503 and "didn't accept the API key" in r.json()["detail"]


def test_key_check_endpoint(tmp_path):
    seen = []

    def tester(key):
        seen.append(key)
        return None if key == KEY else "Claude didn't accept that key."
    client = make(tmp_path, FakeClaude(), key_tester=tester)
    test = lambda headers: client.post("/api/ai/test", headers=headers)  # noqa: E731
    assert test({}).status_code == 403
    assert test({**HDR, "X-Anthropic-Key": KEY}).json() == {"ok": True, "using": "your key"}
    r = test({**HDR, "X-Anthropic-Key": "sk-ant-wrong"})
    assert r.status_code == 400 and "didn't accept" in r.json()["detail"]
    assert test({**HDR, "X-Anthropic-Key": "nope"}).status_code == 400
    assert test(HDR).status_code == 400  # server's own key (None) fails the fake tester
    assert seen == [KEY, "sk-ant-wrong", None]
    no_sdk = make(tmp_path, FakeClaude())
    assert no_sdk.post("/api/ai/test", headers=HDR).status_code == 503


def test_switched_off_by_env(monkeypatch):
    monkeypatch.setenv("HEALTHLINK_ASSISTANT", "off")
    assert assistant_mod.from_env() is None
