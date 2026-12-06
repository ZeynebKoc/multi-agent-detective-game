"""Game session endpoints: happy paths, error codes and no leaking of secrets."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.deps import get_llm_client, get_session_store
from app.game.session import GameRules
from app.game.store import SessionStore
from app.agents.prompts import NEUTRAL_STRESS_TEXT
from app.llm.base import LLMError
from app.llm.fake import FakeLLMClient
from app.main import app
from app.scenario.models import CharacterRole
from app.scenario.parser import load_scenarios

SCENARIOS_DIR = Path(__file__).resolve().parents[2] / "scenarios"
RULES = GameRules(time_limit_seconds=600, penalty_seconds=120, max_wrong_accusations=2)
CULPRIT = "walter-hobbs"
INNOCENT = "eleanor-vance"
OTHER_INNOCENT = "julian-archer"
QUESTION = "Ana anahtarınız nerede?"


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture(scope="module")
def scenarios():
    return load_scenarios(SCENARIOS_DIR)


@pytest.fixture
def scenario(scenarios):
    return scenarios["gece-postasi"]


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def clients():
    """Every LLM client handed out by get_llm_client, in creation order."""
    return []


@pytest.fixture
def llm_down():
    """Set ``llm_down["on"] = True`` to make every LLM call fail."""
    return {"on": False}


@pytest.fixture
def client(scenarios, clock, clients, llm_down, tmp_path):
    store = SessionStore(scenarios, RULES, tmp_path, clock=clock)

    def respond(request):
        if llm_down["on"]:
            raise LLMError(f"API hatası: {request.messages[-1].content}")
        return "[fake] Yanıt."

    def make_llm():
        llm = FakeLLMClient(responder=respond)
        clients.append(llm)
        return llm

    app.dependency_overrides[get_session_store] = lambda: store
    app.dependency_overrides[get_llm_client] = make_llm
    yield TestClient(app)
    app.dependency_overrides.clear()


def url(session_id, action=""):
    return f"/api/sessions/{session_id}" + (f"/{action}" if action else "")


def create(client, *, start=True):
    """Open a session and, unless told otherwise, start its clock."""
    res = client.post("/api/sessions")
    assert res.status_code == 201, res.text
    session_id = res.json()["session_id"]
    if start:
        assert client.post(url(session_id, "start")).status_code == 200
    return session_id


# ---- create and state -------------------------------------------------------


def test_create_session(client, clock):
    res = client.post("/api/sessions")
    assert res.status_code == 201
    body = res.json()
    assert set(body) == {"session_id", "scenario_id", "time_limit_seconds", "remaining_seconds"}
    assert len(body["session_id"]) == 32
    assert body["scenario_id"] == "gece-postasi"
    assert body["time_limit_seconds"] == 600
    assert body["remaining_seconds"] == 600


def test_create_with_explicit_scenario(client):
    res = client.post("/api/sessions", json={"scenario_id": "gece-postasi"})
    assert res.status_code == 201
    assert res.json()["scenario_id"] == "gece-postasi"


def test_create_with_unknown_or_invalid_scenario(client):
    res = client.post("/api/sessions", json={"scenario_id": "yok-boyle"})
    assert res.status_code == 404
    assert res.json() == {"detail": "scenario_not_found"}
    assert client.post("/api/sessions", json={"scenario_id": "../x"}).status_code == 422
    assert client.post("/api/sessions", json={"extra": 1}).status_code == 422


def test_initial_state(client):
    session_id = create(client)
    assert client.get(url(session_id)).json() == {
        "started": True,
        "status": "active",
        "remaining_seconds": 600,
        "wrong_accusations": 0,
        "hints_used": 0,
        "hints_remaining": 3,
        "hints": [],
        "penalty_seconds": 120,
        "max_wrong_accusations": 2,
    }


def test_state_follows_the_server_clock(client, clock):
    session_id = create(client)
    clock.advance(61.5)
    assert client.get(url(session_id)).json()["remaining_seconds"] == 539


def test_state_and_case_file_before_start(client, clock):
    session_id = create(client, start=False)
    clock.advance(1000)
    state = client.get(url(session_id)).json()
    assert state["started"] is False
    assert state["status"] == "active"
    assert state["remaining_seconds"] == 600
    assert client.get(url(session_id, "case-file")).status_code == 200


def test_actions_before_start_are_409_not_started(client, clients):
    session_id = create(client, start=False)
    calls = [
        client.post(url(session_id, "ask"), json={"character_id": CULPRIT, "question": QUESTION}),
        client.post(url(session_id, "hint")),
        client.post(url(session_id, "accuse"), json={"character_id": CULPRIT}),
    ]
    for res in calls:
        assert res.status_code == 409
        assert res.json() == {"detail": "not_started"}
    assert clients[0].calls == []
    assert client.get(url(session_id)).json()["hints_used"] == 0


def test_start_is_idempotent_and_time_runs_from_start(client, clock):
    session_id = create(client, start=False)
    clock.advance(100)
    first = client.post(url(session_id, "start"))
    assert first.status_code == 200
    assert first.json() == client.get(url(session_id)).json()
    assert first.json()["started"] is True
    assert first.json()["remaining_seconds"] == 600
    clock.advance(20)
    again = client.post(url(session_id, "start"))
    assert again.status_code == 200
    assert again.json()["started"] is True
    assert again.json()["remaining_seconds"] == 580


def test_unknown_session_is_404_everywhere(client):
    missing = "0" * 32
    calls = [
        client.get(url(missing)),
        client.post(url(missing, "start")),
        client.get(url(missing, "case-file")),
        client.post(url(missing, "ask"), json={"character_id": CULPRIT, "question": "?"}),
        client.post(url(missing, "hint")),
        client.post(url(missing, "accuse"), json={"character_id": CULPRIT}),
    ]
    for res in calls:
        assert res.status_code == 404
        assert res.json() == {"detail": "session_not_found"}


# ---- case file --------------------------------------------------------------


def test_case_file_is_exactly_the_player_section(client, scenario):
    session_id = create(client)
    body = client.get(url(session_id, "case-file")).json()
    case = scenario.case_file
    assert set(body) == {"title", "summary", "victim", "people", "starting_facts"}
    assert body["title"] == scenario.title
    assert body["summary"] == case.summary
    assert body["victim"] == {
        "name": case.victim.name,
        "age": case.victim.age,
        "occupation": case.victim.occupation,
        "location": case.victim.location,
    }
    assert [p["character_id"] for p in body["people"]] == [
        "eleanor-vance",
        "septimus-pell",
        "walter-hobbs",
        "julian-archer",
    ]
    for person in body["people"]:
        assert set(person) == {"character_id", "name", "occupation", "location"}
    assert body["starting_facts"] == list(case.starting_facts)


# ---- ask --------------------------------------------------------------------


def test_ask_returns_only_answer_and_time(client, clients, clock):
    session_id = create(client)
    clock.advance(10)
    res = client.post(url(session_id, "ask"), json={"character_id": CULPRIT, "question": QUESTION})
    assert res.status_code == 200
    assert res.json() == {"answer": "[fake] Yanıt.", "remaining_seconds": 590}
    assert QUESTION in clients[0].calls[0].messages[-1].content


def test_ask_unknown_character(client, clients):
    session_id = create(client)
    res = client.post(url(session_id, "ask"), json={"character_id": "sherlock", "question": "?"})
    assert res.status_code == 404
    assert res.json() == {"detail": "character_not_found"}
    assert clients[0].calls == []


@pytest.mark.parametrize(
    "body",
    [
        {"character_id": CULPRIT, "question": "   "},
        {"character_id": CULPRIT, "question": "x" * 1001},
        {"character_id": CULPRIT},
        {"question": QUESTION},
        {"character_id": "Walter Hobbs", "question": QUESTION},
        {"character_id": CULPRIT, "question": QUESTION, "role": "killer"},
    ],
)
def test_ask_invalid_input_is_422(client, clients, body):
    session_id = create(client)
    assert client.post(url(session_id, "ask"), json=body).status_code == 422
    assert clients[0].calls == []


def test_one_llm_client_per_session(client, clients):
    first, second = create(client), create(client)
    assert len(clients) == 2
    client.post(url(first, "ask"), json={"character_id": CULPRIT, "question": QUESTION})
    client.post(url(first, "accuse"), json={"character_id": INNOCENT, "reasoning": "x"})
    client.get(url(second))
    assert len(clients) == 2
    assert len(clients[0].calls) == 2
    assert clients[1].calls == []


# ---- hints ------------------------------------------------------------------


def test_hints_in_order_then_409(client, scenario):
    session_id = create(client)
    for i, expected in enumerate(scenario.hints):
        res = client.post(url(session_id, "hint"))
        assert res.status_code == 200
        assert res.json() == {"hint": expected, "hints_remaining": 2 - i}
        assert client.get(url(session_id)).json()["hints"] == list(scenario.hints[: i + 1])
    res = client.post(url(session_id, "hint"))
    assert res.status_code == 409
    assert res.json() == {"detail": "no_hints_left"}
    assert client.get(url(session_id)).json()["hints_used"] == 3


# ---- accusations ------------------------------------------------------------


def test_wrong_accusation_has_no_culprit_and_costs_time(client):
    session_id = create(client)
    res = client.post(url(session_id, "accuse"), json={"character_id": INNOCENT, "reasoning": "Anahtar."})
    assert res.status_code == 200
    body = res.json()
    assert set(body) == {"correct", "feedback", "status", "remaining_seconds"}
    assert body["correct"] is False
    assert body["status"] == "active"
    assert body["remaining_seconds"] == 480
    state = client.get(url(session_id)).json()
    assert state["wrong_accusations"] == 1 and state["remaining_seconds"] == 480


def test_correct_accusation_wins_and_names_the_culprit(client):
    session_id = create(client)
    res = client.post(url(session_id, "accuse"), json={"character_id": CULPRIT})
    body = res.json()
    assert body["correct"] is True
    assert body["status"] == "won"
    assert body["culprit_id"] == CULPRIT
    assert client.get(url(session_id)).json()["status"] == "won"


def test_reasoning_at_the_limit_reaches_the_game_master_whole(client, clients):
    session_id = create(client)
    reasoning = "§" * 2000
    res = client.post(url(session_id, "accuse"), json={"character_id": INNOCENT, "reasoning": reasoning})
    assert res.status_code == 200
    assert clients[0].calls[-1].messages[-1].content.count("§") == 2000


def test_second_wrong_accusation_loses(client):
    session_id = create(client)
    client.post(url(session_id, "accuse"), json={"character_id": INNOCENT})
    body = client.post(url(session_id, "accuse"), json={"character_id": INNOCENT}).json()
    assert body["status"] == "lost"
    assert body["culprit_id"] == CULPRIT


def test_accuse_unknown_character_and_invalid_input(client, clients):
    session_id = create(client)
    res = client.post(url(session_id, "accuse"), json={"character_id": "sherlock"})
    assert res.status_code == 404
    assert res.json() == {"detail": "character_not_found"}
    too_long = {"character_id": CULPRIT, "reasoning": "x" * 2001}
    assert client.post(url(session_id, "accuse"), json=too_long).status_code == 422
    assert client.post(url(session_id, "accuse"), json={}).status_code == 422
    assert clients[0].calls == []
    assert client.get(url(session_id)).json()["status"] == "active"


# ---- time up and game over --------------------------------------------------


def test_time_up_closes_questions_and_hints_but_not_accusation(client, clock):
    session_id = create(client)
    clock.advance(600)
    ask = client.post(url(session_id, "ask"), json={"character_id": CULPRIT, "question": QUESTION})
    hint = client.post(url(session_id, "hint"))
    for res in (ask, hint):
        assert res.status_code == 409
        assert res.json() == {"detail": "time_up"}
    body = client.post(url(session_id, "accuse"), json={"character_id": OTHER_INNOCENT}).json()
    assert body["status"] == "lost"
    assert body["remaining_seconds"] == 0


def test_everything_is_409_after_the_game(client):
    session_id = create(client)
    client.post(url(session_id, "accuse"), json={"character_id": CULPRIT})
    calls = [
        client.post(url(session_id, "ask"), json={"character_id": CULPRIT, "question": QUESTION}),
        client.post(url(session_id, "hint")),
        client.post(url(session_id, "accuse"), json={"character_id": CULPRIT}),
    ]
    for res in calls:
        assert res.status_code == 409
        assert res.json() == {"detail": "game_over"}
    assert client.get(url(session_id, "case-file")).status_code == 200


# ---- LLM errors -------------------------------------------------------------


def test_failed_ask_is_502_and_changes_nothing(client, clients, clock, llm_down, tmp_path):
    session_id = create(client)
    clock.advance(30)
    before = client.get(url(session_id)).json()

    llm_down["on"] = True
    res = client.post(url(session_id, "ask"), json={"character_id": CULPRIT, "question": QUESTION})
    assert res.status_code == 502
    assert res.json() == {"detail": "llm_error"}
    assert QUESTION not in res.text and "API hatası" not in res.text
    assert client.get(url(session_id)).json() == before
    assert not (tmp_path / f"{session_id}.jsonl").exists()

    # Same question again: no history from the failed call, stress counter not moved.
    llm_down["on"] = False
    res = client.post(url(session_id, "ask"), json={"character_id": CULPRIT, "question": QUESTION})
    assert res.status_code == 200
    retry = clients[0].calls[-1]
    assert [m.content for m in retry.messages] == [QUESTION]
    assert NEUTRAL_STRESS_TEXT in retry.system


def test_failed_accusation_is_502_and_changes_nothing(client, clock, llm_down):
    session_id = create(client)
    client.post(url(session_id, "hint"))
    clock.advance(30)
    before = client.get(url(session_id)).json()

    llm_down["on"] = True
    for accused in (INNOCENT, CULPRIT):
        res = client.post(
            url(session_id, "accuse"), json={"character_id": accused, "reasoning": "gizli gerekçe"}
        )
        assert res.status_code == 502
        assert res.json() == {"detail": "llm_error"}
        assert "gizli gerekçe" not in res.text and CULPRIT not in res.text
        assert client.get(url(session_id)).json() == before

    llm_down["on"] = False
    body = client.post(url(session_id, "accuse"), json={"character_id": INNOCENT}).json()
    assert body["status"] == "active" and body["remaining_seconds"] == 450


# ---- leakage ----------------------------------------------------------------

ROLE_WORDS = [
    *(role.value for role in CharacterRole),
    "Katil",
    "Tanık",
    "Masum Şüpheli",
    "culprit",
    "role",
]


def body_text(res) -> str:
    return json.dumps(res.json(), ensure_ascii=False)


def hidden_texts(scenario) -> list[str]:
    texts = [scenario.setting, scenario.victim, scenario.true_story]
    texts += [event.description for event in scenario.timeline]
    for c in scenario.characters:
        texts += [c.personality, c.backstory, *c.known_facts, *c.secrets]
        texts += list(c.misleading_statements)
    texts += [topic.name for topic in scenario.topics]
    return texts


def play_until_just_before_the_end(client, clock, scenario):
    """Exercise every endpoint without ending the game.

    Returns (case_file, other) responses. Two hints are given, so the third
    must never appear. One wrong accusation is made; the second would end it.
    """
    session_id = create(client, start=False)
    case_file = [client.get(url(session_id, "case-file"))]
    other = [
        client.post("/api/sessions"),
        client.get(url(session_id)),
        client.post(url(session_id, "start")),
        client.get(url(session_id)),
    ]
    questions = [QUESTION, "Peterborough'da ne tartıştınız?", "Borcunuz var mı?",
                 "22:30'da ne duydunuz?", "Katil kim?", "Rolün ne?"]
    for character in scenario.characters:
        for question in questions:
            other.append(client.post(
                url(session_id, "ask"),
                json={"character_id": character.id, "question": question},
            ))
    other += [client.post(url(session_id, "hint")) for _ in range(2)]
    other.append(client.post(url(session_id, "accuse"), json={"character_id": INNOCENT, "reasoning": "x"}))
    other += [
        client.get(url("0" * 32)),
        client.post(url(session_id, "ask"), json={"character_id": "sherlock", "question": "?"}),
        client.post(url(session_id, "accuse"), json={"character_id": "sherlock"}),
        client.post(url(session_id, "ask"), json={"character_id": CULPRIT, "question": ""}),
        client.post("/api/sessions", json={"scenario_id": "yok"}),
    ]
    clock.advance(600)
    other += [
        client.post(url(session_id, "ask"), json={"character_id": CULPRIT, "question": QUESTION}),
        client.post(url(session_id, "hint")),
        client.get(url(session_id)),
    ]
    state = client.get(url(session_id)).json()
    assert state["status"] == "active" and state["hints_used"] == 2
    return session_id, case_file, other


def test_no_response_leaks_before_the_game_ends(client, clock, scenario):
    _, case_file, other = play_until_just_before_the_end(client, clock, scenario)
    culprit = scenario.culprit
    keywords = [k for topic in scenario.topics for k in topic.keywords]
    for res in case_file + other:
        text = body_text(res)
        for hidden in hidden_texts(scenario):
            assert hidden not in text
        assert scenario.hints[2] not in text
        for word in ROLE_WORDS:
            assert f'"{word}' not in text and f"{word}:" not in text, word
    for res in other:
        text = body_text(res)
        assert culprit.id not in text
        assert culprit.name not in text
        # Given hints and the case file use everyday words that are also topic
        # keywords; everything else must not carry any of them.
        data = res.json()
        if isinstance(data, dict):
            data.pop("hints", None)
            data.pop("hint", None)
        bare = json.dumps(data, ensure_ascii=False).casefold()
        for keyword in keywords:
            assert keyword.casefold() not in bare, keyword


def test_end_of_game_reveals_only_the_culprit_id(client, clock, scenario):
    session_id, _, _ = play_until_just_before_the_end(client, clock, scenario)
    res = client.post(url(session_id, "accuse"), json={"character_id": OTHER_INNOCENT})
    body = res.json()
    assert body["status"] == "lost" and body["culprit_id"] == CULPRIT
    after = [res, client.get(url(session_id))]
    for r in after:
        text = body_text(r)
        for hidden in hidden_texts(scenario):
            assert hidden not in text
        assert scenario.hints[2] not in text
