# Fire Spread + Fire Truck Scenario (Part 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A pre-built, view-only QTSC1 fire demo: floors catch fire one after another while a fire truck, recorded from a real SUMO run with the Đường số 2 jam, drives to QTSC1. Everything replays on the Fire Simulation clock.

**Architecture:** Offline Python (in `simulation/`) computes the floor timeline with a rule-based spread model. It records one SUMO run with the truck in it (whole traffic at 1 Hz) and writes two JSON files into `public/fire-sim/`. On the web, a new `src/app/features/fire-scenario/` feature derives floor states, events and countdown from `FireSimService.time()`. It feeds the recorded traffic to the existing `LiveTrafficService` renderer through a replay source, so it uses the same rendering path as live traffic.

**Tech Stack:** Python 3.12 + libsumo 1.28 (`simulation/.runtime`), unittest; Angular 21 signals, ArcGIS JS 5 SceneView, Vitest via `ng test`.

**Spec:** `docs/superpowers/specs/2026-11-26-fire-spread-truck-scenario-design.md` (approved 2026-11-27; alignment gate passed, see its last section).

## Global Constraints

- No git in this project: there are no commit steps. Each task ends by listing every changed line in a shared (pre-existing) file in the task report, so the user can re-apply it by hand.
- New work in new files. Shared files are changed only where this plan names them.
- Never lower visual quality or smoothness: full-detail truck model, vehicle update interval stays `VEHICLE_UPDATE_INTERVAL_MS = 100`, no change to how existing layers render.
- Vertical placement: everything on QTSC1 uses `QTSC1_BASE_Z` (= 20.88) exported from `src/app/features/fire-sim/services/fire-sim.service.ts`, with `elevationInfo: { mode: 'absolute-height', offset: QTSC1_BASE_Z }` and z in the QTSC1 model frame (z = 0 at the ground floor).
- Every assumed value is listed in `meta.assumptions` of the scenario file with a one-line note, and shown as "assumed" in the panel legend.
- The truck obeys `simulation/avoid_roads.json` (`close_avoided_roads`). `python3 -m unittest discover -s simulation -p 'test_*.py'` must still pass.
- Scenario time 0 = FDS ignition = `FireSimService.time()` 0. Alarm at 60 s (`fireHeatC`, unchanged).
- UI copy in English, like the existing Fire Simulation panel.
- Run web tests with `npx ng test --watch=false --include='<glob>'` and Python tests from `simulation/` with `python3 -m unittest <module>`.

## Review Focus

1. Seeking forward past the extinguish moment with the slider: smoke must be in the state a straight play would show at that time, and playback must not start by itself. Pinned in Task 4 (`extinguish(at)` does not play) and Task 7 (seek test).
2. Closing the Fire Simulation panel mid-scenario: live SUMO traffic comes back, the floor overlay is gone, and no replay timer keeps running. Pinned in Task 6 (source `close()` stops the timer) and Task 7 (close test).
3. Scenario JSON missing (404) or malformed: the FDS smoke plays exactly as today and the manual "Fire truck arrived" button is still there. Pinned in Task 7.
4. SUMO vehicles switched off (traffic layer not attached): no errors. The panel shows "Turn on SUMO vehicles to see the fire truck". Pinned in Task 7.
5. Browser tab hidden for a while, so the replay timer is throttled: when the tab comes back, no duplicated or frozen vehicles. The emitted `time` jumps more than 1 s, which hits the existing reset path in `renderStream`. Pinned in Task 6.

---

### Task 1: Spread model (offline)

