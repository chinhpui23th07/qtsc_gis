# Fire spread and fire truck scenario (QTSC1) — Part 1

Date: 2026-11-26 · Size: project · Part 2 (floor plan on click) follows in its own design.

## Intent
A pre-built, view-only demo for a city manager watching the screen while a fire burns in QTSC1.
The story it must tell: a fire that starts where there is a lot of combustible material grows fast;
while the fire truck is on its way (detouring around a traffic jam), the fire spreads to other floors;
the later the truck arrives, the more floors burn. It must play perfectly smoothly and the same every time.

## Goals
- One scenario file, computed offline, drives everything on screen.
- Per-floor fire state over time for QTSC1, from a rule-based spread model that depends on each floor's fire load.
- A fire truck drives a route recorded from a real SUMO run (with the passive Đường số 2 jam), from the
  `south-access` gate to the QTSC1 door, and the panel shows its countdown to arrival.
- Everything follows the existing Fire Simulation clock (`FireSimService.time`, with play/pause/seek/speed).
- Existing pieces keep working and line up with the timeline: FDS smoke playback, heat detector alarm at 57 °C
  (reached at t = 60 s), dashboard alert, `FireSimService.extinguish()` when the truck starts fighting the fire.

## Non-goals
- Interactive choices (other buildings, other ignition floors, other stations, "what if" sliders).
- Machine-learning training or new FDS runs. FDS stays the smoke picture for the first 150 s only.
- Floor plan, people per floor, exits (Part 2).
- Real fire-station location: the truck starts at the SUMO `south-access` gate, labelled as illustrative.

## Anti-goals
- Any drop in visual quality or smoothness (user rule): full-detail truck model, no lowered update rates,
  no change to how existing layers render.
- Numbers presented as real measurements: every assumed value (fire loads, delays) is labelled "assumed" in
  the scenario file and in the on-screen legend.
- A scenario that depends on live services to look right during the demo (backend down or SUMO busy must not break it).

## Constraints
- Machine: Intel HD 530 (shared RAM), 4 cores. One extra full-detail model (truck: 291k tris, 13.7 MB) is acceptable;
  per-frame work must stay small.
- Team rule: no git; new work in new folders/files; shared files changed only by a few listed lines.
- Web: Angular 21 + ArcGIS JS 5 SceneView. Backend: NestJS in `backend/` (not needed at runtime for this part).
- Offline tools may use Python + the SUMO install already used by `simulation/`.

## Approaches
- **A (picked): pre-built scenario file replayed on the Fire Simulation clock.** Deterministic, smooth, offline-safe,
  reuses the clock/alarm/SUMO routing already built. Trade-off: one fixed scenario — which is what the demo wants.
- B: live — backend runs the spread model and SUMO drives an emergency vehicle in the running simulation. More "real",
  but every showing differs and can fail on stage; more load on a weak machine.
- C: FDS with pyrolysis spreading across floors. Days of compute per run on this machine and hard-to-control visuals.

## Design

### 1. Building facts (from the QTSC1 GLB, `qtsc_github_share/engine_city_2026-11-13_v3/buildings/B035_QTSC1.glb`)
Levels B1, F01–F10. F07–F10 surround an atrium (open vertical shaft). Floor slab elevations and the building footprint
come from the GLB interior objects (`Int_F01_…` … `Int_F10_…`, placement in `asset.extras.engineCity`, UTM 48N,
rotation 26° CCW — same affine as `fds_fire/qtsc1_f03_fire/domain.json`). FDS fire floor F03 z = 8.0 m.

### 2. Spread model (offline, rule-based)
Per floor, from its use class (assumed, labelled):

| Floor | Use (from GLB names) | Fire load (assumed, Eurocode EN 1991-1-2 mean) | Growth |
|---|---|---|---|
| F03 | offices + storage/archive area (ignition) | 1 500 MJ/m² near ignition, 420 elsewhere | ultra-fast t² (α ≈ 0.19 kW/s², matches FDS ramp to 5 MW at ~150 s) |
| F02, F04–F06 | offices | 420 MJ/m² | fast t² (α ≈ 0.047 kW/s²) |
| F07–F10 | atrium galleries | 300 MJ/m² | fast, shortened vertical delay (open shaft) |
| F01 | lobby | 100 MJ/m² | slow |
| B1 | basement | not reached in this scenario | — |

