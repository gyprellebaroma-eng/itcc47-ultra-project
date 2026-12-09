from collections import deque

from src.api import Position, WorldAction, WorldActionType


# (row change, column change, action)
MOVES = [
    (-1, 0, WorldActionType.MOVE_NORTH),
    (1, 0, WorldActionType.MOVE_SOUTH),
    (0, -1, WorldActionType.MOVE_WEST),
    (0, 1, WorldActionType.MOVE_EAST),
]


class AgentController:
    def __init__(self) -> None:
        self._plan = []                   
        self._next_expected_turn = None    

   
    # Main function called by the workbench
   
    def choose_action(self, state, agent_id: str) -> WorldAction:
        patrols = list(state.level.patrols)

        # Use the saved plan only if the last action was accepted.
        # Patrol worlds are planned again every turn.
        if not patrols and self._plan:
            if state.turn == self._next_expected_turn:
                action = self._plan.pop(0)
                self._next_expected_turn = state.turn + 1
                return action

            self._plan.clear()
            self._next_expected_turn = None

        # Make a new plan with BFS.
        self._plan = self._find_best_plan(state, patrols)
        action = self._plan.pop(0)

        if not patrols:
            self._next_expected_turn = state.turn + 1

        return action

    
    # Patrol helpers
    
    def _starting_phases(self, state, patrols):
        """Current phase of every patrol (the observed value wins)."""
        observations = {}
        for observation in state.enemy_observations:
            observations[observation.enemy_id] = observation

        phases = []
        for patrol in patrols:
            period = len(patrol.positions)
            observation = observations.get(patrol.enemy_id)

            if observation is not None and observation.phase is not None:
                phases.append(observation.phase % period)
            else:
                phases.append(patrol.initial_phase % period)

        return tuple(phases)

    def _patrol_cells(self, patrols, phases):
        """Cells where the patrols stand for these phases."""
        cells = set()
        for patrol, phase in zip(patrols, phases):
            cells.add(patrol.positions[phase])
        return cells

    def _next_phases(self, patrols, phases):
        """Every patrol moves one step in its own schedule."""
        new_phases = []
        for patrol, phase in zip(patrols, phases):
            new_phases.append((phase + 1) % len(patrol.positions))
        return tuple(new_phases)

    
    # Score helpers (total cost = actions + encounter cost)
    
    def _artifact_points(self, artifacts, collected):
        total = 0
        for artifact in artifacts:
            if artifact.artifact_id in collected:
                total += artifact.value
        return total

    def _encounter_cost(self, enemies, defeated):
        total = 0
        for enemy in enemies:
            if enemy.enemy_id in defeated:
                total += enemy.encounter_penalty
        return total

    def _points(self, state, artifacts, total_cost, collected):
        # A cost below the baseline has no excess.
        excess = max(0, total_cost - state.baseline_cost)

        if excess >= state.zero_score_excess:
            return 0

        points = (
            state.base_points
            + self._artifact_points(artifacts, collected)
            - state.deduction_rate * excess
        )
        return max(0, points)

    
    # Limits
    
    def _can_do_normal_action(self, state, elapsed):
        turn = state.turn + elapsed + 1
        if turn > state.max_turns:
            return False
        if state.deadline_turn is not None and turn > state.deadline_turn:
            return False
        return True

    def _can_exit(self, state, elapsed):
        if state.turn + elapsed + 1 > state.max_turns:
            return False
        if state.deadline_turn is not None and state.turn + elapsed > state.deadline_turn:
            return False
        return True

    
    # BFS over states
    
    def _find_best_plan(self, state, patrols):
        patrol_ids = set()
        for patrol in patrols:
            patrol_ids.add(patrol.enemy_id)

        artifacts = list(state.level.artifacts)

        # Patrols cannot be engaged, so they are not static enemies.
        enemies = []
        for enemy in state.level.enemies:
            if enemy.enemy_id not in patrol_ids:
                enemies.append(enemy)

        # Static enemy ids by cell (they block that cell until defeated).
        enemy_ids_at = {}
        for enemy in enemies:
            enemy_ids_at.setdefault(enemy.position, []).append(enemy.enemy_id)

        # Starting collected / defeated sets (only ids that exist in this world).
        collected = set()
        for artifact in artifacts:
            if artifact.artifact_id in state.collected_artifact_ids:
                collected.add(artifact.artifact_id)

        defeated = set()
        for enemy in enemies:
            if enemy.enemy_id in state.defeated_enemy_ids:
                defeated.add(enemy.enemy_id)

        allowed = set(state.allowed_actions)
        exit_position = state.exit_position

        # A state = (position, collected, defeated, patrol phases)
        start = (
            state.agent_position,
            frozenset(collected),
            frozenset(defeated),
            self._starting_phases(state, patrols),
        )

        queue = deque([(start, 0)])     
        seen = {start}
        parents = {start: None}         

        best_state = None
        best_result = None

        while queue:
            node, elapsed = queue.popleft()
            position, collected, defeated, phases = node

            patrols_now = self._patrol_cells(patrols, phases)

            # A patrol on our cell at the start of the action = collision.
            if position in patrols_now:
                continue

            # Can we EXIT here? Then score this ending. 
            if (
                position == exit_position
                and WorldActionType.EXIT in allowed
                and self._can_exit(state, elapsed)
            ):
                actions = elapsed + 1
                total_cost = actions + self._encounter_cost(enemies, defeated)
                earned = self._points(state, artifacts, total_cost, collected)

                # Higher points first, then lower cost, then fewer actions,
                # then more artifact points.
                result = (
                    earned,
                    -total_cost,
                    -actions,
                    self._artifact_points(artifacts, collected),
                )

                if best_result is None or result > best_result:
                    best_result = result
                    best_state = node

            if not self._can_do_normal_action(state, elapsed):
                continue

            # Patrols move after every normal action.
            new_phases = self._next_phases(patrols, phases)
            patrols_after = self._patrol_cells(patrols, new_phases)

            # List every state we can reach with ONE action.
            next_steps = self._next_steps(
                state, position, collected, defeated, artifacts, enemies,
                enemy_ids_at, allowed, patrols_now, patrols_after,
            )

            for next_position, next_collected, next_defeated, action in next_steps:
                next_node = (next_position, next_collected, next_defeated, new_phases)

                if next_node in seen:
                    continue

                seen.add(next_node)
                parents[next_node] = (node, action)
                queue.append((next_node, elapsed + 1))

        if best_state is None:
            raise RuntimeError("No safe completed route was found within the limits.")

        # Go back through the parents, then reverse (same as reconstruct_path).
        route = []
        node = best_state
        while parents[node] is not None:
            previous, action = parents[node]
            route.append(action)
            node = previous

        route.reverse()
        route.append(WorldAction(WorldActionType.EXIT))
        return route

    
    # All one-action choices from a state
    
    def _next_steps(self, state, position, collected, defeated, artifacts,
                    enemies, enemy_ids_at, allowed, patrols_now, patrols_after):
        steps = []   # each item: (position, collected, defeated, action)

        # 1. COLLECT an artifact on our own cell.
        if WorldActionType.COLLECT in allowed and position not in patrols_after:
            for artifact in artifacts:
                if artifact.artifact_id in collected:
                    continue
                if artifact.position == position:
                    action = WorldAction(
                        WorldActionType.COLLECT,
                        target_id=artifact.artifact_id,
                    )
                    steps.append((position, collected | {artifact.artifact_id},
                                  defeated, action))

        # 2. ENGAGE a static enemy on a cell next to us (never a patrol).
        if WorldActionType.ENGAGE in allowed and position not in patrols_after:
            for enemy in enemies:
                if enemy.enemy_id in defeated:
                    continue

                distance = (
                    abs(position.row - enemy.position.row)
                    + abs(position.column - enemy.position.column)
                )
                if distance == 1:
                    action = WorldAction(
                        WorldActionType.ENGAGE,
                        target_id=enemy.enemy_id,
                    )
                    steps.append((position, collected,
                                  defeated | {enemy.enemy_id}, action))

        # 3. MOVE north, south, west, east.
        for row_change, column_change, action_type in MOVES:
            if action_type not in allowed:
                continue

            neighbor = Position(position.row + row_change,
                                position.column + column_change)

            if not state.is_traversable(neighbor):
                continue

            # Not onto a patrol now, and not where a patrol will be next.
            if neighbor in patrols_now or neighbor in patrols_after:
                continue

            # A static enemy that is not defeated blocks the cell.
            blocked = False
            for enemy_id in enemy_ids_at.get(neighbor, []):
                if enemy_id not in defeated:
                    blocked = True
                    break
            if blocked:
                continue

            steps.append((neighbor, collected, defeated, WorldAction(action_type)))

        # 4. WAIT (only when a patrol will not reach us).
        if WorldActionType.WAIT in allowed and position not in patrols_after:
            steps.append((position, collected, defeated, WorldAction.wait()))

        return steps
