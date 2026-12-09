from src.api import EnemyDefinition, Position


class Enemy:
    def __init__(self, enemy_id: str, position: Position, encounter_penalty: int) -> None:
        # EnemyDefinition checks that the data is valid.
        definition = EnemyDefinition(enemy_id, position, encounter_penalty)
        self._enemy_id = definition.enemy_id
        self._position = definition.position
        self._encounter_penalty = definition.encounter_penalty

    @property
    def enemy_id(self) -> str:
        return self._enemy_id

    @property
    def position(self) -> Position:
        return self._position

    @property
    def encounter_penalty(self) -> int:
        return self._encounter_penalty
