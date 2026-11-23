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
        print(f"Vehículo {self.unique_id}: Inicio {self.pos} → Destino {self.destination.coordinate}") #esto es para la entrega para ver de donde sale a donde tienen que llegar 


    @property
    def capacity(self) -> int:
        """int: Maximum passenger capacity of the vehicle."""
        return self.__capacity

    @property
    def destination(self) -> Park:
        return self.__destination

    def mandarETA (self) -> None:
        """checa si hay semaforo en las celdas de adelante o en las vecinas y manda el eta"""
        from agents.traffic_light import VTL
        self.current_light = None

        for pasos, cell in enumerate(self.route[:LIGHT_RANGE], start=1):
            celdas = [cell] + list(cell.neighborhood)

            for celda in celdas:
                for agent in celda.agents:
                    if isinstance(agent, VTL):
                            agent.receiveETA(pasos)
                            self.current_light = agent
                            return

    def calcularRuta(self) -> list[Cell]:
        """Calcular la ruta a partir de sus vecinos, usa un BFS"""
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

#ya tiene direccion  
    def _neighbors(self,cell: Cell) ->list[Cell]: 
        """Ya checa en que direccion debe de ir y checa si las celdas son para que pueda manejar en """
        from model.map.cells import Side, Road
        result= []

        direcciones = {
        (1, 0): Side.X_POSITIVE,
        (-1, 0): Side.X_NEGATIVE,
        (0, 1): Side.Z_POSITIVE,
        (0, -1): Side.Z_NEGATIVE,
        }

        for neighbor in cell.neighborhood:
            calle = neighbor.cell_type.name in DRIVABLE or neighbor is self.destination
            
            if not calle:
                continue

            ladox = neighbor.coordinate[0] - cell.coordinate[0]
            ladoz = neighbor.coordinate[1] - cell.coordinate[1]

            steps = direcciones.get((ladox, ladoz))

            if steps is None:
                continue

            if isinstance(cell, Road) and steps not in cell.flow:
                continue

            result.append(neighbor)

        return result

    def avanzar(self)->None:
        """checa si ya llego a su destino checa si se tiene que parar por si hay otro vehiculo ocupando la celda y sigue avanzando segun su ruta """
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
            """este es para frenar si el semaforo esta enfrente o a lado y no esta en verde """
            light =  self.current_light

            self.wait = False

            if light is None or not self.route:
                return

            next_step = self.route[0]

            if light.light.name != "GREEN":
                if light.cell is next_step or light.cell in next_step.neighborhood:
                    self.wait = True


     