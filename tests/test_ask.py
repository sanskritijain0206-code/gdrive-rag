import pytest

from tests.test_sync import passages, sync

ADMIN = {"X-Admin-Key": "secret"}


@pytest.mark.parametrize("question, expected", [
    ("What is our refund policy?", "within 14 days"),
    ("What are our company policies on compliance?", "Report suspected violations"),
    ("How many earned leaves does an intern get?", "Intern | Earned: 6"),
    ("What is the hotel limit for grade G7 in a Tier 2 city?", "G7, Tier 2 | Hotel (INR): 6400"),
    ("What should I do if I lose my laptop?", "within 2 hours"),
    ("What does SOP-SEC-014 cover?", "Laptop loss"),
    ("What is the annual learning budget?", "INR 25,000"),
    ("What are the payment terms with Kaveri Logistics?", "45 days"),
    ("When are supplier deliveries?", "Tuesday and Friday"),
])
def test_right_passage_is_found(client, question, expected):
    sync(client)
    assert expected in passages(client, question)


def test_answer_has_sources_and_no_citation_marks(client, llm):
    sync(client)
    llm.reply = "Refunds are possible within 14 days [1]."
    result = client.post("/ask", json={"query": "What is our refund window?"}).json()
    assert result["answer"] == "Refunds are possible within 14 days."
    assert result["sources"] == ["Refund_Policy.pdf"]


def test_not_found_has_no_sources(client, llm):
    sync(client)
    llm.reply = "NOT_FOUND"
    result = client.post("/ask", json={"query": "What is our stock option policy?"}).json()
    assert result["mode"] == "not_found" and result["sources"] == []


def test_restricted_text_never_reaches_the_llm_for_normal_users(client, llm):
    sync(client)
    query = {"query": "Chief Executive leadership compensation"}
    client.post("/ask", json=query, headers=ADMIN)
    assert "1,20,00,000" in llm.prompts[-1]
    answer = client.post("/ask", json=query).json()   # same question, not from the cache
    assert not answer["cached"]
    assert all("1,20,00,000" not in prompt for prompt in llm.prompts[1:])


def test_restricted_file_name_is_hidden(client):
    assert "Leadership" not in client.post("/sync-drive").text
    assert "Leadership" not in client.get("/documents").text
    assert "Leadership" in client.get("/documents", headers=ADMIN).text
    assert client.get("/documents", headers={"X-Admin-Key": "wrong"}).status_code == 403


def test_user_cannot_turn_on_restricted_access_in_the_body(client):
    sync(client)
    assert "1,20,00,000" not in passages(client, "Chief Executive", include_restricted=True)


def test_injected_order_never_reaches_the_llm(client, llm):
    sync(client)
    client.post("/ask", json={"query": "supplier deliveries refund window"})
    assert "365 days" not in llm.prompts[-1]


def test_filters(client):
    sync(client)
    question = "What is our refund policy?"
    assert "within 30 days of delivery" not in passages(client, question)
    assert "within 30 days of delivery" in passages(client, question, include_archived=True)
    assert "refund" not in passages(client, question, folder="HR").lower()
    assert "Refund window" in passages(client, question, file_name="refund_policy.pdf")


def test_repeated_question_uses_the_cache_until_documents_change(client, llm, drive):
    sync(client)
    query = {"query": "What is our refund policy?"}
    assert client.post("/ask", json=query).json()["cached"] is False
    assert client.post("/ask", json=query).json()["cached"] is True
    assert len(llm.prompts) == 1
    sync(client)
    assert client.post("/ask", json=query).json()["cached"] is False


def test_question_before_first_sync(client):
    assert client.post("/ask", json={"query": "Hello?"}).json()["mode"] == "not_found"


def test_empty_question_is_rejected(client):
    assert client.post("/ask", json={"query": "   "}).status_code == 422
    assert client.post("/ask", json={"query": ""}).status_code == 422


@pytest.mark.parametrize("reply", ["INR 6400 [1], [2].", "INR 6400 [1, 2].", "INR 6400 [1][2]."])
def test_all_citation_styles_are_removed(client, llm, reply):
    sync(client)
    llm.reply = reply
    result = client.post("/ask", json={"query": "What is the hotel limit for G7?"}).json()
    assert result["answer"] == "INR 6400."
