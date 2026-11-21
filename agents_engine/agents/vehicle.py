"""Vehicle agent definition for the PR-City Mesa multi-agent simulation."""

from __future__ import annotations
from typing import TYPE_CHECKING

from mesa.discrete_space import CellAgent, Cell

if TYPE_CHECKING:
    from model.model import PRCityModel
    from model.map.cells import Side, Park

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

    @property
    def capacity(self) -> int:
        """int: Maximum passenger capacity of the vehicle."""
        return self.__capacity

    @property
    def destination(self) -> Park:
        return self.__destination