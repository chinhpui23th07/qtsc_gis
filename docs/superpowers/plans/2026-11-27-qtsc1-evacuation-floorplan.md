# QTSC1 Evacuation Floor Plan (Part 2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** In the pre-built QTSC1 fire demo, clicking the burning building opens a panel that shows, floor by floor, who is still inside, who is trapped and which stair is still safe, with a 2D floor plan and people walking to the stairs.

**Architecture:** Offline Python in `simulation/` cuts floor plans from the QTSC1 triangles and runs a rule-based evacuation on top of Part 1's floor fire states. It writes `public/fire-sim/qtsc1-evacuation.json`. A new web feature, `src/app/features/fire-evacuation/`, derives counts, stair states and dot positions from `FireSimService.time()`, and draws them in its own SVG panel.

**Tech Stack:** Python 3.12 + numpy, unittest; Angular 21 signals, SVG, Vitest via `ng test`.

**Spec:** `docs/superpowers/specs/2026-11-27-qtsc1-evacuation-floorplan-design.md` (approved 2026-11-27)

## Global Constraints

- The project is now a git repo, but the user commits and pushes himself. No commit steps; the final report lists the shared-file lines.
- New work goes in new files. Shared files change only where named: `map-view.component.html` (mount line) and `fire-scenario-panel.component.html` (button, our own file).
- Every assumed value goes into `meta.assumptions` and the panel legend. No casualty numbers, only "trapped".
- Deterministic: fixed seed `20261127`. Scenario time 0 = ignition. Part 1 times are read from `public/fire-sim/qtsc1-fire-scenario.json`.
- Geometry: `../fds_fire/qtsc1_tris.npz`, QTSC1 local metres. Slabs come from `build_fire_scenario.SLABS` and `ROOF_Z`.
- UI copy is in English. Floor fire colours are the same as the Part 1 overlay.
- Never lower visual quality. Dots are drawn for the selected floor only, refreshed at most every 100 ms.
- Run tests with `python3 -m unittest <module>` from `simulation/`, and with `npx ng test --watch=false --include='<glob>'` for the web.

## Review Focus

