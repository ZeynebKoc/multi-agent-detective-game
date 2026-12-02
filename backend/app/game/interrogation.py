"""One interrogation session: topics -> stress level -> agent -> counters -> log.

Thin on purpose: time limits, hints and penalties come in Step 7, and there is
no HTTP endpoint yet. The session owns the character agents created by the
Game Master, one stress tracker and one conversation log.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.agents.character import CharacterAgent
from app.agents.game_master import GameMaster
from app.agents.stress import StressTracker, match_topics
from app.game.conversation_log import ConversationLog, validate_session_id
from app.llm.base import LLMClient, Message


@dataclass(frozen=True)
class Exchange:
    character_id: str
    question: str
    answer: str
    matched_topics: tuple[str, ...]
    stress_level: int


class InterrogationSession:
    def __init__(
        self,
        session_id: str,
        game_master: GameMaster,
        log_dir: str | Path,
        *,
        llm: LLMClient | None = None,
    ) -> None:
        self.session_id = validate_session_id(session_id)
        self._topics = game_master.scenario.topics
        self._agents: dict[str, CharacterAgent] = game_master.create_agents(llm)
        self._stress = StressTracker()
        self._log = ConversationLog(log_dir, session_id)

    @property
    def character_ids(self) -> tuple[str, ...]:
        return tuple(self._agents)

    @property
    def log_path(self) -> Path:
        return self._log.path

    def topic_count(self, character_id: str, topic: str) -> int:
        """Answered questions on ``topic`` for this character so far."""
        return self._stress.count(character_id, topic)

    def history(self, character_id: str) -> tuple[Message, ...]:
        return self._agent(character_id).history

    def ask(self, character_id: str, question: str) -> Exchange:
        """Question one character.

        Counters and the log change only after the agent answered: an invalid
        question or a failed LLM call raises and leaves the session as it was.
        """
        agent = self._agent(character_id)
        topics = match_topics(self._topics, question)
        level = self._stress.level(character_id, agent.role, topics)
        answer = agent.ask(question, stress_level=level)
        self._stress.record(character_id, topics)
        exchange = Exchange(
            character_id=character_id,
            question=question.strip(),
            answer=answer,
            matched_topics=topics,
            stress_level=level,
        )
        self._log.write(
            character_id=exchange.character_id,
            matched_topics=exchange.matched_topics,
            stress_level=exchange.stress_level,
            question=exchange.question,
            answer=exchange.answer,
        )
        return exchange

    def _agent(self, character_id: str) -> CharacterAgent:
        try:
            return self._agents[character_id]
        except KeyError:
            raise KeyError(f"unknown character id: {character_id}") from None