**Files:**
- Create: `simulation/fire_spread.py`
- Test: `simulation/test_fire_spread.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Floor: id: str; label: str; level: int; use: str; fire_load: float` where `use` ∈ `{'ignition','office','atrium','lobby','basement'}`, and `level` is the vertical order (B1 = -1, F01 = 1 … F10 = 10).
  - `QTSC1_FLOORS: list[Floor]`: B1 basement 0 (never reached), F01 lobby 100, F02 office 420, F03 ignition 1500, F04–F06 office 420, F07–F10 atrium 300 (MJ/m², Eurocode EN 1991-1-2 means, assumed).
  - `@dataclass(frozen=True) class Params` with defaults: `alpha = {'ignition': 0.19, 'office': 0.047, 'atrium': 0.047, 'lobby': 0.003}` (kW/s², NFPA t² ultra-fast / fast / slow), `developed_kw = 1000`, `flashover_kw = 3000`, `vertical_delay_s = 90`, `atrium_delay_factor = 0.5`, `smoke_lead_s = 60`, `atrium_smoke_s = 120`, `extinguish_base_s = 120`, `extinguish_s_per_mj = 0.2`, `extinguish_stagger_s = 30`.
  - `def floor_timeline(floors: list[Floor], attack_s: float, p: Params = Params()) -> dict[str, list[tuple[float, str]]]`: per floor id, the time-ordered state changes. States: `normal, smoke, ignited, developed, fully_involved, extinguishing, out`. A floor with no changes stays `normal`.
  - `def state_at(changes: list[tuple[float, str]], t: float) -> str`
  - `def assumptions(p: Params) -> list[dict]`: `{key, value, unit, note}` for every Params field and every fire load.

Rules that the signature does not determine:
- Ignition floor: ignited 0, developed √(developed_kw/α), fully involved √(flashover_kw/α).
- The next floor up ignites `vertical_delay_s` after the floor below is fully involved, or `vertical_delay_s × atrium_delay_factor` if it is an atrium floor. It then grows with its own α. No downward spread. A floor that would ignite at or after `attack_s` never ignites.
- Smoke: a non-atrium floor above the ignition floor gets `smoke` `smoke_lead_s` after the floor below reaches `developed`, if that comes before its own ignition. Atrium floors get `smoke` at ignition-floor developed + `atrium_smoke_s`.
- At `attack_s`, burning floors (ignited / developed / fully_involved) are ordered most involved first, then lowest level first. The k-th one goes `extinguishing` at `attack_s + k × extinguish_stagger_s`. It goes `out` after a further `extinguish_base_s + extinguish_s_per_mj × fire_load`. Smoke-only floors go `out` when the last burning floor goes `out`.

- [ ] **Step 1: Write the failing tests** in `simulation/test_fire_spread.py`:
  - `test_state_order`: for every floor, the states in its changes follow the order normal→smoke→ignited→developed→fully_involved→extinguishing→out (skipping allowed, never going back).
  - `test_upward_only`: with `attack_s=10_000`, F01, F02 and B1 have no `ignited` change.
  - `test_ignition_floor_growth`: F03 changes start with `(0, 'ignited')`; developed ≈ 72.5 s, fully involved ≈ 125.7 s (`assertAlmostEqual(..., places=1)`).
  - `test_atrium_shortcut`: with `attack_s=10_000`, the gap between F06 fully involved and F07 ignited is 45 s, and between F05 fully involved and F06 ignited is 90 s.
  - `test_fire_load_scales_extinguish`: the `extinguishing`→`out` duration of F03 (1500) is longer than F04's (420), and equals `120 + 0.2 × 1500`.
  - `test_target_outcome_at_arrival`: with `attack_s = 820` and `arrival = 700`, `state_at` at 700 gives F03 `fully_involved`, F04 and F05 in {ignited, developed, fully_involved}, F06 not burning, F07–F10 `smoke`.
  - `test_no_ignition_after_attack`: with `attack_s=820`, F06 never gets `ignited`.
  - `test_assumptions_listed`: every `Params` field and every floor's fire load appears in `assumptions()` with a non-empty note.

- [ ] **Step 2: Run them and see them fail.** Run (from `simulation/`): `python3 -m unittest test_fire_spread -v`. Expected: `ModuleNotFoundError: fire_spread`.
- [ ] **Step 3: Implement `simulation/fire_spread.py`** to the interfaces and rules above. Stdlib only.
- [ ] **Step 4: Run them and see them pass.** Run the same command. Expected: 8 tests OK.

### Task 2: Record the SUMO run with the fire truck

**Files:**
- Modify: `simulation/live_traffic.py`. A `scenario=None` hook in `run()`; about 6 lines.
- Create: `simulation/record_fire_scenario.py`
- Test: `simulation/test_record_fire_scenario.py`
- Output (generated): `public/fire-sim/qtsc1-fire-traffic.json`, `simulation/fire_truck_run.json`

