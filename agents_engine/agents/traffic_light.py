"""Traffic light agent definitions (VTL and PTL) for the PR-City simulation."""

from __future__ import annotations

from collections import deque
from typing import Iterable, List, Optional, Set, TYPE_CHECKING

from mesa.discrete_space import Cell, FixedAgent

from model.map.cells import Crosswalk, Side, TrafficLightColour

if TYPE_CHECKING:
    from mesa.model import Model


def _same_axis(a: Side, b: Side) -> bool:
    """Return whether two cardinal ``Side`` directions lie on the same grid axis.

    Args:
        a (Side): First cardinal direction.
        b (Side): Second cardinal direction.

    Returns:
        bool: ``True`` if both lie on the X-axis or both lie on the Z-axis.
    """
    x_axis = {Side.X_POSITIVE, Side.X_NEGATIVE}
    z_axis = {Side.Z_POSITIVE, Side.Z_NEGATIVE}
    return (a in x_axis and b in x_axis) or (a in z_axis and b in z_axis)


class TrafficLight(FixedAgent):
    """Base immobile traffic light agent supporting Contract-Net coordination."""

    __direction: Side
    __light: TrafficLightColour
    __index: int

    def __init__(
        self,
        model: Model,
        cell: Cell,
        direction: Side,
        light: TrafficLightColour = TrafficLightColour.YELLOW,
        index: int = 0,
    ) -> None:
        """Initialise a traffic light agent at ``cell``.

        Args:
            model (Model): Parent simulation model.
            cell (Cell): Grid cell hosting the traffic light.
            direction (Side): Cardinal direction the signal faces.
            light (TrafficLightColour): Initial signal colour.
            index (int): Shared logical group index for synchronised signals.
        """
        super().__init__(model)
        self.cell = cell
        self.__direction = direction
        self.__light = light
        self.__index = index
        self.ETA: float | None = None
        self.quantityETA: int = 0

    @property
    def index(self) -> int:
        """int: Shared logical index identifying synchronized multi-lane/curb signals."""
        return self.__index

    @property
    def direction(self) -> Side:
        """Side: Cardinal direction this traffic light faces."""
        return self.__direction

    @property
    def light(self) -> TrafficLightColour:
        """TrafficLightColour: Current active signal colour."""
        return self.__light

    def change_light(self, colour: TrafficLightColour) -> None:
        """Updates the active signal colour."""
        self.__light = colour

    def receiveETA(self, eta: float) -> None:
        """Records an incoming agent's ETA and increments approaching demand count."""
        if self.ETA is None or eta < self.ETA:
            self.ETA = eta
        self.quantityETA += 1

    def resetETA(self) -> None:
        """Clears per-tick ETA demand accumulators at the start of a simulation step."""
        self.ETA = None
        self.quantityETA = 0

    def detectProblem(self) -> bool:
        """Returns True when at least one approaching agent has requested passage."""
        return self.ETA is not None

    def SendContract(self, others: Iterable[TrafficLight]) -> List[dict]:
        """Broadcasts a Call For Proposals (CFP) to peer/paired traffic lights."""
        return [tl.receiveContract(self) for tl in others]

    def receiveContract(self, contratista: TrafficLight) -> dict:
        """Builds a Contract-Net bid containing current ETA, queue count, and crossing state."""
        return {
            "agent": self,
            "contratista": contratista,
            "ETA": self.ETA,
            "quantityETA": self.quantityETA,
            "in_crossing": self.has_crossing_pedestrian() if isinstance(self, PTL) else False,
        }

    def evaluateContracts(self, propuestas: List[dict]) -> TrafficLight:
        """Evaluates Contract-Net proposals between a VTL and its paired PTLs."""
        if isinstance(self, VTL) and self.red_wait_ticks >= 10 and self.ETA is not None:
            if not any(p.get("in_crossing", False) for p in propuestas):
                return self

        contratado: TrafficLight = self
        for propuesta in propuestas:
            agente: TrafficLight = propuesta["agent"]
            eta = propuesta["ETA"]
            cantidad = propuesta["quantityETA"]
            in_crossing = propuesta.get("in_crossing", False)

            if in_crossing:
                return agente

            if eta is None:
                continue

            if contratado.ETA is None or eta < contratado.ETA:
                contratado = agente
            elif eta == contratado.ETA:
                if cantidad > contratado.quantityETA:
                    contratado = agente
                elif cantidad == contratado.quantityETA:
                    if isinstance(agente, PTL) and isinstance(contratado, VTL):
                        contratado = agente
        return contratado

    def awardContract(self, aceptado: bool) -> None:
        """Applies the Contract-Net award decision (GREEN if accepted, else RED)."""
        self.change_light(TrafficLightColour.GREEN if aceptado else TrafficLightColour.RED)


