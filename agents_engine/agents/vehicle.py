"""Vehicle agent definition for the PR-City Mesa multi-agent simulation.
Casita estuvo aqui"""

from __future__ import annotations

from collections import deque
from typing import Deque, Dict, List, Optional, Tuple, TYPE_CHECKING

from mesa.discrete_space import Cell, CellAgent

from utils.logger import logger

if TYPE_CHECKING:
    from agents.traffic_light import VTL
    from model.map.cells import Park, Side
    from model.model import PRCityModel

LIGHT_RANGE = 5
MAX_LANE_DETOUR = 2
LANE_COOLDOWN_TICKS = 4
STUCK_DETOUR_TICKS = 14
TABU_MEMORY_SIZE = 10
PATIENCE_MIN = 15
PATIENCE_MAX = 25
PATIENCE_CANDIDATES = 4

def _opposite_side(side: Side) -> Side:
    """Return the cardinal ``Side`` directly opposite to ``side``.

    Args:
        side (Side): Input cardinal direction.

    Returns:
        Side: Opposite cardinal direction on the same axis.
    """
    from model.map.cells import Side

    return {
        Side.X_POSITIVE: Side.X_NEGATIVE,
        Side.X_NEGATIVE: Side.X_POSITIVE,
        Side.Z_POSITIVE: Side.Z_NEGATIVE,
        Side.Z_NEGATIVE: Side.Z_POSITIVE,
    }[side]


def _perpendicular_sides(side: Side) -> List[Side]:
    """Return the two cardinal ``Side`` directions perpendicular to ``side``.

    Args:
        side (Side): Input cardinal direction.

    Returns:
        List[Side]: Both lateral directions orthogonal to ``side``.
    """
    from model.map.cells import Side

    if side in (Side.Z_POSITIVE, Side.Z_NEGATIVE):
        return [Side.X_NEGATIVE, Side.X_POSITIVE]
    return [Side.Z_NEGATIVE, Side.Z_POSITIVE]


