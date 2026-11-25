"""Core Mesa simulation model orchestrating the PR-City grid and its agents."""

from typing import Dict, List, Optional, Tuple, Set

from mesa import Model
from mesa.discrete_space import OrthogonalMooreGrid, Cell

from agents.vehicle import Vehicle
from agents.traffic_light import VTL, TrafficLightColour
from agents.zeppelin import Zeppelin
from model.map.factory import PRCityFactory
from model.map.cells import Road, Side, Crosswalk, Park, Pavement
from utils.logger import logger


class PRCityModel(Model):
    """Mesa simulation model for the PR-City urban mobility environment.

    Builds the city's ``OrthogonalMooreGrid`` via ``PRCityFactory`` and spawns
    initial ``Vehicle`` and ``VTL`` (Vehicular Traffic Light) agents onto their
    corresponding cells.
    """

    __city_grid: OrthogonalMooreGrid
    __intersections: List[List[VTL]]

    def __init__(self, *, n_vehicles: int = 19):
        """Initialises the PR-City model, city grid, vehicles, and traffic lights.

        Args:
            n_vehicles (int): Number of vehicles to spawn at valid boundary road cells.
        """
        super().__init__(rng=None)

        self.__city_grid = PRCityFactory.build_city(rng=self.random, force_reload=True)
        
        Zeppelin.create_agents(model=self, n=1)

        spawn_cells, destinations, spawn_directions, capacities = self._spawn_vehicles(n_vehicles)
        Vehicle.create_agents(
            model=self,
            n=n_vehicles,
            cell=spawn_cells,
            direction=spawn_directions,
            destination=destinations,
            capacity=capacities,
        )
        print()
        vtl_cells, vtl_directions, vtl_light_colours, vtl_indices = self._collect_vtl_data()
        vtls = VTL.create_agents(
            model=self,
            n=len(vtl_cells),
            cell=vtl_cells,
            direction=vtl_directions,
            light=vtl_light_colours,
            index=vtl_indices,
        )
        self.__intersections = self._build_vtl_groups(list(vtls))
        
    def _build_vtl_groups(self, vtls: List[VTL]) -> List[List[VTL]]:
        """Convierte los grupos de índices del city.json en grupos de agentes VTL."""
        porIndice: Dict[int, List[VTL]] = {}
        for vtl in vtls:
            porIndice.setdefault(vtl.index, []).append(vtl)

        grupos: List[List[VTL]] = []
        for grupoIndex in PRCityFactory.get_vtl_groups():
            grupo = [v for i in grupoIndex for v in porIndice.get(i, [])]
            if grupo:
                grupos.append(grupo)

        return grupos

    @property
    def grid(self) -> OrthogonalMooreGrid:
        return self.__city_grid

    def _collect_vtl_data(
        self,
    ) -> Tuple[List[Cell], List[Side], List[TrafficLightColour], List[int]]:
        """Collects cell references and signal metadata for all VTL-equipped cells.

        Scans the city grid for ``Road`` and ``Crosswalk`` cells that define a
        ``vtl_spec`` and prepares parallel lists for batch agent creation.

        Returns:
            Tuple[List[Cell], List[Side], List[TrafficLightColour], List[int]]: Parallel
            lists of target cells, facing directions, initial light colours, and shared
            logical indices for each VTL.
        """
        cells: List[Cell] = []
        vtl_directions: List[Side] = []
        vtl_light_colours: List[TrafficLightColour] = []
        vtl_indices: List[int] = []

        for cell in self.__city_grid._celllist:
            if isinstance(cell, (Crosswalk, Road)) and cell.vtl_spec:
                cells.append(cell)
                vtl_directions.append(cell.vtl_spec.direction)
                vtl_light_colours.append(cell.vtl_spec.initial_light)
                vtl_indices.append(cell.vtl_spec.index)
                logger.info(
                    f"VTL {len(cells)} (idx={cell.vtl_spec.index}) | Coords{cell.coordinate}. "
                    f"Direction: {cell.vtl_spec.direction}. "
                    f"Light Colour: {cell.vtl_spec.initial_light}"
                )
        return cells, vtl_directions, vtl_light_colours, vtl_indices

    def _spawn_vehicles(self, n_vehicles: int) -> Tuple[List[Park], List[Park], List[Side], List[int]]:
        park_options: Set[Park] = set()
        origin_parks: List[Park] = []
        vehicles_directions: List[Side] = []
        destination_parks: List[Park] = []
        vehicles_capacities: List[int] = [4 for _ in range(n_vehicles)]

        for cell in self.__city_grid._celllist:
            if isinstance(cell, Park):
                park_options.add(cell)

        for i in range(n_vehicles):
            origin_park: Optional[Park] = None
            destination_park: Optional[Park] = None
            while origin_park == destination_park:
                origin_park = self.random.choice(list(park_options))
                destination_park = self.random.choice(list(park_options))
            vehicle_direction: Side = list(self._park_exit(origin_park))[0]
            origin_parks.append(origin_park)
            vehicles_directions.append(vehicle_direction)
            destination_parks.append(destination_park)

            logger.info(f"Vehicle {i + 1} | Origin park: index = {origin_park.index}, coords = ({origin_park.coordinate[0]}x, {origin_park.coordinate[1]}y) → Destination Park: index = {destination_park.index}, coords = ({destination_park.coordinate[0]}x, {destination_park.coordinate[1]}y)")

        return origin_parks, destination_parks, vehicles_directions, vehicles_capacities

    def _spawn_vehicles(self, n_vehicles: int) -> Tuple[List[Park], List[Park], List[Side], List[int]]:
        park_options: Set[Park] = set()
        origin_parks: List[Park] = []
        vehicles_directions: List[Side] = []
        destination_parks: List[Park] = []
        vehicles_capacities: List[int] = [4 for _ in range(n_vehicles)]

        for cell in self.__city_grid._celllist:
            if isinstance(cell, Park):
                park_options.add(cell)

        for i in range(n_vehicles):
            origin_park: Optional[Park] = None
            destination_park: Optional[Park] = None
            while origin_park == destination_park:
                origin_park = self.random.choice(list(park_options))
                destination_park = self.random.choice(list(park_options))
            vehicle_direction: Side = list(self._park_exit(origin_park))[0]
            origin_parks.append(origin_park)
            vehicles_directions.append(vehicle_direction)
            destination_parks.append(destination_park)

            logger.info(f"Vehicle {i + 1} | Origin park: index = {origin_park.index}, coords = ({origin_park.coordinate[0]}x, {origin_park.coordinate[1]}y) → Destination Park: index = {destination_park.index}, coords = ({destination_park.coordinate[0]}x, {destination_park.coordinate[1]}y)")

        return origin_parks, destination_parks, vehicles_directions, vehicles_capacities
    
    def _spawn_pedestrians(self, n_pedestrians: int) -> Tuple[List[Park], List[Park], List[Side], List[int]]:
        park_options: Set[Park] = set()
        spawn_options: Set[Pavement] = set()
        origin_parks: List[Park] = []
        pedestrians_directions: List[Side] = []
        destination_parks: List[Park] = []

        for cell in self.__city_grid._celllist:
            if isinstance(cell, Park):
                park_options.add(cell)
            if cell.coordinate[1] == 0 or cell.coordinate[1] >= 53 or cell.coordinate[0] == 0 or cell.coordinate[0] >= 37:
                if isinstance(cell, Pavement):
                    spawn_options.add(cell)

        for i in range(n_pedestrians):
            origin_pavement: Optional[Park] = None
            destination_park: Optional[Park] = None
            while origin_pavement == destination_park:
                origin_pavement = self.random.choice(list(spawn_options))
                destination_park = self.random.choice(list(park_options))
            pedestrian_direction: Side = list(self._park_exit(origin_pavement))[0]
            origin_parks.append(origin_pavement)
            pedestrians_directions.append(pedestrian_direction)
            destination_parks.append(destination_park)

            logger.info(f"Pedestrian {i + 1} | Origin cell: index = {origin_pavement.index}, coords = ({origin_pavement.coordinate[0]}x, {origin_pavement.coordinate[1]}y) → Destination Park: index = {destination_park.index}, coords = ({destination_park.coordinate[0]}x, {destination_park.coordinate[1]}y)")

        return origin_parks, destination_parks, pedestrians_directions

    @staticmethod
    def _park_exit(park: Park) -> Set[Side]:
        borders: Set[Side] = park.borders
        all_possible_borders: Set[Side] = { Side.X_POSITIVE, Side.X_NEGATIVE, Side.Z_POSITIVE, Side.Z_NEGATIVE }
        return all_possible_borders.difference(borders)

    def _spawn_vehicles_from_edges(self, n_vehicles: int) -> Tuple[List[Cell], List[Side], List[int], List[Park]]:
        """Selects distinct boundary entry road cells and initial states for vehicles.

        Args:
            n_vehicles (int): Number of vehicles to place on valid grid-edge road cells.

        Returns:
            Tuple[List[Cell], List[Side], List[int]]: Parallel lists of spawn cells,
            initial heading directions, and passenger capacities.
        """
        spawn_cells: List[Cell] = []
        spawn_directions: List[Side] = []
        capacities: List[int] = [4 for _ in range(n_vehicles)]
        park_options: Set[Park] = set()
        park_destinations: List[Park] = []

        options: Dict[Road, Side] = {}
        for cell in self.__city_grid._celllist:
            if isinstance(cell, Road):
                side: Optional[Side] = self._validate_corner_road(
                    cell, self.__city_grid.width, self.__city_grid.height
                )
                if side:
                    options[cell] = side
            elif isinstance(cell, Park):
                park_options.add(cell)
        for i in range(n_vehicles):
            spawn_cell, side = self.random.choice(list(options.items()))
            spawn_cells.append(spawn_cell)
            spawn_directions.append(side)
            del options[spawn_cell]

            park_destination = self.random.choice(list(park_options))
            park_destination.expected += 1
            park_destinations.append(park_destination)
            if park_destination.expected == park_destination.capacity:
                park_options.remove(park_destination)

            logger.info(
                f"Vehicle {i + 1} | Coords{spawn_cell.coordinate}, "
                f"Direction: {spawn_directions[i]}, Capacity: {capacities[i]}, "
                f"Destination: {park_destination}"
            )
        return spawn_cells, spawn_directions, capacities, park_destinations

    def _validate_corner_road(
        self, cell: Cell, grid_width: int, grid_height: int
    ) -> Optional[Side]:
        """Checks whether a cell is an inbound boundary road suitable for vehicle spawning.

        A ``Road`` cell is considered a valid entry point if it lies on one of the four
        outer edges of the grid and its allowed ``flow`` includes the inward direction.

        Args:
            cell (Cell): Candidate grid cell to evaluate.
            grid_width (int): Total width (X dimension) of the grid.
            grid_height (int): Total height (Z dimension) of the grid.

        Returns:
            Optional[Side]: The inward heading ``Side`` if the cell is a valid boundary
            entry road, or ``None`` otherwise.
        """
        if isinstance(cell, Road):
            if cell.coordinate[0] == 0 and Side.X_POSITIVE in cell.flow:
                return Side.X_POSITIVE
            if cell.coordinate[0] == grid_width - 1 and Side.X_NEGATIVE in cell.flow:
                return Side.X_NEGATIVE
            if cell.coordinate[1] == 0 and Side.Z_POSITIVE in cell.flow:
                return Side.Z_POSITIVE
            if cell.coordinate[1] == grid_height - 1 and Side.Z_NEGATIVE in cell.flow:
                return Side.Z_NEGATIVE
        return None
    
    def is_near(self, a:VTL, b:VTL, radio: int) -> bool:
        """Busca si dos semaforos si estan dentro de radio"""
        coordsA = a.cell.coordinate
        coordsB = b.cell.coordinate
        
        distance = []
        
        for coordsA, coordsB  in zip(coordsA, coordsB):
            distance.append(abs(coordsA-coordsB))
            
        maxDistance = max(distance)
        
        return radio >= maxDistance
        
    # def createVtlsGroups(self, vtls: List[VTL], radius: int) -> List[List[VTL]]:
    #     """Agrupa semaforos cercanos para las intersecciones"""
    #     groups: List[List[VTL]] = []
    #     noVisited = set(vtls)
    #     logger.info(f"{len(vtls) = }")
        
    #     while noVisited:
    #         group = [noVisited.pop()]
    #         for current in group:
    #             for other in list(noVisited):
    #                 if self.is_near(current, other, radius):
    #                     noVisited.remove(other)
    #                     group.append(other)
    #         groups.append(group)
    #     logger.info(f"{groups = }")
    #     logger.info(f"{len(groups) = }")
    #     return groups
    
    def step(self) -> None:
        """Lo que se hace (hasta ahora), es que se resetea el tiempo de llegada, despues los vehiculos registrados mandan su tiempo
        despues por group se ponen de acuerdo de que va a a cambiar de color y luego cada vehiculo avanza"""
        for group in self.__intersections:
            for vtl in group:
                vtl.resetETA()

        for vehicule in list(self.agents_by_type[Vehicle]):
            if not vehicule.arrived and vehicule.route:
                vehicule.mandarETA()

        for group in self.__intersections:
            for vtl in group:
                vtl.change_state(group)

        for vehicule in list(self.agents_by_type[Vehicle]):
            vehicule.avanzar()
