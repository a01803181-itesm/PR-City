from __future__ import annotations
from collections import deque
from typing import TYPE_CHECKING, List, Set

from mesa.discrete_space import FixedAgent, Cell

from model.map.cells import CellType
from utils.logger import logger

if TYPE_CHECKING:
    from model.model import PRCityModel

class Zeppelin(FixedAgent):
    def __init__(self, model: PRCityModel) -> None:
        super().__init__(model)
        self.pos = model.grid.width // 2, model.grid.height // 2
        logger.info(f"Zeppelin location: {self.pos}")

    def calculate_path(self, origin: Cell, destination: Cell) -> List[Cell]:
        visited: Set[Cell] = { origin }
        queue = deque([(origin, [])])

        while queue:
            current, path = queue.popleft()

            if current == destination: 
                return path

            for neighbour in self._neighbours(current):
                if neighbour in visited:
                    continue

                visited.add(neighbour)
                queue.append((neighbour, path + [neighbour]))

        return []

    def _neighbours(self, cell: Cell) ->list[Cell]: 
            """Ya checa en que direccion debe de ir y checa si las celdas son para que pueda manejar en """
            from model.map.cells import Side, Road
            result= []
    
            directions = {
                (1, 0): Side.X_POSITIVE,
                (-1, 0): Side.X_NEGATIVE,
                (0, 1): Side.Z_POSITIVE,
                (0, -1): Side.Z_NEGATIVE,
            }
    
            for neighbour in cell.neighborhood:
                calle = neighbour.cell_type.name in (CellType.ROAD, CellType.CROSSWALK or CellType.FOOTBRIDGE) or neighbour is self.destination
                
                if not calle:
                    continue
    
                ladox = neighbour.coordinate[0] - cell.coordinate[0]
                ladoz = neighbour.coordinate[1] - cell.coordinate[1]
    
                steps = directions.get((ladox, ladoz))
    
                if steps is None:
                    continue
    
                if isinstance(cell, Road) and steps not in cell.flow:
                    continue
    
                result.append(neighbour)
    
            return result