"""Core Mesa simulation model orchestrating the PR-City grid, traffic lights, and agents."""

from __future__ import annotations

from typing import Dict, List, Set, Tuple

from mesa import Model
from mesa.discrete_space import Cell, OrthogonalMooreGrid

from agents.pedestrian import Pedestrian
from agents.traffic_light import PTL, TrafficLightColour, VTL
from agents.vehicle import Vehicle
from agents.zeppelin import Zeppelin
from model.map.cells import Crosswalk, Park, Pavement, Road, Side
from model.map.factory import PRCityFactory
from utils.logger import logger


class PRCityModel(Model):
    """Mesa simulation model for the PR-City urban mobility environment.

    Coordinates:
    - ``PRCityFactory`` to build the ``38 x 54`` ``OrthogonalMooreGrid``.
    - ``Zeppelin`` navigation service for congestion-aware Dijkstra routing.
    - Dual Contract-Net traffic light arbitration (``VTL-PTL-group`` & ``VTL-group``).
    - Immediate multi-vehicle ``Park`` spawning and cycle-free traffic movement.
    """

    __city_grid: OrthogonalMooreGrid
    __parks: List[Park]
    __intersections: List[List[VTL]]
    __total_vehicles_not_arrived: int
    __total_pedestrians_not_arrived: int
    zeppelin: Zeppelin
    vtls_by_index: Dict[int, List[VTL]]
    ptls_by_index: Dict[int, List[PTL]]

    def __init__(self, *, n_vehicles: int = 19, n_pedestrians: int = 10) -> None:
        """Build the PR-City grid, traffic light network, Zeppelin GPS, and initial agents.

        Args:
            n_vehicles (int): Number of :class:`Vehicle` agents to spawn.
            n_pedestrians (int): Number of :class:`Pedestrian` agents to spawn.
        """
        super().__init__(rng=None)

        self.__city_grid = PRCityFactory.build_city(rng=self.random, force_reload=True)
        self.__total_vehicles_not_arrived = n_vehicles
        self.__total_pedestrians_not_arrived = n_pedestrians
        self.running = (self.__total_vehicles_not_arrived or self.__total_pedestrians_not_arrived)
        self.__parks = [cell for cell in self.__city_grid._celllist if isinstance(cell, Park)]
        self.zeppelin = Zeppelin(self)

        vtl_cells, vtl_directions, vtl_light_colours, vtl_indices = self._collect_vtl_data()
        vtls = (
            list(
                VTL.create_agents(
                    model=self,
                    n=len(vtl_cells),
                    cell=vtl_cells,
                    direction=vtl_directions,
                    light=vtl_light_colours,
                    index=vtl_indices,
                )
            )
            if vtl_cells
            else []
        )

        ptl_cells, ptl_directions, ptl_light_colours, ptl_indices = self._collect_ptl_data()
        ptls = (
            list(
                PTL.create_agents(
                    model=self,
                    n=len(ptl_cells),
                    cell=ptl_cells,
                    direction=ptl_directions,
                    light=ptl_light_colours,
                    index=ptl_indices,
                )
            )
            if ptl_cells
            else []
        )

        self.vtls_by_index = {}
        for vtl in vtls:
            self.vtls_by_index.setdefault(vtl.index, []).append(vtl)

        self.ptls_by_index = {}
        for ptl in ptls:
            self.ptls_by_index.setdefault(ptl.index, []).append(ptl)

        self.__intersections = self._build_vtl_groups(vtls)
        self._vtl_conflict_map: Dict[int, Set[int]] = {idx: set() for idx in self.vtls_by_index}
        for group_set in PRCityFactory.get_vtl_groups():
            for idx in group_set:
                self._vtl_conflict_map.setdefault(idx, set()).update(group_set - {idx})

        self._vtl_to_ptl_indices: Dict[int, Set[int]] = {idx: set() for idx in self.vtls_by_index}
        self._ptl_to_vtl_indices: Dict[int, Set[int]] = {idx: set() for idx in self.ptls_by_index}
        self._build_vtl_ptl_groups(vtls, ptls)

        if n_vehicles > 0:
            (
                vehicular_spawn_cells,
                vehicular_destinations,
                vehicular_spawn_directions,
                vehicular_capacities,
            ) = self._spawn_vehicles(n_vehicles)
            Vehicle.create_agents(
                model=self,
                n=n_vehicles,
                cell=vehicular_spawn_cells,
                direction=vehicular_spawn_directions,
                destination=vehicular_destinations,
                capacity=vehicular_capacities,
            )

        if n_pedestrians > 0:
            (
                pedestrian_spawn_cells,
                pedestrian_destinations,
                pedestrian_spawn_directions,
            ) = self._spawn_pedestrians(n_pedestrians)
            Pedestrian.create_agents(
                model=self,
                n=n_pedestrians,
                cell=pedestrian_spawn_cells,
                direction=pedestrian_spawn_directions,
                destination=pedestrian_destinations,
            )

    def decrease_n_vehicles_not_arrived(self) -> None:
        """Decrement the count of vehicles that have not yet reached their destination."""
        self.__total_vehicles_not_arrived -= 1

    def decrease_n_pedestrians_not_arrived(self) -> None:
        """Decrement the count of pedestrians that have not yet reached their destination."""
        self.__total_pedestrians_not_arrived -= 1

    @property
    def grid(self) -> OrthogonalMooreGrid:
        """OrthogonalMooreGrid: The underlying PR-City spatial grid."""
        return self.__city_grid

    @property
    def cell_list(self) -> List[Cell]:
        """List[Cell]: All cells in the PR-City grid."""
        return self.__city_grid._celllist

    @property
    def parks(self) -> List[Park]:
        """List[Park]: Cached list of all Park cells in the PR-City grid."""
        return self.__parks

    def _build_vtl_groups(self, vtls: List[VTL]) -> List[List[VTL]]:
        """Maps VTL index sets from ``city.json`` into lists of ``VTL`` agent instances."""
        grupos: List[List[VTL]] = []
        for grupo_index in PRCityFactory.get_vtl_groups():
            grupo = [v for i in grupo_index for v in self.vtls_by_index.get(i, [])]
            if grupo:
                grupos.append(grupo)
        return grupos

    def _build_vtl_ptl_groups(self, vtls: List[VTL], ptls: List[PTL]) -> None:
        """Links paired VTL and PTL agents and populates logical index maps."""
        for grupo in PRCityFactory.get_vtl_ptl_groups():
            for v_idx in grupo.vtl_indices:
                self._vtl_to_ptl_indices.setdefault(v_idx, set()).update(grupo.ptl_indices)
            for p_idx in grupo.ptl_indices:
                self._ptl_to_vtl_indices.setdefault(p_idx, set()).update(grupo.vtl_indices)

            for vtl in vtls:
                if vtl.index in grupo.vtl_indices:
                    for ptl in ptls:
                        if ptl.index in grupo.ptl_indices:
                            vtl.ptls.add(ptl)
                            ptl.vtls.add(vtl)

    def asignTrafficLight(self) -> None:
        """Executes two-stage Contract-Net coordination across VTL-PTL and VTL groups."""
        vtl_locked_red: Set[int] = set()
        ptl_drain_red: Set[int] = set()

        for vtl_idx, semaforos in self.vtls_by_index.items():
            lider = semaforos[0]
            paired_ptl_indices = self._vtl_to_ptl_indices.get(vtl_idx, set())
            if not paired_ptl_indices:
                continue

            paired_ptl_leaders = [
                self.ptls_by_index[p_idx][0]
                for p_idx in paired_ptl_indices
                if p_idx in self.ptls_by_index
            ]
            if not paired_ptl_leaders:
                continue

            any_in_crossing = any(
                ptl.has_crossing_pedestrian()
                for p_idx in paired_ptl_indices
                for ptl in self.ptls_by_index.get(p_idx, [])
            )
            if any_in_crossing:
                vtl_locked_red.add(vtl_idx)
                if lider.red_wait_ticks >= 10 and lider.detectProblem():
                    ptl_drain_red.update(paired_ptl_indices)
                continue

            has_vtl_demand = lider.detectProblem()
            has_ptl_demand = any(ptl.detectProblem() for ptl in paired_ptl_leaders)
            if not has_vtl_demand and not has_ptl_demand:
                continue

            propuestas = lider.SendContract(paired_ptl_leaders)
            contratado = lider.evaluateContracts(propuestas)
            if isinstance(contratado, PTL):
                vtl_locked_red.add(vtl_idx)

        candidates = [
            vtl_idx
            for vtl_idx, semaforos in self.vtls_by_index.items()
            if vtl_idx not in vtl_locked_red and semaforos[0].ETA is not None
        ]

        def _vtl_rank_key(idx: int) -> Tuple[float, int, int]:
            """Compute the priority sort key ``(effective_eta, -effective_load, idx)`` for a VTL group."""
            leader = self.vtls_by_index[idx][0]
            effective_eta = 0.0 if leader.red_wait_ticks >= 8 else float(leader.ETA or 99.0)
            platoon_bonus = (
                5
                if (0 < leader.green_streak_ticks < 4 and leader.ETA is not None and leader.ETA <= 2)
                else 0
            )
            effective_load = leader.quantityETA + (leader.red_wait_ticks * 2) + platoon_bonus
            return (effective_eta, -effective_load, idx)

        candidates.sort(key=_vtl_rank_key)

        green_vtls: Set[int] = set()
        red_vtls: Set[int] = set(vtl_locked_red)

        for vtl_idx in candidates:
            if vtl_idx in red_vtls:
                continue
            conflicts = self._vtl_conflict_map.get(vtl_idx, set())
            if conflicts & green_vtls:
                red_vtls.add(vtl_idx)
            else:
                green_vtls.add(vtl_idx)
                red_vtls.update(conflicts)

        for vtl_idx, semaforos in self.vtls_by_index.items():
            has_demand = semaforos[0].ETA is not None
            if vtl_idx in green_vtls:
                for vtl in semaforos:
                    vtl.awardContract(True)
                    vtl.green_streak_ticks += 1
                    vtl.red_wait_ticks = (
                        max(0, vtl.red_wait_ticks - 3)
                        if (has_demand and vtl.green_streak_ticks < 4)
                        else 0
                    )
            elif vtl_idx in red_vtls:
                for vtl in semaforos:
                    vtl.awardContract(False)
                    vtl.green_streak_ticks = 0
                    vtl.red_wait_ticks = (vtl.red_wait_ticks + 1) if has_demand else 0
            else:
                for vtl in semaforos:
                    vtl.change_light(TrafficLightColour.YELLOW)
                    vtl.green_streak_ticks = 0
                    vtl.red_wait_ticks = 0

        for ptl_idx, ptls in self.ptls_by_index.items():
            paired_vtls = self._ptl_to_vtl_indices.get(ptl_idx, set())
            must_be_red = (ptl_idx in ptl_drain_red) or bool(paired_vtls & green_vtls)
            for ptl in ptls:
                ptl.awardContract(not must_be_red)

    def _collect_vtl_data(
        self,
    ) -> Tuple[List[Cell], List[Side], List[TrafficLightColour], List[int]]:
        """Collects cell references and signal metadata for all VTL-equipped cells."""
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
        return cells, vtl_directions, vtl_light_colours, vtl_indices

    def _collect_ptl_data(
        self,
    ) -> Tuple[List[Cell], List[Side], List[TrafficLightColour], List[int]]:
        """Collects cell references and signal metadata for all PTL-equipped cells."""
        cells: List[Cell] = []
        ptl_directions: List[Side] = []
        ptl_light_colours: List[TrafficLightColour] = []
        ptl_indices: List[int] = []

        for cell in self.__city_grid._celllist:
            if isinstance(cell, Pavement) and cell.ptl_spec:
                cells.append(cell)
                ptl_directions.append(cell.ptl_spec.direction)
                colour = cell.ptl_spec.initial_light
                if colour == TrafficLightColour.YELLOW:
                    colour = TrafficLightColour.GREEN
                ptl_light_colours.append(colour)
                ptl_indices.append(cell.ptl_spec.index)
        return cells, ptl_directions, ptl_light_colours, ptl_indices

    def _spawn_vehicles(
        self, n_vehicles: int
    ) -> Tuple[List[Park], List[Park], List[Side], List[int]]:
        """Assigns balanced origin and destination Parks for all ``n_vehicles`` at once."""
        all_parks: List[Park] = [park for park in self.parks if self._park_exit(park)]
        origin_counts: Dict[Park, int] = {p: 0 for p in all_parks}
        dest_counts: Dict[Park, int] = {p: 0 for p in all_parks}

        origin_parks: List[Park] = []
        vehicles_directions: List[Side] = []
        destination_parks: List[Park] = []
        vehicles_capacities: List[int] = [4 for _ in range(n_vehicles)]

        for _ in range(n_vehicles):
            min_origin_load = min(origin_counts.values())
            candidate_origins = [p for p in all_parks if origin_counts[p] == min_origin_load]
            origin_park = self.random.choice(candidate_origins)
            origin_counts[origin_park] += 1

            other_parks = [p for p in all_parks if p is not origin_park]
            min_dest_load = min(dest_counts[p] for p in other_parks)
            candidate_dests = [p for p in other_parks if dest_counts[p] == min_dest_load]
            destination_park = self.random.choice(candidate_dests)
            dest_counts[destination_park] += 1
            destination_park.expected += 1

            vehicle_direction: Side = next(iter(self._park_exit(origin_park)))
            origin_parks.append(origin_park)
            vehicles_directions.append(vehicle_direction)
            destination_parks.append(destination_park)

        logger.info(
            f"Spawned {n_vehicles} vehicles simultaneously across {len(all_parks)} origin Parks."
        )
        return origin_parks, destination_parks, vehicles_directions, vehicles_capacities

    def _spawn_pedestrians(
        self, n_pedestrians: int
    ) -> Tuple[List[Pavement], List[Park], List[Side]]:
        """Assigns boundary Pavement spawn cells and destination Parks for ``n_pedestrians``."""
        park_options: List[Park] = self.parks
        spawn_options: List[Pavement] = []
        max_x = self.__city_grid.width - 1
        max_z = self.__city_grid.height - 1

        for cell in self.__city_grid._celllist:
            if isinstance(cell, Pavement):
                cx, cz = cell.coordinate
                if cx == 0 or cx >= max_x or cz == 0 or cz >= max_z:
                    spawn_options.append(cell)

        spawn_counts: Dict[Pavement, int] = {p: 0 for p in spawn_options}
        origin_pavements: List[Pavement] = []
        pedestrians_directions: List[Side] = []
        destination_parks: List[Park] = []

        for _ in range(n_pedestrians):
            available = [p for p in spawn_options if spawn_counts[p] < p.max_pedestrians]
            if not available:
                available = spawn_options
            min_load = min(spawn_counts[p] for p in available)
            origin_pavement = self.random.choice([p for p in available if spawn_counts[p] == min_load])
            spawn_counts[origin_pavement] += 1

            destination_park = self.random.choice(park_options)
            exits = list(self._park_exit(origin_pavement))
            pedestrian_direction: Side = (
                exits[0] if exits else next(iter(origin_pavement.flow), Side.Z_POSITIVE)
            )
            origin_pavements.append(origin_pavement)
            pedestrians_directions.append(pedestrian_direction)
            destination_parks.append(destination_park)

        logger.info(
            f"Spawned {n_pedestrians} pedestrians across {len(spawn_options)} boundary pavements."
        )
        return origin_pavements, destination_parks, pedestrians_directions

    @staticmethod
    def _park_exit(cell: Cell) -> Set[Side]:
        """Return the set of open (non-bordered) cardinal sides leading out of ``cell``.

        Args:
            cell (Cell): Park cell whose open exits are queried.

        Returns:
            Set[Side]: Cardinal directions not blocked by ``cell.borders``.
        """
        borders: Set[Side] = getattr(cell, "borders", set())
        all_sides = {Side.X_POSITIVE, Side.X_NEGATIVE, Side.Z_POSITIVE, Side.Z_NEGATIVE}
        return all_sides.difference(borders)

    @staticmethod
    def _resolve_vehicle_wait_cycles(vehicles: List[Vehicle]) -> None:
        """Detects closed directed wait cycles among ready road vehicles and rotates them 1 step."""
        wait_for: Dict[Vehicle, Vehicle] = {}
        for veh in vehicles:
            if veh.cell is None or veh.cell.cell_type.name == "PARK":
                continue
            if not veh.can_advance_if_clear():
                continue
            if veh._active_vehicles_on(veh.cell):
                continue
            blockers = veh._active_vehicles_on(veh.route[0])
            if len(blockers) == 1:
                wait_for[veh] = blockers[0]

        if not wait_for:
            return

        state: Dict[Vehicle, int] = {}
        for start in list(wait_for.keys()):
            if state.get(start, 0) != 0:
                continue

            chain: List[Vehicle] = []
            pos_in_chain: Dict[Vehicle, int] = {}
            curr: Vehicle | None = start

            while curr is not None and curr in wait_for and state.get(curr, 0) == 0:
                state[curr] = 1
                pos_in_chain[curr] = len(chain)
                chain.append(curr)
                curr = wait_for.get(curr)

            if curr is not None and state.get(curr, 0) == 1 and curr in pos_in_chain:
                cycle = chain[pos_in_chain[curr] :]
                if len(cycle) >= 2 and all(
                    cycle[i].route and cycle[i].route[0] is cycle[(i + 1) % len(cycle)].cell
                    for i in range(len(cycle))
                ):
                    targets = [v.route[0] for v in cycle]
                    for veh, target_cell in zip(cycle, targets):
                        veh._step_onto(target_cell)

            for node in chain:
                state[node] = 2

    def step(self) -> None:
        """Advances the PR-City simulation by one discrete time step."""
        if self.__total_vehicles_not_arrived <= 0 and self.__total_pedestrians_not_arrived <= 0:
            self.running = False
            return
        vehicles = list(self.agents_by_type.get(Vehicle, ()))
        pedestrians = list(self.agents_by_type.get(Pedestrian, ()))

        self.zeppelin.refresh_planned_load(vehicles)

        for ptl in list(self.agents_by_type.get(PTL, ())):
            ptl.resetETA()
        for vtl in list(self.agents_by_type.get(VTL, ())):
            vtl.resetETA()

        for vehicle in vehicles:
            if not vehicle.arrived and vehicle.route:
                vehicle.mandarETA()

        for pedestrian in pedestrians:
            if not pedestrian.arrived and pedestrian.route:
                pedestrian.mandarETA()

        self.asignTrafficLight()

        for vehicle in vehicles:
            vehicle.reset_tick_state()
        self.random.shuffle(vehicles)
        for vehicle in vehicles:
            vehicle.avanzar()
        self._resolve_vehicle_wait_cycles(vehicles)

        self.random.shuffle(pedestrians)
        for pedestrian in pedestrians:
            pedestrian.step()

        if self.__total_vehicles_not_arrived <= 0 and self.__total_pedestrians_not_arrived <= 0:
            self.running = False