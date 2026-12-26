import json
from types import SimpleNamespace as NS

import pytest

from app.core.config import settings
from app.domain import models as m
from app.services import assistant
from tests import ops
from tests.conftest import make_user, sign_in


class FakeAI:
    """Plays back a list of replies: a string is an answer, a list is tool calls."""

    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []
        self.chat = NS(completions=NS(create=self.create))

    def create(self, **request):
        self.requests.append({**request, "messages": list(request["messages"])})
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        calls = None
        if isinstance(reply, list):
            calls = [
                NS(id=f"c{i}", function=NS(name=name, arguments=args if isinstance(args, str) else json.dumps(args)))
                for i, (name, args) in enumerate(reply)
            ]
        message = NS(content=None if calls else reply, tool_calls=calls)
        return NS(choices=[NS(message=message)], usage=NS(prompt_tokens=100, completion_tokens=10))

    def tool_results(self):
        return [x["content"] for x in self.requests[-1]["messages"] if x["role"] == "tool"]


@pytest.fixture
def ai(monkeypatch):
    def use(*replies):
        fake = FakeAI(*replies)
        monkeypatch.setattr(settings, "openai_api_key", "test")
        monkeypatch.setattr(assistant.ai, "_get_client", lambda: fake)
        return fake

    return use


def test_without_a_key_it_lists_what_matches(client, db):
    row = ops.shipment(db, customer=ops.customer(db))
    out = client.post("/api/v1/ask", json={"question": f"Where is {row.ref} for Al Noor?"}).json()
    assert "AI key" in out["answer"] and row.ref in out["answer"]
    assert out["sources"][0]["href"] == f"/shipments/{row.id}"
    out = client.post("/api/v1/ask", json={"question": "Where is zzzz?"}).json()
    assert out["sources"] == [] and "Nothing on file" in out["answer"]


def test_it_looks_things_up_and_names_its_sources(client, db, ai):
    who = ops.partner(db)
    row, other = ops.job(db, who), ops.shipment(db)
    fake = ai([("list_shipments", {}), ("get_shipment", {"reference": row.ref})], f"{row.ref} is planned.")
    out = client.post("/api/v1/ask", json={"question": "How is my shipment?"}).json()
    assert out["answer"] == f"{row.ref} is planned."
    assert [x["title"] for x in out["sources"]] == [row.ref] and other.ref not in str(out["sources"])
    listed, opened = map(json.loads, fake.tool_results())
    assert listed["total"] == 2 and opened["cost_total"] == 2450
    call = db.query(m.AICall).one()
    assert (call.operation, call.input_tokens, call.output_tokens, call.ok) == ("ask", 200, 20, True)
    assert call.cost_usd > 0


def test_every_tool_answers_and_none_writes(db, ai):
    who = ops.partner(db)
    q = ops.quote(db)
    ops.offer(db, q, who)
    ops.offer(db, q, who, 99.0, needs_review=True)
    row = ops.job(db, who)
    fake = ai(
        [("search", {"query": "gulf"}), ("list_quotes", {"stage": "new", "text": "shang"})],
        [("get_quote", {"reference": "q-1001"}), ("partner_stats", {"name": "gulf"})],
        [("lane_rates", {"origin": "shanghai"}), ("report", {"days": 30}), ("get_shipment", {"reference": row.ref})],
        "Done",
    )
    db.commit()
    before = {t.name: db.execute(t.select()).all() for t in m.Base.metadata.sorted_tables}
    assert assistant.ask(db, "Tell me everything").answer == "Done"
    results = [json.loads(x) for x in fake.tool_results()]
    assert len(results) == 7 and not any(isinstance(r, dict) and "error" in r for r in results)
    assert results[4]["median"] == 2450 and results[4]["offers"] == 1  # the unchecked offer is left out
    after = {t.name: db.execute(t.select()).all() for t in m.Base.metadata.sorted_tables}
    assert {k for k in after if after[k] != before[k]} == {"ai_calls"}


def test_bad_tool_calls_are_answered_not_raised(db, ai):
    fake = ai(
        [
            ("delete_everything", {}),
            ("get_shipment", "not json"),
            ("get_shipment", {}),
            ("report", {"days": "many"}),
            ("list_shipments", "[]"),
            ("get_quote", {"reference": "Q-9"}),
        ],
        "Sorry",
    )
    assert assistant.ask(db, "Hello there").answer == "Sorry"
    assert all("error" in json.loads(x) for x in fake.tool_results())