**Interfaces:**
- Changes to `live_traffic.run(args, scenario=None)`. If `scenario` is given:
  - `command += scenario.extra_args` before `traci.start`.
  - After `jam.step(tick); trips.step()`, call `scenario.on_step(traci, now - WARMUP, types)`. It may add a vehicle and register it with `types[vid] = ('fire_truck', now)`.
  - The half-length bumper offset uses `LENGTHS = {**TYPES, 'fire_truck': 10.3}` instead of `TYPES[kind]`. `TYPES` stays 3 keys, because `rng.choices` weights depend on it.
  - With no scenario, the behaviour is byte-for-byte the same.
- Produces `record_fire_scenario.py`:
  - Constants `SEED = 20261127`, `ALARM_S = 60`, `CALL_HANDLING_S = 60`, `STATION_TO_GATE_S = 420`, `RECORD_S = 1800`, `GATE_EDGE = 'R072-1-2-f'`, `JAM_EDGE = 'R022-1-6-f'`. The B035 door (edge + pos) is read from `buildings.json`.
  - `class TruckScenario` with `extra_args = ['--lateral-resolution', '0.8']` and `on_step`.
    - At `t >= ALARM_S + CALL_HANDLING_S + STATION_TO_GATE_S` (= 540), it adds vehicle `fire_truck` on a route `GATE_EDGE → door edge`, found with `traci.simulation.findRoute` on live travel times. The vType is copied from `suv`, length 10.3, param `has.bluelight.device=true`, and vClass `emergency` if the lanes allow it, else `passenger`.
    - It adds a stop at the door (`pos`, duration 100000) so the truck stays parked.
    - When inserting it records: `usual_edges` (findRoute with free-flow efforts, `routingMode=0`, before any reroute), `usual_s` = the sum of `traci.edge.getTraveltime` over `usual_edges` at insertion, and `truck_edges`.
    - It records the arrival time: the first step where the truck is stopped at the door.
  - `def downsample(lines: Iterable[str]) -> list[dict]`: keep snapshots whose `time` is a whole second. Keep only `time`, `vehicles` (drop the 6th speed field) and `signals`. Return them in time order.
  - `def main()`: runs `live_traffic.run(Namespace(seed=SEED, seconds=RECORD_S, fast=True), TruckScenario())`, capturing stdout with `contextlib.redirect_stdout`. It then writes:
    - `public/fire-sim/qtsc1-fire-traffic.json` = `{ "version": 1, "dt": 1, "crosswalks": <from first raw snapshot>, "snapshots": [...] }`
    - `simulation/fire_truck_run.json` = `{ seed, at_gate_s, arrival_s, usual_edges, usual_s, truck_edges, truck_s, detour: bool }`, where `detour = JAM_EDGE in usual_edges and JAM_EDGE not in truck_edges`.

- [ ] **Step 1: Write the failing tests** in `simulation/test_record_fire_scenario.py`:
  - `test_downsample_keeps_whole_seconds`: feeding 11 lines at 0.2 s steps from t = 0 to 2.0 gives times `[0, 1, 2]`, each vehicle has 5 fields, and there are no keys other than time/vehicles/signals.
  - `test_live_traffic_unchanged_without_scenario`: `run(Namespace(seed=7, seconds=5, fast=True))` gives the same stdout before and after the change. Save a golden file first with the unmodified code: `simulation/testdata/live_seed7_5s.jsonl`, generated in Step 2.
  - Tests on the generated files (`skipUnless` both files exist):
    - `test_track_starts_at_gate_and_ends_at_door`: `truck_edges[0] == 'R072-1-2-f'` and `truck_edges[-1]` is the B035 door edge.
    - `test_truck_in_every_snapshot_after_gate`: every snapshot with `time >= at_gate_s + 2` contains a `fire_truck` vehicle, and none before `at_gate_s`.
    - `test_detour_flag_consistent`: if `'R022-1-6-f' in usual_edges` then `detour == ('R022-1-6-f' not in truck_edges)`, else `detour is False`.
    - `test_no_tma_roads`: no edge of `truck_edges` maps to a road in `avoid_roads.json`. Reuse the edge→road mapping that `test_avoid_roads.py` uses.
    - `test_snapshots_ordered`: snapshot times are strictly increasing, step 1.