States per floor: `normal → smoke → ignited → developed → fully_involved → extinguishing → out`.
- Smoke reaches a floor before flames (from FDS for F03–F05; rule-based delay above).
- Vertical flame spread to the floor above after the floor below is fully involved, with an assumed delay
  (façade window leap-frog); through the atrium the delay is shorter. Downward spread: none.
- Burn duration of a floor scales with its fire load.
- Firefighting: after the truck arrives plus an assumed set-up time, floors go `extinguishing` from the most
  involved downward/outward; the call to `FireSimService.extinguish()` happens at the same moment.
- All delays and α values are parameters at the top of the script, each with a one-line source/assumption note.
- Calibration check: F03's growth must reach the 57 °C detector point at 60 s (already true for `fireHeatC`) and
  its HRR curve must match the FDS ramp shape for the first 150 s.

### 3. Fire truck route (offline, recorded from SUMO)
- A script runs SUMO headless on the QTSC network with `simulation/hotspots.json` active (the passive Đường số 2 jam),
  warms it up, inserts one emergency vehicle (SUMO vClass `emergency`) at the `south-access` entry edge
  (`R072-1-2-f`) at the dispatch time, routes it with live travel times to the B035 door
  (`buildings.json`: edge `R258-1-0-r`, pos 7.0, plus the driveway), and records position/heading every 0.5 s.
- It also records the usual (free-flow) route's duration under the same traffic, so the panel can say how much
  the detour saved.
- Dispatch time in the scenario = alarm (60 s) + assumed call handling time.
- Assumed `stationToGateS` = 6–8 min (user decision 1a): the drive from a fire station outside the map to the gate,
  labelled "assumed" on screen; the countdown runs through it and the truck appears at the gate when it ends.
- Target outcome when the truck arrives (user decision 1a, tune the assumed delays toward it):
  F03 fully involved, F04–F05 burning, smoke (not flames) in the atrium F07–F10.
- **Whole traffic is recorded, not only the truck** (user decision 2: "it must be as close to reality as possible").
  The same SUMO run records every vehicle and signal snapshot (same format as `/api/traffic/live`, ~1 Hz) for the whole
  scenario window. The truck uses SUMO's `device.bluelight`, so other cars form a rescue lane / give way and the truck
  may pass red lights, as in reality. The truck appears in the snapshots as its own vehicle kind.

### 4. Scenario file
`public/fire-sim/qtsc1-fire-scenario.json` (next to the FDS frames), schema version 1:
- `meta`: building B035, ignition floor F03, generated-at, all assumptions with their values and notes.
- `floors[]`: id, label, use, z range (m), footprint ring (lon/lat), fire load, and state change times.
- `truck`: model file, track `[[t, lon, lat, headingDeg], …]` in scenario seconds, dispatch/arrival times,
  usual-route duration.
- `events[]`: `{ t, kind, text }` for the panel (ignition, alarm, dispatch, detour, arrival, attack, floor changes, out).
- Scenario time 0 = FDS ignition = `FireSimService.time` 0.

### 5. Web playback (`src/app/features/fire-scenario/`, new folder)
- `FireScenarioService`: loads the JSON when the Fire Simulation panel opens, unloads on close; derives everything
  from `FireSimService.time()` (computed signals), so pause/seek/speed work for free.
- Floor overlay: one translucent extruded polygon per floor around QTSC1, colour/opacity by state
  (smoke grey, ignited light orange, developed dark orange, fully involved red, extinguishing blue-grey, out none),
  with a gentle pulse for burning floors. Symbols are created once per state and reused.
- Traffic during the scenario: `LiveTrafficService` is fed the recorded snapshots for the current scenario time
  instead of the live `/api/traffic/live` stream (same renderer, same interpolation, same per-frame cost), so jam,
  signals, other cars and the truck always match. After the scenario (or when the panel closes) it switches back to live.
