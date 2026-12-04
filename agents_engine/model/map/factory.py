"""Singleton factory for constructing the PR-City Mesa ``OrthogonalMooreGrid``.

Reads a JSON map configuration (``city.json``) exported by the interactive
``draw-editor`` and instantiates every coordinate with its specialized
``PRCityCell`` subclass, borders, directional flows, and traffic light specs.
"""

from __future__ import annotations

import json
from pathlib import Path
from random import Random
from typing import Any, Dict, List, Optional, Set

from mesa.discrete_space import OrthogonalMooreGrid
from mesa.discrete_space.cell import Coordinate

from model.map.cells import (
    Building,
    CellType,
    Crosswalk,
    Footbridge,
    MedianStrip,
    Park,
    Pavement,
    PRCityCell,
    Road,
    Side,
    TrafficLightColour,
    TrafficLightSpec,
    VTLPTLGroup,
)
from utils.logger import SUCCESS, logger

MAP_WIDTH: int = 38
MAP_HEIGHT: int = 54
DEFAULT_CITY_JSON_PATH: Path = Path(__file__).resolve().parent / "city.json"


class PRCityFactory:
    """Singleton factory that builds and caches the PR-City ``OrthogonalMooreGrid``."""

    __instance: Optional[PRCityFactory] = None
    __grid: Optional[OrthogonalMooreGrid] = None
    __vtl_groups: List[Set[int]] = []
    __vtl_ptl_groups: List[VTLPTLGroup] = []

    def __new__(cls) -> PRCityFactory:
        """Ensures only a single ``PRCityFactory`` instance exists."""
        if cls.__instance is None:
            cls.__instance = super().__new__(cls)
        return cls.__instance

    @classmethod
    def get_vtl_groups(cls) -> List[Set[int]]:
        """Returns the parsed VTL-only coordination groups from the loaded city map.

        Returns:
            List[Set[int]]: List of sets, where each set holds the shared VTL indices
            that coordinate to prevent vehicular collisions.
        """
        instance = cls()
        return [set(group) for group in instance.__vtl_groups]

    @classmethod
    def get_vtl_ptl_groups(cls) -> List[VTLPTLGroup]:
        """Returns the parsed mixed VTL-PTL coordination groups from the loaded city map.

        Returns:
            List[VTLPTLGroup]: List of ``VTLPTLGroup`` objects pairing sets of VTL
            indices with sets of PTL indices.
        """
        instance = cls()
        return [
            VTLPTLGroup(vtl_indices=set(g.vtl_indices), ptl_indices=set(g.ptl_indices))
            for g in instance.__vtl_ptl_groups
        ]

    @staticmethod
    def _parse_side(value: str) -> Side:
        """Converts a string side name into a ``Side`` enum member.

        Args:
            value (str): Side identifier (e.g., ``"X_POSITIVE"``, ``"Z_NEGATIVE"``).

        Returns:
            Side: Corresponding ``Side`` enum value.

        Raises:
            ValueError: If ``value`` is not a valid ``Side`` member name.
        """
        try:
            return Side[value]
        except KeyError as exc:
            raise ValueError(
                f"Invalid Side value '{value}'. Expected one of {[s.name for s in Side]}."
            ) from exc

    @staticmethod
    def _parse_borders(raw_borders: list[str] | None) -> Set[Side]:
        """Parses a list of border side names into a ``Set[Side]``.

        Args:
            raw_borders (list[str] | None): List of side strings or ``None``.

        Returns:
            Set[Side]: Set of parsed ``Side`` borders.
        """
        if not raw_borders:
            return set()
        return {PRCityFactory._parse_side(b) for b in raw_borders}

    @staticmethod
    def _parse_colour(value: str) -> TrafficLightColour:
        """Converts a string colour name into a ``TrafficLightColour`` enum member.

        Args:
            value (str): Colour identifier (``"GREEN"``, ``"YELLOW"``, or ``"RED"``).

        Returns:
            TrafficLightColour: Corresponding signal colour enum value.

        Raises:
            ValueError: If ``value`` is not a valid ``TrafficLightColour`` member name.
        """
        try:
            return TrafficLightColour[value]
        except KeyError as exc:
            raise ValueError(
                f"Invalid TrafficLightColour '{value}'. "
                f"Expected one of {[c.name for c in TrafficLightColour]}."
            ) from exc

    @classmethod
    def _parse_light_spec(
        cls,
        light_data: Any,
        default_dir: str,
        default_light: str = "YELLOW",
        allow_yellow: bool = True,
    ) -> Optional[TrafficLightSpec]:
        """Parses a JSON traffic light dictionary into a ``TrafficLightSpec``.

        Args:
            light_data (Any): Raw ``vtl`` or ``ptl`` JSON field from a cell entry.
            default_dir (str): Fallback ``Side`` name if ``direction`` is omitted.
            default_light (str): Default colour string if omitted (``"YELLOW"`` for VTL,
                ``"GREEN"`` for PTL).
            allow_yellow (bool): When ``False`` (for PTLs), maps ``YELLOW`` to ``GREEN``.

        Returns:
            Optional[TrafficLightSpec]: Parsed specification if enabled, or ``None``.
        """
        if not isinstance(light_data, dict) or not light_data.get("enabled", True):
            return None
        colour = cls._parse_colour(light_data.get("light", default_light))
        if not allow_yellow and colour == TrafficLightColour.YELLOW:
            colour = TrafficLightColour.GREEN
        return TrafficLightSpec(
            direction=cls._parse_side(light_data.get("direction", default_dir)),
            initial_light=colour,
            index=int(light_data.get("index", 0)),
        )

    @classmethod
    def _parse_flow_set(cls, raw_flows: Any) -> Set[Side]:
        """Normalises a single Side string or list of Side strings into a ``Set[Side]``."""
        if not raw_flows:
            return set()
        if isinstance(raw_flows, str):
            raw_flows = [raw_flows]
        return {cls._parse_side(f) for f in raw_flows if f}

    @classmethod
    def _parse_traffic_light_groups(
        cls, raw_groups: Any
    ) -> tuple[List[Set[int]], List[VTLPTLGroup]]:
        """Parses top-level ``traffic_light_groups`` from ``city.json``.

        Args:
            raw_groups (Any): Dictionary containing ``vtl_groups`` and ``vtl_ptl_groups``.

        Returns:
            tuple[List[Set[int]], List[VTLPTLGroup]]: Parsed VTL groups and VTL-PTL groups.
        """
        vtl_groups: List[Set[int]] = []
        vtl_ptl_groups: List[VTLPTLGroup] = []

        if not isinstance(raw_groups, dict):
            return vtl_groups, vtl_ptl_groups

        for raw_vtl_group in raw_groups.get("vtl_groups", []):
            if isinstance(raw_vtl_group, dict):
                indices = raw_vtl_group.get("indices", [])
            elif isinstance(raw_vtl_group, list):
                indices = raw_vtl_group
            else:
                continue
            parsed = {int(i) for i in indices}
            if parsed:
                vtl_groups.append(parsed)

        for raw_mix in raw_groups.get("vtl_ptl_groups", []):
            if not isinstance(raw_mix, dict):
                continue
            v_indices = {int(i) for i in raw_mix.get("vtl_indices", [])}
            p_indices = {int(i) for i in raw_mix.get("ptl_indices", [])}
            if v_indices or p_indices:
                vtl_ptl_groups.append(VTLPTLGroup(vtl_indices=v_indices, ptl_indices=p_indices))

        return vtl_groups, vtl_ptl_groups

    @classmethod
    def _build_cell(
        cls,
        cell_data: Dict[str, Any],
    ) -> PRCityCell:
        """Instantiates the appropriate ``PRCityCell`` subclass from a JSON cell record.

        Args:
            cell_data (Dict[str, Any]): Dictionary describing one cell's coordinate,
                ``cell_type``, ``borders``, flows, and optional metadata.

        Returns:
            PRCityCell: Concrete cell instance (``Park``, ``Crosswalk``, ``Pavement``,
            ``Road``, ``MedianStrip``, or ``Building``).

        Raises:
            ValueError: If the coordinate, ``cell_type``, or nested enum values are invalid.
        """
        raw_coord = cell_data.get("coordinate")
        if not isinstance(raw_coord, list) or len(raw_coord) != 2:
            raise ValueError(f"Invalid cell coordinate: {raw_coord}")
        coordinate: Coordinate = (int(raw_coord[0]), int(raw_coord[1]))

        raw_type = cell_data.get("cell_type", "ROAD")
        try:
            cell_type = CellType[raw_type]
        except KeyError as exc:
            raise ValueError(
                f"Invalid cell_type '{raw_type}' at {coordinate}. "
                f"Expected one of {[t.name for t in CellType]}."
            ) from exc

        borders: Set[Side] = cls._parse_borders(cell_data.get("borders"))

        if cell_type == CellType.PARK:
            index = int(cell_data.get("index", 1))
            capacity = int(cell_data.get("capacity", 1000))
            return Park(
                coordinate=coordinate,
                borders=borders,
                index=index,
                capacity=capacity,
            )

        if cell_type == CellType.CROSSWALK:
            raw_ped_flows = cell_data.get("pedestrian_flows", cell_data.get("pedestrian_flow", []))
            pedestrian_flows: Set[Side] = cls._parse_flow_set(raw_ped_flows)

            raw_veh_flows = cell_data.get("vehicular_flows", cell_data.get("vehicular_flow", []))
            vehicular_flows: Set[Side] = cls._parse_flow_set(raw_veh_flows)

            return Crosswalk(
                coordinate=coordinate,
                borders=borders,
                pedestrian_flows=pedestrian_flows,
                vehicular_flows=vehicular_flows,
                vtl_spec=cls._parse_light_spec(cell_data.get("vtl"), default_dir="Z_POSITIVE"),
            )

        if cell_type == CellType.PAVEMENT:
            raw_flows = cell_data.get("flow", cell_data.get("flows", []))
            flows = cls._parse_flow_set(raw_flows)
            has_footbridge_edge = bool(cell_data.get("has_footbridge_edge", False))

            return Pavement(
                coordinate=coordinate,
                borders=borders,
                flow=flows,
                ptl_spec=cls._parse_light_spec(
                    cell_data.get("ptl"),
                    default_dir="X_POSITIVE",
                    default_light="GREEN",
                    allow_yellow=False,
                ),
                has_footbridge_edge=has_footbridge_edge,
            )

        if cell_type == CellType.FOOTBRIDGE:
            ped_flows = cls._parse_flow_set(cell_data.get("pedestrian_flows", []))
            veh_flows = cls._parse_flow_set(cell_data.get("vehicular_flows", []))

            return Footbridge(
                coordinate=coordinate,
                borders=borders,
                pedestrian_flows=ped_flows,
                vehicular_flows=veh_flows,
            )

        if cell_type == CellType.ROAD:
            flows = cls._parse_flow_set(cell_data.get("flow", []))

            return Road(
                coordinate=coordinate,
                borders=borders,
                flow=flows,
                vtl_spec=cls._parse_light_spec(cell_data.get("vtl"), default_dir="Z_POSITIVE"),
            )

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
        rng: Optional[Random] = Random(),
        force_reload: bool = False,
    ) -> OrthogonalMooreGrid:
        """Builds or returns the cached ``OrthogonalMooreGrid`` configured from JSON.

        Populates every grid coordinate with its corresponding ``PRCityCell``
        subclass, refreshes ``grid._celllist``, and reconnects all 8-neighbor
        Moore adjacency links via ``grid._connect_cells()``. If the JSON file is
        missing or empty, falls back to a default ``38x54`` grid of empty ``Road`` cells.

        Args:
            json_path (Optional[Path | str], optional): Path to the city map JSON file.
                Defaults to ``DEFAULT_CITY_JSON_PATH`` (``city.json``).
            rng (Optional[Random], optional): Random number generator passed to the
                Mesa grid for reproducibility. Defaults to ``Random()``.
            force_reload (bool, optional): When ``True``, rebuilds the grid from disk
                even if a cached grid already exists. Defaults to ``False``.

        Returns:
            OrthogonalMooreGrid: Fully connected Mesa Moore grid containing
            specialized ``PRCityCell`` instances.
        """
        instance = cls()
        if instance.__grid is not None and not force_reload:
            return instance.__grid

        target_path = Path(json_path) if json_path is not None else DEFAULT_CITY_JSON_PATH
        if not target_path.exists() or target_path.stat().st_size == 0:
            logger.warning(
                f"City configuration file '{target_path}' is missing or empty. "
                f"Generating default {MAP_WIDTH}x{MAP_HEIGHT} Road grid."
            )
            grid = OrthogonalMooreGrid((MAP_WIDTH, MAP_HEIGHT), torus=False, random=rng)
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
        torus = bool(data.get("torus", False))

        grid = OrthogonalMooreGrid((width, height), torus=torus, random=rng)

        for x in range(width):
            for z in range(height):
                coord: Coordinate = (x, z)
                grid._cells[coord] = Road(coordinate=coord, borders=set(), flow=set())

        raw_cells = data.get("cells", [])
        loaded_count = 0
        for cell_entry in raw_cells:
            custom_cell = cls._build_cell(cell_entry)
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
        grid.__dict__.pop("all_cells", None)
        grid._connect_cells()

        vtl_groups, vtl_ptl_groups = cls._parse_traffic_light_groups(
            data.get("traffic_light_groups")
        )
        instance.__vtl_groups = vtl_groups
        instance.__vtl_ptl_groups = vtl_ptl_groups
        instance.__grid = grid
        logger.log(
            SUCCESS,
            f"PRCityFactory built {width}x{height} OrthogonalMooreGrid (torus={torus}) "
            f"with {loaded_count} configured cells, {len(vtl_groups)} VTL-group(s), "
            f"and {len(vtl_ptl_groups)} VTL-PTL-group(s).",
        )
        return instance.__grid