- [ ] **Step 2: Make the golden file with the UNMODIFIED `live_traffic.py`.** Run (from `simulation/`): `python3 live_traffic.py --seed 7 --seconds 5 --fast > testdata/live_seed7_5s.jsonl`. Expected: 25 JSON lines.
- [ ] **Step 3: Run the tests and see them fail.** Run: `python3 -m unittest test_record_fire_scenario -v`. Expected: ImportError for `record_fire_scenario`.
- [ ] **Step 4: Implement the hook in `live_traffic.py` and `record_fire_scenario.py`.**
- [ ] **Step 5: Run the recorder.** Run: `python3 record_fire_scenario.py`. Expected on stderr: lanes closed, then a line `fire truck: at gate 540 s, arrival <N> s, detour <bool>`. Both output files are written. Check the size: `qtsc1-fire-traffic.json` should be under ~8 MB. If it is larger, report it rather than lowering the rate.
- [ ] **Step 6: Run all simulation tests.** Run: `python3 -m unittest discover -s . -p 'test_*.py'`. Expected: all OK, including `test_avoid_roads`. If `detour` is false, write that in the report: the panel then drops the detour line (spec "Detour check first").

### Task 3: Build the scenario file

**Files:**
- Create: `simulation/build_fire_scenario.py`
- Test: `simulation/test_build_fire_scenario.py`
- Output (generated): `public/fire-sim/qtsc1-fire-scenario.json`

**Interfaces:**
- Consumes: `fire_spread.QTSC1_FLOORS`, `floor_timeline`, `state_at` and `assumptions` (Task 1); `simulation/fire_truck_run.json` (Task 2); `public/fire-sim/qtsc1-f03.json` (`meta.local_to_lonlat_affine`); `../fds_fire/qtsc1_tris.npz` (`tris`, in the QTSC1 local frame of `domain.json`).
- Constants: `SETUP_S = 120` (assumed), `SMOKE_OUT_S = 40` (must equal `fire-sim.service.ts`).
  - Slab z (m, model frame, measured 2026-11-27 on the GLB `Int_F..` objects): B1 -2.6, F01 0.8, F02 4.55, F03 8.0, F04 11.5, F05 15.0, F06 18.5, F07 22.0, F08 25.5, F09 29.0, F10 32.5, roof 38.38.
  - Floor `z = [slab, next_slab - 0.3]`; F10 top = roof.
- Produces `public/fire-sim/qtsc1-fire-scenario.json`:
  ```
  { version: 1,
    meta: { buildingId: 'B035', ignitionFloor: 'F03', generatedAt, ring: [[lon,lat],…] (closed), assumptions: [...] },
    floors: [{ id, label, use, z: [z0, z1], fireLoad, changes: [[t, state], …] }],
    truck: { dispatchS, atGateS, arrivalS, attackS, extinguishS, endS, usualRouteS, truckRouteS, detour },
    events: [{ t, kind, text }],
    trafficUrl: 'fire-sim/qtsc1-fire-traffic.json' }
  ```
  - `dispatchS = 120`, `atGateS` and `arrivalS` from the run, `attackS = arrivalS + SETUP_S`, `endS` = latest `out`, `extinguishS = endS - SMOKE_OUT_S`.
  - `ring`: the axis-aligned XY bounding box of the `tris` vertices with 0 ≤ z ≤ roof, grown by 0.5 m, then converted with the affine (metres in, lon/lat out).
  - `events` kinds and English texts:
    - `ignition` "Fire starts on F03 (storage area)"
    - `alarm` "Heat detector alarm on F03 (57 °C)"
    - `dispatch` "Fire truck dispatched"
    - `gate` "Fire truck enters QTSC at the south gate"
    - `detour` "Truck avoids the jam on Đường số 2", only if `detour`
    - `arrival` "Fire truck arrives at QTSC1"
    - `attack` "Firefighting starts"
    - one `floor` event per change to ignited / fully_involved / out ("F04 catches fire", "F04 fully involved", "F04 fire out")
    - `out` "All fires out"
  - Sorted by t.
- `def build(run: dict, affine, tris) -> dict` (pure) and `main()` (reads inputs, writes the JSON with `separators=(',', ':')`).
- `build` raises `ValueError` if, at `arrivalS`, the target outcome (spec, user decision 1a) is not met: F03 fully involved, F04 and F05 burning, F07–F10 smoke. It also raises if `extinguishS < attackS`.

