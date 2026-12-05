"""Pedestrian agent definition for the PR-City Mesa multi-agent simulation."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple, TYPE_CHECKING

from mesa.discrete_space import Cell, CellAgent

if TYPE_CHECKING:
    from agents.traffic_light import PTL
    from model.map.cells import Park, Side
    from model.model import PRCityModel

WALKABLE = ("PAVEMENT", "CROSSWALK", "FOOTBRIDGE")
LIGHT_RANGE = 5
WALK_CADENCE_TICKS = 1
PATIENCE_MIN = 10
PATIENCE_MAX = 15
PATIENCE_CANDIDATES = 4


def _same_axis(a: Optional[Side], b: Optional[Side]) -> bool:
    """Returns True if ``a`` and ``b`` lie on the same X or Z movement axis."""
    if a is None or b is None:
        return False
    from model.map.cells import Side

    x_axis = {Side.X_POSITIVE, Side.X_NEGATIVE}
    z_axis = {Side.Z_POSITIVE, Side.Z_NEGATIVE}
    return (a in x_axis and b in x_axis) or (a in z_axis and b in z_axis)


class Pedestrian(CellAgent):
    """Mobile pedestrian agent following a weighted Zeppelin route over walkable cells.

    Evaluates its bottom-to-top decision table every tick (Rows 1 -> 6 in AGENTS.md):
    - Walks 1 step every 4 ticks (``__walk_countdown = 3``), keeping countdown at 0
      while waiting so green-light openings are taken without artificial lag.
    - Detects ``PTL`` signals aligned with its crossing axis (X or Z regardless of
      polarity) and broadcasts ETAs across shared ``PTL`` indices.
    - **Commit-to-Clear Crosswalk**: Never freezes mid-crosswalk when a ``PTL`` turns
      ``RED``; ``RED`` ``PTL``s only hold pedestrians on the curb *before* stepping
      onto a ``Crosswalk``.
    """

    direction: Side
    __destination: Park
    __walk_countdown: int
    __patience_capacity: int
    __current_patience: int

    def __init__(
        self,
        model: PRCityModel,
        cell: Cell,
        direction: Side,
        destination: Park,
        patience: Optional[int] = None,
    ) -> None:
        """Initialise a Pedestrian agent and compute its initial walkable route.

        Args:
            model (PRCityModel): Parent simulation model.
            cell (Cell): Starting grid cell for the pedestrian.
            direction (Side): Initial cardinal facing direction.
            destination (Park): Target ``Park`` cell the pedestrian aims to reach.
            patience (Optional[int]): Optional patience budget in waiting ticks; when
                ``None``, sampled uniformly from ``[PATIENCE_MIN, PATIENCE_MAX]``.
        """
        super().__init__(model)
        self.pos = cell.coordinate
        self.cell = cell
        self.direction = direction
        self.__destination = destination
        self.__patience_capacity = (
            max(1, patience)
            if patience is not None
            else self.random.randint(PATIENCE_MIN, PATIENCE_MAX)
        )
        self.__current_patience = self.__patience_capacity
        self.current_light: Optional[PTL] = None
        self._guarded_crosswalk_entry: Optional[Cell] = None
        self.wait: bool = False
        self.wait_ticks: int = 0
        self.route: List[Cell] = self.ask_for_directions()
        self.arrived: bool = not self.route
        self.__walk_countdown = WALK_CADENCE_TICKS

    def ask_for_directions(
        self,
        blocked_penalties: Optional[Dict[Tuple[int, int], float]] = None,
    ) -> List[Cell]:
        """Queries the model's Zeppelin GPS service for an optimal walkable route."""
        return self.model.zeppelin.calculate_path(
            vehicular=False,
            origin=self.cell,
            destination=self.__destination,
            blocked_penalties=blocked_penalties,
            register=False,
        )

    @property
    def destination(self) -> Park:
        """Park: Destination the pedestrian is walking toward."""
        return self.__destination

    @property
    def patience(self) -> int:
        """int: Remaining patience ticks before choosing an alternative Park destination."""
        return self.__current_patience

    @property
    def patience_capacity(self) -> int:
        """int: Initial randomised patience budget for this pedestrian."""
        return self.__patience_capacity

    def _mark_arrived(self) -> None:
        """Mark the pedestrian as arrived once and decrement the model's active counter."""
        if not self.arrived:
            self.arrived = True
            self.model.decrease_n_pedestrians_not_arrived()

    def step(self) -> None:
        """Executes the Pedestrian bottom-to-top decision table (Rows 1 -> 6)."""
        if self.arrived or not self.route:
            self._mark_arrived()
            self.stand(increment_wait=False)
            return

        if self.__walk_countdown > 0:
            self.__walk_countdown -= 1
            return

        next_step = self.route[0]
        next_side = self._side_between(self.cell, next_step)
        if next_side is not None:
            self.turn(next_side)

        if self._crowd_blocks():
            self.stand(increment_wait=True)
            return

        on_crosswalk = self.cell.cell_type.name == "CROSSWALK"

        if on_crosswalk:
            if self.detectarVehiculo():
                self.stand(increment_wait=True)
                return
            self.walk()
            return

        if next_step.cell_type.name == "CROSSWALK":
            if self.detectarVehiculo() or self._light_blocks():
                self.stand(increment_wait=True)
                return

        self.walk()

    def turn(self, side: Side) -> None:
        """Aligns the pedestrian's heading with ``side``."""
        self.direction = side

    def walk(self) -> None:
        """Advances the pedestrian one step along ``self.route``."""
        if not self.route:
            self._mark_arrived()
            return

        self.wait = False
        self.wait_ticks = 0
        self.__current_patience = self.__patience_capacity

        next_step = self.route.pop(0)
        self.cell = next_step
        self.pos = next_step.coordinate
        self.__walk_countdown = WALK_CADENCE_TICKS

        if not self.route:
            self._mark_arrived()

    def stand(self, increment_wait: bool = True) -> None:
        """Keeps the pedestrian stationary on its current cell; consumes patience when waiting."""
        self.wait = True
        if increment_wait:
            self.wait_ticks += 1
            self._consume_patience()

    def _consume_patience(self) -> bool:
        """Decrements patience on any waiting tick and switches Park destination when exhausted."""
        if self.arrived or not self.route:
            return False

        self.__current_patience -= 1
        if self.__current_patience > 0:
            return False

        return self._change_destination_on_desperation()

    def _change_destination_on_desperation(self) -> bool:
        """Open-minded goal switch: selects a random alternative Park and queries Zeppelin."""
        candidates = [
            park
            for park in self.model.parks
            if park is not self.__destination and park is not self.cell
        ]
        if not candidates:
            self.__current_patience = self.__patience_capacity
            return False

        blocked_cell = self.route[0] if self.route else None
        penalties: Dict[Tuple[int, int], float] = {}
        if blocked_cell is not None:
            penalties[blocked_cell.coordinate] = 35.0

        sampled: List[Park] = []
        pool = list(candidates)
        for _ in range(min(PATIENCE_CANDIDATES, len(pool))):
            pick = self.random.choice(pool)
            sampled.append(pick)
            pool.remove(pick)

        best_park: Optional[Park] = None
        best_route: List[Cell] = []
        best_diverts = False

        for candidate_park in sampled:
            new_route = self.model.zeppelin.calculate_path(
                vehicular=False,
                origin=self.cell,
                destination=candidate_park,
                blocked_penalties=penalties,
                register=False,
            )
            if not new_route:
                continue
            diverts = blocked_cell is None or new_route[0] is not blocked_cell
            if (
                best_park is None
                or (diverts and not best_diverts)
                or (diverts == best_diverts and len(new_route) < len(best_route))
            ):
                best_park = candidate_park
                best_route = new_route
                best_diverts = diverts

        self.__current_patience = self.__patience_capacity
        if best_park is None or not best_route:
            return False

        self.__destination = best_park
        self.route = best_route
        self.wait_ticks = 0

        first = best_route[0]
        next_side = self._side_between(self.cell, first)
        if next_side is not None:
            self.turn(next_side)

        if not self._crowd_blocks() and not self.detectarVehiculo():
            entering_cw = self.cell.cell_type.name != "CROSSWALK" and first.cell_type.name == "CROSSWALK"
            if not entering_cw:
                self.walk()
                return True
            ptl = self._find_axis_ptl(self.cell, first, next_side)
            if ptl is None or ptl.light.name != "RED":
                self.walk()
                return True

        return False

    def mandarETA(self) -> None:
        """Scans ahead for the nearest axis-aligned PTL guarding a crosswalk entry."""
        self.current_light = None
        self._guarded_crosswalk_entry = None

        if self.arrived or not self.route:
            return

        if self.cell.cell_type.name == "CROSSWALK":
            return

        prev_cell = self.cell
        for pasos, step_cell in enumerate(self.route[:LIGHT_RANGE], start=1):
            if prev_cell.cell_type.name != "CROSSWALK" and step_cell.cell_type.name == "CROSSWALK":
                cross_dir = self._side_between(prev_cell, step_cell)
                ptl = self._find_axis_ptl(prev_cell, step_cell, cross_dir)
                if ptl is not None:
                    self.current_light = ptl
                    self._guarded_crosswalk_entry = step_cell
                    eta_metric = (pasos - 1) * (WALK_CADENCE_TICKS + 1) + self.__walk_countdown + 1
                    for peer_ptl in self.model.ptls_by_index.get(ptl.index, (ptl,)):
                        peer_ptl.receiveETA(eta_metric)
                    return
            prev_cell = step_cell

    def _find_axis_ptl(
        self,
        curb_cell: Cell,
        crosswalk_cell: Cell,
        cross_dir: Optional[Side],
    ) -> Optional[PTL]:
        """Finds a PTL on ``curb_cell`` or orthogonal curb neighbours matching ``cross_dir``'s axis."""
        from agents.traffic_light import PTL

        for agent in curb_cell.agents:
            if isinstance(agent, PTL) and _same_axis(cross_dir, agent.direction):
                return agent

        for nb in crosswalk_cell.neighborhood:
            step = self._side_between(crosswalk_cell, nb)
            if step is None or not _same_axis(cross_dir, step):
                continue
            for agent in nb.agents:
                if isinstance(agent, PTL) and _same_axis(cross_dir, agent.direction):
                    return agent

        return None

    def _light_blocks(self) -> bool:
        """Returns True iff waiting on a non-crosswalk cell before a RED-guarded crosswalk."""
        if self.cell.cell_type.name == "CROSSWALK" or not self.route:
            return False

        light = self.current_light
        if light is None:
            return False

        next_step = self.route[0]
        if next_step is self._guarded_crosswalk_entry and light.light.name == "RED":
            return True
        return False

    def _crowd_blocks(self) -> bool:
        """Returns True if ``route[0]`` has reached its ``max_pedestrians`` limit."""
        return bool(self.route) and getattr(self.route[0], "is_crowded", False)

    def detectarVehiculo(self) -> bool:
        """Returns True if ``route[0]`` is a Crosswalk currently occupied by an active Vehicle."""
        from agents.vehicle import Vehicle

        if not self.route:
            self._mark_arrived()
            return False

        next_step = self.route[0]
        if next_step.cell_type.name != "CROSSWALK":
            return False

        return any(
            isinstance(agent, Vehicle)
            and not getattr(agent, "arrived", False)
            and getattr(agent.cell, "cell_type", None) is not None
            and agent.cell.cell_type.name != "PARK"
            for agent in next_step.agents
        )

    @staticmethod
    def _side_between(origin: Cell, target: Cell) -> Optional[Side]:
        """Returns the cardinal ``Side`` from ``origin`` to an orthogonal ``target`` cell."""
        from model.map.cells import Side

        sides = {
            (1, 0): Side.X_POSITIVE,
            (-1, 0): Side.X_NEGATIVE,
            (0, 1): Side.Z_POSITIVE,
            (0, -1): Side.Z_NEGATIVE,
        }
        dx = target.coordinate[0] - origin.coordinate[0]
        dz = target.coordinate[1] - origin.coordinate[1]
        return sides.get((dx, dz))
