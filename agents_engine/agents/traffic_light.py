from __future__ import annotations

from typing import TYPE_CHECKING

from mesa.discrete_space import Cell, FixedAgent
if TYPE_CHECKING:
    from mesa.model import Model

from model.map.cells import Side, TrafficLightColour

class TrafficLight(FixedAgent):
    __direction: Side
    __light: TrafficLightColour

    def __init__(
        self,
        model: Model,
        cell: Cell,
        direction: Side,
        light: TrafficLightColour = TrafficLightColour.YELLOW,
    ) -> None:
        super().__init__(model)
        self.cell = cell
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
    ...


class PTL(TrafficLight):
    ...