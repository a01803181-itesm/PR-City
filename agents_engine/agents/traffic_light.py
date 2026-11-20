from __future__ import annotations

from enum import Enum
from typing import Optional, TYPE_CHECKING

from mesa.discrete_space import CellAgent

if TYPE_CHECKING:
    from mesa.model import Model
    from model.map.cells import Side

class TrafficLightColour(Enum):
    GREEN = 1
    YELLOW = 2
    RED = 3

class TrafficLight(CellAgent):
    __direction: Side
    __light: TrafficLightColour

    def __init__(
        self,
        direction: Side,
        light: TrafficLightColour = TrafficLightColour.YELLOW,
        model: Optional[Model] = None,
    ) -> None:
        if model is not None:
            super().__init__(model)
        else:
            self.model = None
            self.unique_id = None
            self.pos = None
            self._mesa_cell = None
        self.__direction = direction
        self.__light = light

    @property
    def direction(self) -> Side:
        return self.__direction

    @property
    def light(self) -> TrafficLightColour:
        return self.__light

    def change_light(self, colour: TrafficLightColour) -> None:
        self.__light = colour


class VTL(TrafficLight):
    def __init__(
        self,
        direction: Side,
        light: TrafficLightColour = TrafficLightColour.YELLOW,
        model: Optional[Model] = None,
    ) -> None:
        super().__init__(direction=direction, light=light, model=model)


class PTL(TrafficLight):
    def __init__(
        self,
        direction: Side,
        light: TrafficLightColour = TrafficLightColour.YELLOW,
        model: Optional[Model] = None,
    ) -> None:
        super().__init__(direction=direction, light=light, model=model)
