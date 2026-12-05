# PR-City Environment Specification

This document formally characterizes the **PR-City** urban mobility simulation environment (`PRCityModel` + `OrthogonalMooreGrid` loaded from `city.json`) using the five classical Multi-Agent Systems / Russell & Norvig task-environment dimensions.

* [Environment Summary Table](#environment-summary-table)
* [1. Spatial &amp; Infrastructure Overview](#1-spatial--infrastructure-overview)
* [2. Five Environmental Characteristics](#2-five-environmental-characteristics)
  * [2.1 Accessible vs. Inaccessible (~20% Accessible / ~80% Inaccessible)](#21-accessible-vs-inaccessible-20-accessible--80-inaccessible)
  * [2.2 Deterministic vs. Non-Deterministic (Non-Deterministic)](#22-deterministic-vs-non-deterministic-non-deterministic)
  * [2.3 Episodic vs. Non-Episodic (Non-Episodic / Sequential)](#23-episodic-vs-non-episodic-non-episodic--sequential)
  * [2.4 Static vs. Dynamic (~25% Static / ~75% Dynamic)](#24-static-vs-dynamic-25-static--75-dynamic)
  * [2.5 Discrete vs. Continuous (Discrete)](#25-discrete-vs-continuous-discrete)

---

## Environment Summary Table

| Environmental Feature                         | Classification                                                  |                Measure / Value                | Primary Justification in PR-City                                                                                                                                                                                            |
| :-------------------------------------------- | :-------------------------------------------------------------- | :-------------------------------------------: | :-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Accessible vs. Inaccessible**         | Predominantly **Inaccessible** *(Partially Observable)* | **~20% Accessible / ~80% Inaccessible** | Individual agents only perceive local $1$-cell neighbourhoods, a `LIGHT_RANGE = 5` lookahead, or scoped `VTL`/`PTL` group messages—never the full $38 \times 54$ ($2{,}052$-cell) global state.                |
| **Deterministic vs. Non-Deterministic** | **Non-Deterministic**                                     |             `Non-Deterministic`             | Randomized per-tick agent activation order (`random.shuffle`), stochastic patience budgets and destination switching, lateral lane shuffling, Dijkstra tie-breaking jitter, and concurrent multi-agent interactions.      |
| **Episodic vs. Non-Episodic**           | **Non-Episodic** *(Sequential)*                         |        `Non-Episodic` *(Boolean)*        | Every tick's movement, waiting, or signal award alters downstream queues, tabu memory (`_recent_cells`), `patience`, `stuck_ticks`, `walk_countdown`, `red_wait_ticks`, and `green_streak_ticks`.               |
| **Static vs. Dynamic**                  | Predominantly **Dynamic**                                 |     **~25% Static / ~75% Dynamic**     | The map layout (`city.json`: cell types, borders, flows, signal groups) is static (~25%), while agent positions, congestion, planned loads, traffic light colours, and agent goals evolve continuously every tick (~75%). |
| **Discrete vs. Continuous**             | **Discrete**                                              |                 `Discrete`                 | Finite $38 \times 54$ integer grid, countable simulation steps (`model.step()`), cardinal movement (`Side`), discrete signal colours (`TrafficLightColour`), and integer counters.                                  |

---

## 1. Spatial & Infrastructure Overview

The PR-City environment is built by `PRCityFactory` from `city.json` onto a non-toroidal Mesa **`OrthogonalMooreGrid`** of dimensions **$38 \times 54$ ($2{,}052$ cells)** mapped to Unity's top-down $XZ$ plane:

* **7 Discrete `CellType` Classes**: `ROAD`, `CROSSWALK`, `PAVEMENT`, `FOOTBRIDGE`, `PARK` (unbounded multi-agent occupancy for origins/destinations), `MEDIAN_STRIP` (impassable divider), and `BUILDING` (impassable footprint).
* **Topological Constraints**: Each cell defines physical/logical `borders: Set[Side]` and directional travel sets (`Road.flow`, `Pavement.flow`, `Crosswalk.vehicular_flows` / `pedestrian_flows`, `Footbridge.vehicular_flows` / `pedestrian_flows`).
* **Signal Coordination Topology**: Multi-lane `VTL`s and opposite-curb `PTL`s share non-unique logical indices (`index: int`) organized into **`VTL-group`** conflict sets and **`VTL-PTL-group`** crosswalk coordination pairs.

---

## 2. Five Environmental Characteristics

### 2.1 Accessible vs. Inaccessible (~20% Accessible / ~80% Inaccessible)

* **Classification**: **~20% Accessible / ~80% Inaccessible** *(Partially Observable)*.
* **Modelling Justification**:
  * Although the simulation host (`PRCityModel`) and the non-agentic `Zeppelin` GPS service hold global grid references, **autonomous agents themselves have strictly bounded local sensors** over the $2{,}052$-cell map:
    * **`Vehicle`**: Directly perceives only its immediate orthogonal forward cell (`route[0]`), the exit cell beyond a contiguous crosswalk strip, immediate left/right lateral `ROAD` cells (and their forward cells), and facing `VTL` signals up to `LIGHT_RANGE = 5` cells ahead. It cannot directly observe other vehicles' destinations, remaining patience, or congestion elsewhere in the city.
    * **`Pedestrian`**: Directly perceives only its immediate next route cell (`is_crowded`, active `Vehicle` on `Crosswalk`) and axis-aligned `PTL` signals within `LIGHT_RANGE = 5` route cells ahead.
    * **`VTL` & `PTL`**: Perceive only incoming ETA broadcasts from agents within `LIGHT_RANGE = 5` on their own approach, direct occupancy of `PTL.guarded_crosswalks`, and Contract-Net proposals from their scoped `VTL-group` / `VTL-PTL-group` peers.
  * The ~20% accessibility reflects that agents do receive **indirect structural knowledge** of the static road/sidewalk graph through `Zeppelin`'s route responses and local signal/neighbour percepts, while ~80% of the live multi-agent state across the city remains hidden from any individual agent.

### 2.2 Deterministic vs. Non-Deterministic (Non-Deterministic)

* **Classification**: **Non-Deterministic** (`Deterministic = False`).
* **Modelling Justification**:
  * From the perspective of any agent (and even at the macro simulation level without fixing an external RNG seed), the next state is **not** uniquely determined by the current state and an agent's chosen action:
    1. **Randomized Activation Order**: In every tick of `PRCityModel.step()`, both `vehicles` and `pedestrians` are shuffled (`self.random.shuffle(...)`), so race conditions for an open merge cell or a Contract-Net contra-flow swap resolve stochastically.
    2. **Stochastic Agent Behaviour**: Each `Vehicle` draws a random patience budget from $[15, 25]$ and each `Pedestrian` draws one from $[10, 15]$; when patience runs out, agents sample random alternative `Park` destinations via `self.random.choice(...)`. Vehicles also shuffle left/right candidate lanes in `_try_lane_change()`.
    3. **Stochastic Routing Tie-Breaking**: `Zeppelin._dijkstra()` adds uniform jitter $\epsilon \sim \mathcal{U}(0, 0.03)$ per edge so parallel lanes split load non-deterministically.
    4. **Concurrent Uncontrolled Agents**: A vehicle stepping toward an intersection cannot predict whether a pedestrian will step onto a crosswalk, whether a conflicting avenue will win Contract-Net #2 and turn its `VTL` `RED`, or whether the car ahead will switch lanes or change destination.

### 2.3 Episodic vs. Non-Episodic (Non-Episodic									)

* **Classification**: **Non-Episodic / Sequential** (`Episodic = False`).
* **Modelling Justification**:
  * Actions taken in tick $t$ have direct, persistent consequences on tick $t+1, t+2, \dots, t+k$:
    * **Spatial & Memory Carry-Over**: Moving onto a cell updates an agent's position, pops its planned `route`, appends to `Vehicle._recent_cells` (10-cell tabu deque), and sets `lane_change_cooldown = 4` or `Pedestrian.__walk_countdown = 3`.
    * **Accumulated Waiting & Goal Switching**: Consecutive waiting ticks accumulate into `wait_ticks`, `stuck_ticks` (triggering a `Zeppelin` detour at `>= 14`), and decrement `__current_patience` (triggering an open-minded destination `Park` change at `<= 0`).
    * **Temporal Signal State**: A `VTL`'s `red_wait_ticks` escalates its priority at `>= 8` (Contract-Net #2) and triggers crosswalk drain overrides at `>= 10` (Contract-Net #1), while `green_streak_ticks` maintains a $4$-tick green platoon bonus. Once a `PTL` lets a pedestrian enter a `Crosswalk`, that pedestrian's presence locks the paired `VTL` to `RED` for all subsequent ticks until the crosswalk clears.

### 2.4 Static vs. Dynamic (~25% Static / ~75% Dynamic)

* **Classification**: **~25% Static / ~75% Dynamic**.
* **Modelling Justification**:
  * **Static Infrastructure (~25%)**: Once `PRCityFactory.build_city()` loads `city.json`, the physical city layout—grid dimensions ($38 \times 54$), `CellType` assignments, `borders`, directional `flow` sets, `Park` locations (`PRCityModel.parks`), `VTL`/`PTL` placements, and coordination group topologies—remains invariant throughout the run.
  * **Dynamic Operational State (~75%)**: The task-relevant state that governs every agent's decisions changes continuously every single tick while agents wait or deliberate: hundreds of vehicles and pedestrians shift positions, queues form and dissolve, `VTL` and `PTL` lights transition via dual Contract-Net arbitration, crosswalks become occupied or clear, `Zeppelin`'s short-horizon `_planned_load` map is rebuilt each tick, and frustrated agents dynamically change lanes or adopt new destination `Park`s.

### 2.5 Discrete vs. Continuous (Discrete)

* **Classification**: **Discrete** (`Discrete = True`).
* **Modelling Justification**:
  * **Discrete Space**: Positions are exact integer grid tuples `(x, z)` within $\{0, \dots, 37\} \times \{0, \dots, 53\}$, and headings belong to the 4-element `Side` enum (`X_POSITIVE`, `X_NEGATIVE`, `Z_POSITIVE`, `Z_NEGATIVE`).
  * **Discrete Time**: The simulation evolves in lockstep integer ticks via `PRCityModel.step()` (with discrete phases: load refresh $\to$ ETA reset $\to$ ETA broadcast $\to$ Contract-Net arbitration $\to$ vehicle movement + cycle resolution $\to$ pedestrian movement).
  * **Discrete States & Actions**: All agent percepts, signal states (`GREEN`, `YELLOW`, `RED` for `VTL`; `GREEN`, `RED` for `PTL`), counters (`patience`, `wait_ticks`, `walk_countdown`, `red_wait_ticks`), and actions (advance $1$ cell, rotate $90^\circ$, change lane $1$ cell laterally, stand/brake, switch destination, toggle light) belong to finite, countable sets. *(Continuous motion only exists downstream in Unity's visual interpolation layer, not in the Mesa simulation environment.)*
