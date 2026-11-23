"""Vehicle agent definition for the PR-City Mesa multi-agent simulation."""

from __future__ import annotations
from typing import TYPE_CHECKING
from collections import deque

from mesa.discrete_space import CellAgent, Cell

if TYPE_CHECKING:
    from model.model import PRCityModel
    from model.map.cells import Side, Park

DRIVABLE = ("ROAD", "CROSSWALK")

LIGHT_RANGE = 5 #Deteccion de semaforo

class Vehicle(CellAgent):
    """Mobile vehicular agent that navigates road and crosswalk cells in PR-City.

    Attributes:
        direction (Side): Current heading direction of the vehicle on the XZ grid.
        pos (Coordinate): Current logical grid coordinate of the vehicle.
        cell (Cell): Discrete grid cell currently occupied by the vehicle.
    """

    __capacity: int
    __destination: Park
    direction: Side
    expected: int

    def __init__(
        self,
        model: PRCityModel,
        cell: Cell,
        direction: Side,
        destination: Park,
        capacity: int = 4,
    ) -> None:
        """Initialises a Vehicle agent placed on a specific grid cell.

        Args:
            model (PRCityModel): The Mesa model instance managing this agent.
            cell (Cell): Initial grid cell where the vehicle spawns.
            direction (Side): Initial facing direction of the vehicle.
            capacity (int, optional): Maximum passenger capacity of the vehicle.
                Defaults to 4.
        """
        super().__init__(model)
        self.pos = cell.coordinate
        self.__capacity = capacity
        self.__destination = destination
        self.cell = cell
        self.direction = direction
        self.arrived = False
        self.current_light = None
        self.wait = False
        self.route: list[Cell] = self.calcularRuta() 


    @property
    def capacity(self) -> int:
        """int: Maximum passenger capacity of the vehicle."""
        return self.__capacity

    @property
    def destination(self) -> Park:
        return self.__destination

    def mandarETA (self) -> None:
        self.current_light = None

        for pasos, cell in enumerate(self.route[:LIGHT_RANGE], start=1):
            for agent in cell.agents:
                if hasattr (agent, "receiveETA"):
                    agent.receiveETA(pasos)
                    self.current_light = agent
                    return 

    def calcularRuta(self) -> list[Cell]:
        """Calcular la ruta a partir de sus vecinos"""
        start = self.cell 
        end = self.destination

        visited = {start}
        queue = deque([(start, [])])

        while queue:
            current, path = queue.popleft()

            if current == end: 
                return path

            for neighbor in self._neighbors(current):
                if neighbor in visited:
                    continue

                visited.add(neighbor)
                queue.append((neighbor, path + [neighbor]))

        return []

##Todavia no tiene direcciones :), esperamos que el grid ya lo tenga pero no lo pusimos aun 
    def _neighbors(self,cell: Cell) ->list[Cell]: 
        """Filtrar los tipos de celda"""
        result= []
        for neighbor in cell.neighborhood:
            calle = neighbor.cell_type.name in DRIVABLE or neighbor is self.destination
            if not calle:
                continue

            steps = (abs(neighbor.coordinate[0]- cell.coordinate[0]) +
                     abs(neighbor.coordinate[1] - cell.coordinate[1]))
            if steps != 1:
                continue

            result.append(neighbor)

        return result

    def avanzar(self)->None:
        if self.arrived:
            return

        if not self.route:
            self.arrived = True
            return 

        self.mandarETA()
        self.frenar()


        if self.wait: 
            return

        next_step = self.route[0]

        if next_step is not self.destination:
            if any(isinstance(a, Vehicle) for a in next_step.agents):
                return

        self.cell =next_step
        self.pos = next_step.coordinate 
        self.route.pop(0)

        if not self.route:
            self.arrived =True
            self.destination.add(self)
                
    def frenar (self):
            """este es para frenar si el semaforo esta enfrente y no esta en verde """
            light =  self.current_light

            self.wait = (light is not None 
                        and light.cell is self.route[0]
                        and light.light.name != "GREEN")

            