class VTL(TrafficLight):
    """Vehicular Traffic Light (VTL) defaulting to YELLOW when idle."""

    def __init__(
        self,
        model: Model,
        cell: Cell,
        direction: Side,
        light: TrafficLightColour = TrafficLightColour.YELLOW,
        index: int = 0,
    ) -> None:
        """Initialise a Vehicular Traffic Light (VTL) with empty PTL pairings and streak counters.

        Args:
            model (Model): Parent simulation model.
            cell (Cell): Road cell hosting the VTL.
            direction (Side): Cardinal direction the VTL faces.
            light (TrafficLightColour): Initial signal colour (defaults to ``YELLOW``).
            index (int): Shared logical VTL group index.
        """
        super().__init__(model, cell, direction, light=light, index=index)
        self.ptls: Set[PTL] = set()
        self.red_wait_ticks: int = 0
        self.green_streak_ticks: int = 0


class PTL(TrafficLight):
    """Pedestrian Traffic Light (PTL) operating strictly over {GREEN, RED} (default GREEN)."""

    def __init__(
        self,
        model: Model,
        cell: Cell,
        direction: Side,
        light: TrafficLightColour = TrafficLightColour.GREEN,
        index: int = 0,
    ) -> None:
        """Initialise a Pedestrian Traffic Light (PTL) restricted to ``GREEN``/``RED``.

        Args:
            model (Model): Parent simulation model.
            cell (Cell): Pavement/curb cell hosting the PTL.
            direction (Side): Cardinal direction aligned with the guarded crosswalk strip.
            light (TrafficLightColour): Initial signal colour (``YELLOW`` is coerced to ``GREEN``).
            index (int): Shared logical PTL group index.
        """
        if light == TrafficLightColour.YELLOW:
            light = TrafficLightColour.GREEN
        super().__init__(model, cell, direction, light=light, index=index)
        self.vtls: Set[VTL] = set()
        self._guarded_crosswalks: Optional[Set[Crosswalk]] = None

    def change_light(self, colour: TrafficLightColour) -> None:
        """Enforces binary {GREEN, RED} domain on PTLs (maps YELLOW -> GREEN)."""
        if colour == TrafficLightColour.YELLOW:
            colour = TrafficLightColour.GREEN
        super().change_light(colour)

    @property
    def guarded_crosswalks(self) -> Set[Crosswalk]:
        """Set[Crosswalk]: Contiguous Crosswalk strip aligned with this PTL's axis."""
        if self._guarded_crosswalks is None:
            self._guarded_crosswalks = self._discover_guarded_crosswalks()
        return self._guarded_crosswalks

    def _discover_guarded_crosswalks(self) -> Set[Crosswalk]:
        """Breadth-first search for contiguous ``Crosswalk`` cells aligned with this PTL's axis.

        Returns:
            Set[Crosswalk]: All connected crosswalk cells along ``self.direction``'s axis.
        """
        sides = {
            (1, 0): Side.X_POSITIVE,
            (-1, 0): Side.X_NEGATIVE,
            (0, 1): Side.Z_POSITIVE,
            (0, -1): Side.Z_NEGATIVE,
        }
        found: Set[Crosswalk] = set()
        queue: deque[Cell] = deque([self.cell])
        visited: Set[Cell] = {self.cell}

        while queue:
            curr = queue.popleft()
            for nb in curr.neighborhood:
                if nb in visited or not isinstance(nb, Crosswalk):
                    continue
                dx = nb.coordinate[0] - curr.coordinate[0]
                dz = nb.coordinate[1] - curr.coordinate[1]
                step = sides.get((dx, dz))
                if step is None or not _same_axis(step, self.direction):
                    continue
                visited.add(nb)
                found.add(nb)
                queue.append(nb)

        return found

    def has_crossing_pedestrian(self) -> bool:
        """Returns True if any Pedestrian is actively mid-crossing on guarded Crosswalk cells."""
        return any(bool(cw.pedestrians) for cw in self.guarded_crosswalks)
