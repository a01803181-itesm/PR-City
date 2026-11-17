from enum import Enum
from typing import Set, Any, Optional, Tuple
from abc import ABC, abstractmethod

from mesa.discrete_space import Cell
from mesa.discrete_space.cell import Coordinate

from agents.pedestrian import Pedestrian
from agents.vehicle import Vehicle
from agents.traffic_light import VTL, PTL

class Side(Enum):
    X_POSITIVE = 1
    X_NEGAVTIVE = 2
    Z_POSITIVE = 3
    Z_NEGATIVE = 4

class PRCityCell(ABC, Cell):
    __borders: Set[Side]

    def __init__(self, coordinate: Coordinate, borders: Set[Side]) -> None:
        super().__init__(coordinate=coordinate)
        self.__borders = borders

    @property
    def borders(self) -> Set[Side]:
        return self.__borders

    @abstractmethod
    def peek(self) -> Any:
        ...

    @abstractmethod
    def add(self, agent: Any) -> None:
        ...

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
            parked: Set[Vehicle] = set()
    ) -> None:
        super().__init__(coordinate, borders)
        self.__index = index
        self.__capacity = capacity
        self.__parked = parked

    @property
    def index(self) -> int:
        return self.__index

    @property
    def capacity(self) -> int:
        return self.__capacity

    def peek(self) -> Set[Vehicle]:
        return self.__parked

    def add(self, vehicle: Vehicle) -> None:
        self.__parked.add(vehicle)

    def remove(self, vehicle: Vehicle) -> Vehicle:
        self.__parked.remove(vehicle)
        return vehicle

class Crosswalk(PRCityCell):
    __pedestrian_flow: Side
    __vehicular_flow: Side
    __pedestrian: Optional[Pedestrian]
    __vehicle: Optional[Vehicle]
    __vtl: Optional[VTL]

    def __init__(
            self,
            coordinate: Coordinate,
            borders: Set[Side],
            pedestrian_flow: Side,
            vehicular_flow: Side,
            pedestrian: Optional[Pedestrian] = None,
            vehicle: Optional[Vehicle] = None,
            vtl: Optional[VTL] = None
    ) -> None:
        super().__init__(coordinate, borders)
        self.__pedestrian_flow = pedestrian_flow
        self.__vehicular_flow = vehicular_flow
        self.__pedestrian = pedestrian
        self.__vehicle = vehicle
        self.__vtl = vtl

    @property
    def pedestrian_flow(self) -> Side:
        return self.__pedestrian_flow

    @property
    def vehicular_flow(self) -> Side:
        return self.__vehicular_flow

    @property
    def vtl(self) -> Optional[VTL]:
        return self.__vtl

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
    __ptl: Optional[PTL]

    def __init__(
            self,
            coordinate: Coordinate,
            borders: Set[Side],
            flow: Side,
            pedestrian: Optional[Pedestrian] = None,
            ptl: Optional[PTL] = None,
    ) -> None:
        super().__init__(coordinate, borders)
        self.__flow = flow
        self.__pedestrian = pedestrian
        self.__ptl = ptl

    @property
    def flow(self) -> Side:
        return self.__flow

    @property
    def ptl(self) -> Optional[PTL]:
        return self.__ptl

    def peek(self) -> Optional[Pedestrian]:
        return self.__pedestrian

    def add(self, pedestrian: Pedestrian) -> None:
        self.__pedestrian = pedestrian

    def remove(self) -> Pedestrian:
        p: Pedestrian = self.__pedestrian
        self.__pedestrian = None
        return p

class Road(PRCityCell):
    __flow: Side
    __vehicle: Optional[Vehicle]

    def __init__(
            self,
            coordinate: Coordinate,
            borders: Set[Side],
            flow: Set[Side],
            vehicle: Optional[Vehicle] = None
    ) -> None:
        super().__init__(self, coordinate, borders)
        self.__flow = flow
        self.__vehicle = vehicle

    @property
    def flow(self) -> Set[Side]:
        return self.__flow

    def peek(self) -> Optional[Vehicle]:
        return self.__vehicle

    def add(self, vehicle: Vehicle) -> None:
        self.__vehicle = vehicle

    def remove(self) -> Vehicle:
        v: Vehicle = self.__vehicle
        self.__vehicle = None
        return v