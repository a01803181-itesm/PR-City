from __future__ import annotations
from typing import TYPE_CHECKING

from mesa.discrete_space import CellAgent, Cell

if TYPE_CHECKING:
    from model.model import PRCityModel
    from model.map.cells import Side

class Vehicle(CellAgent):
    __capacity: int
    direction: Side

    def __init__(
        self,
        model: PRCityModel,
        cell: Cell,
        direction: Side,
        capacity: int = 4,
    ) -> None:
        super().__init__(model)
        self.pos = cell.coordinate
        self.__capacity = capacity
        self.cell = cell
        self.direction = direction

    @property
    def capacity(self) -> int:
        return self.__capacity