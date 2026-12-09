from src.api import CharacterDefinition


class Character:
    def __init__(self, agent_id: str) -> None:
        # CharacterDefinition checks that the id is valid.
        definition = CharacterDefinition(agent_id)
        self._agent_id = definition.agent_id

    @property
    def agent_id(self) -> str:
        return self._agent_id
