# QTSC1 evacuation floor plan (fire scenario Part 2)

Date: 2026-11-27 · Size: project · Builds on Part 1 (`2026-11-26-fire-spread-truck-scenario-design.md`).

## Intent
In the pre-built QTSC1 fire demo, a city manager clicks the burning building and sees **who is still in danger,
where, and which way they can get out**: people per floor going down over time, the stairs that are still safe or
already smoke-logged, and the people trapped above the fire who need rescue. This is the question an operations
centre asks once the alarm is raised and 114 is called (Part 1 covers alarm and fire truck).

## Goals
- Per floor of QTSC1: people still on the floor over time, from an offline rule-based evacuation model, on the same
  clock as Part 1 (`FireSimService.time()`), deterministic every run.
- A 2D floor plan of the selected floor: walls, cores, the two stairs, exits, people as dots walking to their stair,
  stairs coloured safe / smoke-logged, floor tinted by its Part 1 fire state.
- Headline numbers: "Still inside N / total", trapped count, people already out.
- Opens when the user clicks QTSC1 while the fire scenario is loaded, and from a button in the Part 1 timeline panel.

## Non-goals
- Real occupancy data (none exists): counts are assumed and labelled so.
- Elevator evacuation, people with reduced mobility, other buildings, other ignition floors.
- 3D cut-away of the building in the map (approach B, possible later with the same data).
- Casualty numbers.

## Anti-goals
- Numbers presented as real: every assumption is in the file's `assumptions` and in the panel legend.
- Showing deaths or injuries.
- Changing the team's building card (`feature-details`) or anything that slows the existing scene.
- A result that depends on live services.

## Constraints
- Same rules as Part 1: no git workflow for the team (new folders, listed lines in shared files), offline Python in
  `simulation/`, outputs in `public/fire-sim/`, UI copy in English, vertical frame = QTSC1 model frame.
- Geometry source: `../fds_fire/qtsc1_tris.npz` (QTSC1 GLB triangles in the local frame of `domain.json`, metres).

## Facts found (recon 2026-11-27)
- Interiors per floor are one mesh each: `Int_B1_Basement`, `Int_F01_Ground_Lobby_Halls`, … `Int_F10_Top_Atrium_…`
  (names carry tenants, e.g. F03 RAKUS / Daito, F09 QTSC HQ). F03 interior spans x −27.6…27.6, y −7.7…19.8.
- `Int_Cores_Elevators_Stairs`: two large cores at the corners (x ≈ −23 and +23, y 0…5) = **Stair W / Stair E**;
  two cores at x ≈ ±4 = elevator banks; the small parts are columns. (Builder confirms on the section image.)
- Ground-floor exits: `Side_EntranceDoors` at the foot of each stair (x ±23, y ≈ −1), `Main_NorthDoors` (y ≈ 20),
  `Entrance_Steps` / lobby to the south (y −8…−16).
- Clicking a building sets `ArcgisFeatureSelectionService.selectedFeature` (attributes include `Building_ID`).

## Approaches
- **A (picked): 2D floor plan in a panel + offline rule-based evacuation.** Clear numbers, light, deterministic,
  same pipeline as Part 1.
- B: 3D cut-away in the scene. QTSC1 is one merged scene-layer feature, so floors cannot be hidden without
  rebuilding the building; numbers are harder to read.
- C: agent simulator (JuPedSim). Most realistic motion, but needs clean wall geometry and days of setup while its
  inputs (occupancy, layout) would still be assumptions.

## Design

### 1. Floor plans (offline, `simulation/build_floor_plans.py`)
- For each floor, cut the floor's `Int_…` mesh, the core mesh and `Main_Block` with the plane z = slab + 1.2 m
  (slabs from `build_fire_scenario.SLABS`), giving 2D segments in local metres (x east-ish, y north-ish of the model).
- Simplify (merge collinear, drop < 0.2 m), keep: outline, interior walls, cores (stairs marked W/E), elevator banks.
- Exits on F01 from the door objects above; stair doors = the core edge facing the floor centre.
- Output inside the evacuation file (§3) as SVG-ready polylines per floor. A north arrow uses the 26° rotation.

### 2. Evacuation model (offline, `simulation/evacuation.py`, rule-based, all values assumed and listed)
- Occupants (working hours): usable area of each floor (interior bbox minus cores) ÷ density. Offices 10 m²/person,
  atrium galleries 12, lobby F01 60 visitors + staff, B1 10. People placed at seeded random points inside the floor
  outline, outside cores (deterministic seed).