- [ ] **Step 1: Write the failing tests** in `simulation/test_build_fire_scenario.py`. Use a fake run `{at_gate_s: 540, arrival_s: 700, usual_s: 210, truck_s: 160, detour: True, …}`, a 2×3 identity-like affine and a cube of tris.
  - `test_times_chain`: `attackS == 820`, `extinguishS == endS - 40`, `extinguishS >= attackS`.
  - `test_events_sorted_and_complete`: the kinds include ignition, alarm (t = 60), dispatch (120), gate (540), detour, arrival (700), attack (820) and out (endS); times are non-decreasing.
  - `test_no_detour_event_without_detour`: with `detour: False`, there is no `detour` event.
  - `test_target_outcome_enforced`: with `arrival_s: 2000`, `build` raises `ValueError`.
  - `test_floor_z_ranges`: F03 `z == [8.0, 11.2]`, F10 `z[1] == 38.38`.
  - `test_ring_closed`: `ring[0] == ring[-1]`, 5 points.
- [ ] **Step 2: Run them and see them fail.** Run: `python3 -m unittest test_build_fire_scenario -v`. Expected: ImportError.
- [ ] **Step 3: Implement `build_fire_scenario.py`.**
- [ ] **Step 4: Run the tests (expect OK), then run `python3 build_fire_scenario.py`.** Expected: it writes `public/fire-sim/qtsc1-fire-scenario.json` and prints arrival / attack / end times. If it raises the target-outcome error with the real arrival time, tune `Params.vertical_delay_s` within 60–180 s. Re-run the Task 1 tests (update `test_target_outcome_at_arrival` to the real arrival if needed) and report the chosen value.

### Task 4: Fire clock that spans the whole scenario

**Files:**
- Modify: `src/app/features/fire-sim/services/fire-sim.service.ts`: `seek()`, `extinguish()`, `close()`, plus one new signal.
- Modify: `src/app/features/fire-sim/fire-sim-controls.component.html`: slider `max` and `value`.
- Test: `src/app/features/fire-sim/services/fire-sim.service.spec.ts` (new)

**Interfaces:**
- Produces:
  - `readonly scenarioEnd = signal<number | null>(null)`.
  - `seek(s)` caps at `this.scenarioEnd() ?? this.duration()`.
  - `extinguish(at?: number)` sets `extinguishedAt` to `at ?? this.time()`, and calls `play()` only when `at === undefined`.
  - `close()` resets `scenarioEnd` to null.
  - Slider: `[max]="fire.scenarioEnd() ?? fire.duration()"`, `[value]="fire.time()"` capped at that max.

- [ ] **Step 1: Write the failing tests** with `TestBed` and a stub `ArcgisMapService`. Set `status` to `'ready'` and `duration` to 150 by hand; `render()` is a no-op without a layer.
  - `seek caps at duration without a scenario`: `seek(500)` → `time() === 150`.
  - `seek reaches scenarioEnd`: `scenarioEnd.set(1100); seek(1000)` → `time() === 1000`.
  - `extinguish(at) does not start playback`: `extinguish(900)` → `extinguishedAt() === 900`, `playing() === false`.
  - `extinguish() without at plays as before`: `extinguishedAt() === time()`, `playing() === true`.
  - `close resets scenarioEnd`.
- [ ] **Step 2: Run them and see them fail.** Run: `npx ng test --watch=false --include='src/app/features/fire-sim/**/*.spec.ts'`. Expected: the new tests fail.
- [ ] **Step 3: Make the changes listed above.**
- [ ] **Step 4: Run them and see them pass,** together with the existing fire-sim specs.

### Task 5: Pure scenario functions (web)

**Files:**
- Create: `src/app/features/fire-scenario/fire-scenario.model.ts` (types matching the Task 3 JSON and the traffic file)
- Create: `src/app/features/fire-scenario/fire-scenario.util.ts`
- Test: `src/app/features/fire-scenario/fire-scenario.util.spec.ts`

**Interfaces:**
- Produces in `fire-scenario.model.ts`:
  - `type FloorState = 'normal'|'smoke'|'ignited'|'developed'|'fully_involved'|'extinguishing'|'out'`
  - `interface ScenarioFloor`, `interface ScenarioEvent`, `interface FireScenario` (fields exactly as in the Task 3 JSON).
  - `interface RecordedTraffic { version: 1; dt: number; crosswalks: Crosswalk[]; snapshots: TrafficSnapshot[] }` (types from `@features/traffic/services/traffic-snapshot`).
