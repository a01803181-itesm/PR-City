# PR-City Multi-Agent & Navigation Service Architecture

* [Architecture Overview & Conventions](#architecture-overview--conventions)
* [1. Pedestrians (`CellAgent`)](#1-pedestrians-cellagent)
* [2. Vehicles (`CellAgent`)](#2-vehicles-cellagent)
* [3. Vehicular Traffic Lights — `VTL` (`FixedAgent`)](#3-vehicular-traffic-lights--vtl-fixedagent)
* [4. Pedestrian Traffic Lights — `PTL` (`FixedAgent`)](#4-pedestrian-traffic-lights--ptl-fixedagent)
* [5. Zeppelin Navigation Service (Non-Agentic GPS)](#5-zeppelin-navigation-service-non-agentic-gps)
* [6. Contract-Net Communication Protocols](#6-contract-net-communication-protocols)

---

## Architecture Overview & Conventions

All entities operate over a discrete 2D **Mesa `OrthogonalMooreGrid`** ($38 \times 54$) aligned to Unity's top-down $XZ$ plane:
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

## 1. Pedestrians (`CellAgent`)

Mobile agents representing city pedestrians walking from boundary sidewalks to destination parking/building access points (`Park`).

### Sensing Limitations
* **Local Spatial Vision ($1$ cell orthogonal)**: Inspects immediate orthogonal neighbour cells (`PAVEMENT`, `CROSSWALK`, `FOOTBRIDGE`, `PARK`), their `borders: Set[Side]`, crowd levels (`is_crowded`), and whether a `Vehicle` currently occupies an adjacent `CROSSWALK` cell.
* **Axis-Aligned PTL Lookahead ($5$ route cells)**: Scans up to `LIGHT_RANGE = 5` steps ahead along its planned route to detect `PTL` signals guarding an upcoming `CROSSWALK` whose `direction` lies on the **same movement axis** ($X$-axis `{X_POSITIVE, X_NEGATIVE}` or $Z$-axis `{Z_POSITIVE, Z_NEGATIVE}`), regardless of positive/negative polarity since crosswalks support bidirectional pedestrian flows.
* **Walking Cadence**: Executes one physical cell step every $4$ simulation ticks (`walk_countdown = 3` cooldown ticks between steps). While waiting at a curb (`wait == True`), `walk_countdown` remains at `0` so the pedestrian steps onto the crosswalk immediately on the tick the signal permits.

### Capabilities
* **Walk $1$ cell ahead** onto legal walkable infrastructure (`PAVEMENT`, `CROSSWALK`, `FOOTBRIDGE`, or destination `PARK`) respecting directional `flow` / `pedestrian_flows` and `borders`.
* **Rotate ($90^\circ$ / $180^\circ$ about the $Y$-axis)** to align heading (`direction: Side`) with the next route step.
* **Stand idle** (`wait = True`) when blocked by a curb-side `RED` `PTL`, a vehicle occupying the next crosswalk cell, or cell crowding.
* **Commit-to-Clear Crosswalk**: Once standing *on* a `CROSSWALK` cell, the pedestrian ignores subsequent `PTL` transitions to `RED` and continues walking until reaching the opposite `PAVEMENT` / `PARK`, preventing mid-road deadlocks.
* **Emit ETA**: Broadcasts remaining steps (`pasos`) to all `PTL` instances sharing the logical `index` of the approached crosswalk.
* **Request GPS Route**: Queries the `Zeppelin` service upon spawning (and if ever blocked by a topological detour) and stores `route: List[Cell]` in internal memory.

### Decision Flow (Evaluated Bottom `1` $\uparrow$ Top `6`)

| Flow | Number | Criteria | Leads to | Action |
| :---: | :---: | --- | :---: | --- |
| `-` | 6 | `walk_countdown == 0` **AND** `route` is non-empty | $\Rightarrow$ | Rotate toward `route[0]`, walk $1$ step ahead (`cell = route.pop(0)`), and set `walk_countdown = 3` (if `route` becomes empty, set `arrived = True`) |
| $\uparrow$ | 5 | Currently **NOT** on `Crosswalk` **AND** `route[0]` is `Crosswalk` **AND** (`Vehicle` occupies `route[0]` **OR** axis-aligned `PTL` guarding `route[0]` is `RED`) | $\Rightarrow$ | Rotate toward `route[0]` **AND** stand idle at the curb (`wait = True`, keep `walk_countdown = 0`) |
| $\uparrow$ | 4 | Currently **ON** `Crosswalk` **AND** a `Vehicle` physically occupies `route[0]` | $\Rightarrow$ | Stand idle (`wait = True`, keep `walk_countdown = 0`) until `route[0]` clears *(ignores `RED` `PTL` to finish clearing the crosswalk)* |
| $\uparrow$ | 3 | `route[0].is_crowded == True` (`len(pedestrians) >= max_pedestrians`) | $\Rightarrow$ | Stand idle (`wait = True`, keep `walk_countdown = 0`) |
| $\uparrow$ | 2 | `walk_countdown > 0` | $\Rightarrow$ | Decrement stride cooldown (`walk_countdown -= 1`) |
| `+` | 1 | `arrived == True` **OR** `route` is empty | $\Rightarrow$ | Remain idle at destination (`stand()`) |

![pavement_shapes.png](pavement_shapes.png)
**Figure 1.** *All possible pedestrian pavement border shapes (`Set[Side]`)*

---

## 2. Vehicles (`CellAgent`)

Autonomous driver agents navigating drivable cells (`ROAD`, `CROSSWALK`, under `FOOTBRIDGE`) from an origin `Park` to a destination `Park`.

### Sensing Limitations
* **Orthogonal & Lateral Vision ($1$ cell)**: Perceives the forward cell `route[0]`, the cell immediately beyond a crosswalk (`route[1]` for anti-box-blocking), and immediate left/right lateral `ROAD` cells (checking `Road.flow`, `borders`, and vehicle/pedestrian occupancy).
* **VTL Lookahead ($5$ route cells)**: Scans up to `LIGHT_RANGE = 5` steps ahead along `route` to detect `VTL` signals on its lane and read their shared `index` and current `TrafficLightColour` (`GREEN`, `YELLOW`, `RED`).
* **Park Dispatch Awareness**: Knows whether it is still queued inside its origin `Park`'s virtual garage (`in_garage == True`) awaiting a clear exit road cell.

### Capabilities
* **Advance $1$ cell per tick** along legal vehicular flows (`Road.flow`, `Crosswalk.vehicular_flows`, `Footbridge.vehicular_flows`).
* **Rotate ($90^\circ$ about the $Y$-axis)** to match movement direction (`direction: Side`).
* **Brake / Stay Idle** (`wait = True`, incrementing `wait_ticks`) before a `RED` `VTL`, an occupied `Crosswalk`, or a blocked cell.
* **Unconditional Pedestrian Priority**: Yields before any `Crosswalk` occupied by a `Pedestrian`, and refuses to enter a `Crosswalk` if the exit cell immediately beyond it is blocked by a stopped vehicle (*"Don't Block the Box"*).
* **Tactical Peripheral Lane Change + Zeppelin Re-Query**: When `route[0]` is occupied by a same-direction vehicle and `lane_change_cooldown == 0`, inspects adjacent left/right `ROAD` cells that share `this.direction in lateral.flow`, have no separating `border`, and are unoccupied; queries `Zeppelin` from that lateral cell and switches lanes if a valid path exists within `len(route) + 6` steps.
* **Contract-Net Two-Way Road Cell Sharing**: Initiates a **Contract-Net CFP** with an oncoming `Vehicle` on a bidirectional `ROAD` cell (`len(flow) >= 2`) so two opposing vehicles can safely share/swap cells without causing 3-vehicle deadlocks.
* **Dynamic Stuck Re-Routing**: If `wait_ticks >= 6` while *not* stopped at a `RED` `VTL`, requests a congestion-penalized detour route from `Zeppelin`.
* **Emit ETA**: Broadcasts `pasos` ($1 \dots 5$) to all `VTL` instances sharing the detected `vtl.index`.

### Decision Flow (Evaluated Bottom `1` $\uparrow$ Top `9`)

| Flow | Number | Criteria | Leads to | Action |
| :---: | :---: | --- | :---: | --- |
| `-` | 9 | `route[0]` is clear (or is `destination` `Park`) | $\Rightarrow$ | Advance $1$ cell (`cell = route.pop(0)`), update `direction`, reset `wait_ticks = 0` (if `route` empty, mark `arrived = True` and park in `destination`) |
| $\uparrow$ | 8 | `route[0]` is occupied by $1$ oncoming `Vehicle` on a two-way `Road` **AND** **Contract-Net Contra-Flow Pass** is accepted | $\Rightarrow$ | Advance $1$ cell onto shared two-way `Road` cell (`cell = route.pop(0)`), reset `wait_ticks = 0` |
| $\uparrow$ | 7 | `route[0]` is blocked by a `Vehicle` **AND** `wait_ticks >= 6` **AND** `Zeppelin` finds an open detour penalizing `route[0]` | $\Rightarrow$ | Replace `route` with detour **AND** advance $1$ step if new `route[0]` is clear (else wait) |
| $\uparrow$ | 6 | `route[0]` is blocked by a `Vehicle` **AND** `cell` is `Road` **AND** `lane_change_cooldown == 0` **AND** an unoccupied parallel lateral `Road` cell has a valid `Zeppelin` route ($\le \text{len(route)} + 6$) | $\Rightarrow$ | Change lane laterally (`cell = lateral_cell`, `route = new_route`, `lane_change_cooldown = 2`, `wait_ticks = 0`) |
| $\uparrow$ | 5 | `route[0]` is blocked by another `Vehicle` (collision / rejected two-way CFP) | $\Rightarrow$ | Brake (`wait = True`, `wait_ticks += 1`) |
| $\uparrow$ | 4 | `route[0]` is `Crosswalk` **AND** (`Pedestrian` occupies `route[0]` **OR** exit cell `route[1]` holds a stopped `Vehicle`) | $\Rightarrow$ | Yield before crosswalk (`wait = True`, `wait_ticks += 1`) |
| $\uparrow$ | 3 | `current_light` (`VTL`) is on `route[0]` **AND** `current_light.light == RED` | $\Rightarrow$ | Brake at stop-line (`wait = True`, `wait_ticks += 1`) |
| $\uparrow$ | 2 | `in_garage == True` (inside origin `Park` `dispatch_queue`) | $\Rightarrow$ | If at head of `origin_park.dispatch_queue` and exit road cell is free, request fresh `Zeppelin` route, step onto road (`in_garage = False`); otherwise wait in garage |
| `+` | 1 | `arrived == True` **OR** (`not in_garage` **AND** `route` is empty) | $\Rightarrow$ | Remain parked (`arrived = True`, `wait = False`) |

---

## 3. Vehicular Traffic Lights — `VTL` (`FixedAgent`)

Immobile signal agents installed on `ROAD` and `CROSSWALK` stop-line cells. Multiple `VTL` instances across parallel lanes of the same avenue share a non-unique logical `index: int` and act as one synchronized signal head.

### Sensing Limitations
* **Default Idle Signal**: Displays **`YELLOW`** when neither its own approach, its `VTL-group` peers, nor its paired `VTL-PTL-group` crosswalk have active demand.
* **Approach ETA Reception**: Receives `(ETA, count)` messages emitted by `Vehicle`s within `LIGHT_RANGE = 5` cells along its lane(s), aggregated across all `VTL` agents sharing the same `index`.
* **Scoped Group Communication**: Communicates exclusively with:
  1. Paired `PTL` indices belonging to its **`VTL-PTL-group`** (`Set` of VTL & PTL indices).
  2. Conflicting `VTL` indices belonging to its **`VTL-group`(s)** (`Set[int]` of VTL indices).

### Capabilities
* **Signal Transitions**: Switches between `YELLOW` (idle/caution), `GREEN` (right-of-way), and `RED` (stop), synchronizing all lane instances sharing `this.index`.
* **Anti-Starvation Tracking**: Tracks `red_wait_ticks` whenever vehicles are queued (`ETA != None`) while `light == RED`.
* **Dual Contract-Net Coordination**:
  1. Executes **Contract-Net #1 (`VTL-PTL-group`)** with paired `PTL`(s) to arbitrate vehicle vs. pedestrian crossing priority.
  2. Executes **Contract-Net #2 (`VTL-group`)** with conflicting vehicular approaches (excluding any `VTL` already locked `RED` in Contract-Net #1 so non-conflicting approaches are never needlessly blocked).

### Decision Flow (Evaluated Bottom `1` $\uparrow$ Top `5` per Logical VTL Index)

| Flow | Number | Criteria | Leads to | Action |
| :---: | :---: | --- | :---: | --- |
| `-` | 5 | Wins **Contract-Net #2 (`VTL-group`)** (lowest `ETA`, tie-broken by highest `quantityETA + wait_bonus`, then lowest `index` among non-`RED`-locked group peers) | $\Rightarrow$ | Award **`GREEN`** to all `VTL` lanes with `this.index`, reset `red_wait_ticks = 0` |
| $\uparrow$ | 4 | Loses **Contract-Net #2 (`VTL-group`)** to a conflicting `GREEN` peer `VTL` (or `this.ETA is None` while a conflicting peer `VTL` is `GREEN`) | $\Rightarrow$ | Set **`RED`** on all `VTL` lanes with `this.index` (increment `red_wait_ticks` if `this.ETA != None`) |
| $\uparrow$ | 3 | Paired `PTL` in **`VTL-PTL-group`** wins **Contract-Net #1** (`ETA_ptl < ETA_vtl`, or equal `ETA` with higher/equal pedestrian count, and `red_wait_ticks < 12`) | $\Rightarrow$ | Lock **`RED`** for this tick, withdraw from `VTL-group` contention, increment `red_wait_ticks` |
| $\uparrow$ | 2 | Paired `Crosswalk` in **`VTL-PTL-group`** currently has $\ge 1$ `Pedestrian` actively mid-crossing (`in_crossing == True`) | $\Rightarrow$ | Safety-lock **`RED`** unconditionally until crosswalk clears, withdraw from `VTL-group` contention |
| `+` | 1 | `this.ETA is None` **AND** no paired `PTL` has demand (`PTL.ETA is None` and `not in_crossing`) **AND** no peer in `VTL-group` has demand | $\Rightarrow$ | Revert to default **`YELLOW`**, reset `red_wait_ticks = 0` |

---

## 4. Pedestrian Traffic Lights — `PTL` (`FixedAgent`)

Immobile signal agents installed on `PAVEMENT` curb cells adjacent to signalized `CROSSWALK`s. Opposite-curb `PTL`s guarding the same crossing share a non-unique `index: int` (in a separate index namespace from `VTL`s).

### Sensing Limitations
* **Binary Signal Domain (No Yellow)**: Displays **`GREEN`** by default and operates strictly over **`{GREEN, RED}`** (never `YELLOW`).
* **Pedestrian ETA & Active Crosswalk Sensing**:
  * Receives `ETA` messages from approaching `Pedestrian`s within `LIGHT_RANGE = 5` along its crossing axis, aggregated across shared `ptl.index`.
  * Directly senses whether any `Pedestrian` currently occupies the `Crosswalk` cell(s) adjacent to its curb (`in_crossing: bool`).
* **Scoped Group Communication**: Communicates with paired `VTL` indices in its **`VTL-PTL-group`**.

### Capabilities
* **Signal Transitions**: Switches between `GREEN` (walk permitted) and `RED` (do not start crossing; pedestrians already on the crosswalk finish clearing).
* **Contract-Net #1 Bidding**: Submits `(in_crossing, min_ETA, quantityETA)` proposals in response to paired `VTL` CFPs and applies the resulting contract award.

### Decision Flow (Evaluated Bottom `1` $\uparrow$ Top `4` per Logical PTL Index)

| Flow | Number | Criteria | Leads to | Action |
| :---: | :---: | --- | :---: | --- |
| `-` | 4 | Paired `VTL`(s) in `VTL-PTL-group` are set to `RED` or `YELLOW` (either `PTL` won Contract-Net #1 or `VTL` lost Contract-Net #2) | $\Rightarrow$ | Display **`GREEN`** on all `PTL` instances with `this.index` |
| $\uparrow$ | 3 | Paired `VTL` in `VTL-PTL-group` wins both Contract-Net #1 and Contract-Net #2 (`VTL.light == GREEN`, including anti-starvation override when `VTL.red_wait_ticks >= 12` and `in_crossing == False`) | $\Rightarrow$ | Display **`RED`** on all `PTL` instances with `this.index` *(blocks new curb entries)* |
| $\uparrow$ | 2 | `in_crossing == True` ($\ge 1$ `Pedestrian` currently occupying guarded `Crosswalk` cells) | $\Rightarrow$ | Submit overriding `in_crossing` bid to keep paired `VTL = RED`; display **`GREEN`** (or **`RED`** to new curb entries if `VTL` anti-starvation flush is pending) |
| `+` | 1 | No paired `VTL` in `VTL-PTL-group` has vehicle demand (`all VTL.ETA is None`) | $\Rightarrow$ | Display default **`GREEN`** |

---

## 5. Zeppelin Navigation Service (Non-Agentic GPS)

`Zeppelin` is a centralized **model-level navigation service** (not an autonomous decision-making agent) queried by `Vehicle`s and `Pedestrian`s to compute optimal, flow-compliant routes across the city grid.

### Routing Formulation: Hybrid Congestion + Planned-Load Weighted Dijkstra
1. **Strict Topological Admissibility**:
   * Movement from cell $u$ to orthogonal neighbour $v$ in direction $s \in \text{Side}$ is legal iff:
     * $s \notin u.\text{borders}$ and $\text{opposite}(s) \notin v.\text{borders}$ (prevents crossing walls, curbs, or median strips).
     * **Vehicular mode**: $v$ is `ROAD`, `CROSSWALK`, `FOOTBRIDGE`, or destination `PARK`, and $s$ belongs to $u$'s allowed vehicular flow set (`Road.flow`, `Crosswalk.vehicular_flows`, `Footbridge.vehicular_flows`, or open `Park` exit).
     * **Pedestrian mode**: $v$ is `PAVEMENT`, `CROSSWALK`, `FOOTBRIDGE`, or destination `PARK`, and $s$ belongs to $u$'s allowed pedestrian flow set (`Pavement.flow`, `Crosswalk.pedestrian_flows`, `Footbridge.pedestrian_flows`, or open `Park` exit).
2. **Dynamic Edge Cost Function**:
   $$\text{cost}(u \to v) = 1.0 + 3.5 \cdot N_{\text{veh}}(v) + 2.5 \cdot \mathbb{I}[\text{stalled}(v)] + 0.75 \cdot L_{\text{planned}}(v) + 1.5 \cdot \mathbb{I}[\text{ped\_crosswalk}(v)] + P_{\text{detour}}(v) + \epsilon$$
   * $N_{\text{veh}}(v)$: Number of active vehicles currently on cell $v$.
   * $\mathbb{I}[\text{stalled}(v)]$: Indicator equal to $1$ if a vehicle on $v$ has `wait_ticks >= 2`.
   * $L_{\text{planned}}(v)$: Number of active vehicles whose next $K = 8$ planned route steps pass through $v$ (forecasts corridor congestion before queues even materialize and distributes vehicles across parallel lanes).
   * $\mathbb{I}[\text{ped\_crosswalk}(v)]$: Indicator equal to $1$ if $v$ is a `Crosswalk` currently occupied by pedestrians.
   * $P_{\text{detour}}(v)$: Optional cell penalty (`+25.0`) passed when a stuck vehicle (`wait_ticks >= 6`) requests a detour around a blocked cell.
   * $\epsilon \sim \mathcal{U}(0, 0.05)$: Symmetry-breaking jitter so parallel multi-lane roads split traffic evenly.
3. **High-Saturation Admission Control (Over-Capacity Handling)**:
   * Because congestion is modelled as **soft edge weights** rather than hard walls, `Zeppelin` always finds a valid path whenever `origin` and `destination` are topologically connected.
   * When `n_vehicles` exceeds simultaneous street capacity (e.g., `150–200` vehicles), excess vehicles wait inside their `origin_park.dispatch_queue` and request a fresh `Zeppelin` route at the exact tick they exit onto the road—preventing grid-wide percolation lockup.

---

## 6. Contract-Net Communication Protocols

### Protocol A: `VTL ↔ PTL` Crosswalk Arbitration (`VTL-PTL-group`)
1. **Task Announcement (CFP)**: Logical `VTL` leader sends a CFP to all paired logical `PTL`s in its `VTL-PTL-group` whenever vehicle or pedestrian demand is detected.
2. **Bidding (Proposals)**: Each paired `PTL` replies with `{in_crossing: bool, min_ETA: int | None, quantityETA: int}`, while `VTL` contributes `{min_ETA: int | None, quantityETA: int, red_wait_ticks: int}`.
3. **Evaluation & Award**:
   * If `in_crossing == True`: `PTL` wins unconditionally (`VTL = RED`) so pedestrians never get trapped mid-crosswalk.
   * Else if `VTL.red_wait_ticks >= 12` and `VTL.min_ETA is not None`: `VTL` wins anti-starvation right-of-way (`PTL = RED` holds new sidewalk pedestrians).
   * Else lowest `min_ETA` wins (ties broken by highest `quantityETA`, then `PTL` pedestrian priority).

### Protocol B: `VTL ↔ VTL` Intersection Arbitration (`VTL-group`)
1. **Task Announcement (CFP)**: Active `VTL` indices that were **not** locked `RED` by Protocol A exchange CFPs across their `VTL-group` conflict sets.
2. **Bidding (Proposals)**: Each candidate submits `{index, min_ETA, effective_load: quantityETA + red_wait_ticks // 3}`.
3. **Evaluation & Award**: Candidates are ranked globally by `(min_ETA ASC, effective_load DESC, index ASC)`. Iteratively, the highest-ranked undecided `VTL` without an already-awarded `GREEN` neighbour in any shared `VTL-group` is awarded **`GREEN`**, and its direct conflict peers in those `VTL-group`s are awarded **`RED`**.

### Protocol C: `Vehicle ↔ Vehicle` Two-Way Road Contra-Flow Pass
```mermaid
sequenceDiagram
    participant VA as Initiator Vehicle (A)
    participant VB as Oncoming Vehicle (B)
    VA->>VB: CFP: request_contraflow_pass(from=cell_A, to=cell_B, dir=dir_A)
    Note right of VB: Checks:<br/>1) cell_B is Road with opposite flows<br/>2) vehicles on cell_B < 2<br/>3) VB.route[0] == cell_A and vehicles on cell_A < 2
    VB-->>VA: Proposal(accepted=True/False)
    VA->>VB: Award: mutual contra-flow pass for current tick
```
