import random
from collections import deque

from src.api import (
    LevelDefinition,
    LevelSpecification, 
    TerrainGeneratorContract,
    Position,
    CharacterDefinition,
    ArtifactDefinition,
    EnemyDefinition,
    GenerationFailure,
)

# Responsible sa pag create sa complete na level, kanang playable na level with start, exit, artifacts, enemies, etc.
class LevelGenerator:
    def __init__(self, terrain_generator: TerrainGeneratorContract) -> None:
        # Keep the supplied terrain generator and use it later.
        # Ang terrain_generator na object sa Terrain_Generator na file kay i pasa diri constractor dayon i recieve sa self.terrain_generator.
        self._terrain_generator = terrain_generator

    # ---------- graph helpers (Module 7) ----------


    # Mag recieve og value when method is called
    # position
    # terrain 
    def _neighbors(self, position, terrain):
        """Floor cells next to this position (up, down, left, right)."""
        candidates = [
            Position(position.row - 1, position.column),
            Position(position.row + 1, position.column),
            Position(position.row, position.column - 1),
            Position(position.row, position.column + 1),
        ]
        result = []
        for point in candidates:
            if terrain.is_traversable(point):
                result.append(point)
        return result

    def _distances(self, start, terrain):
        """BFS: number of moves from start to every reachable floor cell."""
        distances = {start: 0}
        queue = deque([start])

        while queue:
            current = queue.popleft()
            for neighbor in self._neighbors(current, terrain):
                if neighbor not in distances:
                    distances[neighbor] = distances[current] + 1
                    queue.append(neighbor)

        return distances

    def _floor_positions(self, terrain):
        floors = []
        for row in range(terrain.rows):
            for column in range(terrain.columns):
                position = Position(row, column)
                if terrain.is_traversable(position):
                    floors.append(position)
        return floors

    def _branch_count(self, terrain):
        """Floor cells that have 3 or more floor neighbors."""
        count = 0
        for position in self._floor_positions(terrain):
            if len(self._neighbors(position, terrain)) >= 3:
                count += 1
        return count

    def _dead_end_count(self, terrain):
        """Floor cells that have only 1 floor neighbor."""
        count = 0
        for position in self._floor_positions(terrain):
            if len(self._neighbors(position, terrain)) == 1:
                count += 1
        return count

    def _has_alternate_path(self, start, exit_position, terrain):
        """True if at least 2 different first steps can still reach the exit."""
        good_first_steps = 0
        for first in self._neighbors(start, terrain):
            distances = self._distances(first, terrain)
            if exit_position in distances:
                good_first_steps += 1
        return good_first_steps >= 2

    # ---------- steps of generate_level ----------

    def _find_endpoint_pairs(self, specification, terrain, floors):
        """All (start, exit, distance) pairs that obey the route rules."""
        pairs = []

        for start in floors:
            distances = self._distances(start, terrain)

            for exit_position, distance in distances.items():
                if exit_position == start:
                    continue

                if distance < specification.min_route_moves:
                    continue
                if distance > specification.max_route_moves:
                    continue

                if specification.require_alternate_path:
                    if not self._has_alternate_path(start, exit_position, terrain):
                        continue

                pairs.append((start, exit_position, distance))

        return pairs

    # ---------- main function ----------

    def generate_level(self, specification: LevelSpecification, seed: int) -> LevelDefinition:
        rng = random.Random(seed)

        # This accesses the terrain generator stored earlier and calls its generate_terrain() method.
        for attempt in range(specification.max_attempts):
            terrain = self._terrain_generator.generate_terrain(
                specification.terrain_spec,
                seed + attempt,
            )   

            floors = self._floor_positions(terrain)

            # Check the terrain rules.
            if len(floors) < 2:
                continue
            if self._branch_count(terrain) < specification.min_branch_tiles:
                continue
            if self._dead_end_count(terrain) > specification.max_dead_end_tiles:
                continue

            # Choose start and exit: prefer the longest allowed route.
            pairs = self._find_endpoint_pairs(specification, terrain, floors)
            if not pairs:
                continue

            pairs.sort(key=lambda item: item[2], reverse=True)
            start, exit_position, distance = pairs[0]

            # Cells where objects may be placed.
            if specification.allow_entities_on_endpoints:
                blocked_cells = set()
            else:
                blocked_cells = {start, exit_position}

            available = []
            for point in floors:
                if point not in blocked_cells:
                    available.append(point)

            artifact_count = specification.artifact_count
            enemy_count = specification.enemy_count
            needed = artifact_count + enemy_count

            if not specification.allow_entity_overlap and len(available) < needed:
                continue

            if specification.allow_entity_overlap:
                if not available and needed > 0:
                    continue
                artifact_positions = []
                for _ in range(artifact_count):
                    artifact_positions.append(rng.choice(available))
                enemy_positions = []
                for _ in range(enemy_count):
                    enemy_positions.append(rng.choice(available))
            else:
                chosen = rng.sample(available, needed)
                artifact_positions = chosen[:artifact_count]
                enemy_positions = chosen[artifact_count:]

            character = CharacterDefinition(specification.agent_id)

            artifacts = []
            for index, position in enumerate(artifact_positions):
                value = rng.randint(
                    specification.artifact_value_min,
                    specification.artifact_value_max,
                )
                artifacts.append(ArtifactDefinition(
                    artifact_id=f"artifact-{index}",
                    position=position,
                    value=value,
                ))

            enemies = []
            for index, position in enumerate(enemy_positions):
                penalty = rng.randint(
                    specification.enemy_penalty_min,
                    specification.enemy_penalty_max,
                )
                enemies.append(EnemyDefinition(
                    enemy_id=f"enemy-{index}",
                    position=position,
                    encounter_penalty=penalty,
                ))

            return LevelDefinition(
                level_id=specification.level_id,
                profile_id=specification.profile_id,
                seed=seed,
                terrain=terrain,
                start=start,
                exit=exit_position,
                character=character,
                artifacts=tuple(artifacts),
                enemies=tuple(enemies),
                patrols=(),
            )

        raise GenerationFailure(
            "LevelGenerator",
            "Could not generate a level satisfying the specification "
            "within max_attempts.",
        )
