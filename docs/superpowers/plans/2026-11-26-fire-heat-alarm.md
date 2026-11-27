# Fire Alarm from Heat Detector Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fire alarms come only from a heat detector crossing 57 °C, and the only way to heat one is playing the FDS fire scenario (QTSC1 / B035 / F03) in the web.

**Architecture:** The web fire panel reports its scenario clock to `PUT /api/scenarios/fire`. The NestJS simulator turns that clock into a detector temperature and ingests a fire reading at once. The dashboard raises a latched alarm on `heat_c >= 57`, clears it on a panel `reset` reading, and pushes alert changes over SSE immediately.

**Tech Stack:** NestJS 12 (ESM, Vitest), RxJS, Angular 21 signals, Angular dev-server proxy.

**Spec:** `docs/superpowers/specs/2026-11-26-fire-heat-alarm-design.md`

## Global Constraints

- Alarm threshold `57` °C; growth `30 + 0.0075·t²` °C (t = scenario seconds), capped at `250` °C; after extinguishing, cool towards room `26` °C with time constant `60` s.
- Scenario fixed to `buildingId: 'B035'`, `floor: 'F03'`.
- Web sends at most one PUT per second.
- `SIMULATOR=off` → `PUT /api/scenarios/fire` answers 409.
- No git (team rule): no commits; new code in new files; shared files only a few lines, listed in the final report.
- Backend relative imports end in `.js`; injected classes are never `import type`.

## Review Focus

- PUT with unknown building, negative/NaN time, `extinguishedAtS > timeS`, missing fields → 400/404, nothing ingested (Task 2 tests).
- Regular 60 s fire tick for B035 during a scenario must report the scenario temperature, not room temperature (Task 2 test).
- Closing the panel mid-fire must clear the alarm (`active: false` → `reset`) (Task 2 + Task 4 tests).
- Seeking back to 0 while alarm is latched keeps the alarm until reset (Task 1 test).
- Backend down while the panel plays: PUT failures must not break playback or spam the console beyond one warning (Task 4 test).

---

### Task 1: Heat model and latched alarm rule (backend, pure code)

**Files:**
- Create: `backend/src/simulator/fire-heat.ts`, `backend/src/simulator/fire-heat.spec.ts`
- Modify: `backend/src/telemetry/reading.model.ts` (FireStatus, optional `floor`), `backend/src/simulator/physics.ts` (remove random alarm, add `heat_c`), `backend/src/dashboard/alert-rules.ts`, `backend/src/dashboard/dashboard.service.ts` (fire alarm message), specs beside them

**Interfaces:**
- Produces: `fireHeatC(timeS: number, extinguishedAtS: number | null): number` in `fire-heat.ts`; constants `ALARM_HEAT_C = 57`, `ROOM_HEAT_C = 26`.
- Produces: `FireStatus = 'normal' | 'fault' | 'reset'`; `Reading.floor?: string`.
- Produces: `step(..., send, heatOverrideC?: number)` — fire reading metrics become `{ heat_c, fire_status }`; `heat_c` = override if given, else room temperature from the env model rounded to 0.1.
- Produces: `evaluate()` fire case: `fire_alarm = isActive('fire_alarm') ? fire_status !== 'reset' : heat_c >= ALARM_HEAT_C`; `fire_fault = fire_status === 'fault'`.
- Produces: fire alarm message `Fire alarm · ${floor} heat detector ${Math.round(heat_c)} °C` (floor omitted when absent).

- [ ] **Step 1: Write failing tests**
  - `fire-heat.spec.ts`: `fireHeatC(0, null) === 30`; `fireHeatC(60, null) ≈ 57` (±0.01); `fireHeatC(1000, null) === 250`; `fireHeatC(120, 60)` < `fireHeatC(60, null)` and > `ROOM_HEAT_C`; `fireHeatC(60 + 600, 60) < 27`.
  - `physics.spec.ts`: over 8640 ticks with `FAULT_ODDS` unchanged, no fire reading has `fire_status === 'alarm'` and every `heat_c` is between 20 and 35; with `heatOverrideC = 80` the fire reading has `heat_c: 80`.
  - `dashboard.service.spec.ts`: fire reading `heat_c 56.9` → no alert; `57` → critical `fire_alarm` with message `Fire alarm · F03 heat detector 57 °C`; then `heat_c 26, fire_status 'normal'` → still active; then `fire_status 'reset'` → resolved. Replace the old `fire_status: 'alarm'` test.
- [ ] **Step 2: Run** `cd backend && npm test` — Expected: new tests FAIL.
- [ ] **Step 3: Implement** the interfaces above. Remove `fireAlarm` from `FAULT_ODDS` and its branch in `step`.
- [ ] **Step 4: Run** `cd backend && npm test` — Expected: all PASS.

### Task 2: Scenario endpoint (backend)

**Files:**
- Create: `backend/src/simulator/fire-scenario.controller.ts`, `backend/src/simulator/fire-scenario.ts` (body validation)
- Modify: `backend/src/simulator/simulator.service.ts`, `backend/src/simulator/simulator.module.ts`, `backend/test/app.e2e-spec.ts`