- Produces in `fire-scenario.util.ts`:
  - `floorStateAt(floor: ScenarioFloor, t: number): FloorState`
  - `isBurning(state: FloorState): boolean` (ignited / developed / fully_involved)
  - `trafficAt(traffic: RecordedTraffic, t: number): Vehicle[]`: interpolates position linearly, and heading along the shorter way round, between the two snapshots around t. A vehicle that is only in one of them is taken as-is. t is clamped to the recorded range.
  - `signalsAt(traffic: RecordedTraffic, t: number): SignalHead[]`: those of the snapshot at or before t.
  - `countdown(scenario: FireScenario, t: number): number | null`: seconds until `truck.arrivalS`, null once arrived.
  - `parseScenario(json: unknown): FireScenario`: throws `Error('Invalid fire scenario')` unless `version === 1` and floors, truck and events are present.

- [ ] **Step 1: Write the failing tests:**
  - `floorStateAt`: before the first change → `'normal'`; exactly at a change time → that state; after `out` → `'out'`.
  - `trafficAt` midpoint: vehicle at lon 0 → 2 over t 0 → 1 gives lon 1 at t = 0.5.
  - `trafficAt` heading wrap: 350° → 10° at f = 0.5 gives 0 (`toBeCloseTo`), not 180.
  - `trafficAt` clamp: t = -5 gives the first snapshot; t past the end gives the last.
  - `trafficAt` vehicle appearing in the later snapshot only: present at its own position.
  - `countdown`: arrival 700, t = 640 → 60; t = 700 → null.
  - `parseScenario`: `{version: 2}` throws `'Invalid fire scenario'`.
- [ ] **Step 2: Run them and see them fail.** Run: `npx ng test --watch=false --include='src/app/features/fire-scenario/**/*.spec.ts'`.
- [ ] **Step 3: Implement the two files.**
- [ ] **Step 4: Run them and see them pass.**

### Task 6: Replay source and fire truck in the traffic renderer

**Files:**
- Create: `src/app/features/fire-scenario/traffic-replay-source.ts`
- Create: `simulation/make_fire_truck_lights.py` → `public/models/vehicles/fire-truck-lights.glb`
- Modify: `src/app/features/traffic/services/live-traffic.service.ts`. The changes are listed under Interfaces.
- Test: `src/app/features/fire-scenario/traffic-replay-source.spec.ts`; extend `src/app/features/traffic/services/live-traffic.service.spec.ts`

**Interfaces:**
- Produces in `traffic-replay-source.ts`:
  - `export interface SnapshotSource { onmessage: ((event: MessageEvent<string>) => void) | null; close(): void }`. `EventSource` already satisfies it.
  - `export function createReplaySource(traffic: RecordedTraffic, scenarioTime: () => number): SnapshotSource`.
    - Every 100 ms it emits `MessageEvent('message', { data: JSON.stringify(snapshot) })`.
    - The snapshot is `{ time: performance.now() / 1000, vehicles: trafficAt(traffic, scenarioTime()), signals: signalsAt(...), crosswalks: traffic.crosswalks }`. The wall-clock `time` makes `renderStream`'s own interpolation interval 100 ms at any playback speed and while paused.
    - Vehicles of kind `fire_truck` are emitted as `fire_truck_lit` during the second half of every 1000 ms of wall time (flashing).
    - `close()` clears the timer.
- `live-traffic.service.ts` changes:
  1. `renderStream(..., stream: SnapshotSource, ...)` instead of `EventSource`.
  2. New field `private sourceFactory: (() => SnapshotSource) | null = null`, and `attach` uses `this.sourceFactory?.() ?? new EventSource(...)`.
  3. New method `replay(factory: (() => SnapshotSource) | null): void`. It stores the factory and, if attached, re-attaches with the stored `scene`/`view` (store them in `attach`).
  4. `symbolFor`: kinds `fire_truck` / `fire_truck_lit` always use `models/vehicles/fire-truck.glb` / `fire-truck-lights.glb`, with `depth: 10.3` and heading `step × 5 + 180` (the glTF faces +Z; the QTSC set faces -Z). This holds in lite mode too (one full-detail instance).
  5. In `tick`, the `graphics` entry also keeps `kind`, and the symbol is refreshed when `kind` changes (not only on a ≥ 5° turn).
  6. `readonly attached = signal(false)`, set in attach / detach.
