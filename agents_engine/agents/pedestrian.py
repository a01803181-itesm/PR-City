# """Pedestrian agent definition for the PR-City Mesa multi-agent simulation."""

# from __future__ import annotations
# from typing import TYPE_CHECKING, List
# from collections import deque

# from mesa.discrete_space import CellAgent, Cell

# from agents.zeppelin import Zeppelin
# if TYPE_CHECKING:
#     from model.model import PRCityModel
#     from model.map.cells import Side, Park

# WALKABLE = ("PAVEMENT", "CROSSWALK", "FOOTBRIDGE")

# LIGHT_RANGE = 5  # Route cells ahead that are scanned for a pedestrian light

# class Pedestrian(CellAgent):
#     """Mobile pedestrian agent that follows a BFS route over walkable cells in PR-City.

#     Every tick the pedestrian applies its rules in priority order:

#     1. Stand still if the next cell is guarded by a pedestrian light that is not
#        green, if the next cell already holds its maximum number of pedestrians,
#        or if the destination has already been reached.
#     2. (Not used: the pedestrian follows a route, so it never turns at random.)
#     3. Otherwise, walk one step along the route.

#     Attributes:
#         direction (Side): Current heading of the pedestrian on the XZ grid.
#         pos (Coordinate): Current logical grid coordinate of the pedestrian.
#         cell (Cell): Discrete grid cell currently occupied by the pedestrian.
#         route (list[Cell]): Remaining cells to walk through, next step first.
#         arrived (bool): Whether the pedestrian has reached its destination.
#         wait (bool): Whether the pedestrian is standing still this tick.
#         current_light (PTL | None): Pedestrian traffic light being watched, if any.
#     """

#     direction: Side
#     __destination: Park

#     def __init__(
#         self,
#         model: PRCityModel,
#         cell: Cell,
#         direction: Side,
#         destination: Park,
#     ) -> None:
#         """Initialises a Pedestrian agent and computes its route.

#         Args:
#             model (PRCityModel): The Mesa model instance managing this agent.
#             cell (Cell): Initial grid cell where the pedestrian spawns.
#             direction (Side): Initial facing direction of the pedestrian.
#             destination (Park): Park the pedestrian is walking to.
#         """
#         super().__init__(model)
#         self.pos = cell.coordinate
#         self.cell = cell
#         self.direction = direction
#         self.__destination = destination
#         self.current_light = None
#         self.wait = False
#         self.route: list[Cell] = self.ask_for_directions()
#         self.arrived = not self.route

#     def ask_for_directions(self) -> List[Cell]:
#         zeppelin: Zeppelin = self.model.agents.select(lambda a: isinstance(a, Zeppelin))[0]
#         return zeppelin.calculate_path(False, self.cell, self.__destination)
    
#     @property
#     def destination(self) -> Park:
#         """Park: Destination the pedestrian is walking to."""
#         return self.__destination

#     def step(self) -> None:
#         """Applies the pedestrian rules in priority order (rule 1, then rule 3)."""
#         if self.arrived:
#             self.stand()
#             return

#         self.turn(self._side_between(self.cell, self.route[0]))
#         self.mandarETA()

#         if self._light_blocks() or self._crowd_blocks():
#             self.stand()
#         else:
#             self.walk()

#     def turn(self, side: Side) -> None:
#         """Turns the pedestrian to face the given side.

#         Args:
#             side (Side): New heading of the pedestrian.
#         """
#         self.direction = side

#     def walk(self) -> None:
#         """Moves the pedestrian one cell along its route.

#         If the next cell already holds its maximum number of pedestrians, the
#         pedestrian stands still instead.
#         """
#         if self._crowd_blocks():
#             self.stand()
#             return

#         self.wait = False

#         next_step = self.route[0]
#         self.cell = next_step
#         self.pos = next_step.coordinate
#         self.route.pop(0)

#         if not self.route:
#             self.arrived = True
#             self.destination.add(self)

#     def stand(self) -> None:
#         """Keeps the pedestrian still in its current cell for this tick."""
#         self.wait = True

