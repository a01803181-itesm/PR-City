"""Pedestrian agent definition for the PR-City Mesa multi-agent simulation."""

from __future__ import annotations
from typing import TYPE_CHECKING
from collections import deque

from mesa.discrete_space import CellAgent, Cell

if TYPE_CHECKING:
    from model.model import PRCityModel
    from model.map.cells import Side, Park

DRIVABLE = ("PAVEMENT", "CROSSWALK", "FOOTBRIDGE")

LIGHT_RANGE = 5 #Deteccion de semaforo

class Pedestrian(CellAgent):
    """Mobile pedestrian agent that traverses pavement and crosswalk cells in PR-City.
    
    Attributes:
        direction: It indicates where the pedestrian is heading at.
    """

    direction: Side
    destination: Park

    def __init__(
            self,
            model: PRCityModel,
            cell: Cell,
            direction: Side,
            destination: Park
        ) -> None:
            
            super().__init__(model)
            self.pos = cell.coordinate
            self.cell = cell
            self.direction = direction
            self.destination = destination
            self.arrived = False
            self.current_light = None
            self.wait = False
            self.route: list[Cell] = self.calcularRuta()
    
    @property
    def destination(self) -> Park:
        return self.destination

    def mandarETA(self) -> None:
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
        start = self.cell 
        end = self.destination

        visited = {start}
        queue = deque([(start, [])])

        while queue:
            current, path = queue.popleft()

            if current == end: 
                return path

            for neighbor in self._neighbors(current):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, path + [neighbor]))

        return []

    def _neighbors(self,cell: Cell) -> list[Cell]: 
        from model.map.cells import Side, Road
        result= []

        direcciones = {
        (1, 0): Side.X_POSITIVE,  # Derecha
        (-1, 0): Side.X_NEGATIVE, # Izquierda
        (0, 1): Side.Z_POSITIVE,  # Arriba
        (0, -1): Side.Z_NEGATIVE, # Abajo
        }

        for neighbor in cell.neighborhood:
            transitable = neighbor.cell_type.name in DRIVABLE or neighbor is self.destination
            
            if transitable:
                ladox = neighbor.coordinate[0] - cell.coordinate[0]
                ladoz = neighbor.coordinate[1] - cell.coordinate[1]

                steps = direcciones.get((ladox, ladoz))

                if steps is None:
                    continue

                if isinstance(cell, Road) and steps not in cell.flow:
                    continue

                result.append(neighbor)

        return result

    def avanzar(self) -> None:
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
            if any(isinstance(a, Vehicle) for a in next_step.agents
                   # or hay 10 o mas pedestrians y ninguno esta de espaldas
                   ):
                return

        self.cell = next_step
        self.pos = next_step.coordinate 
        self.route.pop(0)

        if not self.route:
            self.arrived =True
            self.destination.add(self)
        
    def frenar (self):
        """este es para frenar si el semaforo esta enfrente o a lado y no esta en verde """
        ...