- `make_fire_truck_lights.py`: copies `public/models/vehicles/fire-truck.glb` and changes only the JSON chunk: `MAT_Light_Red` emissiveFactor [1, 0.05, 0.05], `MAT_Light_Blue` [0.1, 0.3, 1], plus `KHR_materials_emissive_strength` 4. Binary chunk untouched; chunk padding kept to 4 bytes.

- [ ] **Step 1: Write the failing tests:**
  - Replay source, with `vi.useFakeTimers()`:
    - after 250 ms, 2 messages have been emitted;
    - the emitted vehicles equal `trafficAt(traffic, scenarioTime())`;
    - after `close()`, no more messages;
    - a `fire_truck` vehicle comes out as `fire_truck_lit` in the second half of each second.
  - Live traffic: `replay(factory)` before attach → `attach` uses the factory, not `EventSource` (stub `EventSource` globally and assert it was not constructed); `replay(null)` after attach → a new `EventSource` is opened and the factory source's `close()` was called.
  - Python, in `simulation/test_record_fire_scenario.py`: `test_lights_glb` (skip if missing) checks that the binary chunk is equal to the source and the two materials carry the emissive values.
- [ ] **Step 2: Run them and see them fail.** Run: `npx ng test --watch=false --include='src/app/features/{fire-scenario,traffic}/**/*.spec.ts'`.
- [ ] **Step 3: Implement the source, the service changes and the GLB script.** Then run `python3 simulation/make_fire_truck_lights.py`.
- [ ] **Step 4: Run them and see them pass.** Also run `python3 -m unittest test_record_fire_scenario` from `simulation/`.

### Task 7: Scenario service, floor overlay and panel

**Files:**
- Create: `src/app/features/fire-scenario/fire-scenario.service.ts`
- Create: `src/app/features/fire-scenario/floor-overlay.ts`
- Create: `src/app/features/fire-scenario/fire-scenario-panel.component.{ts,html,scss}`
- Modify: `src/app/features/fire-sim/fire-sim-controls.component.ts` (import + inject `FireScenarioService` + `imports: [FireScenarioPanelComponent]`) and `.html`:
  - mount `<app-fire-scenario-panel />` after the speed row;
  - wrap the manual "Fire truck arrived" button in `@if (!scenario.loaded())`;
  - when loaded, the second FDS note reads "Pre-built scenario: smoke from FDS for the first 150 s, floor spread and truck from a rule-based model and a recorded SUMO run. Demo data, not a prediction."
- Test: `src/app/features/fire-scenario/fire-scenario.service.spec.ts`

**Interfaces:**
- Consumes: Tasks 4–6 (`FireSimService.scenarioEnd`, `extinguish(at)`, `QTSC1_BASE_Z`, the util functions, `createReplaySource`, `LiveTrafficService.replay` / `attached`).
- Produces `FireScenarioService` (providedIn root):
  - `loaded = signal(false)`, `scenario = signal<FireScenario | null>(null)`
  - `floors = computed(() => floor id → FloorState at fire.time())`
  - `pastEvents = computed(...)`, `countdown = computed(...)`
  - `trafficHint = computed(() => loaded && !live.attached())`
  - An effect on `fire.status()`:
    - `'ready'` → fetch `fire-sim/qtsc1-fire-scenario.json` and `parseScenario`, then fetch the traffic file. On success: `fire.scenarioEnd.set(truck.endS)`, `live.replay(() => createReplaySource(traffic, () => fire.time()))`, overlay shown, `loaded.set(true)`. On any failure: `console.warn('[fire scenario]', …)`, nothing else changes.
    - anything else → `live.replay(null)` (only if it was set), overlay removed, `loaded.set(false)`, signals cleared.
  - An effect on `fire.time()`: if loaded, `time >= truck.extinguishS` and `fire.extinguishedAt() === null`, call `fire.extinguish(truck.extinguishS)`.