#     def mandarETA(self) -> None:
#         """Looks ahead for a pedestrian light and sends it this pedestrian's ETA."""
#         from agents.traffic_light import PTL
#         self.current_light = None

#         for pasos, cell in enumerate(self.route[:LIGHT_RANGE], start=1):
#             celdas = [cell] + list(cell.neighborhood)

#             for celda in celdas:
#                 for agent in celda.agents:
#                     if isinstance(agent, PTL):
#                         agent.receiveETA(pasos)
#                         self.current_light = agent
#                         return

#     def _light_blocks(self) -> bool:
#         """Rule 1a: checks if a light that is not green guards the next step.

#         Returns:
#             bool: True if the pedestrian must wait for the light.
#         """
#         light = self.current_light
#         if light is None:
#             return False

#         next_step = self.route[0]
#         guards_next_step = light.cell is next_step or light.cell in next_step.neighborhood
#         return light.light.name != "GREEN" and guards_next_step

#     def _crowd_blocks(self) -> bool:
#         """Rule 1b: checks if the next cell already holds its maximum of pedestrians.

#         Cells without a pedestrian limit (such as a Park) never block.

#         Returns:
#             bool: True if the pedestrian must wait because the next cell is full.
#         """
#         return getattr(self.route[0], "is_crowded", False)

#     def _side_between(self, origin: Cell, target: Cell) -> Side | None:
#         """Gives the side of ``origin`` where an adjacent ``target`` cell lies.

#         Args:
#             origin (Cell): Cell the movement starts from.
#             target (Cell): Adjacent cell the movement ends at.

#         Returns:
#             Side | None: The side, or None if the cells are not orthogonal neighbors.
#         """
#         from model.map.cells import Side

#         sides = {
#             (1, 0): Side.X_POSITIVE,
#             (-1, 0): Side.X_NEGATIVE,
#             (0, 1): Side.Z_POSITIVE,
#             (0, -1): Side.Z_NEGATIVE,
#         }
#         dx = target.coordinate[0] - origin.coordinate[0]
#         dz = target.coordinate[1] - origin.coordinate[1]
#         return sides.get((dx, dz))
"""Pedestrian agent definition for the PR-City Mesa multi-agent simulation."""

from __future__ import annotations
from typing import TYPE_CHECKING, List
from collections import deque

from mesa.discrete_space import CellAgent, Cell

from utils.logger import logger
from agents.zeppelin import Zeppelin
if TYPE_CHECKING:
    from model.model import PRCityModel
    from model.map.cells import Side, Park

WALKABLE = ("PAVEMENT", "CROSSWALK", "FOOTBRIDGE")

LIGHT_RANGE = 5  # Route cells ahead that are scanned for a pedestrian light

