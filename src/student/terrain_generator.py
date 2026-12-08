"""Generate deterministic terrain from a TerrainGenerationSpec."""

import random

from src.api import (
    Terrain,
    TerrainGenerationSpec,
    TerrainTopology,
    GenerationFailure,
)


class TerrainGenerator:
    """Generate connected terrain using a repeatable random seed."""

    def __init__(self) -> None:
        pass

    @staticmethod
    def _neighbors(cell, rows, columns):
        row, column = cell

        candidates = (
            (row - 1, column),
            (row + 1, column),
            (row, column - 1),
            (row, column + 1),
        )

        return [
            point for point in candidates
            if 0 <= point[0] < rows
            and 0 <= point[1] < columns
        ]

    @staticmethod
    def _adjacent_floor_count(cell, floors, rows, columns):
        return sum(
            neighbor in floors
            for neighbor in TerrainGenerator._neighbors(
                cell, rows, columns
            )
        )

    def _grow_connected(self, rows, columns, target, rng, tree=False):
        """Grow a connected set of floor cells from a random starting cell."""
        start = (
            rng.randrange(rows),
            rng.randrange(columns)
        )

        floors = {start}

        while len(floors) < target:
            frontier = set()

            for cell in floors:
                for neighbor in self._neighbors(cell, rows, columns):
                    if neighbor in floors:
                        continue

                    if tree:
                        # Adding a cell with exactly one existing neighbor
                        # avoids introducing a cycle.
                        if self._adjacent_floor_count(
                            neighbor, floors, rows, columns
                        ) == 1:
                            frontier.add(neighbor)
                    else:
                        frontier.add(neighbor)

            if not frontier:
                break

            chosen = rng.choice(sorted(frontier))
            floors.add(chosen)

        return floors

    def _straight_path(self, rows, columns, target, rng):
        """Create a straight horizontal or vertical path."""
        if target > max(rows, columns):
            return None

        horizontal = columns >= target
        if rows >= target and columns >= target:
            horizontal = rng.choice((True, False))

        if horizontal:
            row = rng.randrange(rows)
            start = rng.randrange(columns - target + 1)
            return {
                (row, column)
                for column in range(start, start + target)
            }

        column = rng.randrange(columns)
        start = rng.randrange(rows - target + 1)
        return {
            (row, column)
            for row in range(start, start + target)
        }

    def _bent_path(self, rows, columns, target, rng):
        if target < 3 or rows < 2 or columns < 2:
            return None

        for _ in range(100):
            horizontal_steps = rng.randint(1, target - 2)
            vertical_steps = target - 1 - horizontal_steps

            if horizontal_steps >= columns or vertical_steps >= rows:
                continue

            horizontal_direction = rng.choice((-1, 1))
            vertical_direction = rng.choice((-1, 1))

            if horizontal_direction == 1:
                start_column = rng.randint(0, columns - 1 - horizontal_steps)
            else:
                start_column = rng.randint(horizontal_steps, columns - 1)

            if vertical_direction == 1:
                start_row = rng.randint(0, rows - 1 - vertical_steps)
            else:
                start_row = rng.randint(vertical_steps, rows - 1)

            cells = set()

            for step in range(horizontal_steps + 1):
                cells.add((start_row, start_column + horizontal_direction * step))

            corner_column = (start_column + horizontal_direction * horizontal_steps)

            for step in range(1, vertical_steps + 1):
                cells.add((start_row + vertical_direction * step, corner_column))
            if len(cells) == target:
                return cells
        return None

    def generate_terrain(self, specification: TerrainGenerationSpec, seed: int) -> Terrain:
        rng = random.Random(seed)
        rows = specification.rows
        columns = specification.columns
        minimum = specification.min_open_tiles
        maximum = specification.max_open_tiles
        topology = specification.topology

        area = rows * columns

        if minimum > area or maximum < 1:
            raise GenerationFailure("TerrainGenerator", "The requested floor count does not fit the board.")
        lower = max(1, minimum)
        upper = min(area, maximum)

        if lower > upper:
            raise GenerationFailure("TerrainGenerator", "No valid floor count is available.")

        # Try multiple candidates within the specified attempt budget.
        for _ in range(specification.max_attempts):
            target = rng.randint(lower, upper)

            floors = None

            if topology == TerrainTopology.STRAIGHT_PATH:
                floors = self._straight_path(rows, columns, target, rng)

            elif topology == TerrainTopology.BENT_PATH:
                floors = self._bent_path(rows, columns, target, rng)

            elif topology == TerrainTopology.BRANCHING_TREE:
                floors = self._grow_connected(rows, columns, target, rng, tree=True)

            else:
                floors = self._grow_connected(rows, columns, target, rng)

            if floors is None or len(floors) != target:
                continue

            terrain_rows = []

            for row in range(rows):
                line = "".join(
                    "." if (row, column) in floors else "#"
                    for column in range(columns)
                )
                terrain_rows.append(line)

            return Terrain(tuple(terrain_rows))

        raise GenerationFailure("TerrainGenerator", "Could not generate a terrain candidate within max_attempts.")