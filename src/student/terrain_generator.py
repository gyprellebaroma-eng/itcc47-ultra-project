import random

from src.api import ( Terrain, TerrainGenerationSpec, TerrainTopology, GenerationFailure,)


class TerrainGenerator:
    def __init__(self) -> None:
        pass

    # Gamiton ang helpers para makita o ma-identify ang neighbors/Position of a cell

    def _neighbors(self, cell, rows, columns):
        """Up, down, left, right cells that are inside the board."""
        row, column = cell
        candidates = [
            (row - 1, column), # up
            (row + 1, column), # down
            (row, column - 1), # left
            (row, column + 1), # right
        ]

        #identify which candidates is in the position

        result = []
        for row, column in candidates:
            if 0 <= row < rows and 0 <= column < columns: 
                result.append((row, column))
        return result

    # makita diri ang mga neighboors sang candidate

    def _count_floor_neighbors(self, cell, floors, rows, columns):
        count = 0
        for neighbor in self._neighbors(cell, rows, columns):
            if neighbor in floors:
                count += 1
        return count

    # ---------- one function per shape ----------

    def _straight_path(self, rows, columns, target, rng):
        """A straight horizontal or vertical line of floor cells."""
        if target > max(rows, columns):
            return None

        # Finds Horizontal
        horizontal = columns >= target
        if rows >= target and columns >= target:
            horizontal = rng.choice((True, False))

        floors = set()
        if horizontal:
            row = rng.randrange(rows)
            start = rng.randrange(columns - target + 1)
            for column in range(start, start + target):
                floors.add((row, column))
        else:
            column = rng.randrange(columns)
            start = rng.randrange(rows - target + 1)
            for row in range(start, start + target):
                floors.add((row, column))
        return floors

    def _bent_path(self, rows, columns, target, rng):
        """A line that turns once (an L shape)."""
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

            # the horizontal part
            for step in range(horizontal_steps + 1):
                cells.add((start_row, start_column + horizontal_direction * step))

            # the vertical part starts at the corner
            corner_column = start_column + horizontal_direction * horizontal_steps
            for step in range(1, vertical_steps + 1):
                cells.add((start_row + vertical_direction * step, corner_column))

            if len(cells) == target:
                return cells

        return None

    def _grow_connected(self, rows, columns, target, rng, tree=False):
        """Start from one random cell and keep adding a neighbor cell.

        tree=True only adds a cell that touches exactly one floor cell,
        so no loop (cycle) is created.
        """
        start = (rng.randrange(rows), rng.randrange(columns))
        floors = {start}

        while len(floors) < target:
            frontier = set()

            for cell in floors:
                for neighbor in self._neighbors(cell, rows, columns):
                    if neighbor in floors:
                        continue
                    if tree:
                        if self._count_floor_neighbors(neighbor, floors, rows, columns) == 1:
                            frontier.add(neighbor)
                    else:
                        frontier.add(neighbor)

            if not frontier:
                break

            chosen = rng.choice(sorted(frontier))
            floors.add(chosen)

        return floors

    # ---------- main function ----------

    def generate_terrain(self, specification: TerrainGenerationSpec, seed: int) -> Terrain:
        rng = random.Random(seed)

        rows = specification.rows
        columns = specification.columns
        topology = specification.topology
        area = rows * columns

        if specification.min_open_tiles > area or specification.max_open_tiles < 1:
            raise GenerationFailure(
                "TerrainGenerator",
                "The requested floor count does not fit the board.",
            )

        lower = max(1, specification.min_open_tiles)
        upper = min(area, specification.max_open_tiles)

        if lower > upper:
            raise GenerationFailure(
                "TerrainGenerator",
                "No valid floor count is available.",
            )

        # Try again and again, but not more than max_attempts.
        for _ in range(specification.max_attempts):
            target = rng.randint(lower, upper)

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

            # Turn the floor cells into text rows: '.' floor, '#' wall.
            terrain_rows = []
            for row in range(rows):
                line = ""
                for column in range(columns):
                    if (row, column) in floors:
                        line += "."
                    else:
                        line += "#"
                terrain_rows.append(line)

            return Terrain(tuple(terrain_rows))

        raise GenerationFailure(
            "TerrainGenerator",
            "Could not generate a terrain candidate within max_attempts.",
        )
