"""Centralised non-agentic GPS navigation service (Zeppelin) for PR-City.

Computes flow- and border-compliant routes for ``Vehicle`` and ``Pedestrian``
agents using a Hybrid Congestion + Planned-Load Weighted Dijkstra search with
keep-right bidirectional separation so multi-lane and two-way corridors flow
smoothly without oscillatory detours.
"""

from __future__ import annotations

import heapq
import itertools
from collections import Counter
from typing import Dict, Iterable, List, Optional, Tuple, TYPE_CHECKING

from mesa.discrete_space import Cell, FixedAgent

from utils.logger import logger

if TYPE_CHECKING:
    from agents.vehicle import Vehicle
    from model.model import PRCityModel

DRIVABLE = ("ROAD", "CROSSWALK", "FOOTBRIDGE")
WALKABLE = ("CROSSWALK", "PAVEMENT", "FOOTBRIDGE")
PLANNED_HORIZON = 8


class Zeppelin(FixedAgent):
    """Non-agentic GPS service computing congestion-aware shortest routes."""

    def __init__(self, model: PRCityModel) -> None:
        """Initialise the Zeppelin GPS service centred over the city grid.

        Args:
            model (PRCityModel): Parent simulation model providing the city grid and RNG.
        """
        super().__init__(model)
        self.pos = model.grid.width // 2, model.grid.height // 2
        self._planned_load: Counter[Tuple[int, int]] = Counter()
        self._tie_counter = itertools.count()
        logger.info(f"Zeppelin GPS service initialised at: {self.pos}")

    def refresh_planned_load(
        self,
        vehicles: Iterable[Vehicle],
        horizon: int = PLANNED_HORIZON,
    ) -> None:
        """Rebuilds the short-horizon corridor load map from active vehicles."""
        load: Counter[Tuple[int, int]] = Counter()
        for veh in vehicles:
            if getattr(veh, "arrived", False):
                continue
            for cell in veh.route[:horizon]:
                if cell.cell_type.name != "PARK":
                    load[cell.coordinate] += 1
        self._planned_load = load

    def register_route(self, route: List[Cell], horizon: int = PLANNED_HORIZON) -> None:
        """Incrementally records a newly assigned vehicular route into planned load."""
        for cell in route[:horizon]:
            if cell.cell_type.name != "PARK":
                self._planned_load[cell.coordinate] += 1

    def calculate_path(
        self,
        vehicular: bool,
        origin: Cell,
        destination: Cell,
        blocked_penalties: Optional[Dict[Tuple[int, int], float]] = None,
        register: bool = True,
    ) -> List[Cell]:
        """Computes a minimum-cost path from ``origin`` to ``destination``."""
        if origin is destination:
            return []

        path = self._dijkstra(
            vehicular=vehicular,
            origin=origin,
            destination=destination,
            blocked_penalties=blocked_penalties,
            strict_flows=True,
        )
        if not path:
            path = self._dijkstra(
                vehicular=vehicular,
                origin=origin,
                destination=destination,
                blocked_penalties=blocked_penalties,
                strict_flows=False,
            )

        if vehicular and register and path:
            self.register_route(path)
        return path

    def _dijkstra(
        self,
        vehicular: bool,
        origin: Cell,
        destination: Cell,
        blocked_penalties: Optional[Dict[Tuple[int, int], float]],
        strict_flows: bool,
    ) -> List[Cell]:
        """Run congestion- and turn-aware Dijkstra search from ``origin`` to ``destination``.

        Args:
            vehicular (bool): ``True`` for road/vehicle routing; ``False`` for walkable pedestrian routing.
            origin (Cell): Starting grid cell.
            destination (Cell): Goal grid cell.
            blocked_penalties (Optional[Dict[Tuple[int, int], float]]): Extra per-coordinate traversal penalties.
            strict_flows (bool): Whether to strictly enforce directed road/footbridge flow constraints.

        Returns:
            List[Cell]: Ordered sequence of cells after ``origin`` ending at ``destination``,
            or an empty list if unreachable.
        """
        rng = self.model.random
        penalties = blocked_penalties or {}

        dist: Dict[Cell, float] = {origin: 0.0}
        parent: Dict[Cell, Cell] = {}
        heading_at: Dict[Cell, Tuple[int, int]] = {}
        heap: List[Tuple[float, int, Cell]] = [(0.0, next(self._tie_counter), origin)]

        while heap:
            cost_u, _, current = heapq.heappop(heap)
            if current is destination:
                return self._reconstruct(parent, origin, destination)

            if cost_u > dist.get(current, float("inf")):
                continue

            prev_vec = heading_at.get(current)
            for neighbour in self._neighbours(
                vehicular=vehicular,
                cell=current,
                destination=destination,
                strict_flows=strict_flows,
            ):
                step_vec = (
                    neighbour.coordinate[0] - current.coordinate[0],
                    neighbour.coordinate[1] - current.coordinate[1],
                )
                turn_penalty = 0.14 if (prev_vec is not None and step_vec != prev_vec) else 0.0
                step_cost = turn_penalty + self._edge_cost(
                    vehicular=vehicular,
                    target=neighbour,
                    destination=destination,
                    step_vec=step_vec,
                    penalties=penalties,
                    jitter=rng.uniform(0.0, 0.03),
                )
                new_cost = cost_u + step_cost
                if new_cost < dist.get(neighbour, float("inf")):
                    dist[neighbour] = new_cost
                    parent[neighbour] = current
                    heading_at[neighbour] = step_vec
                    heapq.heappush(heap, (new_cost, next(self._tie_counter), neighbour))

        return []

    @staticmethod
    def _reconstruct(parent: Dict[Cell, Cell], origin: Cell, destination: Cell) -> List[Cell]:
        """Reconstruct the forward path from ``origin`` (exclusive) to ``destination`` (inclusive).

        Args:
            parent (Dict[Cell, Cell]): Back-pointer map produced by Dijkstra search.
            origin (Cell): Starting cell of the search.
            destination (Cell): Reached goal cell.

        Returns:
            List[Cell]: Ordered list of cells from the first step after ``origin`` to ``destination``.
        """
        path: List[Cell] = []
        node = destination
        while node is not origin:
            path.append(node)
            node = parent[node]
        path.reverse()
        return path

    def _edge_cost(
        self,
        vehicular: bool,
        target: Cell,
        destination: Cell,
        step_vec: Tuple[int, int],
        penalties: Dict[Tuple[int, int], float],
        jitter: float,
    ) -> float:
        """Compute the traversal cost of entering ``target`` given live traffic and planned load.

        Args:
            vehicular (bool): ``True`` when costing a vehicular move; ``False`` for a pedestrian move.
            target (Cell): Candidate next cell.
            destination (Cell): Final goal cell.
            step_vec (Tuple[int, int]): ``(dx, dz)`` step vector into ``target``.
            penalties (Dict[Tuple[int, int], float]): Additional coordinate-keyed detour penalties.
            jitter (float): Small random tie-breaking noise to distribute traffic across equal lanes.

        Returns:
            float: Positive edge cost for moving into ``target``.
        """
        if target is destination or target.cell_type.name == "PARK":
            return 1.0

        cost = 1.0 + jitter
        coord = target.coordinate
        if coord in penalties:
            cost += penalties[coord]

        if vehicular:
            from agents.pedestrian import Pedestrian
            from agents.vehicle import Vehicle
            from model.map.cells import Crosswalk, Road, Side

            veh_count = 0
            stalled = False
            ped_on_crosswalk = False

            for agent in target.agents:
                if isinstance(agent, Vehicle) and not getattr(agent, "arrived", False):
                    veh_count += 1
                    if getattr(agent, "wait_ticks", 0) >= 3:
                        stalled = True
                elif isinstance(agent, Pedestrian) and target.cell_type.name == "CROSSWALK":
                    ped_on_crosswalk = True

            cost += 2.5 * veh_count
            if stalled:
                cost += 2.0
            cost += min(2.5, 0.35 * self._planned_load.get(coord, 0))
            if ped_on_crosswalk:
                cost += 1.5

            flows = (
                target.flow
                if isinstance(target, Road)
                else (target.vehicular_flows if isinstance(target, Crosswalk) else set())
            )
            if flows:
                bi_x = {Side.X_POSITIVE, Side.X_NEGATIVE}.issubset(flows)
                bi_z = {Side.Z_POSITIVE, Side.Z_NEGATIVE}.issubset(flows)

                if bi_x and step_vec[0] != 0:
                    if step_vec == (1, 0):
                        if Side.Z_POSITIVE in target.borders and Side.Z_NEGATIVE not in target.borders:
                            cost += 0.65
                    elif step_vec == (-1, 0):
                        if Side.Z_NEGATIVE in target.borders and Side.Z_POSITIVE not in target.borders:
                            cost += 0.65
                    if {Side.Z_POSITIVE, Side.Z_NEGATIVE}.issubset(target.borders):
                        cost += 0.8

                if bi_z and step_vec[1] != 0:
                    if step_vec == (0, 1):
                        if Side.X_NEGATIVE in target.borders and Side.X_POSITIVE not in target.borders:
                            cost += 0.65
                    elif step_vec == (0, -1):
                        if Side.X_POSITIVE in target.borders and Side.X_NEGATIVE not in target.borders:
                            cost += 0.65
                    if {Side.X_POSITIVE, Side.X_NEGATIVE}.issubset(target.borders):
                        cost += 0.8
        else:
            peds = getattr(target, "pedestrians", None)
            if peds:
                cost += 0.15 * len(peds)

        return cost

    @staticmethod
    def _neighbours(
        vehicular: bool,
        cell: Cell,
        destination: Cell,
        strict_flows: bool = True,
    ) -> List[Cell]:
        """Returns orthogonal neighbours reachable under flow and border rules."""
        from model.map.cells import Crosswalk, Footbridge, Park, Pavement, Road, Side

        directions = {
            (1, 0): Side.X_POSITIVE,
            (-1, 0): Side.X_NEGATIVE,
            (0, 1): Side.Z_POSITIVE,
            (0, -1): Side.Z_NEGATIVE,
        }
        opposite = {
            Side.X_POSITIVE: Side.X_NEGATIVE,
            Side.X_NEGATIVE: Side.X_POSITIVE,
            Side.Z_POSITIVE: Side.Z_NEGATIVE,
            Side.Z_NEGATIVE: Side.Z_POSITIVE,
        }

        allowed_types = DRIVABLE if vehicular else WALKABLE
        result: List[Cell] = []

        for neighbour in cell.neighborhood:
            dx = neighbour.coordinate[0] - cell.coordinate[0]
            dz = neighbour.coordinate[1] - cell.coordinate[1]
            step = directions.get((dx, dz))
            if step is None:
                continue

            if neighbour.cell_type.name not in allowed_types and neighbour is not destination:
                continue

            opp = opposite[step]

            if vehicular and strict_flows:
                if isinstance(cell, Park) and step in cell.borders:
                    continue
                if neighbour is destination and isinstance(neighbour, Park) and opp in neighbour.borders:
                    continue

            if vehicular:
                if strict_flows and not isinstance(cell, Park) and neighbour is not destination:
                    if step in cell.borders or opp in neighbour.borders:
                        continue

                if strict_flows and neighbour is not destination:
                    if isinstance(cell, Road) and cell.flow and step not in cell.flow:
                        continue
                    if isinstance(cell, (Crosswalk, Footbridge)) and cell.vehicular_flows:
                        if step not in cell.vehicular_flows:
                            continue
                    if isinstance(neighbour, Road) and neighbour.flow == {opp}:
                        continue
                    if isinstance(neighbour, (Crosswalk, Footbridge)) and neighbour.vehicular_flows == {opp}:
                        continue
            else:
                if strict_flows and neighbour is not destination:
                    if isinstance(cell, Pavement) and isinstance(neighbour, Footbridge):
                        if cell.flow and step not in cell.flow and not cell.has_footbridge_edge:
                            continue
                    elif isinstance(cell, Pavement) and cell.flow and step not in cell.flow:
                        continue
                    elif isinstance(cell, (Crosswalk, Footbridge)) and cell.pedestrian_flows:
                        if step not in cell.pedestrian_flows:
                            continue

            result.append(neighbour)

        return result