def test_it_stops(db, ai):
    fake = ai([("search", {"query": "gulf"})])  # never answers
    out = assistant.ask(db, "Loop forever")
    assert len(fake.requests) == assistant.MAX_ROUNDS and fake.requests[-1]["tool_choice"] == "none"
    assert "could not answer" in out.answer


def test_a_broken_provider_falls_back(client, db, ai):
    ai(RuntimeError("secret detail"))
    row = ops.shipment(db)
    out = client.post("/api/v1/ask", json={"question": f"Where is {row.ref}?"})
    assert out.status_code == 200 and out.json()["sources"] and "secret" not in out.text
    assert db.query(m.AICall).one().ok is False


def test_long_results_are_cut(db):
    for _ in range(30):
        ops.shipment(db, commodity="x" * 50, contact_name="y" * 200)
    text = assistant.Desk(db).run("list_shipments", '{"limit": 500}')
    assert len(text) <= assistant.MAX_RESULT_CHARS + 50


# --- Suggested actions ---


def test_it_can_only_offer_a_button_and_a_person_presses_it(client, db, ai):
    q, gulf, _ = ops.quote(db), ops.partner(db, company="Gulf Line"), ops.partner(db, company="Orient Sea")
    ai(
        [("suggest_action", {"action": "ask_vendors", "reference": q.ref.lower(), "vendors": ["gulf"]})],
        "Press the button.",
    )
    out = client.post("/api/v1/ask", json={"question": "Ask Gulf Line for a rate"}).json()
    (action,) = out["actions"]
    assert action["partner_ids"] == [gulf.id] and action["label"] == f"Ask Gulf Line about {q.ref}"
    assert db.query(m.OutboxItem).count() == 0  # nothing has happened yet
    done = client.post("/api/v1/ask/act", json=action)
    assert done.status_code == 200, done.text
    assert done.json() == {"text": "Asking 1 vendor", "href": f"/quotes/{q.id}"}
    item = db.query(m.OutboxItem).one()
    assert (item.author, item.kind, item.partner_id) == ("user", "rate_request", gulf.id)


@pytest.mark.parametrize(
    "arguments",
    [
        {"action": "ask_vendors", "reference": "Q-1001", "vendors": ["line"]},  # two match
        {"action": "ask_vendors", "reference": "Q-1001", "vendors": ["Nobody Ltd"]},
        {"action": "ask_vendors", "reference": "Q-9999"},
        {"action": "remind_vendors", "reference": "Q-1001"},
        {"action": "delete_everything", "reference": "Q-1001"},
        {"action": "request_documents", "reference": "S-9999"},
    ],
)
def test_no_button_for_what_cannot_work(client, db, ai, arguments):
    ops.quote(db), ops.partner(db, company="Gulf Line"), ops.partner(db, company="Red Line")
    fake = ai([("suggest_action", arguments)], "I could not do that.")
    assert client.post("/api/v1/ask", json={"question": "Do it"}).json()["actions"] == []
    assert "error" in fake.tool_results()[0]


def test_pressing_the_button_needs_the_right_role(client, db):
    q, p = ops.quote(db), ops.partner(db)
    ops_person = sign_in(db, make_user(db, "operations", "ops@example.com"))
    body = {"kind": "ask_vendors", "target_id": q.id, "partner_ids": [p.id]}
    assert ops_person.post("/api/v1/ask/act", json=body).status_code == 403
    assert client.post("/api/v1/ask/act", json={**body, "target_id": 999}).status_code == 404


def test_it_offers_only_what_the_person_may_do(client, db, ai):
    q = ops.quote(db)
    ops.partner(db)
    fake = ai(
        [("suggest_action", {"action": "ask_vendors", "reference": q.ref, "vendors": ["Gulf"]})], "Ask Sales to do it."
    )
    viewer = sign_in(db, make_user(db, "viewer", "viewer@example.com"))
    assert viewer.post("/api/v1/ask", json={"question": "Ask Gulf Line"}).json()["actions"] == []
    assert "may not do this" in fake.tool_results()[0]