1. **Seeking backwards:** counts and dots must match a straight play at that time. All state is a pure function of t, pinned in Task 4 (`peopleAt`/`floorCounts` at arbitrary t, non-monotonic calls).
2. **Clicking another building, or clicking QTSC1 with no scenario loaded:** the panel must not open. Pinned in Task 5.
3. **Closing the Fire Simulation while the panel is open:** the panel closes and nothing keeps ticking. Pinned in Task 5.
4. **Evacuation file missing:** Part 1 behaves exactly as today and the "Evacuation" button is hidden. Pinned in Task 5.
5. **The fire floor itself (F03 is "ignited" at t = 0):** its people must not all be trapped at t = 0. The trap rule uses `fully_involved` for the ignition floor (ruling against the spec's literal "ignited"). Pinned in Task 2.

---

### Task 1: Floor plans from the QTSC1 triangles

**Files:**
- Create: `simulation/floor_plans.py`
- Test: `simulation/test_floor_plans.py`

**Interfaces:**
- Consumes: `build_fire_scenario.SLABS`, `ROOF_Z`; the npz arrays `tris`, `obj_ids`, `obj_names`.
- Produces:
  - `section(tris: np.ndarray, z: float) -> list[tuple[float, float, float, float]]`: the triangle × plane segments `(x0, y0, x1, y1)`, rounded to 0.05 m, with zero-length and duplicate segments dropped.
  - `simplify(segments, min_len=0.2) -> list[...]`: merges collinear touching segments and drops the ones shorter than `min_len`.
  - `@dataclass Core: id: str ('W'|'E'|'LIFT'); bbox: (x0, y0, x1, y1); door: (x, y)`.
  - `cores_at(segments) -> list[Core]`: groups the core segments into connected parts on a 1 m grid and keeps the parts with a bbox area ≥ 6 m². |centre x| > 15 → stair W (x < 0) or E. |centre x| < 8 → LIFT. The door is the midpoint of the bbox side facing x = 0.
  - `F01_EXITS: list[dict]`: `[{id:'stair-W', x:-23, y:-1}, {id:'stair-E', x:23, y:-1}, {id:'north', x:0, y:20.3}, {id:'south', x:0, y:-8}]`, taken from the door objects found in recon.
  - `floor_plans(npz) -> dict[floor_id, {outline, walls, cores: list[Core]}]`. The cut height is slab + 1.2. `outline` is the `Main_Block` section, `walls` is the `Int_<floor>…` mesh section, cores come from the `Int_Cores_Elevators_Stairs` section.

- [ ] **Step 1: Write the failing tests** (`test_floor_plans.py`):
  - `test_section_of_unit_cube_is_square`: a cube from 0 to 1 cut at z = 0.5 gives 4 segments of length 1 (after `simplify`).
  - `test_simplify_merges_collinear`: `[(0,0,1,0), (1,0,2,0)]` → `[(0,0,2,0)]`; a 0.1 m segment is dropped.
  - `test_cores_detected` (`skipUnless` the npz exists): for every floor B1–F10, exactly one W and one E core, door x of W > bbox x0 of W, ≥ 1 LIFT.
  - `test_outline_present`: every floor has ≥ 4 outline segments, and the outline bbox spans ≥ 50 m in x.
- [ ] **Step 2: Run them and see them fail.** Run: `python3 -m unittest test_floor_plans -v`. Expected: ImportError.
- [ ] **Step 3: Implement `floor_plans.py`.** numpy only. The section uses edge interpolation of triangles that straddle z.
- [ ] **Step 4: Run them and see them pass.** Also write a quick look image to `/tmp/qtsc1_F03_plan.svg` (one-off; not committed) and confirm by eye that stairs are at the two corners. Report this in the task note.

### Task 2: Evacuation model

**Files:**
- Create: `simulation/evacuation.py`
- Test: `simulation/test_evacuation.py`

**Interfaces:**
- Consumes: Task 1 `Core`, `F01_EXITS`. Floor fire changes `{floor_id: [(t, state), …]}` and `attack_s` (from Part 1).
- Produces:
  - `@dataclass(frozen=True) class EvacParams`, with defaults and notes, all assumed:
    - densities: `density_m2 = {'office': 10, 'atrium': 12}`, `lobby_people = 60`, `basement_people = 10`;
    - pre-movement: `alarm_s = 60`, `premove_fire_floor_s = 30`, `premove_adjacent_s = 60`, `premove_other_s = 120`, `premove_jitter_s = 30`;
    - motion: `walk_m_s = 1.2`, `stair_flow_p_s = 1.3`, `storey_s = 12`;
    - smoke: `smoke_near_stair_s = 120`, `smoke_far_stair_s = 300`;
    - rescue: `rescue_every_s = 20`;
    - `seed = 20261127`.
  - `@dataclass Person: floor: str; x: float; y: float; stair: str|None; start_s: float; door_s: float|None; leave_s: float|None; out_s: float|None; trapped: bool; trap_s: float|None`. `trap_s` is added to the spec's row so that the web can freeze a trapped person where they stopped (ruling).
  - `occupants(plans, p) -> list[Person]`:
    - count = (outline bbox area − core bbox areas) ÷ density for office/atrium floors; F01 = `lobby_people`; B1 = `basement_people`;
    - points are drawn from `random.Random(p.seed)`, inside the outline bbox shrunk by 1 m and outside the core bboxes;
    - floor use comes from `fire_spread.QTSC1_FLOORS`.
  - `stair_smoke(fire_changes, plans, p, fire_xy=(0.0, 12.0)) -> dict[stair, dict[floor, float|None]]`: for floors above the ignition floor, the stair nearer `fire_xy` (tie → W) gets `t_full(F03) + smoke_near_stair_s`, the other `+ smoke_far_stair_s`. Floors at or below the ignition floor get None. `fire_xy` is the centre of `burner_local_m`.
  - `evacuate(people, plans, fire_changes, attack_s, p) -> list[Person]`, run in 1 s steps up to 3600 s:
    - start = alarm + premove(floor) + uniform(−jitter, +jitter), clamped to ≥ alarm;
    - F01 people walk to the nearest `F01_EXITS` entry: out = arrival, no stair;
    - B1 people go up the nearest stair, which takes one storey;
    - everyone else walks to the nearer stair door that is not smoke-logged at their planned arrival (distance |dx| + |dy|), and re-chooses on arrival if it is smoke-logged by then;
    - stair entry capacity: per stair, landing L, and window of 10 s, at most `round(10 × stair_flow_p_s)` people pass L. Each second, floors are processed top-down, so people already descending reserve the landings below first;
    - a person entering at floor f at time t reserves landing g at `t + (f − g) × storey_s` for every g < f;
    - out = leave + level(f) × `storey_s`;
    - trapped when both stairs are smoke-logged on their floor before they enter, or when their floor reaches `ignited` (the ignition floor: `fully_involved`) while they are still on it; `trap_s` = that time;
    - rescue: from `attack_s`, one trapped person every `rescue_every_s`, floors ordered by |level − ignition level| and then lower first; their `out_s` = the rescue time.
  - `assumptions(p) -> list[dict]`, same shape as `fire_spread.assumptions`.

- [ ] **Step 1: Write the failing tests** (`test_evacuation.py`), using small synthetic plans (2 cores at x ± 23, a 50 × 20 outline, floors F01–F06, ignition F03) plus one test on the real data:
  - `test_conservation`: at t in {0, 100, 300, 600, 1200}, out + trapped + still inside == total.
  - `test_nobody_moves_before_alarm`: min `start_s` ≥ 60.
  - `test_stair_capacity`: for every stair, landing and 10 s window, the passes are ≤ 13.
  - `test_no_entry_into_smoked_stair`: every person with `leave_s` has `smoke[stair][floor]` None or > `leave_s`.
  - `test_above_fire_trapped_when_both_stairs_smoked`: with `smoke_near_stair_s = 0` and `smoke_far_stair_s = 0`, everyone on F04–F06 who had not left by `t_full + 0` is trapped.
  - `test_rescue_after_attack`: every trapped person has `out_s` ≥ `attack_s`, or None if rescue did not reach them before 3600 s.
  - `test_fire_floor_not_all_trapped_at_start`: on F03 the trapped share is < 100 %, and no `trap_s` < `t_full(F03)`.
  - `test_deterministic`: two runs give identical rows.
  - `test_real_qtsc1_totals` (skip without the npz): the total is between 900 and 1800.
- [ ] **Step 2: Run them and see them fail.** Run: `python3 -m unittest test_evacuation -v`.
- [ ] **Step 3: Implement `evacuation.py`.**
- [ ] **Step 4: Run them and see them pass.** Report the real totals: total, trapped at peak, all out by.

### Task 3: Build the evacuation file

**Files:**
- Create: `simulation/build_evacuation.py`
- Test: `simulation/test_build_evacuation.py`
- Output: `public/fire-sim/qtsc1-evacuation.json`

**Interfaces:**
- Consumes: Tasks 1–2; `public/fire-sim/qtsc1-fire-scenario.json` (`floors[].changes`, `truck.attackS`).
- Produces: `build(plans, scenario, p=EvacParams()) -> dict` (pure) and `main()`. The JSON (version 1):
  ```
  { version: 1,
    meta: { generatedAt, assumptions, totals: { people, trappedPeak, allOutS } },
    floors: [{ id, label, outline: [[x0,y0,x1,y1],…], walls: […], cores: [{id, bbox, door}], exits?: [...] (F01 only), occupants }],
    stairs: [{ id: 'W'|'E', smokeFrom: { floorId: seconds|null } }],
    people: [[floorIndex, x, y, stair('W'|'E'|''), startS, doorS|null, leaveS|null, outS|null, trapped 0|1, trapS|null], …] }
  ```
  - Numbers are rounded to 0.1. `floorIndex` indexes `floors`.
- [ ] **Step 1: Write the failing tests:**
  - `test_schema`: version 1, 11 floors in B1…F10 order, both stairs, and each people row has 10 fields.
  - `test_uses_part1_times`: changing `truck.attackS` in the scenario changes the earliest rescued `outS`.
  - `test_size`: the JSON of the real build is < 3 MB (`skipUnless` npz).
- [ ] **Step 2: Run them and see them fail.**
- [ ] **Step 3: Implement it, then run `python3 build_evacuation.py`.** Expected: it writes the file and prints the totals.
- [ ] **Step 4: Run them and see them pass,** together with the whole simulation suite: `python3 -m unittest discover -s . -p 'test_*.py'`.

### Task 4: Pure evacuation functions (web)

**Files:**
- Create: `src/app/features/fire-evacuation/evacuation.model.ts`, `src/app/features/fire-evacuation/evacuation.util.ts`
- Test: `src/app/features/fire-evacuation/evacuation.util.spec.ts`

**Interfaces:**
- Produces:
  - Types `EvacuationData`, `EvacFloor`, `EvacCore`, `PersonRow` (a tuple of 10, exactly as in Task 3).
  - `personAt(row: PersonRow, door: [number, number], t: number, index: number): { x: number; y: number; state: 'waiting'|'walking'|'queued'|'trapped' } | null`:
    - before `startS` → at the start point, `waiting`;
    - walking → straight line to the door, reached at `doorS`;
    - queued → door + offset on a 1.5 m ring by `index` (golden angle);
    - trapped → frozen where they were at `trapS`, until `outS`;
    - null once gone (`leaveS` passed, or `outS` passed).
  - `floorCounts(data, t): Record<floorId, { inside: number; trapped: number }>` and `totals(data, t): { inside: number; trapped: number; out: number; people: number }`.
  - `stairSmoked(data, stair, floorId, t): boolean`.
  - `parseEvacuation(json: unknown): EvacuationData`, which throws `'Invalid evacuation data'`.
- [ ] **Step 1: Write the failing tests** (rows built by hand):
  - `personAt`: waiting at t < start; halfway between start and door at the midpoint of [start, door]; queued on the ring at door ≤ t < leave; null at t ≥ leave; trapped stays at the `trapS` position until `outS`, then null.
  - `floorCounts` and `totals` at several t, including going **backwards** (t = 500, then t = 100, gives the same values as a fresh call at 100);
  - `stairSmoked` before / at / after `smokeFrom`, and with null;
  - `parseEvacuation({version: 2})` throws.
- [ ] **Step 2: Run them and see them fail.** Run: `npx ng test --watch=false --include='src/app/features/fire-evacuation/**/*.spec.ts'`.
- [ ] **Step 3: Implement both files.**
- [ ] **Step 4: Run them and see them pass.**

### Task 5: Evacuation service, panel and opening

**Files:**
- Create: `src/app/features/fire-evacuation/evacuation.service.ts` and `evacuation-panel.component.{ts,html,scss}`
- Modify: `src/app/features/fire-scenario/floor-overlay.ts` (export the colour table as `FLOOR_COLORS`); `src/app/features/fire-scenario/fire-scenario-panel.component.{ts,html}` (an "Evacuation" button shown when `evacuation.available()`); `src/app/features/map/map-view.component.html` (mount `<app-evacuation-panel />` next to `<app-fire-sim-controls />`, plus the import in the component's `imports`).
- Test: `src/app/features/fire-evacuation/evacuation.service.spec.ts`

**Interfaces:**
- Consumes: `FireScenarioService.loaded()` and `floors()`, `FireSimService.time()`, `ArcgisFeatureSelectionService.selectedFeature` (`attributes['Building_ID']`), and the Task 4 functions.
- Produces `EvacuationService` (root):
  - `data = signal<EvacuationData | null>(null)`, `available = computed(() => !!data())`, `isOpen = signal(false)`, `floorId = signal('F03')`;
  - `counts`, `totals`, `dots` (selected floor only; computed from a 100 ms-throttled time signal);
  - `open(floorId?)`, `close()`, `selectFloor(id)`.
  - Effects:
    - scenario loaded → fetch `fire-sim/qtsc1-evacuation.json`; on failure `console.warn` and keep `data` null;
    - scenario unloaded → `data` null, `isOpen` false;
    - `selectedFeature` with `Building_ID === 'B035'` while `available()` → `open()`.
- Panel:
  - header "Evacuation · QTSC1", the clock, "Still inside N / total", "Trapped N", "Out N", and a close button;
  - floor list F10 → B1, each with a fire chip (`FLOOR_COLORS`), people inside, "⚠ above fire" (level > 3 and inside > 0), "⛔ N trapped";
  - SVG plan of the selected floor, in local metres, y flipped: outline, walls (thin), cores (stairs filled green `#3bb273` when safe, `#a14b4b` when smoke-logged, lifts grey), F01 exits, dots (blue `#4fc3f7` walking or queued, white waiting, red `#ff5252` trapped), floor tint from its fire state, a north arrow rotated by −26°;
  - a collapsible "Assumed values" list.
- [ ] **Step 1: Write the failing tests** (stubs as in `fire-scenario.service.spec.ts`; `fetch` mocked):
  - `loads when the fire scenario loads; available() true`;
  - `missing file → available() false, no throw`;
  - `opens on a B035 click only when available`: B035 with no data → closed; another building with data → closed; B035 with data → open;
  - `closes and clears when the scenario unloads`;
  - `dots only for the selected floor`: change `floorId` and the dots' floor changes.
- [ ] **Step 2: Run them and see them fail.**
- [ ] **Step 3: Implement the service, the panel and the listed shared lines.**
- [ ] **Step 4: Run them and see them pass.** Then run the whole web suite and the type check: `npx ng test --watch=false`, `npx tsc -p tsconfig.app.json --noEmit`.

### Task 6: README and handover

**Files:**
- Modify: `simulation/README.md`. Add the section "Sơ tán QTSC1 (phần 2)": how to rebuild (`build_evacuation.py` after `build_fire_scenario.py`), what the panel shows, and the assumptions.

- [ ] **Step 1: Write the README section.**
- [ ] **Step 2: Report to the user:**
  - the real totals (people, trapped peak, all out by);
  - the shared-file lines;
  - the commit/push commands;
  - what to check on a strong machine: plan matches the building, stairs at corners, dots walk to the stairs, stairs turn red, counts fall, trapped people above F03 are rescued after firefighting starts.
