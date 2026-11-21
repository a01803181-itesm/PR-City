"""Entry point for running the PR-City Mesa multi-agent simulation."""

from typing import Dict, Any

from mesa.visualization import SolaraViz, SpaceRenderer

from model.model import PRCityModel

model_params: Dict[str, Any] = {
    "n_vehicles": {
        "type": "SliderInt",
        "value": 10,
        "label": "N. of vehicles",
        "min": 1,
        "max": 19,
        "step": 1,
    },
}

model: PRCityModel = PRCityModel(n_vehicles=10)

renderer = (
    SpaceRenderer(model, backend="matplotlib")
    .render()
)

page = SolaraViz(
    model,
    renderer,
    model_params=model_params,
    name="PR City Simulation"
)

page