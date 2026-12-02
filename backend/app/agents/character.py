"""One character agent: its own package, its own conversation history."""

from __future__ import annotations

from app.agents.package import AgentPackage
from app.agents.prompts import build_character_prompt
from app.llm.base import LLMClient, Message
from app.scenario.models import CharacterRole

DEFAULT_MAX_TOKENS = 400
DEFAULT_TEMPERATURE = 0.7


class CharacterAgent:
    """Answers the detective's questions in character.

    Isolation: the agent holds only its ``AgentPackage``, the LLM client and a
    private message history. It never sees other agents' histories, the
    scenario or the files on disk, and the ``LLMClient`` interface offers no
    tools.

    History is kept in memory for the whole session and sent in full on every
    call. There is deliberately no history window or trimming: the character
    must see everything it has said to stay consistent (above all the killer
    with its lies). Exchanges are also written to the JSONL log by the session.
    """

    def __init__(
        self,
        package: AgentPackage,
        llm: LLMClient,
        *,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        temperature: float = DEFAULT_TEMPERATURE,
    ) -> None:
        self._package = package
        self._llm = llm
        self._max_tokens = max_tokens
        self._temperature = temperature
        self._history: list[Message] = []

    @property
    def character_id(self) -> str:
        return self._package.character_id

    @property
    def role(self) -> CharacterRole:
        return self._package.role

    @property
    def history(self) -> tuple[Message, ...]:
        """A copy of this agent's conversation so far."""
        return tuple(self._history)

    def ask(self, question: str, *, stress_level: int = 0) -> str:
        """Send one question and return the character's reply.

        The history only grows when the whole exchange succeeded, so a failed
        LLM call or an invalid argument leaves it unchanged.
        """
        question = question.strip()
        if not question:
            raise ValueError("question must not be empty")
        system = build_character_prompt(self._package, stress_level=stress_level)
        user_message = Message("user", question)
        reply = self._llm.complete(
            system,
            [*self._history, user_message],
            max_tokens=self._max_tokens,
            temperature=self._temperature,
        ).strip()
        self._history.extend([user_message, Message("assistant", reply)])
        return reply
