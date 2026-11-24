"""Custom Mesa discrete-space cell hierarchy and spatial enums for PR-City.

Defines directional enums (``Side``), cell classification enums (``CellType``),
traffic light configuration metadata (``TrafficLightColour``, ``TrafficLightSpec``),
and specialised ``PRCityCell`` subclasses representing urban infrastructure
(``Park``, ``Crosswalk``, ``Pavement``, ``Road``, ``MedianStrip``, and ``Building``).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from random import Random
from typing import Set, Any, Optional, Tuple, TYPE_CHECKING
from abc import ABC, abstractmethod

from mesa.discrete_space import Cell
from mesa.discrete_space.cell import Coordinate

from agents.pedestrian import Pedestrian
from agents.vehicle import Vehicle

if TYPE_CHECKING:
    from agents.traffic_light import VTL, PTL


class Side(Enum):
    """Cardinal edges and movement directions on the top-down Unity XZ ground plane.

    Attributes:
        X_POSITIVE: Right / East (+X).
        X_NEGATIVE: Left / West (-X).
        Z_POSITIVE: Top / North (+Z).
        Z_NEGATIVE: Bottom / South (-Z).
    """

    X_POSITIVE = 1
    X_NEGATIVE = 2
    Z_POSITIVE = 3
    Z_NEGATIVE = 4


class CellType(Enum):
    """Classification of urban cell types represented on the PR-City grid."""

    PARK = 1
    CROSSWALK = 2
    PAVEMENT = 3
    ROAD = 4
    MEDIAN_STRIP = 5
    BUILDING = 6
    FOOTBRIDGE = 7


class PRCityCell(ABC, Cell):
    """Abstract base cell extending Mesa's ``Cell`` with border and type metadata.

    Every cell in PR-City tracks which of its four edges act as physical or logical
    borders (``borders: Set[Side]``) so agents can detect curbs, walls, corners,
    and intersections.

    Attributes:
        _mesa_properties (Set[str]): Property layer registry required by Mesa 3.
    """

    _mesa_properties: Set[str] = set()
    __borders: Set[Side]
    __cell_type: CellType

    def __init__(
        self,
        coordinate: Coordinate,
        borders: Set[Side],
        cell_type: CellType,
        capacity: Optional[int] = None,
        random: Optional[Random] = None,
    ) -> None:
        """Initialises a PRCityCell with coordinates, borders, and cell type.

        Args:
            coordinate (Coordinate): Logical ``(x, z)`` position on the grid.
            borders (Set[Side]): Set of cell sides that form borders or edges.
            cell_type (CellType): Semantic classification of this cell.
            capacity (Optional[int], optional): Maximum agent capacity for Mesa's
                base ``Cell``. Defaults to ``None`` (unbounded).
            random (Optional[Random], optional): Random number generator used by
                Mesa neighborhood helpers. Defaults to a new ``Random()`` instance.
        """
        super().__init__(
            coordinate=coordinate,
            capacity=capacity,
            random=random if random is not None else Random(),
        )
        self.__borders = set(borders)
        self.__cell_type = cell_type

    @property
    def borders(self) -> Set[Side]:
        """Set[Side]: Cardinal edges of this cell marked as borders."""
        return self.__borders

    @property
    def cell_type(self) -> CellType:
        """CellType: Semantic type of this city cell."""
        return self.__cell_type

    @abstractmethod
    def peek(self) -> Any:
        """Returns the occupant(s) currently tracked by this cell without removing them."""
        ...

    @abstractmethod
    def add(self, agent: Any) -> None:
        """Registers an agent as occupying this cell.

        Args:
            agent (Any): Agent instance to store in this cell.
        """
        ...


class TrafficLightColour(Enum):
    """Signal light states available for vehicular and pedestrian traffic lights."""

    GREEN = 1
    YELLOW = 2
    RED = 3


@dataclass
class TrafficLightSpec:
    """Configuration blueprint describing a traffic light installed on a cell.

    Used by ``PRCityFactory`` to attach static JSON metadata to cells before
    ``PRCityModel`` instantiates the live ``VTL`` / ``PTL`` Mesa ``FixedAgent``s.
    Multiple lane cells may share the same ``index`` when they represent one
    physical multi-lane traffic light.

    Attributes:
        direction (Side): Cardinal direction the traffic light faces.
        initial_light (TrafficLightColour): Initial signal colour at simulation start.
        index (int): Logical (non-unique) traffic light identifier within its type space.
    """

    direction: Side
    initial_light: TrafficLightColour = TrafficLightColour.YELLOW
    index: int = 0


@dataclass
class VTLPTLGroup:
    """Coordination group linking VTL indices with PTL indices.

    Because VTL and PTL use separate index spaces, each group stores both sets
    of shared indices explicitly.

    Attributes:
        vtl_indices (Set[int]): Shared VTL indices participating in this group.
        ptl_indices (Set[int]): Shared PTL indices participating in this group.
    """

    vtl_indices: Set[int]
    ptl_indices: Set[int]


class Park(PRCityCell):
    """Parking lot cell capable of holding multiple parked ``Vehicle`` agents.

    Attributes:
        index (int): Unique numeric identifier for the parking lot (e.g., 1..39).
        capacity (int): Maximum number of vehicles that can park simultaneously.
    """

    __index: int
    __capacity: int
    __parked: Set[Vehicle]
    expected: int

    def __init__(
        self,
        coordinate: Coordinate,
        borders: Set[Side],
        index: int,
        capacity: int = 5,
        expected: int = 0,
        parked: Optional[Set[Vehicle]] = None,
    ) -> None:
        """Initialises a Park cell.

        Args:
            coordinate (Coordinate): Logical ``(x, z)`` position on the grid.
            borders (Set[Side]): Set of bordered sides of the parking cell.
            index (int): Unique parking lot identifier.
            capacity (int, optional): Maximum vehicle capacity. Defaults to 5.
            parked (Optional[Set[Vehicle]], optional): Initial set of parked vehicles.
                Defaults to an empty set.
        """
        self.__capacity = capacity
        super().__init__(coordinate, borders, CellType.PARK, capacity=capacity)
        self.__index = index
        self.__parked = set(parked) if parked is not None else set()
        self.expected = expected

    @property
    def index(self) -> int:
        """int: Unique identifier number of the parking lot."""
        return self.__index

    @property
    def capacity(self) -> int:
        """int: Maximum number of vehicles this parking cell can hold."""
        return self.__capacity

    @capacity.setter
    def capacity(self, value: Optional[int]) -> None:
        """Sets the parking capacity when a non-None value is provided.

        Args:
            value (Optional[int]): New capacity limit.
        """
        if value is not None:
            self.__capacity = value

    def peek(self) -> Set[Vehicle]:
        """Returns the set of vehicles currently parked in this cell.

        Returns:
            Set[Vehicle]: Set of parked ``Vehicle`` instances.
        """
        return self.__parked

    def add(self, vehicle: Vehicle) -> None:
        """Adds a vehicle to the parked set.

        Args:
            vehicle (Vehicle): Vehicle entering the parking lot.
        """
        self.__parked.add(vehicle)

    def remove(self, vehicle: Vehicle) -> Vehicle:
        """Removes and returns a vehicle leaving the parking lot.

        Args:
            vehicle (Vehicle): Vehicle exiting the parking lot.

        Returns:
            Vehicle: The removed vehicle instance.
        """
        self.__parked.remove(vehicle)
        return vehicle


class Crosswalk(PRCityCell):
    """Pedestrian crossing cell shared by pedestrians and vehicles.

    Supports multiple pedestrian crossing directions, one or more vehicular flow
    directions (for intersections), and an optional ``VTL`` specification.
    """

    __pedestrian_flows: Set[Side]
    __vehicular_flows: Set[Side]
    __pedestrian: Optional[Pedestrian]
    __vehicle: Optional[Vehicle]
    __vtl_spec: Optional[TrafficLightSpec]

    def __init__(
        self,
        coordinate: Coordinate,
        borders: Set[Side],
        pedestrian_flows: Set[Side],
        vehicular_flows: Set[Side],
        pedestrian: Optional[Pedestrian] = None,
        vehicle: Optional[Vehicle] = None,
        vtl_spec: Optional[TrafficLightSpec] = None,
    ) -> None:
        """Initialises a Crosswalk cell.

        Args:
            coordinate (Coordinate): Logical ``(x, z)`` position on the grid.
            borders (Set[Side]): Set of bordered sides of the crosswalk.
            pedestrian_flows (Set[Side]): Allowed pedestrian crossing direction(s).
            vehicular_flows (Set[Side]): Allowed vehicular travel direction(s).
            pedestrian (Optional[Pedestrian], optional): Initially occupying pedestrian.
            vehicle (Optional[Vehicle], optional): Initially occupying vehicle.
            vtl_spec (Optional[TrafficLightSpec], optional): Optional vehicular
                traffic light blueprint for this crosswalk.
        """
        super().__init__(coordinate, borders, CellType.CROSSWALK)
        self.__pedestrian_flows = set(pedestrian_flows)
        self.__vehicular_flows = set(vehicular_flows)
        self.__pedestrian = pedestrian
        self.__vehicle = vehicle
        self.__vtl_spec = vtl_spec

    @property
    def pedestrian_flows(self) -> Set[Side]:
        """Set[Side]: Allowed pedestrian crossing directions."""
        return self.__pedestrian_flows

    @property
    def vehicular_flows(self) -> Set[Side]:
        """Set[Side]: Allowed vehicular flow directions through the crosswalk."""
        return self.__vehicular_flows

    @property
    def vtl_spec(self) -> Optional[TrafficLightSpec]:
        """Optional[TrafficLightSpec]: VTL specification attached to this cell, if any."""
        return self.__vtl_spec

    def peek(self) -> Tuple[Optional[Pedestrian], Optional[Vehicle]]:
        """Returns the current pedestrian and vehicle occupants of this crosswalk.

        Returns:
            Tuple[Optional[Pedestrian], Optional[Vehicle]]: Pair of ``(pedestrian, vehicle)``.
        """
        return self.__pedestrian, self.__vehicle

    def add(self, agent: Pedestrian | Vehicle) -> None:
        """Places a pedestrian or vehicle onto this crosswalk cell.

        Args:
            agent (Pedestrian | Vehicle): Agent entering the crosswalk.
        """
        if isinstance(agent, Pedestrian):
            self.__pedestrian = agent
        if isinstance(agent, Vehicle):
            self.__vehicle = agent

    def remove(self, agent: Pedestrian | Vehicle) -> Pedestrian | Vehicle:
        """Clears the specified pedestrian or vehicle from this crosswalk cell.

        Args:
            agent (Pedestrian | Vehicle): Agent leaving the crosswalk.

        Returns:
            Pedestrian | Vehicle: The removed agent instance.
        """
        if isinstance(agent, Pedestrian):
            self.__pedestrian = None
        if isinstance(agent, Vehicle):
            self.__vehicle = None
        return agent

#aqui estuvo Alex e Ibi
class Pavement(PRCityCell):
    """Sidewalk cell traversed by pedestrians, optionally hosting a ``PTL`` spec or footbridge edge."""

    __flow: Set[Side]
    __pedestrians: Set[Pedestrian]
    __ptl_spec: Optional[TrafficLightSpec]
    __has_footbridge_edge: bool
    __capacity: int

    def __init__(
        self,
        coordinate: Coordinate,
        borders: Set[Side],
        flow: Set[Side],
        pedestrians: Set[Pedestrian] = {},
        ptl_spec: Optional[TrafficLightSpec] = None,
        has_footbridge_edge: bool = False,
        capacity: int = 10
    ) -> None:
        """Initialises a Pavement cell.

        Args:
            coordinate (Coordinate): Logical ``(x, z)`` position on the grid.
            borders (Set[Side]): Set of bordered sides representing curbs or walls.
            flow (Set[Side]): Allowed pedestrian walking flow direction(s).
            pedestrian (Optional[Pedestrian], optional): Initially occupying pedestrian.
            ptl_spec (Optional[TrafficLightSpec], optional): Optional pedestrian
                traffic light blueprint for this pavement cell.
            has_footbridge_edge (bool, optional): Whether a footbridge entry/exit edge
                is located on this pavement cell. Defaults to ``False``.
        """
        super().__init__(coordinate, borders, CellType.PAVEMENT)
        self.__flow = set(flow)
        self.__pedestrians = pedestrians
        self.__ptl_spec = ptl_spec
        self.__has_footbridge_edge = bool(has_footbridge_edge)

    @property
    def flow(self) -> Set[Side]:
        """Set[Side]: Allowed pedestrian flow directions on this pavement cell."""
        return self.__flow

    @property
    def ptl_spec(self) -> Optional[TrafficLightSpec]:
        """Optional[TrafficLightSpec]: PTL specification attached to this cell, if any."""
        return self.__ptl_spec

    @property
    def has_footbridge_edge(self) -> bool:
        """bool: Whether this pavement cell hosts a footbridge entry/exit edge."""
        return self.__has_footbridge_edge

    def peek(self) -> Set[Pedestrian]:
        """Returns the pedestrian currently occupying this pavement cell.

        Returns:
            Optional[Pedestrian]: Current pedestrian occupant, or ``None``.
        """
        return self.__pedestrians

    def add(self, newPedestrian: Pedestrian) -> None:
        """Places a pedestrian onto this pavement cell.

        Args:
            pedestrian (Pedestrian): Pedestrian entering the cell.
        """
        self.__pedestrians.add(newPedestrian)

    def remove(self, pedestrian: Pedestrian) -> Set[Pedestrian]:
        """Removes and returns the pedestrian currently occupying this cell.

        Returns:
            Optional[Pedestrian]: The removed pedestrian, or ``None`` if empty.
        """
        p: Set[Pedestrian] = self.__pedestrians.remove(pedestrian.unique_id)
        # self.__pedestrians.remove(pedestrian)
        return p


class Footbridge(PRCityCell):
    """Elevated pedestrian bridge cell spanning over a drivable road.

    Allows pedestrians to cross above traffic without requiring traffic lights or
    crosswalks while vehicles continue flowing underneath. Supports multiple
    pedestrian flows and multiple vehicular flows simultaneously.
    """

    __pedestrian_flows: Set[Side]
    __vehicular_flows: Set[Side]
    __pedestrian: Optional[Pedestrian]
    __vehicle: Optional[Vehicle]

    def __init__(
        self,
        coordinate: Coordinate,
        borders: Set[Side],
        pedestrian_flows: Set[Side],
        vehicular_flows: Set[Side],
        pedestrian: Optional[Pedestrian] = None,
        vehicle: Optional[Vehicle] = None,
    ) -> None:
        """Initialises a Footbridge cell.

        Args:
            coordinate (Coordinate): Logical ``(x, z)`` position on the grid.
            borders (Set[Side]): Set of bordered sides of the footbridge cell.
            pedestrian_flows (Set[Side]): Allowed pedestrian flow directions on the bridge.
            vehicular_flows (Set[Side]): Allowed vehicular flow directions underneath.
            pedestrian (Optional[Pedestrian], optional): Initially occupying pedestrian.
            vehicle (Optional[Vehicle], optional): Initially occupying vehicle.
        """
        super().__init__(coordinate, borders, CellType.FOOTBRIDGE)
        self.__pedestrian_flows = set(pedestrian_flows)
        self.__vehicular_flows = set(vehicular_flows)
        self.__pedestrian = pedestrian
        self.__vehicle = vehicle

    @property
    def pedestrian_flows(self) -> Set[Side]:
        """Set[Side]: Allowed pedestrian travel directions along the footbridge."""
        return self.__pedestrian_flows

    @property
    def vehicular_flows(self) -> Set[Side]:
        """Set[Side]: Allowed vehicular travel directions beneath the footbridge."""
        return self.__vehicular_flows

    def peek(self) -> Tuple[Optional[Pedestrian], Optional[Vehicle]]:
        """Returns the current pedestrian and vehicle occupants of this footbridge cell.

        Returns:
            Tuple[Optional[Pedestrian], Optional[Vehicle]]: Pair of ``(pedestrian, vehicle)``.
        """
        return self.__pedestrian, self.__vehicle

    def add(self, agent: Pedestrian | Vehicle) -> None:
        """Places a pedestrian (on top) or vehicle (underneath) on this footbridge cell.

        Args:
            agent (Pedestrian | Vehicle): Agent entering the footbridge cell.
        """
        if isinstance(agent, Pedestrian):
            self.__pedestrian = agent
        if isinstance(agent, Vehicle):
            self.__vehicle = agent

    def remove(self, agent: Pedestrian | Vehicle) -> Pedestrian | Vehicle:
        """Clears the specified pedestrian or vehicle from this footbridge cell.

        Args:
            agent (Pedestrian | Vehicle): Agent leaving the footbridge cell.

        Returns:
            Pedestrian | Vehicle: The removed agent instance.
        """
        if isinstance(agent, Pedestrian):
            self.__pedestrian = None
        if isinstance(agent, Vehicle):
            self.__vehicle = None
        return agent

class Road(PRCityCell):
    """Vehicular road cell supporting one-way, two-way, or intersection flows and optional VTL."""

    __flow: Set[Side]
    __vehicle: Optional[Vehicle]
    __vtl_spec: Optional[TrafficLightSpec]

    def __init__(
        self,
        coordinate: Coordinate,
        borders: Set[Side],
        flow: Set[Side],
        vehicle: Optional[Vehicle] = None,
        vtl_spec: Optional[VTL] = None,
    ) -> None:
        """Initialises a Road cell.

        Args:
            coordinate (Coordinate): Logical ``(x, z)`` position on the grid.
            borders (Set[Side]): Set of bordered sides (e.g., curbs or medians).
            flow (Set[Side]): Allowed vehicular travel direction(s).
            vehicle (Optional[Vehicle], optional): Initially occupying vehicle.
            vtl_spec (Optional[TrafficLightSpec], optional): Optional vehicular
                traffic light blueprint for roads without crosswalks.
        """
        super().__init__(coordinate, borders, CellType.ROAD)
        self.__flow = set(flow)
        self.__vehicle = vehicle
        self.__vtl_spec = vtl_spec

    @property
    def flow(self) -> Set[Side]:
        """Set[Side]: Allowed vehicular travel directions on this road cell."""
        return self.__flow

    @property
    def vtl_spec(self) -> Optional[VTL]:
        """Optional[TrafficLightSpec]: VTL specification attached to this cell, if any."""
        return self.__vtl_spec

    def peek(self) -> Optional[Vehicle]:
        """Returns the vehicle currently occupying this road cell.

        Returns:
            Optional[Vehicle]: Current vehicle occupant, or ``None``.
        """
        return self.__vehicle

    def add(self, vehicle: Vehicle) -> None:
        """Places a vehicle onto this road cell.

        Args:
            vehicle (Vehicle): Vehicle entering the cell.
        """
        self.__vehicle = vehicle

    def remove(self) -> Optional[Vehicle]:
        """Removes and returns the vehicle currently occupying this cell.

        Returns:
            Optional[Vehicle]: The removed vehicle, or ``None`` if empty.
        """
        v: Optional[Vehicle] = self.__vehicle
        self.__vehicle = None
        return v


class MedianStrip(PRCityCell):
    """Impassable central divider (camellón) cell separating opposing road lanes."""

    def __init__(
        self,
        coordinate: Coordinate,
        borders: Set[Side],
    ) -> None:
        """Initialises a MedianStrip cell.

        Args:
            coordinate (Coordinate): Logical ``(x, z)`` position on the grid.
            borders (Set[Side]): Set of bordered sides of the median strip.
        """
        super().__init__(coordinate, borders, CellType.MEDIAN_STRIP)

    def peek(self) -> None:
        """Always returns ``None`` as median strips cannot hold agents."""
        return None

    def add(self, agent: Any) -> None:
        """Rejects agent placement on impassable median strip cells.

        Args:
            agent (Any): Agent attempting to enter the cell.

        Raises:
            ValueError: Always raised because median strips are impassable.
        """
        raise ValueError(f"Cannot add agent {agent} to a MedianStrip cell at {self.coordinate}.")

    def remove(self) -> None:
        """No-op removal returning ``None``."""
        return None


class Building(PRCityCell):
    """Impassable urban building block cell."""

    def __init__(
        self,
        coordinate: Coordinate,
        borders: Set[Side],
    ) -> None:
        """Initialises a Building cell.

        Args:
            coordinate (Coordinate): Logical ``(x, z)`` position on the grid.
            borders (Set[Side]): Set of bordered sides of the building footprint.
        """
        super().__init__(coordinate, borders, CellType.BUILDING)

    def peek(self) -> None:
        """Always returns ``None`` as buildings cannot hold agents."""
        return None

    def add(self, agent: Any) -> None:
        """Rejects agent placement on impassable building cells.

        Args:
            agent (Any): Agent attempting to enter the cell.

        Raises:
            ValueError: Always raised because buildings are impassable.
        """
        raise ValueError(f"Cannot add agent {agent} to a Building cell at {self.coordinate}.")

    def remove(self) -> None:
        """No-op removal returning ``None``."""
        return None