**Interfaces:**
- Consumes: `fireHeatC`, `step(..., heatOverrideC)` from Task 1.
- Produces: `PUT /api/scenarios/fire`, body `{ buildingId: string; floor: string; timeS: number; extinguishedAtS: number | null; active: boolean }`, answers `204`.
- Produces: `parseFireScenario(body: unknown): FireScenario` throwing `BadRequestException` (floor must match `/^[A-Z0-9-]{1,10}$/`, `0 <= timeS <= 86400`, `extinguishedAtS` null or `0 <= x <= timeS`, `active` boolean).
- Produces: `SimulatorService.setFireScenario(s: FireScenario): void` — 409 (`ConflictException`) when simulator is off; unknown building → 404 via `BuildingsService.findOne`. Active: store `{ buildingId, floor, heatC }` and ingest a fire reading now (`floor` set, `heat_c` = `fireHeatC`). Inactive: clear the override and ingest one reading with `fire_status: 'reset'`, `heat_c: 26`. Regular ticks pass the stored `heatC` as `heatOverrideC` and `floor` for that building.

- [ ] **Step 1: Write failing e2e tests** in `app.e2e-spec.ts`:
  - PUT `{B035, F03, timeS: 70, null, true}` → 204, then `GET /api/dashboard` has an active `fire_alarm` for `B035` with `severity: 'critical'`.
  - then PUT same with `active: false` → 204, alert has `resolvedAt` set.
  - PUT `timeS: -1` → 400; `extinguishedAtS: 80, timeS: 70` → 400; `buildingId: 'NOPE'` → 404; body `{}` → 400.
  - With `process.env.SIMULATOR = 'off'` in a separate `describe` (restore after) → 409.
  - `GET /api/buildings/B035/telemetry` after the active PUT: fire reading has `heat_c >= 57` and `floor: 'F03'`.
- [ ] **Step 2: Run** `cd backend && npm run test:e2e` — Expected: new tests FAIL (404 route).
- [ ] **Step 3: Implement** controller (`@Put('scenarios/fire') @HttpCode(204)`), validation and service method; register controller in `SimulatorModule`.
- [ ] **Step 4: Run** `cd backend && npm test && npm run test:e2e` — Expected: all PASS.

### Task 3: Push alert changes immediately (backend)

**Files:**
- Modify: `backend/src/dashboard/dashboard.service.ts`, `backend/src/dashboard/dashboard.controller.ts`, `backend/src/dashboard/dashboard.service.spec.ts`

**Interfaces:**
- Produces: `DashboardService.changes$: Observable<void>` emitting after every `raise` and `clear` that changed state.
- Produces: SSE `live()` = `merge(interval(10_000).pipe(startWith(0)), changes$.pipe(throttleTime(500, undefined, { leading: true, trailing: true })))` mapped to a snapshot.

- [ ] **Step 1: Failing test:** subscribing to `changes$`, a `heat_c 60` reading emits once; a second `heat_c 61` reading (already active) emits nothing more; a `reset` emits once.
- [ ] **Step 2: Run** `npm test` — FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `npm test && npm run test:e2e` — PASS.

### Task 4: Web reports the fire scenario clock

**Files:**
- Create: `src/app/features/fire-sim/services/fire-scenario-sync.service.ts`, `src/app/features/fire-sim/services/fire-scenario-sync.service.spec.ts`
- Modify (few lines): `src/app/features/fire-sim/fire-sim-controls.component.ts` (inject the sync service once), `proxy.conf.json` (add `/api/scenarios`)

**Interfaces:**
- Consumes: `FireSimService.status()`, `.phase()`, `.time()`, `.extinguishedAt()`.
- Produces: `scenarioBody(status, phase, timeS, extinguishedAtS): FireScenarioBody | null` — `null` while status is `closed`/`loading` and nothing was sent yet; `active = status === 'ready' && phase !== 'out'`; `buildingId 'B035'`, `floor 'F03'`.
- Produces: `FireScenarioSyncService` (root) with an `effect` that sends the body via `fetch(new URL('api/scenarios/fire', document.baseURI), { method: 'PUT', ... })` at most once per second (trailing send so the last state always arrives), always sends immediately when `active` flips, and logs one `console.warn` on the first failure only.

- [ ] **Step 1: Failing tests:** `scenarioBody('ready','growing',70,null)` → `{buildingId:'B035',floor:'F03',timeS:70,extinguishedAtS:null,active:true}`; `('ready','out',300,200)` → `active:false`; `('closed','growing',0,null)` after an active send → `active:false`; service test with stubbed `fetch` rejecting: two state changes → playback signals untouched, `console.warn` called once.
- [ ] **Step 2: Run** `npx ng test --watch=false` — FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `npx ng test --watch=false` — all PASS.
- [ ] **Step 5: End-to-end check:** start backend (`cd backend && PORT=3000 node dist/main.js`) and `npx ng serve --port 4300`; `curl -X PUT localhost:4300/api/scenarios/fire -H 'content-type: application/json' -d '{"buildingId":"B035","floor":"F03","timeS":70,"extinguishedAtS":null,"active":true}'` → 204 and `curl localhost:4300/api/dashboard` shows the critical alert. Stop both servers by PID.
