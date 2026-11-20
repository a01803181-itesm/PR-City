"""Traffic light agent definitions (VTL and PTL) for the PR-City simulation."""

from __future__ import annotations

from typing import TYPE_CHECKING

from mesa.discrete_space import Cell, FixedAgent

if TYPE_CHECKING:
    from mesa.model import Model

from model.map.cells import Side, TrafficLightColour


class TrafficLight(FixedAgent):
    """Base immobile reactive traffic light agent fixed to a grid cell.

    Attributes:
        cell (Cell): Discrete grid cell to which the traffic light is permanently fixed.
    """

    __direction: Side
    __light: TrafficLightColour

    def __init__(
        self,
        model: Model,
        cell: Cell,
        direction: Side,
        light: TrafficLightColour = TrafficLightColour.YELLOW,
    ) -> None:
        """Initialises a TrafficLight agent on a fixed cell.

        Args:
            model (Model): The Mesa model instance managing this agent.
            cell (Cell): The grid cell where the traffic light is installed.
            direction (Side): The direction the traffic light faces.
            light (TrafficLightColour, optional): Initial signal colour.
                Defaults to TrafficLightColour.YELLOW.
        """
        super().__init__(model)
        self.cell = cell
        self.__direction = direction
        self.__light = light

    @property
    def direction(self) -> Side:
        """Side: The cardinal direction this traffic light faces."""
        return self.__direction

    @property
    def light(self) -> TrafficLightColour:
        """TrafficLightColour: Current active signal colour of the traffic light."""
        return self.__light

    def change_light(self, colour: TrafficLightColour) -> None:
        """Updates the active signal colour of the traffic light.

        Args:
            colour (TrafficLightColour): New traffic light colour to display.
        """
        self.__light = colour


class VTL(TrafficLight):
    """Vehicular Traffic Light (VTL) regulating vehicular flow on roads and crosswalks."""

    ...


class PTL(TrafficLight):
    """Pedestrian Traffic Light (PTL) regulating pedestrian crossings on pavements."""

    ...
