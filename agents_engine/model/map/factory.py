from __future__ import annotations

import json
from pathlib import Path
from random import Random
from typing import Any, Dict, Optional, Set, TYPE_CHECKING

from mesa.discrete_space import OrthogonalMooreGrid
from mesa.discrete_space.cell import Coordinate

from agents.traffic_light import VTL, PTL, TrafficLightColour
from model.map.cells import (
    Building,
    CellType,
    Crosswalk,
    MedianStrip,
    Park,
    Pavement,
    PRCityCell,
    Road,
    Side,
)
from utils.logger import SUCCESS, logger

if TYPE_CHECKING:
    from mesa.model import Model

MAP_WIDTH: int = 38
MAP_HEIGHT: int = 54
DEFAULT_CITY_JSON_PATH: Path = Path(__file__).resolve().parent / "city.json"

class PRCityFactory:
    __instance: Optional[PRCityFactory] = None
    __grid: Optional[OrthogonalMooreGrid] = None

    def __new__(cls) -> PRCityFactory:
        if cls.__instance is None:
            cls.__instance = super().__new__(cls)
        return cls.__instance

    @staticmethod
    def _parse_side(value: str) -> Side:
        try:
            return Side[value]
        except KeyError as exc:
            raise ValueError(f"Invalid Side value '{value}'. Expected one of {[s.name for s in Side]}.") from exc

    @staticmethod
    def _parse_borders(raw_borders: list[str] | None) -> Set[Side]:
        if not raw_borders:
            return set()
        return {PRCityFactory._parse_side(b) for b in raw_borders}

    @staticmethod
    def _parse_colour(value: str) -> TrafficLightColour:
        try:
            return TrafficLightColour[value]
        except KeyError as exc:
            raise ValueError(
                f"Invalid TrafficLightColour '{value}'. Expected one of {[c.name for c in TrafficLightColour]}."
            ) from exc

    @classmethod
    def _build_cell(
        cls,
        cell_data: Dict[str, Any],
        model: Optional[Model] = None,
    ) -> PRCityCell:
        raw_coord = cell_data.get("coordinate")
        if not isinstance(raw_coord, list) or len(raw_coord) != 2:
            raise ValueError(f"Invalid cell coordinate: {raw_coord}")
        coordinate: Coordinate = (int(raw_coord[0]), int(raw_coord[1]))

        raw_type = cell_data.get("cell_type", "ROAD")
        try:
            cell_type = CellType[raw_type]
        except KeyError as exc:
            raise ValueError(
                f"Invalid cell_type '{raw_type}' at {coordinate}. Expected one of {[t.name for t in CellType]}."
            ) from exc

        borders: Set[Side] = cls._parse_borders(cell_data.get("borders"))

        if cell_type == CellType.PARK:
            index = int(cell_data.get("index", 1))
            capacity = int(cell_data.get("capacity", 5))
            return Park(
                coordinate=coordinate,
                borders=borders,
                index=index,
                capacity=capacity,
            )

        if cell_type == CellType.CROSSWALK:
            ped_flow_str = cell_data.get("pedestrian_flow") or "X_POSITIVE"
            pedestrian_flow = cls._parse_side(ped_flow_str)

            raw_veh_flows = cell_data.get("vehicular_flows", cell_data.get("vehicular_flow", []))
            if isinstance(raw_veh_flows, str):
                raw_veh_flows = [raw_veh_flows]
            vehicular_flows: Set[Side] = {cls._parse_side(f) for f in raw_veh_flows if f}

            vtl_obj: Optional[VTL] = None
            vtl_data = cell_data.get("vtl")
            if isinstance(vtl_data, dict) and vtl_data.get("enabled", True):
                vtl_dir = cls._parse_side(vtl_data.get("direction", "Z_POSITIVE"))
                vtl_light = cls._parse_colour(vtl_data.get("light", "GREEN"))
                vtl_obj = VTL(direction=vtl_dir, light=vtl_light, model=model)

            cell = Crosswalk(
                coordinate=coordinate,
                borders=borders,
                pedestrian_flow=pedestrian_flow,
                vehicular_flows=vehicular_flows,
                vtl=vtl_obj,
            )
            if vtl_obj is not None:
                vtl_obj.cell = cell
            return cell

        if cell_type == CellType.PAVEMENT:
            flow_str = cell_data.get("flow") or "Z_POSITIVE"
            flow = cls._parse_side(flow_str)

            ptl_obj: Optional[PTL] = None
            ptl_data = cell_data.get("ptl")
            if isinstance(ptl_data, dict) and ptl_data.get("enabled", True):
                ptl_dir = cls._parse_side(ptl_data.get("direction", "X_POSITIVE"))
                ptl_light = cls._parse_colour(ptl_data.get("light", "GREEN"))
                ptl_obj = PTL(direction=ptl_dir, light=ptl_light, model=model)

            cell = Pavement(
                coordinate=coordinate,
                borders=borders,
                flow=flow,
                ptl=ptl_obj,
            )
            if ptl_obj is not None:
                ptl_obj.cell = cell
            return cell

        if cell_type == CellType.ROAD:
            raw_flows = cell_data.get("flow", [])
            if isinstance(raw_flows, str):
                raw_flows = [raw_flows]
            flows: Set[Side] = {cls._parse_side(f) for f in raw_flows if f}

            vtl_obj = None
            vtl_data = cell_data.get("vtl")
            if isinstance(vtl_data, dict) and vtl_data.get("enabled", True):
                vtl_dir = cls._parse_side(vtl_data.get("direction", "Z_POSITIVE"))
                vtl_light = cls._parse_colour(vtl_data.get("light", "GREEN"))
                vtl_obj = VTL(direction=vtl_dir, light=vtl_light, model=model)

            cell = Road(
                coordinate=coordinate,
                borders=borders,
                flow=flows,
                vtl=vtl_obj,
            )
            if vtl_obj is not None:
                vtl_obj.cell = cell
            return cell

        if cell_type == CellType.MEDIAN_STRIP:
            return MedianStrip(
                coordinate=coordinate,
                borders=borders,
            )

        if cell_type == CellType.BUILDING:
            return Building(
                coordinate=coordinate,
                borders=borders,
            )

        raise ValueError(f"Unhandled CellType: {cell_type}")

    @classmethod
    def build_city(
        cls,
        json_path: Optional[Path | str] = None,
        model: Optional[Model] = None,
        force_reload: bool = False,
    ) -> OrthogonalMooreGrid:
        instance = cls()
        if instance.__grid is not None and not force_reload:
            return instance.__grid

        rng = model.random if model is not None and hasattr(model, "random") else Random()
        target_path = Path(json_path) if json_path is not None else DEFAULT_CITY_JSON_PATH
        if not target_path.exists() or target_path.stat().st_size == 0:
            logger.warning(
                f"City configuration file '{target_path}' is missing or empty. "
                f"Generating default {MAP_WIDTH}x{MAP_HEIGHT} Road grid."
            )
            grid = OrthogonalMooreGrid((MAP_WIDTH, MAP_HEIGHT), torus=True, random=rng)
            for coord in list(grid._cells.keys()):
                grid._cells[coord] = Road(coordinate=coord, borders=set(), flow=set())
            grid._celllist = list(grid._cells.values())
            grid._connect_cells()
            instance.__grid = grid
            return instance.__grid

        with target_path.open("r", encoding="utf-8") as file:
            data = json.load(file)

        width = int(data.get("width", MAP_WIDTH))
        height = int(data.get("height", MAP_HEIGHT))
        torus = bool(data.get("torus", True))

        grid = OrthogonalMooreGrid((width, height), torus=torus, random=rng)

        for x in range(width):
            for z in range(height):
                coord: Coordinate = (x, z)
                grid._cells[coord] = Road(coordinate=coord, borders=set(), flow=set())

        raw_cells = data.get("cells", [])
        loaded_count = 0
        for cell_entry in raw_cells:
            custom_cell = cls._build_cell(cell_entry, model=model)
            x, z = custom_cell.coordinate
            if 0 <= x < width and 0 <= z < height:
                grid._cells[(x, z)] = custom_cell
                loaded_count += 1
            else:
                logger.warning(
                    f"Skipping out-of-bounds cell at {custom_cell.coordinate} "
                    f"for grid dimensions ({width}, {height})."
                )

        grid._celllist = list(grid._cells.values())
        grid._connect_cells()

        instance.__grid = grid
        logger.log(
            SUCCESS,
            f"PRCityFactory built {width}x{height} OrthogonalMooreGrid (torus={torus}) with {loaded_count} configured cells.",
        )
        return instance.__grid