- Fire truck: `blender/fire_truck/Vietnam_Fire_Truck_AAA.glb` copied to `public/models/vehicles/fire-truck.glb` and
  drawn by the same renderer as one more vehicle kind (full detail, one instance); emergency lights by swapping
  between two cached symbols (lights on/off).
- Timeline panel: events list (past ones ticked), countdown "Truck arrives in m:ss", detour saving, and a small
  legend that marks assumed values.
- At the truck's attack time the service calls `FireSimService.extinguish()` once (and not again after a seek back
  past it until the next play-through).
- Shared files touched: one line to mount the panel next to the fire-sim controls, one import in the fire-sim
  component (listed in the final report).

### 6. Tests
- Spread model: unit tests for state order, upward-only spread, atrium shortcut, fire-load scaling, 57 °C at 60 s.
- Route recording: the track starts on `R072-1-2-f`, ends at the B035 door, is time-ordered, avoids the jammed
  `R022-1-6-f` when the usual route uses it, and the recorded snapshots contain the truck at every sample after dispatch.
- Replay switch: live → recorded → live without leftover vehicles or a stuck stream.
- Web: pure functions for floor state at time t, truck position interpolation (including heading wrap 359°→1°),
  and the one-shot `extinguish()` trigger under seek.

## Alignment gate (first task, before anything else is built)
Lesson from the removed pedestrians: models placed relative to the original ground sank under the raised
CityEngine road/landscape surfaces (vehicles now use `relative-to-scene`). Floor overlays can go wrong the same way.
- Horizontal position uses the same `local_to_lonlat_affine` as the FDS smoke (`fds_fire/qtsc1_f03_fire/domain.json`).
- Draw only the static floor slabs B1–F10 first. The user views QTSC1 from the side and sends screenshots.
- Proceed only when every slab lines up with its floor on the building actually shown in the WebScene. If not, fix
  the elevation mode/offset or the floor heights first (the scene may show a different QTSC1 than the Blender GLB,
  and the team's placement is still marked "review required").

## Builder's calls (made by the designer, user may override)
- **Clock length:** `FireSimService` gets a small, listed change: an optional scenario end time so `seek()` can reach
  it (today it caps at the 150 s FDS length) and playback holds until the scenario's last floor is `out`. The scenario
  calls `extinguish()` so that the 40 s smoke fade (`SMOKE_OUT_S`) ends together with the last floor going `out`,
  not at the attack time, so the clock never stops mid-sequence.
- **Manual controls while a scenario is loaded:** the panel's slider spans the whole scenario and the manual
  Extinguish button is hidden (a few listed lines in `fire-sim-controls`), so nobody can desync smoke and floors.
- **Seek and the one-shot extinguish:** the scenario state is a pure function of time; seeking back before the
  extinguish moment clears it (as `seek()` already does) and it fires again when time passes it.
- **TMA compound:** the truck obeys `simulation/avoid_roads.json` like every other vehicle (no exemption).
- **Detour check first:** before recording, verify that the usual route from `south-access` uses `R022-1-6-f`
  under the jam. If it does not, the panel drops the "detour" line instead of inventing one.

## User decisions (2026-11-26)
- 1a: add an assumed 6–8 min station-to-gate drive; target outcome F03 fully involved, F04–F05 burning, atrium smoke.
- 2: background traffic must match reality — record and replay the whole SUMO traffic with the truck in it.

## Left to the builder
Exact delay/α values within the stated classes (with notes), colour hex values, panel layout details, script
locations under `simulation/` or `tools/`, how the footprint ring is extracted from the GLB.

## Alignment gate result (2026-11-27, passed)
The WebScene shows the Blender QTSC1 (layer `Buildings_Blender`) on CityEngine's own terrain: its model z = 0 sits at
absolute 20.88 m (scene ground 7.48 m). Floor slabs drawn with `absolute-height` + 20.88 lined up with every floor, and
the FDS smoke now uses the same (`QTSC1_BASE_Z` in `fire-sim.service.ts`). The scenario's floor overlay and floor
z values use `QTSC1_BASE_Z` too (model frame, z = 0 at the ground floor). Spike removed.