- Produces `FloorOverlay`:
  - `constructor(scene: WebScene, scenario: FireScenario)`. It creates a GraphicsLayer `id 'fire-scenario-floors'`, `listMode 'hide'`, `elevationInfo { mode: 'absolute-height', offset: QTSC1_BASE_Z }`, with one extruded polygon per floor: ring at z0, extrude `z1 - z0`.
  - `update(states: Record<string, FloorState>, nowMs: number)` swaps symbols only on change.
  - Colours with alpha: smoke `#8a8f98` 0.35; ignited `#ffb347` 0.45; developed `#ff7a1a` 0.55; fully_involved `#e8261c` 0.65; extinguishing `#7d93a8` 0.45; normal / out: no graphic.
  - Burning floors pulse through 6 cached opacity levels (±0.12) on a 1.5 s sine, updated from a `requestAnimationFrame` loop at most every 100 ms.
  - `destroy()`.
- Panel shows:
  - the countdown "Fire truck arrives in m:ss", then "Fire truck on scene";
  - when `truck.detour`: "Detour saves {usualRouteS − truckRouteS} s versus the usual route through the jam";
  - the event list with past events ticked (✓) and future ones dimmed;
  - the `trafficHint` line "Turn on SUMO vehicles to see the fire truck";
  - a collapsible "Assumed values" legend listing `meta.assumptions` (key, value unit, note).

- [ ] **Step 1: Write the failing tests** with `TestBed`, a stub `FireSimService` (signals), a stub `LiveTrafficService` (`replay` spy, `attached` signal), `fetch` mocked and `FloorOverlay` stubbed via a provider or a spy on its module:
  - `loads on ready`: status → ready → `loaded() === true`, `scenarioEnd` set to `endS`, `replay` called with a function.
  - `missing scenario keeps FDS-only mode`: fetch 404 → `loaded() === false`, `replay` not called, `scenarioEnd() === null`.
  - `malformed scenario keeps FDS-only mode`: `{version: 2}` → same as above.
  - `close restores live traffic`: ready → closed → `replay` called last with `null`, `loaded() === false`.
  - `extinguish fires once at extinguishS, without playing`: time → `extinguishS + 1` → `extinguish` called once with `extinguishS`; time moves on → not called again.
  - `seek back past extinguishS rearms`: stub `extinguishedAt` back to null, time < extinguishS, then ≥ → called a second time.
  - `traffic hint`: loaded and `attached` false → `trafficHint() === true`.
- [ ] **Step 2: Run them and see them fail.** Run: `npx ng test --watch=false --include='src/app/features/fire-scenario/**/*.spec.ts'`.
- [ ] **Step 3: Implement the service, the overlay, the panel and the shared-file lines.**
- [ ] **Step 4: Run all web tests and the type check.** Run: `npx ng test --watch=false` and `npx tsc -p tsconfig.app.json --noEmit`. Expected: all pass, no errors.

### Task 8: Check it in the real app, and document it

**Files:**
- Modify: `simulation/README.md`: a new section "Kịch bản cháy QTSC1 + xe cứu hỏa" (in Vietnamese, like the file). It covers how to regenerate the scenario, in order: `record_fire_scenario.py` → `build_fire_scenario.py` → `make_fire_truck_lights.py`. It lists the output files and the assumed values, and notes that the truck obeys `avoid_roads.json`.

- [ ] **Step 1: Restart `ng serve`.** The watcher misses changes on this machine (inotify limit). Check that the served `main.js` contains `fire-scenario-floors`: `curl -s http://localhost:4200/main.js | grep -c fire-scenario-floors` ≥ 1.
- [ ] **Step 2: Ask the user to check in Firefox,** with SUMO vehicles on and Fire Simulation open:
  - floor colours change on F03 → F04 → F05 and the atrium shows smoke;
  - the countdown reaches 0 when the truck parks at the QTSC1 door;
  - the lights flash;
  - other cars move as smoothly as in live mode;
  - Pause, a 10× speed run and a slider seek past the end all keep floors, smoke and traffic consistent;
  - closing the panel brings live traffic back.
  Do not claim this passes until the user confirms it.
- [ ] **Step 3: Report to the user:** every shared-file line changed (Tasks 2, 4, 6, 7), the arrival time, the detour result, the tuned `vertical_delay_s`, the traffic file size, and anything skipped.
