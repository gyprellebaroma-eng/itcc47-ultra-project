"""Character identity for the Adventure Explorer."""

from src.api import CharacterDefinition

class Character:
    """Expose a read-only agent_id."""
    def __init__(self, agent_id: str) -> None:
        # Use the public API value to validate the identifier.
        definition = CharacterDefinition(agent_id)
        self._agent_id = definition.agent_id

    @property
    def agent_id(self) -> str:
        return self._agent_id