class Pedestrian(CellAgent):
    """Mobile pedestrian agent that follows a BFS route over walkable cells in PR-City.

    Every tick the pedestrian applies its rules in priority order:

    1. Stand still if the next cell is guarded by a pedestrian light that is not
       green, if the next cell already holds its maximum number of pedestrians,
       or if the destination has already been reached.
    2. (Not used: the pedestrian follows a route, so it never turns at random.)
    3. Otherwise, walk one step along the route.

    Attributes:
        direction (Side): Current heading of the pedestrian on the XZ grid.
        pos (Coordinate): Current logical grid coordinate of the pedestrian.
        cell (Cell): Discrete grid cell currently occupied by the pedestrian.
        route (list[Cell]): Remaining cells to walk through, next step first.
        arrived (bool): Whether the pedestrian has reached its destination.
        wait (bool): Whether the pedestrian is standing still this tick.
        current_light (PTL | None): Pedestrian traffic light being watched, if any.
    """

    direction: Side
    __destination: Park
    __walk_countdown: int

    def __init__(
        self,
        model: PRCityModel,
        cell: Cell,
        direction: Side,
        destination: Park,
    ) -> None:
        """Initialises a Pedestrian agent and computes its route.

        Args:
            model (PRCityModel): The Mesa model instance managing this agent.
            cell (Cell): Initial grid cell where the pedestrian spawns.
            direction (Side): Initial facing direction of the pedestrian.
            destination (Park): Park the pedestrian is walking to.
        """
        super().__init__(model)
        self.pos = cell.coordinate
        self.cell = cell
        self.direction = direction
        self.__destination = destination
        self.current_light = None
        self.wait = False
        self.route: list[Cell] = self.ask_for_directions()
        self.arrived = not self.route
        self.__walk_countdown = 3

    def ask_for_directions(self) -> List[Cell]:
        zeppelin: Zeppelin = self.model.agents.select(lambda a: isinstance(a, Zeppelin))[0]
        return zeppelin.calculate_path(False, self.cell, self.__destination)
    
    @property
    def destination(self) -> Park:
        """Park: Destination the pedestrian is walking to."""
        return self.__destination

    def step(self) -> None:
        """Applies the pedestrian rules in priority order (rule 1, then rule 3)."""
        if self.__walk_countdown:
            self.__walk_countdown -= 1
            return

        self.__walk_countdown = 3

        if self.arrived:
            self.stand()
            return

        self.turn(self._side_between(self.cell, self.route[0]))

        if self._light_blocks() or self._crowd_blocks() or self.detectarVehiculo():
            self.stand()
        else:
            self.walk()

    def turn(self, side: Side) -> None:
        """Turns the pedestrian to face the given side.

        Args:
            side (Side): New heading of the pedestrian.
        """
        self.direction = side

    def walk(self) -> None:
        """Moves the pedestrian one cell along its route.

        If the next cell already holds its maximum number of pedestrians, the
        pedestrian stands still instead.
        """
        # if self._crowd_blocks():
        #     self.stand()
        #     return
        if len(self.route) == 0: return

        self.wait = False

        if self.unique_id == 29: logger.info(f"{len(self.route) = }, {self.unique_id = }")
        next_step = self.route[0]
        self.cell = next_step
        self.pos = next_step.coordinate
        self.route.pop(0)

        if not self.route:
            self.arrived = True
            self.destination.add(self)

    def stand(self) -> None:
        """Keeps the pedestrian still in its current cell for this tick."""
        self.wait = True

    def mandarETA(self) -> None:
        """Looks ahead for a pedestrian light and sends it this pedestrian's ETA."""
        from agents.traffic_light import PTL
        self.current_light = None

        for pasos, cell in enumerate(self.route[:LIGHT_RANGE], start=1):
                for agent in cell.agents:
                    if isinstance(agent, PTL):
                        self.current_light = agent
                        agent.receiveETA(pasos)


    def _light_blocks(self) -> bool:
        """Rule 1a: checks if a light that is not green guards the next step.

        Returns:
            bool: True if the pedestrian must wait for the light.
        """
        light = self.current_light
        if light is None:
            return False

        next_step = self.route[0]
        guards_next_step = light.cell is next_step or light.cell in next_step.neighborhood
        return light.light.name != "GREEN" and guards_next_step

    def _crowd_blocks(self) -> bool:
        """Rule 1b: checks if the next cell already holds its maximum of pedestrians.

        Cells without a pedestrian limit (such as a Park) never block.

        Returns:
            bool: True if the pedestrian must wait because the next cell is full.
        """
        return getattr(self.route[0], "is_crowded", False)

    def _side_between(self, origin: Cell, target: Cell) -> Side | None:
        """Gives the side of ``origin`` where an adjacent ``target`` cell lies.

        Args:
            origin (Cell): Cell the movement starts from.
            target (Cell): Adjacent cell the movement ends at.

        Returns:
            Side | None: The side, or None if the cells are not orthogonal neighbors.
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

    def detectarVehiculo(self)-> bool:
        from agents.vehicle import Vehicle

        if not self.route:
            return False

        next_step = self.route[0]
        if next_step.cell_type.name != "CROSSWALK":
            return False

        for agent in next_step.agents:
            if isinstance(agent, Vehicle):
                return True 
        return False 