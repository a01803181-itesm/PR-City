# """Entry point for running the PR-City Mesa multi-agent simulation."""

# from typing import Dict, Any
# import solara

# from mesa.discrete_space import PropertyLayer
# from mesa.visualization import SolaraViz, SpaceRenderer
# from mesa.visualization.components import PropertyLayerStyle, AgentPortrayalStyle    
# from mesa.visualization.utils import update_counter
# import matplotlib
# from matplotlib.colors import ListedColormap

# from agents.vehicle import Vehicle
# from agents.pedestrian import Pedestrian
# from agents.traffic_light import VTL
# from model.map.cells import CellType
# from model.model import PRCityModel


# model_params: Dict[str, Any] = {
#     "n_vehicles": {
#         "type": "SliderInt",
#         "value": 1,
#         "label": "Vehicles",
#         "min": 1,
#         "max": 19,
#         "step": 1,
#     },
#     "n_pedestrians": {
#         "type": "SliderInt",
#         "value": 1,
#         "label": "Pedestrians",
#         "min": 1,
#         "max": 20,
#         "step": 1,
#     },
# }

# cells: Dict[CellType, str] = {
#     CellType.PARK: "#F7951E",
#     CellType.CROSSWALK: "#B29062",
#     CellType.PAVEMENT: "#C7BFBF",
#     CellType.ROAD: "#2E3440",
#     CellType.MEDIAN_STRIP: "#5DA040",
#     CellType.BUILDING: "#00A8F3",
#     CellType.FOOTBRIDGE: "#A63126",
# }

# cell_types = { name: i for i, name in enumerate(cells) }
# colours = ListedColormap(list(cells.values()))

# def agentesEnMapa(agent):
#     if isinstance(agent, VTL):
#         colores_semaforo = {
#             "RED": "#FC1919",
#             "YELLOW": "#FAEE05",
#             "GREEN": "#15FA05",
#         }
#         return AgentPortrayalStyle(
#             color=colores_semaforo[agent.light.name],
#             marker="s",
#             size=30,
#             zorder=2,
#         )

#     return AgentPortrayalStyle(color="#4873FF" if isinstance(agent, Pedestrian) else "#444444", marker="o", size=30, zorder=3)

# if "coloresmapapr" not in matplotlib.colormaps:
#     matplotlib.colormaps.register(colours, name="coloresmapapr")

# def crearMapa(model):
#     mapa = PropertyLayer (
#         name= "mapa",
#         dimensions=(model.grid.width, model.grid.height),
#         default_value=0,
#         dtype=int,
#     )
#     for cell in model.grid._cells.values():
#         mapa.data[cell.coordinate] = cell_types[cell.cell_type]

#     model.grid.add_property_layer(mapa)

# class PRCityVisualization(PRCityModel):
#     def __init__(self, **kwargs):
#         kwargs.pop("scenario", None)
#         super().__init__(**kwargs)
#         crearMapa(self)

# @solara.component
# def MapaFinal(model):

#     update_counter.get()

#     renderer = SpaceRenderer(model, backend="matplotlib")
#     renderer.setup_agents(agentesEnMapa)
#     renderer.setup_propertylayer(
#         PropertyLayerStyle(
#             colormap="coloresmapapr",
#             vmin=0,
#             vmax=len(cells),
#             alpha=0.5,
#         )
#     )
#     renderer.render()

#     solara.FigureMatplotlib(
#         renderer.canvas.get_figure(),
#         format="png",
#         bbox_inches="tight",
#     )


# model = PRCityVisualization(n_vehicles=1, n_pedestrians=1)

# page = SolaraViz(
#     model,
#     components=[(MapaFinal, 0)],
#     model_params=model_params,
#     name="PR City Simulation",
#     play_interval=1000,
#     render_interval=1,
#     use_threads=False,
# )

# page

"""Entry point for running the PR-City Mesa multi-agent simulation."""

from typing import Dict, Any
import solara

from mesa.discrete_space import PropertyLayer
from mesa.visualization import SolaraViz, SpaceRenderer
from mesa.visualization.components import PropertyLayerStyle, AgentPortrayalStyle    
from mesa.visualization.utils import update_counter
import matplotlib
from matplotlib.colors import ListedColormap

from agents.vehicle import Vehicle
from agents.pedestrian import Pedestrian
from agents.traffic_light import VTL, PTL
from model.map.cells import CellType
from model.model import PRCityModel


model_params: Dict[str, Any] = {
    "n_vehicles": {
        "type": "SliderInt",
        "value": 100,
        "label": "Vehicles",
        "min": 1,
        "max": 200,
        "step": 1,
    },
    "n_pedestrians": {
        "type": "SliderInt",
        "value": 100,
        "label": "Pedestrians",
        "min": 1,
        "max": 1000,
        "step": 1,
    },
}

cells: Dict[CellType, str] = {
    CellType.PARK: "#F7951E",
    CellType.CROSSWALK: "#B29062",
    CellType.PAVEMENT: "#C7BFBF",
    CellType.ROAD: "#2E3440",
    CellType.MEDIAN_STRIP: "#5DA040",
    CellType.BUILDING: "#00A8F3",
    CellType.FOOTBRIDGE: "#A63126",
}

cell_types = { name: i for i, name in enumerate(cells) }
colours = ListedColormap(list(cells.values()))

def agentesEnMapa(agent):
    if isinstance(agent, (VTL, PTL)):
        colores_semaforo = {
            "RED": "#FC1919",
            "YELLOW": "#FAEE05",
            "GREEN": "#15FA05",
        }
        if isinstance(agent, VTL):
            return AgentPortrayalStyle(
            color=colores_semaforo[agent.light.name],
            marker="s",
            size=30,
            zorder=2,
        )

        if isinstance(agent, PTL):
            return AgentPortrayalStyle(
                color = colores_semaforo[agent.light.name],
                marker="^",
                size=30,
                zorder=2
            )

    return AgentPortrayalStyle(color="#4873FF" if isinstance(agent, Pedestrian) else "#444444", marker="o", size=30, zorder=3)

if "coloresmapapr" not in matplotlib.colormaps:
    matplotlib.colormaps.register(colours, name="coloresmapapr")

def crearMapa(model):
    mapa = PropertyLayer (
        name= "mapa",
        dimensions=(model.grid.width, model.grid.height),
        default_value=0,
        dtype=int,
    )
    for cell in model.grid._cells.values():
        mapa.data[cell.coordinate] = cell_types[cell.cell_type]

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
            vmax=len(cells),
            alpha=0.5,
        )
    )
    renderer.render()

    solara.FigureMatplotlib(
        renderer.canvas.get_figure(),
        format="png",
        bbox_inches="tight",
    )


model = PRCityVisualization(n_vehicles=1, n_pedestrians=1)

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