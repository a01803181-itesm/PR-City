from typing import Dict, List, Optional

from mesa import Model
from mesa.discrete_space import OrthogonalMooreGrid, Cell

from agents.vehicle import Vehicle
from model.map.factory import PRCityFactory
from model.map.cells import Road, Side
from utils.logger import logger

class PRCityModel(Model):
    __city_grid: OrthogonalMooreGrid

    def __init__(self, n_vehicles: int):
        super().__init__(rng=None)

        self.__city_grid = PRCityFactory.build_city(model=self, force_reload=True)
        self._spawn_vehicles(n_vehicles)

    def _spawn_vehicles(self, n_vehicles: int) -> List[Vehicle]:
        spawns: List[Vehicle] = []
        options: Dict[Road, Side] = {}
        for cell in self.__city_grid._celllist:
            side: Optional[Side] = self._validate_corner_road(cell, self.__city_grid.width, self.__city_grid.height)
            if side: options[cell] = side
        for _ in range(n_vehicles):
            spawn_cell, side = self.random.choice(list(options.items()))
            spawns.append(Vehicle(self, spawn_cell, side))
            del options[spawn_cell]
        for i, spawn in enumerate(spawns):
            logger.info(f"Vehicle {i + 1} {spawn = }")
        return spawns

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