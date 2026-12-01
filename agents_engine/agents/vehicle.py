

# """Vehicle agent definition for the PR-City Mesa multi-agent simulation."""

# from __future__ import annotations
# from typing import TYPE_CHECKING, List

# from mesa.discrete_space import CellAgent, Cell

# from agents.zeppelin import Zeppelin

# if TYPE_CHECKING:
#     from model.model import PRCityModel
#     from model.map.cells import Side, Park

# LIGHT_RANGE = 5 #Deteccion de semaforo

# class Vehicle(CellAgent):
#     """Mobile vehicular agent that navigates road and crosswalk cells in PR-City.

#     Attributes:
#         direction (Side): Current heading direction of the vehicle on the XZ grid.
#         pos (Coordinate): Current logical grid coordinate of the vehicle.
#         cell (Cell): Discrete grid cell currently occupied by the vehicle.
#     """

#     __capacity: int
#     __destination: Park
#     direction: Side
#     expected: int

#     def __init__(
#         self,
#         model: PRCityModel,
#         cell: Cell,
#         direction: Side,
#         destination: Park,
#         capacity: int = 4,
#     ) -> None:
#         """Initialises a Vehicle agent placed on a specific grid cell.

#         Args:
#             model (PRCityModel): The Mesa model instance managing this agent.
#             cell (Cell): Initial grid cell where the vehicle spawns.
#             direction (Side): Initial facing direction of the vehicle.
#             capacity (int, optional): Maximum passenger capacity of the vehicle.
#                 Defaults to 4.
#         """
#         super().__init__(model)
#         self.pos = cell.coordinate
#         self.__capacity = capacity
#         self.__destination = destination
#         self.cell = cell
#         self.direction = direction
#         self.arrived = False
#         self.current_light = None
#         self.wait = False
#         self.route: list[Cell] = self.ask_for_directions()

#     @property
#     def capacity(self) -> int:
#         """int: Maximum passenger capacity of the vehicle."""
#         return self.__capacity

#     @property
#     def destination(self) -> Park:
#         return self.__destination

#     def ask_for_directions(self) -> List[Cell]:
#         zeppelin: Zeppelin = self.model.agents.select(lambda a: isinstance(a, Zeppelin))[0]
#         return zeppelin.calculate_path(True, self.cell, self.destination)

#     def mandarETA (self) -> None:
#         """checa si hay semaforo en las celdas de adelante o en las vecinas y manda el eta"""
#         from agents.traffic_light import VTL
#         self.current_light = None

#         for pasos, cell in enumerate(self.route[:LIGHT_RANGE], start=1):
#                 for agent in cell.agents:
#                     if isinstance(agent, VTL):
#                             self.current_light = agent 
#                             indice = agent.index
#                             for vtl in self.model.agents:
#                                 if isinstance(vtl, VTL) and vtl.index == indice:
#                                     vtl.receiveETA(pasos)
#                                     print(f"ETA: {pasos} | Indice: {vtl.index} | Celda: {vtl.cell.coordinate}")
#                             return

#     def avanzar(self) -> None:
#         """checa si ya llego a su destino checa si se tiene que parar por si hay otro vehiculo ocupando la celda y sigue avanzando segun su ruta """
#         if self.arrived:
#             return

#         if not self.route:
#             self.arrived = True
#             return 

#         self.frenar()


#         if self.wait: 
#             return

#         next_step = self.route[0]

#         if next_step is not self.destination:
#             if self.detectarColision(next_step):
#                 return

#         self.cell = next_step
#         self.pos = next_step.coordinate 
#         self.route.pop(0)

#         if not self.route:
#             self.arrived =True
#             self.destination.add(self)
                
#     def frenar (self):
#         """este es para frenar si el semaforo esta enfrente o a lado y no esta en verde """
#         light =  self.current_light

#         self.wait = False

#         if light is None or not self.route:
#             return

#         next_step = self.route[0]

#         if light.light.name != "GREEN":
#             if light.cell is next_step:
#                 self.wait = True

#     def detectarColision(self, next_step: Cell) -> bool:
#         """Checa si un vehiculo viene enfrente en la misma celda (calles compartidas)"""
#         vehiculos = [a for a in next_step.agents
#             if isinstance(a, Vehicle) and a is not self]

