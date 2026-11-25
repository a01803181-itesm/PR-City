"""Entry point for running the PR-City Mesa multi-agent simulation."""

from typing import Dict, Any
import solara

from mesa.visualization import SolaraViz, SpaceRenderer
from mesa.visualization.components import PropertyLayerStyle, AgentPortrayalStyle    
from mesa.discrete_space import PropertyLayer
from matplotlib.colors import ListedColormap
import matplotlib
from model.model import PRCityModel
from mesa.visualization.utils import update_counter
from agents.traffic_light import VTL


model_params: Dict[str, Any] = {
    "n_vehicles": {
        "type": "SliderInt",
        "value": 1,
        "label": "N. of vehicles",
        "min": 1,
        "max": 19,
        "step": 1,
    },
}

cell_types = {
    "ROAD": 0,
    "CROSSWALK":1,
    "PARK": 2,
    "PAVEMENT":3,
    "MEDIAN_STRIP": 4,
    "BUILDING": 5,
    "FOOTBRIDGE": 6,
}

def agentesEnMapa(agent):
    if isinstance(agent, VTL):
        colores_semaforo = {
            "RED": "#FC1919",
            "YELLOW": "#FAEE05",
            "GREEN": "#15FA05",
        }
        return AgentPortrayalStyle(
            color=colores_semaforo[agent.light.name],
            marker="s",
            size=30,
            zorder=2,
        )

    return AgentPortrayalStyle(color="#444444", marker="o", size=30, zorder=3)

colores = ListedColormap([
    "#F5F5F5",
    "#F9AC06",
    "#F7FA46",
    "#F9063F",
    "#46FAEE",
    "#464CFA",
    "#A046FA",
])

if "coloresmapapr" not in matplotlib.colormaps:
    matplotlib.colormaps.register(colores, name="coloresmapapr")

def crearMapa(model):
    mapa = PropertyLayer (
        name= "mapa",
        dimensions=(model.grid.width, model.grid.height),
        default_value=0,
        dtype=int,
    )
    for cell in model.grid._cells.values():
        mapa.data[cell.coordinate] = cell_types[cell.cell_type.name]

    model.grid.add_property_layer(mapa)

class PRCityVisualization(PRCityModel):
    def __init__(self, **kwargs):
        kwargs.pop("scenario", None)
        super().__init__(**kwargs)
        crearMapa(self)

@solara.component
def MapaFinal(model):

    update_counter.get()

    renderer = SpaceRenderer(model, backend="matplotlib")
    renderer.setup_agents(agentesEnMapa)
    renderer.setup_propertylayer(
        PropertyLayerStyle(
            colormap="coloresmapapr",
            vmin=0,
            vmax=5,
            alpha=0.5,
        )
    )
    renderer.render()

    solara.FigureMatplotlib(
        renderer.canvas.get_figure(),
        format="png",
        bbox_inches="tight",
    )


model = PRCityVisualization(n_vehicles=1)

page = SolaraViz(
    model,
    components=[(MapaFinal, 0)],
    model_params=model_params,
    name="PR City Simulation",
    play_interval=1000,
    render_interval=1,
    use_threads=False,
)

page