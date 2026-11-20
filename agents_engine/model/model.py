from typing import Dict, List, Optional, Tuple

from mesa import Model
from mesa.discrete_space import OrthogonalMooreGrid, Cell

from agents.vehicle import Vehicle
from agents.traffic_light import VTL, TrafficLightColour
from model.map.factory import PRCityFactory
from model.map.cells import Road, Side, Crosswalk
from utils.logger import logger

class PRCityModel(Model):
    __city_grid: OrthogonalMooreGrid

    def __init__(self, n_vehicles: int):
        super().__init__(rng=None)

        self.__city_grid = PRCityFactory.build_city(rng=self.random, force_reload=True)
        spawn_cells, spawn_directions, capacities = self._spawn_vehicles(n_vehicles)
        Vehicle.create_agents(model=self, n=n_vehicles, cell=spawn_cells, direction=spawn_directions, capacity=capacities)
        print()
        vtl_cells, vtl_directions, vtl_light_colours = self._collect_vtl_data()
        VTL.create_agents(model=self, n=len(vtl_cells), cell=vtl_cells, direction=vtl_directions, light=vtl_light_colours)

    def _collect_vtl_data(self) -> Tuple[List[Cell], List[Side], List[TrafficLightColour]]:
        cells: List[Cell] = []
        vtl_directions: List[Side] = []
        vtl_light_colours: List[TrafficLightColour] = []

        for cell in self.__city_grid._celllist:
            if isinstance(cell, (Crosswalk, Road)) and cell.vtl_spec:
                cells.append(cell)
                vtl_directions.append(cell.vtl_spec.direction)
                vtl_light_colours.append(cell.vtl_spec.initial_light)
                logger.info(f"VTL {len(cells)} | Coords{cell.coordinate}. Direction: {cell.vtl_spec.direction}. Light Colour: {cell.vtl_spec.initial_light}")
        return cells, vtl_directions, vtl_light_colours

    def _spawn_vehicles(self, n_vehicles: int) -> Tuple[List[Cell], List[Side], List[int]]:
        spawn_cells: List[Cell] = []
        spawn_directions: List[Side] = []
        capacities: List[int] = [4 for _ in range(n_vehicles)]

        options: Dict[Road, Side] = {}
        for cell in self.__city_grid._celllist:
            side: Optional[Side] = self._validate_corner_road(cell, self.__city_grid.width, self.__city_grid.height)
            if side: options[cell] = side
        for i in range(n_vehicles):
            spawn_cell, side = self.random.choice(list(options.items()))
            spawn_cells.append(spawn_cell)
            spawn_directions.append(side)
            del options[spawn_cell]
            logger.info(f"Vehicle {i + 1} | Coords{spawn_cell.coordinate}, Direction: {spawn_directions[i]}, Capacity: {capacities[i]}")
        return spawn_cells, spawn_directions, capacities

    def _validate_corner_road(self, cell: Cell, grid_width: int, grid_height: int) -> Optional[Side]:
        if isinstance(cell, Road):
            if cell.coordinate[0] == 0 and Side.X_POSITIVE in cell.flow:
                return Side.X_POSITIVE
            if cell.coordinate[0] == grid_width - 1 and Side.X_NEGATIVE in cell.flow:
                return Side.X_NEGATIVE
            if cell.coordinate[1] == 0 and Side.Z_NEGATIVE in cell.flow:
                return Side.Z_NEGATIVE
            if cell.coordinate[1] == grid_height - 1 and Side.Z_POSITIVE in cell.flow:
                return Side.Z_POSITIVE
        return None