# PR-City Agents Engine (Mesa 3.3)

Python multi-agent urban mobility simulation built on **Mesa 3.3** (`mesa.discrete_space.OrthogonalMooreGrid`).

> [!note]
> To see further detail of the simulation progress, revise the terminal logs when running the model either through SolaraViz or Python directly.

## Package Structure

```txt
agents_engine/
├── app.py                        # Simulation entry point
├── pyproject.toml                # Package metadata and dependencies (mesa[rec]>=3.3, seaborn)
├── agents/
│   ├── pedestrian.py             # Pedestrian (CellAgent)
│   ├── traffic_light.py          # TrafficLight (FixedAgent), VTL, PTL
│   └── vehicle.py                # Vehicle (CellAgent)
├── model/
│   ├── model.py                  # PRCityModel (Mesa Model orchestrating grid & agent spawning)
│   └── map/
│       ├── cells.py              # Side, CellType, TrafficLightColour, TrafficLightSpec, PRCityCell hierarchy
│       ├── city.json             # Serialized 38×54 city grid configuration
│       ├── factory.py            # PRCityFactory singleton grid builder
│       └── draw-editor/          # Interactive browser-based grid map editor for city.json
└── utils/
    └── logger.py                 # Centralised ANSI-coloured logger with custom SUCCESS level
```

## Core Architecture

### 1. Spatial Grid & Custom Cell Hierarchy (`model/map/cells.py`)

All cells inherit from `PRCityCell(ABC, mesa.discrete_space.Cell)` and define:

- `coordinate: Coordinate` — Logical `(x, z)` position on the Unity top-down XZ plane (`+X` Right, `-X` Left, `+Z` Top, `-Z` Bottom).
- `borders: Set[Side]` — Physical/logical edges (curbs, walls, corners) used by agents for spatial awareness.
- `cell_type: CellType` — `PARK`, `CROSSWALK`, `PAVEMENT`, `ROAD`, `MEDIAN_STRIP`, or `BUILDING`.

| Cell Subclass   | Agent Occupants                               | Specialized Attributes                                                                              |
| --------------- | --------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| `Park`        | `Set[Vehicle]`                              | `index: int`, `capacity: int = 5`                                                               |
| `Crosswalk`   | `(Optional[Pedestrian], Optional[Vehicle])` | `pedestrian_flow: Side`, `vehicular_flows: Set[Side]`, `vtl_spec: Optional[TrafficLightSpec]` |
| `Pavement`    | `Optional[Pedestrian]`                      | `flow: Side`, `ptl_spec: Optional[TrafficLightSpec]`                                            |
| `Road`        | `Optional[Vehicle]`                         | `flow: Set[Side]`, `vtl_spec: Optional[TrafficLightSpec]`                                       |
| `MedianStrip` | None (impassable)                             | —                                                                                                  |
| `Building`    | None (impassable)                             | —                                                                                                  |

### 2. Singleton City Factory (`model/map/factory.py`)

`PRCityFactory.build_city(json_path=..., rng=..., force_reload=...)`:

- Parses `city.json` (defaulting to `38 × 54` if missing or empty).
- Populates `grid._cells[(x, z)]` with the corresponding `PRCityCell` subclass instances and `TrafficLightSpec` blueprints.
- Refreshes `grid._celllist` and reconnects the 8-neighbor Moore graph via `grid._connect_cells()`.

### 3. Simulation Model & Agents (`model/model.py`, `agents/`)

- **`PRCityModel(n_vehicles)`**:
  - Builds the city grid via `PRCityFactory.build_city(rng=self.random, force_reload=True)`.
  - Spawns `n_vehicles` `Vehicle` (`CellAgent`) instances on distinct inbound boundary `Road` cells (`_validate_corner_road`).
  - Scans `Road` and `Crosswalk` cells with a `vtl_spec` and instantiates `VTL` (`FixedAgent`) agents on those cells.
- **`Vehicle` (`CellAgent`)**: Tracks `cell`, `pos`, `direction: Side`, and `capacity: int = 4`.
- **`Pedestrian` (`CellAgent`)**: Mobile pedestrian agent (scaffolded for pavement/crosswalk/footbridge navigation).
- **`TrafficLight` (`FixedAgent`) / `VTL` / `PTL`**: Immobile reactive traffic lights fixed to a cell with `direction: Side`, `light: TrafficLightColour`, and `change_light()`.

### 4. Interactive Map Editor (`model/map/draw-editor/`)

Open `model/map/draw-editor/index.html` in a browser to visually paint cell types, toggle per-side borders, assign single/multi-directional flows, attach `VTL`/`PTL` metadata, and import/export `city.json`.

## Running the Simulation

From the `agents_engine/` directory (with the virtual environment activated):

```powershell
.\.venv\Scripts\python.exe app.py
```
