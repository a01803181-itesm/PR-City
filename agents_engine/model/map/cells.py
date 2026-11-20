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
    X_POSITIVE = 1
    X_NEGATIVE = 2
    Z_POSITIVE = 3
    Z_NEGATIVE = 4

class CellType(Enum):
    PARK = 1
    CROSSWALK = 2
    PAVEMENT = 3
    ROAD = 4
    MEDIAN_STRIP = 5
    BUILDING = 6

class PRCityCell(ABC, Cell):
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
        super().__init__(
            coordinate=coordinate,
            capacity=capacity,
            random=random if random is not None else Random(),
        )
        self.__borders = set(borders)
        self.__cell_type = cell_type

    @property
    def borders(self) -> Set[Side]:
        return self.__borders

    @property
    def cell_type(self) -> CellType:
        return self.__cell_type

    @abstractmethod
    def peek(self) -> Any:
        ...

    @abstractmethod
    def add(self, agent: Any) -> None:
        ...

class TrafficLightColour(Enum):
    GREEN = 1
    YELLOW = 2
    RED = 3

@dataclass
class TrafficLightSpec:
    direction: Side
    initial_light: TrafficLightColour = TrafficLightColour.YELLOW

class Park(PRCityCell):
    __index: int
    __capacity: int
    __parked: Set[Vehicle]

    def __init__(
        self,
        coordinate: Coordinate,
        borders: Set[Side],
        index: int,
        capacity: int = 5,
        parked: Optional[Set[Vehicle]] = None,
    ) -> None:
        self.__capacity = capacity
        super().__init__(coordinate, borders, CellType.PARK, capacity=capacity)
        self.__index = index
        self.__parked = set(parked) if parked is not None else set()

    @property
    def index(self) -> int:
        return self.__index

    @property
    def capacity(self) -> int:
        return self.__capacity

    @capacity.setter
    def capacity(self, value: Optional[int]) -> None:
        if value is not None:
            self.__capacity = value

    def peek(self) -> Set[Vehicle]:
        return self.__parked

    def add(self, vehicle: Vehicle) -> None:
        self.__parked.add(vehicle)

    def remove(self, vehicle: Vehicle) -> Vehicle:
        self.__parked.remove(vehicle)
        return vehicle

class Crosswalk(PRCityCell):
    __pedestrian_flow: Side
    __vehicular_flows: Set[Side]
    __pedestrian: Optional[Pedestrian]
    __vehicle: Optional[Vehicle]
    __vtl_spec: Optional[VTL]

    def __init__(
        self,
        coordinate: Coordinate,
        borders: Set[Side],
        pedestrian_flow: Side,
        vehicular_flows: Set[Side],
        pedestrian: Optional[Pedestrian] = None,
        vehicle: Optional[Vehicle] = None,
        vtl_spec: Optional[TrafficLightSpec] = None,
    ) -> None:
        super().__init__(coordinate, borders, CellType.CROSSWALK)
        self.__pedestrian_flow = pedestrian_flow
        self.__vehicular_flows = set(vehicular_flows)
        self.__pedestrian = pedestrian
        self.__vehicle = vehicle
        self.__vtl_spec = vtl_spec

    @property
    def pedestrian_flow(self) -> Side:
        return self.__pedestrian_flow

    @property
    def vehicular_flows(self) -> Set[Side]:
        return self.__vehicular_flows

    @property
    def vtl_spec(self) -> Optional[VTL]:
        return self.__vtl_spec

    def peek(self) -> Tuple[Optional[Pedestrian], Optional[Vehicle]]:
        return self.__pedestrian, self.__vehicle

    def add(self, agent: Pedestrian | Vehicle) -> None:
        if isinstance(agent, Pedestrian):
            self.__pedestrian = agent
        if isinstance(agent, Vehicle):
            self.__vehicle = agent

    def remove(self, agent: Pedestrian | Vehicle) -> Pedestrian | Vehicle:
        if isinstance(agent, Pedestrian):
            self.__pedestrian = None
        if isinstance(agent, Vehicle):
            self.__vehicle = None
        return agent

class Pavement(PRCityCell):
    __flow: Side
    __pedestrian: Optional[Pedestrian]
    __ptl_spec: Optional[TrafficLightSpec]

    def __init__(
        self,
        coordinate: Coordinate,
        borders: Set[Side],
        flow: Side,
        pedestrian: Optional[Pedestrian] = None,
        ptl_spec: Optional[PTL] = None,
    ) -> None:
        super().__init__(coordinate, borders, CellType.PAVEMENT)
        self.__flow = flow
        self.__pedestrian = pedestrian
        self.__ptl_spec = ptl_spec

    @property
    def flow(self) -> Side:
        return self.__flow

    @property
    def ptl_spec(self) -> Optional[PTL]:
        return self.__ptl_spec

    def peek(self) -> Optional[Pedestrian]:
        return self.__pedestrian

    def add(self, pedestrian: Pedestrian) -> None:
        self.__pedestrian = pedestrian

    def remove(self) -> Optional[Pedestrian]:
        p: Optional[Pedestrian] = self.__pedestrian
        self.__pedestrian = None
        return p

class Road(PRCityCell):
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
        super().__init__(coordinate, borders, CellType.ROAD)
        self.__flow = set(flow)
        self.__vehicle = vehicle
        self.__vtl_spec = vtl_spec

    @property
    def flow(self) -> Set[Side]:
        return self.__flow

    @property
    def vtl_spec(self) -> Optional[VTL]:
        return self.__vtl_spec

    def peek(self) -> Optional[Vehicle]:
        return self.__vehicle

    def add(self, vehicle: Vehicle) -> None:
        self.__vehicle = vehicle

    def remove(self) -> Optional[Vehicle]:
        v: Optional[Vehicle] = self.__vehicle
        self.__vehicle = None
        return v

class MedianStrip(PRCityCell):
    def __init__(
        self,
        coordinate: Coordinate,
        borders: Set[Side],
    ) -> None:
        super().__init__(coordinate, borders, CellType.MEDIAN_STRIP)

    def peek(self) -> None:
        return None

    def add(self, agent: Any) -> None:
        raise ValueError(f"Cannot add agent {agent} to a MedianStrip cell at {self.coordinate}.")

    def remove(self) -> None:
        return None


class Building(PRCityCell):
    def __init__(
        self,
        coordinate: Coordinate,
        borders: Set[Side],
    ) -> None:
        super().__init__(coordinate, borders, CellType.BUILDING)

    def peek(self) -> None:
        return None

    def add(self, agent: Any) -> None:
        raise ValueError(f"Cannot add agent {agent} to a Building cell at {self.coordinate}.")

    def remove(self) -> None:
        return None
