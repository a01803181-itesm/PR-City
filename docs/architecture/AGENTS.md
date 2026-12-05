# PR-City Multi-Agent & Navigation Service Architecture

* [Architecture Overview &amp; Conventions](#architecture-overview--conventions)
* [Agency Justification: Agents vs. Non-Agentic `Zeppelin` Service](#agency-justification-agents-vs-non-agentic-zeppelin-service)
* [1. Pedestrians (`CellAgent`)](#1-pedestrians-cellagent)
* [2. Vehicles (`CellAgent`)](#2-vehicles-cellagent)
* [3. Vehicular Traffic Lights — `VTL` (`FixedAgent`)](#3-vehicular-traffic-lights--vtl-fixedagent)
* [4. Pedestrian Traffic Lights — `PTL` (`FixedAgent`)](#4-pedestrian-traffic-lights--ptl-fixedagent)
* [5. Zeppelin Navigation Service (Non-Agentic Service Object)](#5-zeppelin-navigation-service-non-agentic-service-object)
* [6. Contract-Net Communication Protocols](#6-contract-net-communication-protocols)

---

## Architecture Overview & Conventions

All entities operate over the discrete 2D **Mesa `OrthogonalMooreGrid`** ($38 \times 54 = 2{,}052$ cells) aligned to Unity's top-down $XZ$ plane (see [ENVIRONMENT.md](ENVIRONMENT.md) for the formal five-feature environment specification: **~20% Accessible / ~80% Inaccessible**, **Non-Deterministic**, **Non-Episodic**, **~25% Static / ~75% Dynamic**, and **Discrete**):

* **`Side.X_POSITIVE` (`+X`)**: East / Right (`+1, 0`)
* **`Side.X_NEGATIVE` (`-X`)**: West / Left (`-1, 0`)
* **`Side.Z_POSITIVE` (`+Z`)**: North / Top (`0, +1`)
* **`Side.Z_NEGATIVE` (`-Z`)**: South / Bottom (`0, -1`)

### Bottom-to-Top Decision Table Convention

Every autonomous agent (`Pedestrian`, `Vehicle`, `VTL`, `PTL`) evaluates its **Decision Flow Table** strictly **from the bottom row (`Number 1`, marked `+`) upward to the top row (`Number N`, marked `-`)**:

1. Evaluation begins at **Row `1` (`+`)** at the bottom of the table (highest-priority guard/constraint).
2. If a row's **Criteria** evaluate to `False`, control flows upward (`$\uparrow$`) to the next row above.
3. The **first** row whose **Criteria** evaluate to `True` triggers its corresponding **Action** and concludes the agent's decision for the current simulation tick.

---

## Agency Justification: Agents vs. Non-Agentic `Zeppelin` Service

In Multi-Agent Systems theory (Wooldridge & Jennings), an entity qualifies as an **autonomous agent** when it satisfies four core properties: **Autonomy**, **Social Ability**, **Reactivity**, and **Proactivity**. The table below evaluates every entity in PR-City against these four criteria:

| Entity                   |                                                                                                           Autonomy                                                                                                           |                                                                                Social Ability                                                                                |                                                               Reactivity                                                               |                                                                                   Proactivity                                                                                   | Verdict                                  |
| :----------------------- | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------: | :---------------------------------------------------------------------------------------------------------------------------------------------------------------------------: | :-------------------------------------------------------------------------------------------------------------------------------------: | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------: | :--------------------------------------- |
| **`Pedestrian`** |                       **Yes** — Owns private state (`route`, `patience`, `walk_countdown`, `wait_ticks`) and independently decides when to walk, yield, or switch destination `Park`.                       |                                      **Yes** — Broadcasts step ETAs to axis-aligned `PTL`s and queries `Zeppelin` for routes.                                      |    **Yes** — Immediately reacts to curb `RED` `PTL`s, vehicles occupying crosswalks, and crowded cells (`is_crowded`).    |                           **Yes** — Actively pursues reaching a `Park` goal and proactively adopts a new `Park` when `patience` runs out.                           | **Agent**                          |
| **`Vehicle`**    | **Yes** — Owns private state (`route`, `patience`, `_recent_cells`, `stuck_ticks`, `lane_change_cooldown`) and independently chooses acceleration, braking, lane changes, detours, or destination switches. |         **Yes** — Broadcasts ETAs to facing `VTL`s, negotiates **Contract-Net #3** contra-flow swaps with oncoming vehicles, and queries `Zeppelin`.         | **Yes** — Reacts immediately to facing `RED` `VTL`s, pedestrians on crosswalks, stalled crosswalk exits, and occupied lanes. | **Yes** — Actively pursues a `Park` goal, proactively changes lanes for forward gain, detours when jammed, and switches destination `Park`s upon patience exhaustion. | **Agent**                          |
| **`VTL`**        |                    **Yes** — Manages its own signal state (`GREEN`/`YELLOW`/`RED`), `red_wait_ticks`, and `green_streak_ticks` without external micromanagement of individual vehicles.                    | **Yes** — Participates in **Contract-Net #1** (`VTL-PTL-group`) and **Contract-Net #2** (`VTL-group`), and synchronizes across shared `index` peers. |                  **Yes** — Reacts every tick to incoming vehicular ETAs and `PTL` mid-crossing safety locks.                  |           **Yes** — Proactively escalates priority on starvation (`red_wait_ticks >= 8` / `>= 10`) and sustains $4$-tick green platoons to clear queues.           | **Agent**                          |
| **`PTL`**        |                                              **Yes** — Independently enforces its binary `{GREEN, RED}` domain and discovers/monitors its own `guarded_crosswalks`.                                              |           **Yes** — Receives pedestrian ETAs and submits **Contract-Net #1** proposals (`in_crossing`, `ETA`, `quantityETA`) to paired `VTL`s.           |          **Yes** — Reacts immediately to live pedestrian presence on `guarded_crosswalks` and paired `VTL` awards.          |                              **Yes** — Proactively asserts crossing-clearance locks so mid-crosswalk pedestrians can safely finish crossing.                              | **Agent**                          |
| **`Zeppelin`**   |                                                   **No** — Has no personal goal, no independent decision loop (`step()`), and never initiates actions on its own.                                                   |                    **Passive only** — Responds strictly when invoked via `calculate_path()`, `refresh_planned_load()`, or `register_route()`.                    |    **No** — Does not monitor or react to the environment autonomously; only reads grid state during an incoming method call.    |                                            **No** — Never pursues objectives or alters the world state on its own initiative.                                            | **Service Object *(Non-Agent)*** |

> [!NOTE]
> Although `Zeppelin` subclasses Mesa's `FixedAgent` purely as a framework convenience to attach to `PRCityModel`, architecturally it is a **centralized GPS service object**, not an agent, because it lacks **autonomy** and **proactivity**.

---

## 1. Pedestrians (`CellAgent`)

Mobile agents representing city pedestrians walking from boundary sidewalks to destination parking/building access points (`Park`).

### Agent Type Classification

* **Type**: **Open-Minded Goal-Based Agent with Internal State (Memory)**.
* **Justification**: A `Pedestrian` is **goal-based** because its behaviour is driven by an explicit spatial goal (`__destination: Park`) and a multi-step plan (`route: List[Cell]`) rather than pure stimulus–response rules. It maintains **internal state/memory** (`walk_countdown`, `wait_ticks`, `current_light`, `_guarded_crosswalk_entry`, and randomized `patience` $\in [10, 15]$). Crucially, it is **open-minded** (rather than blindly/fanatically committed): whenever waiting exhausts its patience (`patience <= 0`), it drops its blocked `Park` goal, randomly samples alternative `Park`s from `PRCityModel.parks`, queries `Zeppelin` for a diverting route, and adopts a new destination.

### PEAS Specification (Aligned to PR-City's 5 Environment Features)

| Component             | Description                                                                                                                                                                                                                                                                                            |
| :-------------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Performance** | Safely reach a destination `Park` in minimal ticks; never collide with a `Vehicle` on a `Crosswalk`; never freeze mid-crosswalk; minimize prolonged waiting via open-minded destination switching.                                                                                               |
| **Environment** | PR-City $38 \times 54$ grid (`PAVEMENT`, `CROSSWALK`, `FOOTBRIDGE`, `PARK`), `PTL`s, other pedestrians, and crossing vehicles — **~20% Accessible**, **Non-Deterministic**, **Non-Episodic**, **~75% Dynamic**, **Discrete**.                               |
| **Actuators**   | `walk()` (advance $1$ cell along `route`), `turn(side)` (rotate heading to `Side`), `stand()` (idle at current cell), `mandarETA()` (broadcast tick-scaled ETA to shared-index `PTL`s), and `_change_destination_on_desperation()` (re-target `Park` + query `Zeppelin`).        |
| **Sensors**     | Local $1$-cell check on `route[0]` (`is_crowded`, active `Vehicle` on `Crosswalk`), `LIGHT_RANGE = 5` lookahead along `route` for axis-aligned `PTL`s (`X` or `Z` axis regardless of polarity), and internal state sensors (`walk_countdown`, `patience`, `cell.cell_type`). |

### Sensing Limitations & Capabilities

* **Local Spatial Vision ($1$ cell orthogonal)** & **Axis-Aligned `PTL` Lookahead (`LIGHT_RANGE = 5`)**: Detects `PTL`s along the same crossing axis (`X` or `Z`, regardless of polarity) since crosswalks support bidirectional pedestrian flows.
* **Walking Cadence**: Advances $1$ cell every $4$ ticks (`WALK_CADENCE_TICKS = 3` cooldown ticks between steps). While waiting at a curb (`wait == True`), `walk_countdown` remains at `0` so the pedestrian steps onto the crosswalk immediately when cleared.
* **Commit-to-Clear Crosswalk**: Once standing *on* a `CROSSWALK` cell, the pedestrian ignores subsequent `PTL` transitions to `RED` and only pauses if a `Vehicle` physically occupies the next crosswalk cell.
* **Unconditional Patience (`PATIENCE_MIN = 10`, `PATIENCE_MAX = 15`)**: Every waiting tick (`stand(increment_wait=True)`—whether due to a `RED` `PTL`, a vehicle on a crosswalk, or cell crowding) decrements `patience` by $1$. Advancing $1$ cell (`walk()`) resets `patience` to `patience_capacity`. At `patience <= 0`, the pedestrian samples up to `PATIENCE_CANDIDATES = 4` random alternative `Park`s from `model.parks`, queries `Zeppelin` penalizing `route[0]` (`+35.0`), adopts the best diverting/shortest route, resets `patience`, and walks immediately if `route[0]` is clear.

### Decision Flow (Evaluated Bottom `1` $\uparrow$ Top `7`)

|     Flow     | Number | Criteria                                                                                                                                                                                                  |    Leads to    | Action                                                                                                                                                                                                                                  |
| :----------: | :----: | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :-------------: | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
|    `-`    |   7   | `walk_countdown == 0` **AND** `route` is non-empty **AND** `route[0]` is clear                                                                                                          | $\Rightarrow$ | Rotate toward `route[0]`, walk $1$ step (`cell = route.pop(0)`), reset `wait_ticks = 0` & `patience = patience_capacity`, set `walk_countdown = 3` (if `route` empty, set `arrived = True`)                             |
| $\uparrow$ |   6   | Waiting (`stand(increment_wait=True)`) **AND** `patience` reaches `0` after decrement                                                                                                         | $\Rightarrow$ | Sample up to `4` random alternative `Park`s from `model.parks`, query `Zeppelin` penalizing `route[0]`, adopt best diverting route, reset `patience = patience_capacity`, and walk immediately if new `route[0]` is clear |
| $\uparrow$ |   5   | Currently **NOT** on `Crosswalk` **AND** `route[0]` is `Crosswalk` **AND** (`Vehicle` occupies `route[0]` **OR** axis-aligned `PTL` guarding `route[0]` is `RED`) | $\Rightarrow$ | Rotate toward `route[0]`, stand idle (`wait = True`, `wait_ticks += 1`, `patience -= 1`, keep `walk_countdown = 0`; triggers Row 6 if `patience <= 0`)                                                                      |
| $\uparrow$ |   4   | Currently **ON** `Crosswalk` **AND** an active `Vehicle` physically occupies `route[0]`                                                                                                 | $\Rightarrow$ | Stand idle (`wait = True`, `wait_ticks += 1`, `patience -= 1`, keep `walk_countdown = 0`; ignores `RED` `PTL` to finish clearing; triggers Row 6 if `patience <= 0`)                                                      |
| $\uparrow$ |   3   | `route[0].is_crowded == True` (`len(pedestrians) >= max_pedestrians`)                                                                                                                                 | $\Rightarrow$ | Stand idle (`wait = True`, `wait_ticks += 1`, `patience -= 1`; triggers Row 6 if `patience <= 0`)                                                                                                                               |
| $\uparrow$ |   2   | `walk_countdown > 0`                                                                                                                                                                                    | $\Rightarrow$ | Decrement stride cooldown (`walk_countdown -= 1`)                                                                                                                                                                                     |
|    `+`    |   1   | `arrived == True` **OR** `route` is empty                                                                                                                                                       | $\Rightarrow$ | Remain idle at destination (`stand(increment_wait=False)`)                                                                                                                                                                            |

![pavement_shapes.png](pavement_shapes.png)
**Figure 1.** *All possible pedestrian pavement border shapes (`Set[Side]`)*

---

## 2. Vehicles (`CellAgent`)

Autonomous driver agents navigating drivable cells (`ROAD`, `CROSSWALK`, under `FOOTBRIDGE`) from an origin `Park` to a destination `Park`. All vehicles spawn simultaneously on their assigned origin `Park` cells, and multiple vehicles may occupy any `Park` cell concurrently without blocking traffic.

### Agent Type Classification

* **Type**: **Open-Minded Goal-Based Agent with Internal State & Memory (Hybrid Reactive / Deliberative)**.
* **Justification**: A `Vehicle` pursues an explicit spatial goal (`__destination: Park`) using deliberative `Zeppelin` route plans, tactical forward-gain lane changes, and congestion detours, while combining fast reactive safety layers (front-facing `RED` `VTL` braking, `Crosswalk` pedestrian yielding, and **Contract-Net #3** contra-flow swaps). It maintains rich **internal memory** (`_recent_cells` 10-cell tabu deque, `wait_ticks`, `stuck_ticks`, `lane_change_cooldown`, and randomized `patience` $\in [15, 25]$) and exhibits **open-minded commitment** by abandoning its current `Park` goal for a random alternative `Park` whenever prolonged waiting exhausts its patience.

### PEAS Specification (Aligned to PR-City's 5 Environment Features)

| Component             | Description                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| :-------------------- | :-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Performance** | Reach a destination `Park` safely and swiftly; zero collisions with pedestrians or same-direction vehicles; zero intersection/crosswalk box-blocking; zero lateral ping-pong oscillation; disperse bottlenecks via lane changes, detours, and open-minded re-targeting.                                                                                                                                                                                 |
| **Environment** | PR-City $38 \times 54$ grid (`ROAD`, `CROSSWALK`, `FOOTBRIDGE`, `PARK`), `VTL`s, other vehicles, and crosswalk pedestrians — **~20% Accessible**, **Non-Deterministic**, **Non-Episodic**, **~75% Dynamic**, **Discrete**.                                                                                                                                                                                     |
| **Actuators**   | `_step_onto()` (advance $1$ cell & rotate heading), `frenar()` (brake/idle), `_try_lane_change()` (lateral $1$-cell lane shift), `_negotiate_contraflow_pass()` (synchronized 2-vehicle swap via Contract-Net #3), `_try_stuck_detour()` (tabu-penalized reroute), `_change_destination_on_desperation()` (switch `Park` goal), and `mandarETA()` (broadcast ETA to facing `VTL` index).                                            |
| **Sensors**     | Orthogonal forward vision (`route[0]` and first non-crosswalk exit cell), lateral parallel `Road` vision (`lat_cell` and `lat_fwd`, `flow`, `borders`, active road vehicles), front-facing `VTL` lookahead (`LIGHT_RANGE = 5`, `step_dir == opposite(peer.direction)`), crosswalk pedestrian detector (ignores `Park` pedestrians), and internal memory (`_recent_cells`, `patience`, `stuck_ticks`, `lane_change_cooldown`). |

### Sensing Limitations & Capabilities

* **Shared `Park` Non-Interference**: Vehicles inside any `Park` cell never block other vehicles (`_active_vehicles_on` returns `[]` on `PARK` cells), and vehicles strictly ignore pedestrians inside `Park` cells (`detectarPeaton` checks `CROSSWALK` cells only).
* **Front-Facing `VTL` Lookahead (`LIGHT_RANGE = 5`)**: Matches `VTL`s strictly facing the vehicle's travel direction (`step_dir == opposite(peer.direction)`), preventing false stops at the back of two-way intersection signals when exiting an intersection.
* **Forward-Gain Anti-Oscillation Lane Change**: Only shifts laterally into an adjacent `Road` cell when `lane_change_cooldown == 0`, `lat_cell` and `lat_fwd` are both clear and non-tabu (`not in _recent_cells`), `lat_side in cell.flow` and `fwd in lat_cell.flow`, and `Zeppelin` confirms `new_route[0] is lat_fwd` within `len(route) + 2` (`MAX_LANE_DETOUR = 2`), setting `LANE_COOLDOWN_TICKS = 4`.
* **Synchronized Contract-Net #3 Contra-Flow Swap**: Atomically swaps positions with an oncoming `Vehicle` (`other.route[0] is self.cell`) across two-way `Road` or `Crosswalk` cells within one tick (`_moved_this_tick = True`), preventing multi-vehicle cell pileups.
* **Anti-Loop Stuck Detour (`STUCK_DETOUR_TICKS = 14`)**: When genuinely jammed (not queued behind a `RED` `VTL` or `Crosswalk` pedestrian within 6 cells), requests a `Zeppelin` detour heavily penalizing `_recent_cells` (`+90.0`) and `route[:4]`, rejecting detours that revisit tabu cells or exceed `len(route) + 18`.
* **Unconditional Road Patience (`PATIENCE_MIN = 15`, `PATIENCE_MAX = 25`)**: Decrements `patience` by $1$ on **every** non-`Park` waiting tick (whether stopped at a `RED` `VTL`, yielding to a `Crosswalk` pedestrian, held by a blocked crosswalk exit, or queued behind vehicles). Resets `patience = patience_capacity` on any forward step (`_step_onto`) or lateral lane change (`_try_lane_change`). When `patience <= 0`, samples up to `PATIENCE_CANDIDATES = 4` random alternative `Park`s from `model.parks`, queries `Zeppelin` penalizing `route[0]` (`+35.0`) and `_recent_cells` (`+40.0`), updates `Park.expected` on old and new destinations, overwrites `route`, resets `patience`, and steps immediately if `route[0]` is clear.

### Decision Flow (Evaluated Bottom `1` $\uparrow$ Top `9`)

|     Flow     | Number | Criteria                                                                                                                                                                                                                                                                      |    Leads to    | Action                                                                                                                                                                                                                                                                                   |
| :----------: | :----: | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :-------------: | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
|    `-`    |   9   | `route[0]` is clear **OR** `route[0]` is a `Park` cell (`destination`)                                                                                                                                                                                          | $\Rightarrow$ | Advance $1$ cell (`_step_onto`), update `direction`, record previous road cell in `_recent_cells`, reset `wait_ticks = 0`, `stuck_ticks = 0`, `patience = patience_capacity` (if `route` empty or at `destination`, mark `arrived = True`)                           |
| $\uparrow$ |   8   | `route[0]` holds $1$ oncoming `Vehicle` (`other.route[0] == self.cell`) **AND** **Contract-Net #3 Contra-Flow Swap** is accepted                                                                                                                          | $\Rightarrow$ | Execute synchronized 2-vehicle cell swap (`self` $\leftrightarrow$ `other`), reset `wait_ticks = 0` & `patience = patience_capacity`, mark both `_moved_this_tick = True`                                                                                                    |
| $\uparrow$ |   7   | Waiting on a non-`Park` cell (at `RED` `VTL`, `Crosswalk`, or behind a `Vehicle`) **AND** `patience` reaches `0` after decrement                                                                                                                          | $\Rightarrow$ | Sample up to `4` random alternative `Park`s from `model.parks`, query `Zeppelin` penalizing `route[0]` & `_recent_cells`, adopt best diverting route, update `Park.expected`, reset `patience = patience_capacity`, and advance immediately if new `route[0]` is clear |
| $\uparrow$ |   6   | `route[0]` is blocked by a `Vehicle` **AND** `stuck_ticks >= 14` (not queued at `RED` `VTL`/pedestrian) **AND** `Zeppelin` finds a non-tabu detour ($\le \text{len(route)} + 18$)                                                                   | $\Rightarrow$ | Replace `route` with detour **AND** advance $1$ step onto `detour[0]` (resets `patience`)                                                                                                                                                                                  |
| $\uparrow$ |   5   | `route[0]` (or crosswalk exit) is blocked **AND** `cell` is `Road` **AND** `lane_change_cooldown == 0` **AND** an unoccupied, non-tabu parallel `Road` lane has `lat_fwd` clear and `new_route[0] == lat_fwd` ($\le \text{len(route)} + 2$) | $\Rightarrow$ | Change lane laterally (`cell = lat_cell`, `route = new_route`, `lane_change_cooldown = 4`, reset `wait_ticks = 0`, `stuck_ticks = 0`, `patience = patience_capacity`)                                                                                                        |
| $\uparrow$ |   4   | `route[0]` is blocked by another road `Vehicle` (no swap, lane change, or detour available)                                                                                                                                                                               | $\Rightarrow$ | Brake (`wait = True`, `wait_ticks += 1`, `patience -= 1`; triggers Row 7 if `patience <= 0`)                                                                                                                                                                                     |
| $\uparrow$ |   3   | `route[0]` is `Crosswalk` **AND** (`Pedestrian` occupies `route[0]` **OR** same-direction exit cell beyond the crosswalk strip holds a stalled `Vehicle`)                                                                                               | $\Rightarrow$ | Yield before crosswalk (`wait = True`, `wait_ticks += 1`, `patience -= 1`; attempts Row 5 lane change if only exit is stalled; triggers Row 7 if `patience <= 0`)                                                                                                                |
| $\uparrow$ |   2   | Facing `VTL` on `route[0]` displays **`RED`** (`step_dir == opposite(peer.direction)`)                                                                                                                                                                          | $\Rightarrow$ | Brake at stop-line (`wait = True`, `wait_ticks += 1`, `stuck_ticks = 0`, `patience -= 1`; triggers Row 7 if `patience <= 0`)                                                                                                                                                   |
|    `+`    |   1   | `arrived == True` **OR** `_moved_this_tick == True` **OR** `route` is empty                                                                                                                                                                                 | $\Rightarrow$ | Remain stationary for this tick (if `route` empty, call `_complete_arrival()`)                                                                                                                                                                                                       |

> [!TIP]
> At the end of each tick's vehicle pass, `PRCityModel._resolve_vehicle_wait_cycles()` also detects any closed directed wait ring $v_1 \to v_2 \to \dots \to v_k \to v_1$ ($k \ge 2$) among unmoved road vehicles that are legally clear of `RED` signals and pedestrians, rotating all $k$ vehicles forward $1$ cell atomically.

---

## 3. Vehicular Traffic Lights — `VTL` (`FixedAgent`)

Immobile signal agents installed on `ROAD` and `CROSSWALK` stop-line cells. Multiple `VTL` instances across parallel lanes of the same avenue share a non-unique logical `index: int` and operate as one synchronized signal head.

### Agent Type Classification

* **Type**: **Model-Based Reflex & Utility-Driven Social Agent (Reactive with Internal State)**.
* **Justification**: A `VTL` does not plan spatial paths; instead it reacts every tick to current approach demand (`ETA`, `quantityETA`) combined with **internal temporal state** (`red_wait_ticks`, `green_streak_ticks`, `light`). Within **Contract-Net #1** and **Contract-Net #2**, it computes a composite **utility/priority score** `(effective_eta, -effective_load, index)`—balancing imminent arrival urgency, queue volume, starvation wait time, and $4$-tick platoon continuity—to maximize intersection throughput fairly.

### PEAS Specification (Aligned to PR-City's 5 Environment Features)

| Component             | Description                                                                                                                                                                                                                                                                                                           |
| :-------------------- | :-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Performance** | Prevent vehicular collisions across conflicting `VTL-group` approaches; protect mid-crossing pedestrians on paired `VTL-PTL-group` crosswalks; maximize green platoon throughput while preventing minor-street starvation.                                                                                        |
| **Environment** | Fixed intersection stop-line cells, approaching vehicles within `LIGHT_RANGE = 5`, conflicting `VTL-group` peers, and paired `VTL-PTL-group` `PTL`s — **~20% Accessible**, **Non-Deterministic**, **Non-Episodic**, **~75% Dynamic**, **Discrete**.                            |
| **Actuators**   | `change_light(GREEN                                                                                                                                                                                                                                                                                                   |
| **Sensors**     | `receiveETA(pasos)` messages from approaching vehicles (min `ETA` & `quantityETA` aggregated across shared `index`), Contract-Net proposals from paired `PTL`s (`in_crossing`, `ETA`, `quantityETA`), conflict-group peer states, and internal counters (`red_wait_ticks`, `green_streak_ticks`). |

### Decision Flow (Evaluated Bottom `1` $\uparrow$ Top `5` per Logical VTL Index)

|     Flow     | Number | Criteria                                                                                                                                                                                                                                                                                                                                 |    Leads to    | Action                                                                                                                                                                                                                                                      |
| :----------: | :----: | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :-------------: | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
|    `-`    |   5   | Wins **Contract-Net #2 (`VTL-group`)** ranked by `(effective_eta ASC, effective_load DESC, index ASC)` where `effective_eta = 0` if `red_wait_ticks >= 8` else `ETA`, and `effective_load = quantityETA + 2*red_wait_ticks + platoon_bonus` (`platoon_bonus = 5` if `0 < green_streak_ticks < 4` and `ETA <= 2`) | $\Rightarrow$ | Award **`GREEN`** to all `VTL` lanes with `this.index`, increment `green_streak_ticks += 1`, decay `red_wait_ticks = max(0, red_wait_ticks - 3)` (or `0` when `green_streak_ticks >= 4`)                                                |
| $\uparrow$ |   4   | Loses **Contract-Net #2 (`VTL-group`)** to a higher-ranked conflicting `GREEN` peer `VTL`                                                                                                                                                                                                                                    | $\Rightarrow$ | Award **`RED`** on all `VTL` lanes with `this.index`, reset `green_streak_ticks = 0`, increment `red_wait_ticks += 1` if `this.ETA != None`                                                                                               |
| $\uparrow$ |   3   | Paired `PTL` in **`VTL-PTL-group`** wins **Contract-Net #1** (`ETA_ptl < ETA_vtl`, or equal `ETA` with higher/equal pedestrian count, while `red_wait_ticks < 10`)                                                                                                                                                 | $\Rightarrow$ | Lock **`RED`** for this tick, withdraw from `VTL-group` contention, reset `green_streak_ticks = 0`, increment `red_wait_ticks += 1`                                                                                                           |
| $\uparrow$ |   2   | Paired `PTL` reports `has_crossing_pedestrian() == True` on its guarded `Crosswalk` strip                                                                                                                                                                                                                                          | $\Rightarrow$ | Safety-lock **`RED`** unconditionally until crosswalk clears and withdraw from `VTL-group` contention *(if `red_wait_ticks >= 10` and `ETA != None`, flag paired `PTL`s for `ptl_drain_red` curb hold so the crosswalk drains cleanly)* |
|    `+`    |   1   | `this.ETA is None` **AND** no conflicting `VTL-group` peer is `GREEN` **AND** not locked `RED` by a paired `PTL`                                                                                                                                                                                                   | $\Rightarrow$ | Revert to default **`YELLOW`**, reset `red_wait_ticks = 0` and `green_streak_ticks = 0`                                                                                                                                                         |

---

## 4. Pedestrian Traffic Lights — `PTL` (`FixedAgent`)

Immobile signal agents installed on `PAVEMENT` curb cells adjacent to signalized `CROSSWALK`s. Opposite-curb `PTL`s guarding the same crossing share a non-unique `index: int` (in a separate namespace from `VTL`s).

### Agent Type Classification

* **Type**: **Model-Based Reflex Social Agent (Reactive with Local Crosswalk State Sensing)**.
* **Justification**: A `PTL` operates via direct condition–action rules over live local crosswalk occupancy (`guarded_crosswalks` / `has_crossing_pedestrian()`), approaching pedestrian ETA broadcasts (`ETA`, `quantityETA`), and **Contract-Net #1** outcomes with its paired `VTL`(s). It enforces a strict binary `{GREEN, RED}` domain (defaulting to **`GREEN`**, mapping any `YELLOW` to `GREEN`) with no long-horizon planning.

### PEAS Specification (Aligned to PR-City's 5 Environment Features)

| Component             | Description                                                                                                                                                                                                                                                                                            |
| :-------------------- | :----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Performance** | Guarantee mid-crossing pedestrian safety (`in_crossing` clearance lock); provide default `GREEN` pedestrian access when roads are clear; prevent vehicular starvation by holding *new* curb entries when `ptl_drain_red` is active.                                                            |
| **Environment** | Fixed `Pavement` curb cell, axis-aligned contiguous `guarded_crosswalks`, approaching pedestrians within `LIGHT_RANGE = 5`, and paired `VTL-PTL-group` `VTL`s — **~20% Accessible**, **Non-Deterministic**, **Non-Episodic**, **~75% Dynamic**, **Discrete**. |
| **Actuators**   | `change_light(GREEN                                                                                                                                                                                                                                                                                    |
| **Sensors**     | `receiveETA(eta_metric)` messages from approaching pedestrians (min `ETA` & `quantityETA` aggregated across shared `index`) and direct occupancy sensing across `guarded_crosswalks` (`has_crossing_pedestrian()`).                                                                        |

### Decision Flow (Evaluated Bottom `1` $\uparrow$ Top `4` per Logical PTL Index)

|     Flow     | Number | Criteria                                                                                                                                                                                         |    Leads to    | Action                                                                                                                                                                                                                                                                                    |
| :----------: | :----: | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | :-------------: | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
|    `-`    |   4   | Paired `VTL`(s) in `VTL-PTL-group` are `RED` or `YELLOW` **AND** not in `ptl_drain_red`                                                                                          | $\Rightarrow$ | Display **`GREEN`** on all `PTL` instances sharing `this.index`                                                                                                                                                                                                               |
| $\uparrow$ |   3   | Paired `VTL` in `VTL-PTL-group` is awarded **`GREEN`** (wins Contract-Net #1 & #2, including anti-starvation override at `VTL.red_wait_ticks >= 10` with `in_crossing == False`) | $\Rightarrow$ | Display **`RED`** on all `PTL` instances sharing `this.index` *(holds new curb entries)*                                                                                                                                                                                    |
| $\uparrow$ |   2   | `has_crossing_pedestrian() == True` ($\ge 1$ `Pedestrian` actively on `guarded_crosswalks`)                                                                                              | $\Rightarrow$ | Submit overriding `in_crossing = True` bid locking paired `VTL = RED`; display **`RED`** to new curb entries if paired `VTL` anti-starvation drain (`red_wait_ticks >= 10`) is active, else **`GREEN`** *(mid-crossing pedestrians finish clearing regardless)* |
|    `+`    |   1   | No paired `VTL` in `VTL-PTL-group` has vehicular demand (`all VTL.ETA is None`)                                                                                                            | $\Rightarrow$ | Display default **`GREEN`**                                                                                                                                                                                                                                                       |

---

## 5. Zeppelin Navigation Service (Non-Agentic Service Object)

`Zeppelin` is a centralized **model-level GPS service object** (not an autonomous agent) queried by `Vehicle`s and `Pedestrian`s to compute congestion-aware, flow- and border-compliant routes across the city grid.

### Routing Formulation: Hybrid Congestion + Planned-Load Weighted Dijkstra

1. **Strict Topological Admissibility** (`strict_flows=True`, with relaxed fallback if disconnected):
   * Movement from cell $u$ to orthogonal neighbour $v$ in direction $s \in \text{Side}$ enforces curb/median `borders` ($s \notin u.\text{borders}$, $\text{opposite}(s) \notin v.\text{borders}$), `Park` driveway openings, vehicular flow sets (`Road.flow`, `Crosswalk.vehicular_flows`, `Footbridge.vehicular_flows`, avoiding head-on one-way entries), and pedestrian flow sets (`Pavement.flow`, `has_footbridge_edge`, `Crosswalk.pedestrian_flows`, `Footbridge.pedestrian_flows`).
2. **Dynamic Vehicular Edge Cost Function**:
   $$
   \text{cost}(u \to v) = 1.0 + T_{\text{turn}}(u, v) + 2.5 \cdot N_{\text{veh}}(v) + 2.0 \cdot \mathbb{I}[\text{stalled}(v)] + \min\!\big(2.5,\; 0.35 \cdot L_{\text{planned}}(v)\big) + 1.5 \cdot \mathbb{I}[\text{ped\_crosswalk}(v)] + B_{\text{dir}}(u, v) + P_{\text{blocked}}(v) + \epsilon
   $$

   * $T_{\text{turn}}(u, v) = 0.14$ when changing heading relative to the previous edge (smooths unnecessary zigzags).
   * $N_{\text{veh}}(v)$: Active non-arrived road vehicles on non-`Park` cell $v$ (`Park` cells always return cost `1.0`).
   * $\mathbb{I}[\text{stalled}(v)]$: Equal to $1$ if any vehicle on $v$ has `wait_ticks >= 3`.
   * $L_{\text{planned}}(v)$: Short-horizon ($K = 8$ steps) planned corridor load across active vehicle routes, capped at $+2.5$ per cell to balance parallel multi-lane avenues without forcing excessive detours.
   * $\mathbb{I}[\text{ped\_crosswalk}(v)]$: Equal to $1$ if $v$ is a `Crosswalk` occupied by pedestrians.
   * $B_{\text{dir}}(u, v)$: **Keep-right separation** (`+0.65`) on 2-lane bidirectional corridors so opposing streams use dedicated lanes, plus `+0.8` on narrow single-lane two-way channelized connectors.
   * $P_{\text{blocked}}(v)$: Optional tabu/blocked-segment penalties passed during lane changes, stuck detours, or open-minded patience destination switches.
   * $\epsilon \sim \mathcal{U}(0, 0.03)$: Symmetry-breaking jitter across parallel lanes.
3. **Pedestrian Edge Cost**: $\text{cost}(u \to v) = 1.0 + T_{\text{turn}} + 0.15 \cdot N_{\text{ped}}(v) + P_{\text{blocked}}(v) + \epsilon$.

---

## 6. Contract-Net Communication Protocols

### Protocol A: `VTL ↔ PTL` Crosswalk Arbitration (`VTL-PTL-group`)

```mermaid
sequenceDiagram
    participant VL as VTL Group Leader (index i)
    participant PL as Paired PTL Leader(s) (VTL-PTL-group)
    Note over VL,PL: Stage 1 of asignTrafficLight()
    VL->>PL: Check has_crossing_pedestrian() across guarded_crosswalks
    alt Pedestrian actively mid-crossing (in_crossing == True)
        PL-->>VL: Safety Lock (in_crossing=True)
        Note over VL: Lock VTL = RED & withdraw from VTL-group.<br/>If red_wait_ticks >= 10 & VTL has demand: set ptl_drain_red.
    else Crosswalk clear & (VTL or PTL has ETA demand)
        VL->>PL: SendContract (CFP)
        PL-->>VL: receiveContract -> Proposal(ETA, quantityETA, in_crossing=False)
        Note over VL: evaluateContracts():<br/>1) If VTL.red_wait_ticks >= 10 & VTL.ETA != None -> VTL wins<br/>2) Else lowest ETA wins (tie: higher quantityETA, then PTL priority)
        VL->>PL: Award: if PTL wins -> lock VTL = RED; else VTL enters Stage 2
    end
```

### Protocol B: `VTL ↔ VTL` Intersection Arbitration (`VTL-group`)

```mermaid
sequenceDiagram
    participant V1 as Candidate VTL Leader (A)
    participant V2 as Conflicting VTL Leader (B) in VTL-group
    Note over V1,V2: Stage 2 of asignTrafficLight() (excludes VTLs locked RED in Stage 1)
    V1->>V2: Exchange Bids: (effective_eta, effective_load, index)
    Note right of V1: effective_eta = 0 if red_wait_ticks >= 8 else ETA<br/>platoon_bonus = 5 if 0 < green_streak_ticks < 4 & ETA <= 2 else 0<br/>effective_load = quantityETA + 2*red_wait_ticks + platoon_bonus
    V2-->>V1: Ranked globally by (effective_eta ASC, effective_load DESC, index ASC)
    Note over V1,V2: Stage 3 Awards:<br/>Winner -> GREEN (green_streak += 1, paired PTL -> RED)<br/>Conflicting peer -> RED (red_wait_ticks += 1 if ETA != None)<br/>Idle VTL -> YELLOW (paired PTL -> GREEN)
```

### Protocol C: `Vehicle ↔ Vehicle` Synchronized Two-Way Contra-Flow Swap

```mermaid
sequenceDiagram
    participant VA as Initiator Vehicle (A on cell_A)
    participant VB as Oncoming Vehicle (B on cell_B)
    VA->>VB: CFP: receive_contraflow_cfp(initiator=A, from=cell_A, to=cell_B, dir=dir_A)
    Note right of VB: Checks:<br/>1) Neither A nor B has _moved_this_tick<br/>2) B.route[0] == cell_A (mutual swap)<br/>3) cell_A clear of facing RED VTL & Crosswalk pedestrians
    VB-->>VA: Proposal(accepted=True/False)
    alt accepted == True
        VA->>VB: Award: Atomic 2-vehicle swap (A -> cell_B, B -> cell_A)
        Note over VA,VB: Both reset wait_ticks, stuck_ticks, patience & set _moved_this_tick = True
    else accepted == False
        Note over VA: Fallback to tactical lane change, detour, patience, or brake
    end
```
