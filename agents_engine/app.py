"""Entry point for running the PR-City Mesa multi-agent simulation."""

from typing import Dict, Any

from mesa.visualization import SolaraViz, SpaceRenderer
from mesa.visualization.components import PropertyLayerStyle, AgentPortrayalStyle    
from mesa.discrete_space import PropertyLayer
from matplotlib.colors import ListedColormap
import matplotlib
from model.model import PRCityModel

from agents.traffic_light import VTL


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

cell_types = {
    "ROAD": 0,
    "CROSSWALK":1,
    "PARK": 2,
    "PAVEMENT":3,
    "MEDIAN_STRIP": 4,
    "BUILDING":5,
}


colores = ListedColormap([
    "#F5F5F5",
    "#F9AC06",
    "#F7FA46",
    "#F9063F",
    "#46FAEE",
    "#464CFA",
])

if "coloresmapapr" not in matplotlib.colormaps:
    matplotlib.colormaps.register(colores, name="coloresmapapr")

mapa = PropertyLayer (
    name= "mapa",
    dimensions=(model.grid.width, model.grid.height),
    default_value=0,
    dtype=int,
)

for cell in model.grid._cells.values():
    mapa.data[cell.coordinate] = cell_types[cell.cell_type.name]

model.grid.add_property_layer(mapa)

renderer = SpaceRenderer(model, backend="matplotlib")
renderer.setup_propertylayer(PropertyLayerStyle(colormap="coloresmapapr", vmin=0, vmax=5, alpha=0.5))
renderer.draw_propertylayer
renderer.render()


page = SolaraViz(
    model,
    renderer,
    model_params=model_params,
    name="PR City Simulation"
)

page