- Timeline from Part 1: alarm 60 s. Pre-movement (time before people start moving): fire floor 30 s after alarm,
  floors directly above/below 60 s, others 120 s, each person ± up to 30 s (seeded).
- Each person walks (1.2 m/s, Manhattan-ish distance to the stair door) to the nearer **usable** stair, queues at the
  door, and enters at the stair's flow: 1.1 persons/s per metre × 1.2 m effective width ≈ 1.3 persons/s per stair
  per floor door, with stair capacity shared top-down (people already descending from above have priority — simple
  merge rule). Descent 0.6 m/s along the stair, about 12 s per storey. Out = leaves through the F01 stair exit.
- Stairs are never used past the fire: people on floors at or below the fire floor go down; people above go down too
  unless their stairs are smoke-logged.
- Smoke in stairs (assumed): the stair nearer the fire (tie → W) becomes smoke-logged on floors above the fire floor
  120 s after the fire floor is fully involved (door left open); the other stair 300 s after. A person who has not
  entered a stair when both are smoke-logged on their floor becomes **trapped** and waits.
- A person still on a floor when that floor reaches `ignited` (Part 1) is **trapped** (no casualty modelling).
- Rescue: from Part 1's `attackS`, fire crews bring trapped people out at an assumed 1 person / 20 s, floor nearest
  the fire first; the rescue time becomes that person's out time.
- Output per person: `[floor, x, y, stair, startS, doorS, leaveS, outS, trapped]` (seconds, metres; stair W/E).

### 3. Evacuation file `public/fire-sim/qtsc1-evacuation.json` (schema version 1)
- `meta`: generatedAt, assumptions (key, value, unit, note), totals.
- `floors[]`: id, label, plan polylines (`outline`, `walls`, `cores`), stair doors, exits (F01), occupants.
- `stairs[]`: id W/E, door position per floor, `smokeFrom` per floor (seconds or null).
- `people[]`: the per-person rows above.
- Scenario time 0 = ignition, like Part 1. Built by `simulation/build_evacuation.py` from Part 1's
  `qtsc1-fire-scenario.json` (floor fire states, `attackS`) so both always agree.

### 4. Web (`src/app/features/fire-evacuation/`, new folder)
- `EvacuationService`: loads the file when the fire scenario loads (Part 1 `FireScenarioService.loaded()`), drops
  it on close; derives everything from `FireSimService.time()`: per floor `{inside, trapped}`, totals, stair state,
  each visible person's position (at start → walking to door → queued near door → gone).
- `EvacuationPanelComponent` (own floating panel, opened by `open()`):
  - header "Evacuation · QTSC1", time, **Still inside N / total**, trapped, out;
  - floor list top → bottom: fire-state chip (same colours as the Part 1 overlay), people, "⚠ above fire",
    "⛔ trapped N";
  - selected floor plan as SVG (walls, cores, stairs green = safe / grey-red = smoke-logged, exits, person dots,
    floor tint by fire state), north arrow, legend "Assumed values"; default floor = the fire floor.
- Opening: clicking QTSC1 (`selectedFeature.attributes.Building_ID === 'B035'`) while the fire scenario is loaded,
  or the "Evacuation" button added to the Part 1 timeline panel. Closing the Fire Simulation closes it.
- Dots are drawn only for the selected floor (≤ ~150 SVG circles), updated at most every 100 ms.
- Shared files touched: one line in `map-view.component.html` to mount the panel; one button in
  `fire-scenario-panel.component.html` (our own file).

### 5. Tests
- Plans: every floor has a closed outline; both stairs found on every floor B1–F10; F01 has ≥ 3 exits.
- Model: totals conserved (out + trapped + inside = total at every t); nobody moves before alarm + pre-movement;
  per-stair flow never exceeds capacity; nobody enters a smoke-logged stair; people above the fire with both stairs
  smoke-logged end trapped; trapped people get out only after `attackS`; deterministic with the same seed.
- Web: position of a person at given times (start / walking / queued / gone), per-floor counts at t, stair state at t,
  panel opens on B035 click only while the scenario is loaded.

## Builder's calls (made by the designer, user may override)
- Occupancy densities, pre-movement times, walking/stair speeds, stair flow and smoke timings: values above, standard
  fire-engineering textbook figures (SFPE handbook, QCVN 06 office occupant load), all labelled assumed.
- People above the fire still try to go down (Vietnamese high-rise practice; no roof refuge modelled).
- Own panel rather than a tab in the team's building card, to leave team files untouched.

## Left to the builder
Exact segment simplification, SVG styling, dot colours, panel layout details, the merge rule's exact form within
"descending people have priority", how the stair door edge is picked from the core outline.