class Vehicle(CellAgent):
    """Autonomous vehicular agent supporting anti-oscillation lane changes and contra-flow swaps.

    Evaluates the bottom-to-top decision table specified in ``AGENTS.md`` (Rows 1 -> 8):
    - Spawns directly on its origin ``Park`` cell (allowing multiple vehicles to share any
      ``Park`` cell simultaneously without blocking traffic or waiting for ``Park`` pedestrians).
    - Obeys ``RED`` ``VTL`` signals facing its travel direction (ignoring the back of two-way
      intersection signals when exiting an intersection).
    - Yields unconditionally to pedestrians on ``Crosswalk`` cells (never inside ``Park`` cells)
      and avoids stopping on ``Crosswalk`` cells when downstream same-direction traffic is stalled.
    - Uses **Contract-Net Protocol #3** to execute synchronized two-way contra-flow cell swaps.
    - Executes **Forward-Gain Tactical Lane Changes** guarded by tabu memory (``_recent_cells``)
      so vehicles balance across multi-lane roads without lateral ping-pong oscillation.
    """

    __capacity: int
    __destination: Park
    __patience_capacity: int
    __current_patience: int
    direction: Side
    expected: int

    def __init__(
        self,
        model: PRCityModel,
        cell: Cell,
        direction: Side,
        destination: Park,
        capacity: int = 4,
        patience: Optional[int] = None,
    ) -> None:
        """Initialise a Vehicle agent, register it on its starting Park if applicable, and plan its route.

        Args:
            model (PRCityModel): Parent simulation model.
            cell (Cell): Starting grid cell (typically a ``Park`` cell).
            direction (Side): Initial cardinal heading.
            destination (Park): Target ``Park`` cell the vehicle aims to reach.
            capacity (int): Passenger capacity of the vehicle.
            patience (Optional[int]): Optional patience budget in waiting ticks; when
                ``None``, sampled uniformly from ``[PATIENCE_MIN, PATIENCE_MAX]``.
        """
        from model.map.cells import Park as ParkCell

        super().__init__(model)
        self.pos = cell.coordinate
        self.__capacity = capacity
        self.__destination = destination
        self.__patience_capacity = (
            max(1, patience)
            if patience is not None
            else self.random.randint(PATIENCE_MIN, PATIENCE_MAX)
        )
        self.__current_patience = self.__patience_capacity
        self.cell = cell
        self.direction = direction
        self.arrived: bool = False
        self.current_light: Optional[VTL] = None
        self.wait: bool = False
        self.wait_ticks: int = 0
        self.stuck_ticks: int = 0
        self.lane_change_cooldown: int = 0
        self._moved_this_tick: bool = False
        self._contraflow_partner: Optional[Vehicle] = None
        self._recent_cells: Deque[Tuple[int, int]] = deque(maxlen=TABU_MEMORY_SIZE)

        if isinstance(cell, ParkCell):
            cell.add(self)

        self.route: List[Cell] = self.ask_for_directions()
        if not self.route:
            self._complete_arrival()

    @property
    def capacity(self) -> int:
        """int: Maximum passenger capacity of the vehicle."""
        return self.__capacity

    @property
    def destination(self) -> Park:
        """Park: Destination parking lot for this vehicle."""
        return self.__destination

    @property
    def patience(self) -> int:
        """int: Remaining patience ticks before adopting an alternative Park destination."""
        return self.__current_patience

    @property
    def patience_capacity(self) -> int:
        """int: Initial randomised patience budget for this vehicle."""
        return self.__patience_capacity

    def reset_tick_state(self) -> None:
        """Resets per-tick movement guards prior to executing the vehicle step pass."""
        self._moved_this_tick = False
        self._contraflow_partner = None

    def ask_for_directions(
        self,
        origin: Optional[Cell] = None,
        blocked_penalties: Optional[Dict[Tuple[int, int], float]] = None,
        register: bool = True,
    ) -> List[Cell]:
        """Queries the model's Zeppelin GPS service for a congestion-aware route."""
        start = origin if origin is not None else self.cell
        return self.model.zeppelin.calculate_path(
            vehicular=True,
            origin=start,
            destination=self.__destination,
            blocked_penalties=blocked_penalties,
            register=register,
        )

    def _vtl_faces_step(self, vtl: VTL, step_dir: Optional[Side]) -> bool:
        """Returns True iff ``vtl`` (or its shared-index group) faces oncoming ``step_dir``."""
        if step_dir is None:
            return False
        peers = self.model.vtls_by_index.get(vtl.index, (vtl,))
        return any(step_dir == _opposite_side(peer.direction) for peer in peers)

    def mandarETA(self) -> None:
        """Scans up to ``LIGHT_RANGE`` cells ahead and broadcasts ETA to facing VTL indices."""
        from agents.traffic_light import VTL

        self.current_light = None
        if self.arrived or not self.route:
            return

        on_origin_park = self.cell.cell_type.name == "PARK"
        prev_cell = self.cell
        for pasos, step_cell in enumerate(self.route[:LIGHT_RANGE], start=1):
            step_dir = self._side_between(prev_cell, step_cell) or self.direction
            for agent in step_cell.agents:
                if isinstance(agent, VTL) and self._vtl_faces_step(agent, step_dir):
                    self.current_light = agent
                    if not on_origin_park or pasos == 1:
                        for peer_vtl in self.model.vtls_by_index.get(agent.index, (agent,)):
                            peer_vtl.receiveETA(pasos)
                    return
            prev_cell = step_cell

    def avanzar(self) -> None:
        """Executes the Vehicle bottom-to-top decision table (Rows 1 -> 8 in AGENTS.md)."""
        if self._moved_this_tick:
            return

        if self.lane_change_cooldown > 0:
            self.lane_change_cooldown -= 1

        if self.arrived:
            self.wait = False
            return

        if not self.route:
            self._complete_arrival()
            return

        next_step = self.route[0]
        step_dir = self._side_between(self.cell, next_step)
        if step_dir is not None:
            self.direction = step_dir

        if next_step is self.__destination or next_step.cell_type.name == "PARK":
            self._step_onto(next_step)
            return

        self.frenar()
        if self.wait:
            self.wait_ticks += 1
            self.stuck_ticks = 0
            if self._consume_patience():
                return
            return

        if next_step.cell_type.name == "CROSSWALK":
            if self.detectarPeaton(next_step):
                self.wait = True
                self.wait_ticks += 1
                self.stuck_ticks = 0
                if self._consume_patience():
                    return
                return
            if self._crosswalk_exit_blocked():
                if self._try_lane_change():
                    return
                self._update_stuck_ticks()
                if self._consume_patience():
                    return
                self.wait = True
                self.wait_ticks += 1
                return

        occupants = self._active_vehicles_on(next_step)
        if occupants:
            if self._negotiate_contraflow_pass(next_step, occupants):
                return

            if self._try_lane_change():
                return

            self._update_stuck_ticks()
            if self.stuck_ticks >= STUCK_DETOUR_TICKS and self._try_stuck_detour():
                return

            if self._consume_patience():
                return

            self.wait = True
            self.wait_ticks += 1
            return

        self._step_onto(next_step)

    def _step_onto(self, next_step: Cell) -> None:
        """Moves the vehicle onto ``next_step`` and updates route, tabu memory, and arrival."""
        from model.map.cells import Park as ParkCell

        prev_cell = self.cell
        step_dir = self._side_between(prev_cell, next_step)

        try:
            if isinstance(prev_cell, ParkCell) and next_step is not prev_cell:
                prev_cell.remove(self)
            elif prev_cell is not None and prev_cell.cell_type.name != "PARK":
                self._recent_cells.append(prev_cell.coordinate)

            self.cell = next_step
        except Exception as exc:
            logger.error(f"Vehicle {self.unique_id} failed moving to {next_step}: {exc}")
            self.wait = True
            self.wait_ticks += 1
            return

        if step_dir is not None:
            self.direction = step_dir
        self.pos = next_step.coordinate
        if self.route and self.route[0] is next_step:
            self.route.pop(0)

        self.wait = False
        self.wait_ticks = 0
        self.stuck_ticks = 0
        self.__current_patience = self.__patience_capacity
        self._moved_this_tick = True

        if not self.route or next_step is self.__destination:
            self._complete_arrival()

    def _complete_arrival(self) -> None:
        """Marks the vehicle as arrived inside its destination Park."""
        self.route.clear()
        self.arrived = True
        self.model.decrease_n_vehicles_not_arrived()
        self.wait = False
        self.wait_ticks = 0
        self.stuck_ticks = 0
        self.__current_patience = self.__patience_capacity
        self.__destination.add(self)

    def _is_red_vtl_on(self, target_cell: Cell, heading: Optional[Side] = None) -> bool:
        """Returns True iff ``target_cell`` hosts a RED VTL facing ``heading``."""
        from agents.traffic_light import VTL

        move_dir = heading or self._side_between(self.cell, target_cell) or self.direction
        for agent in target_cell.agents:
            if (
                isinstance(agent, VTL)
                and agent.light.name == "RED"
                and self._vtl_faces_step(agent, move_dir)
            ):
                return True
        return False

    def frenar(self) -> None:
        """Sets ``self.wait = True`` iff ``route[0]`` hosts a facing ``RED`` VTL."""
        self.wait = False
        if not self.route:
            return

        next_step = self.route[0]
        step_dir = self._side_between(self.cell, next_step) or self.direction
        light = self.current_light
        if (
            light is not None
            and light.cell is next_step
            and light.light.name == "RED"
            and self._vtl_faces_step(light, step_dir)
        ):
            self.wait = True
            return

        if self._is_red_vtl_on(next_step, heading=step_dir):
            self.wait = True

    def can_advance_if_clear(self) -> bool:
        """Returns True if this vehicle could legally enter ``route[0]`` once vacated."""
        if self.arrived or self._moved_this_tick or not self.route:
            return False
        next_step = self.route[0]
        if next_step.cell_type.name == "PARK":
            return True
        step_dir = self._side_between(self.cell, next_step) or self.direction
        if self._is_red_vtl_on(next_step, heading=step_dir):
            return False
        if self.detectarPeaton(next_step):
            return False
        return True

    def _queued_for_signal_or_pedestrian(self) -> bool:
        """Returns True if a facing RED VTL or Crosswalk Pedestrian holds the queue ahead."""
        prev_cell = self.cell
        for step_cell in self.route[:6]:
            step_dir = self._side_between(prev_cell, step_cell) or self.direction
            if self._is_red_vtl_on(step_cell, heading=step_dir) or self.detectarPeaton(step_cell):
                return True
            prev_cell = step_cell
        return False

    def _update_stuck_ticks(self) -> None:
        """Increments ``stuck_ticks`` only when NOT queued behind a RED signal or pedestrian."""
        if self.cell.cell_type.name == "PARK" or self._queued_for_signal_or_pedestrian():
            self.stuck_ticks = 0
            return

        self.stuck_ticks += 1

    def _consume_patience(self) -> bool:
        """Decrements patience on any non-Park wait (vehicles, RED VTLs, or pedestrians)."""
        if self.cell.cell_type.name == "PARK":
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
            if park is not self.__destination
            and park is not self.cell
            and self.model._park_exit(park)
        ]
        if not candidates:
            self.__current_patience = self.__patience_capacity
            return False

        blocked_cell = self.route[0] if self.route else None
        penalties: Dict[Tuple[int, int], float] = {c: 40.0 for c in self._recent_cells}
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
                vehicular=True,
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

        self.__destination.expected = max(0, self.__destination.expected - 1)
        self.__destination = best_park
        self.__destination.expected += 1

        self.route = best_route
        self.model.zeppelin.register_route(best_route)
        self.stuck_ticks = 0

        first = best_route[0]
        step_dir = self._side_between(self.cell, first) or self.direction
        if first is self.__destination or first.cell_type.name == "PARK":
            self._step_onto(first)
            return True
        if (
            not self._is_red_vtl_on(first, heading=step_dir)
            and not self.detectarPeaton(first)
            and not self._active_vehicles_on(first)
        ):
            self._step_onto(first)
            return True

        return False

    def _crosswalk_exit_blocked(self) -> bool:
        """Prevents stopping on a Crosswalk strip if same-direction exit traffic is stalled."""
        idx = 1
        while idx < len(self.route) and self.route[idx].cell_type.name == "CROSSWALK":
            if self.detectarPeaton(self.route[idx]):
                return True
            idx += 1

        if idx >= len(self.route):
            return False

        last_crosswalk = self.route[idx - 1]
        exit_cell = self.route[idx]
        if exit_cell is self.__destination or exit_cell.cell_type.name == "PARK":
            return False

        for veh in self._active_vehicles_on(exit_cell):
            if veh.route and veh.route[0] is last_crosswalk:
                continue
            if veh.wait or veh.wait_ticks >= 2:
                return True
        return False

    def _negotiate_contraflow_pass(self, next_step: Cell, occupants: List[Vehicle]) -> bool:
        """Initiates a Contract-Net CFP to swap cells with an oncoming vehicle."""
        if self._moved_this_tick or len(occupants) != 1:
            return False

        if self.cell.cell_type.name != "PARK" and self._active_vehicles_on(self.cell):
            return False

        step_dir = self._side_between(self.cell, next_step)
        if step_dir is None:
            return False

        other = occupants[0]
        proposal = other.receive_contraflow_cfp(
            initiator=self,
            initiator_cell=self.cell,
            target_cell=next_step,
            initiator_dir=step_dir,
        )
        if not proposal.get("accepted", False):
            return False

        origin_cell = self.cell
        self._contraflow_partner = other
        other._contraflow_partner = self
        self._step_onto(next_step)
        other._step_onto(origin_cell)
        return True

    def receive_contraflow_cfp(
        self,
        initiator: Vehicle,
        initiator_cell: Cell,
        target_cell: Cell,
        initiator_dir: Side,
    ) -> dict:
        """Evaluates an oncoming vehicle's CFP for a synchronized contra-flow cell swap."""
        if self.arrived or self._moved_this_tick or not self.route:
            return {"accepted": False, "agent": self}

        if self.cell is not target_cell or self.route[0] is not initiator_cell:
            return {"accepted": False, "agent": self}

        my_dir = self._side_between(self.cell, initiator_cell) or _opposite_side(initiator_dir)
        if initiator_cell.cell_type.name != "PARK":
            if self._is_red_vtl_on(initiator_cell, heading=my_dir):
                return {"accepted": False, "agent": self}
            if self.detectarPeaton(initiator_cell):
                return {"accepted": False, "agent": self}

        return {"accepted": True, "agent": self}

    def _try_lane_change(self) -> bool:
        """Switches laterally into an open parallel Road lane only when gaining forward progress."""
        from model.map.cells import Road

        if (
            self.lane_change_cooldown > 0
            or not isinstance(self.cell, Road)
            or not self.route
        ):
            return False

        fwd = self._side_between(self.cell, self.route[0])
        if fwd is None:
            return False

        candidate_sides = _perpendicular_sides(fwd)
        self.model.random.shuffle(candidate_sides)

        for lat_side in candidate_sides:
            if self.cell.flow and lat_side not in self.cell.flow:
                continue

            lat_cell = self._neighbour_on_side(self.cell, lat_side)
            if lat_cell is None or not isinstance(lat_cell, Road):
                continue

            opp_lat = _opposite_side(lat_side)
            if lat_side in self.cell.borders or opp_lat in lat_cell.borders:
                continue

            if fwd not in lat_cell.flow:
                continue

            if lat_cell.coordinate in self._recent_cells:
                continue

            if self._active_vehicles_on(lat_cell):
                continue

            lat_fwd = self._neighbour_on_side(lat_cell, fwd)
            if lat_fwd is None:
                continue
            if fwd in lat_cell.borders or _opposite_side(fwd) in lat_fwd.borders:
                continue
            if lat_fwd.coordinate in self._recent_cells:
                continue
            if lat_fwd is not self.__destination and lat_fwd.cell_type.name != "PARK":
                if lat_fwd.cell_type.name not in ("ROAD", "CROSSWALK", "FOOTBRIDGE"):
                    continue
                if self._active_vehicles_on(lat_fwd):
                    continue
                if self._is_red_vtl_on(lat_fwd, heading=fwd) or self.detectarPeaton(lat_fwd):
                    continue

            penalties: Dict[Tuple[int, int], float] = {c: 80.0 for c in self._recent_cells}
            penalties[self.cell.coordinate] = 80.0
            penalties[self.route[0].coordinate] = 8.0

            new_route = self.ask_for_directions(
                origin=lat_cell,
                blocked_penalties=penalties,
                register=False,
            )
            if not new_route or new_route[0] is not lat_fwd:
                continue

            if len(new_route) > len(self.route) + MAX_LANE_DETOUR:
                continue

            self._recent_cells.append(self.cell.coordinate)
            self.cell = lat_cell
            self.pos = lat_cell.coordinate
            self.direction = fwd
            self.route = new_route
            self.model.zeppelin.register_route(new_route)
            self.lane_change_cooldown = LANE_COOLDOWN_TICKS
            self.wait = False
            self.wait_ticks = 0
            self.stuck_ticks = 0
            self.__current_patience = self.__patience_capacity
            self._moved_this_tick = True
            return True

        return False

    def _try_stuck_detour(self) -> bool:
        """Requests an anti-loop corridor detour from Zeppelin when genuinely jammed."""
        if not self.route or self.cell.cell_type.name == "PARK":
            return False

        blocked_cell = self.route[0]
        penalties: Dict[Tuple[int, int], float] = {c: 90.0 for c in self._recent_cells}
        for idx, cell in enumerate(self.route[:4]):
            penalties[cell.coordinate] = max(penalties.get(cell.coordinate, 0.0), 45.0 - 8.0 * idx)

        detour = self.ask_for_directions(
            origin=self.cell,
            blocked_penalties=penalties,
            register=False,
        )
        if not detour or detour[0] is blocked_cell:
            return False

        if len(detour) > len(self.route) + 18:
            return False
        recent_set = set(self._recent_cells)
        recent_set.add(self.cell.coordinate)
        if any(step.coordinate in recent_set for step in detour[:4]):
            return False

        first = detour[0]
        step_dir = self._side_between(self.cell, first) or self.direction
        if first is not self.__destination and first.cell_type.name != "PARK":
            if (
                self.detectarPeaton(first)
                or self._active_vehicles_on(first)
                or self._is_red_vtl_on(first, heading=step_dir)
            ):
                return False

        self.route = detour
        self.model.zeppelin.register_route(detour)
        self._step_onto(first)
        return True

    def _active_vehicles_on(self, cell: Cell) -> List[Vehicle]:
        """Returns active road vehicles on ``cell`` (vehicles inside Park cells never block)."""
        if cell.cell_type.name == "PARK":
            return []
        return [
            a
            for a in cell.agents
            if isinstance(a, Vehicle)
            and a is not self
            and not a.arrived
            and a.cell is not None
            and a.cell.cell_type.name != "PARK"
        ]

    def _has_active_vehicle(self, cell: Cell) -> bool:
        """Return ``True`` if ``cell`` currently contains any active non-Park vehicle other than ``self``.

        Args:
            cell (Cell): Grid cell to inspect.

        Returns:
            bool: Whether another active vehicle occupies ``cell``.
        """
        return bool(self._active_vehicles_on(cell))

    def detectarColision(self, next_step: Cell) -> bool:
        """Collision helper returning True iff ``next_step`` holds a non-Park blocking vehicle."""
        occupants = self._active_vehicles_on(next_step)
        if not occupants:
            return False
        if len(occupants) == 1 and occupants[0].route and occupants[0].route[0] is self.cell:
            return False
        return True

    @staticmethod
    def detectarPeaton(next_step: Cell) -> bool:
        """Returns True iff ``next_step`` is a Crosswalk occupied by a Pedestrian (never Park)."""
        from agents.pedestrian import Pedestrian

        if next_step.cell_type.name == "PARK" or next_step.cell_type.name != "CROSSWALK":
            return False
        return any(isinstance(agent, Pedestrian) for agent in next_step.agents)

    @staticmethod
    def _side_between(origin: Cell, target: Cell) -> Optional[Side]:
        """Return the cardinal ``Side`` from ``origin`` to an orthogonally adjacent ``target`` cell.

        Args:
            origin (Cell): Source grid cell.
            target (Cell): Candidate adjacent grid cell.

        Returns:
            Optional[Side]: Cardinal step direction, or ``None`` if not orthogonally adjacent.
        """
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

    @classmethod
    def _neighbour_on_side(cls, origin: Cell, target_side: Side) -> Optional[Cell]:
        """Return the immediate neighbour of ``origin`` lying in ``target_side``, if any.

        Args:
            origin (Cell): Source grid cell.
            target_side (Side): Desired cardinal direction.

        Returns:
            Optional[Cell]: Adjacent cell in ``target_side``, or ``None`` at grid boundaries.
        """
        for nb in origin.neighborhood:
            if cls._side_between(origin, nb) == target_side:
                return nb
        return None