#         if not vehiculos:
#             return False
        
#         if len(vehiculos) >= 2:
#             return True

#         otro = vehiculos[0]

#         x, y = self.cell.coordinate
#         nx, ny = next_step.coordinate

#         dx = nx - x
#         dy = ny - y

#         if not otro.route:
#             return True

#         ox, oy = otro.cell.coordinate
#         onx, ony = otro.route[0].coordinate

#         odx = onx - ox
#         ody = ony - oy
    
#         if dx == -odx and dy == -ody:
#             return False

#         return True


"""Vehicle agent definition for the PR-City Mesa multi-agent simulation."""

from __future__ import annotations
from typing import TYPE_CHECKING, List

from mesa.discrete_space import CellAgent, Cell

from agents.zeppelin import Zeppelin

from utils.logger import logger
if TYPE_CHECKING:
    from model.model import PRCityModel
    from model.map.cells import Side, Park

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
        self.route: list[Cell] = self.ask_for_directions()

    @property
    def capacity(self) -> int:
        """int: Maximum passenger capacity of the vehicle."""
        return self.__capacity

    @property
    def destination(self) -> Park:
        return self.__destination

    def ask_for_directions(self) -> List[Cell]:
        zeppelin: Zeppelin = self.model.agents.select(lambda a: isinstance(a, Zeppelin))[0]
        return zeppelin.calculate_path(True, self.cell, self.destination)

    def mandarETA (self) -> None:
        """checa si hay semaforo en las celdas de adelante o en las vecinas y manda el eta"""
        from agents.traffic_light import VTL
        self.current_light = None

        for pasos, cell in enumerate(self.route[:LIGHT_RANGE], start=1):
                for agent in cell.agents:
                    if isinstance(agent, VTL):
                            self.current_light = agent 
                            indice = agent.index
                            for vtl in self.model.agents:
                                if isinstance(vtl, VTL) and vtl.index == indice:
                                    vtl.receiveETA(pasos)
                                    print(f"ETA: {pasos} | Indice: {vtl.index} | Celda: {vtl.cell.coordinate}")
                            return

    def avanzar(self) -> None:
        """checa si ya llego a su destino checa si se tiene que parar por si hay otro vehiculo ocupando la celda y sigue avanzando segun su ruta """
        if self.arrived:
            return

        if not self.route:
            self.arrived = True
            return 

        self.frenar()


        if self.wait: 
            return

        next_step = self.route[0]

        if self.detectarPeaton(next_step):
            self.wait = True
            return 

        if next_step is not self.destination:
            if self.detectarColision(next_step):
                self.wait= True
                return

        try:
            self.cell = next_step
        except Exception as e:
            logger.error(e)
            logger.error(f"{self.unique_id =}")
            logger.error(f"{self.pos =}")
            logger.error(f"{next_step =}")
            logger.error(f"{self.cell =}")
            self.wait = True 
            return           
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
            if light.cell is next_step:
                self.wait = True

    def detectarColision(self, next_step: Cell) -> bool:
        """Checa si un vehiculo viene enfrente en la misma celda (calles compartidas)"""
        vehiculos = [a for a in next_step.agents
            if isinstance(a, Vehicle) and a is not self]

        if not vehiculos:
            return False
        
        if len(vehiculos) >= 2:
            return True


        otro = vehiculos[0]

        x, y = self.cell.coordinate
        nx, ny = next_step.coordinate

        dx = nx - x
        dy = ny - y

        if not otro.route:
            return True

        ox, oy = otro.cell.coordinate
        onx, ony = otro.route[0].coordinate

        odx = onx - ox
        ody = ony - oy
    
        if dx == -odx and dy == -ody:
            return False

        return True

    def detectarPeaton(self, next_step:Cell) -> bool:
        """Por si quiere pasar sobre un cruce detecte al peaton y pare"""
        from agents.pedestrian import Pedestrian

        if next_step.cell_type.name != "CROSSWALK":
            return False

        for agent in next_step.agents:
            if isinstance(agent,Pedestrian):
                return True

        return False 