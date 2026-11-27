# Fire alarm from heat detector, driven by the FDS fire scenario

Date: 2026-11-26 · Size: small change

## Intent
A fire is rare. The dashboard must never show a random fire alarm. An alarm appears only when someone
runs the existing Fire Simulation (FDS, QTSC1 = B035, floor F03), and it is raised by the backend because
a heat detector reading crossed a threshold, the way a real fire panel works.

## Goals
- Remove the random `alarm` from the simulator. Keep the rare random `fault` (panel fault).
- The fire device reports a heat detector temperature `heat_c` every 60 s (room temperature normally).
- Backend rule: `heat_c >= 57 °C` raises `fire_alarm` (critical). 57 °C = UL 521 ordinary / EN 54-5 A1 fixed-temperature detector.
- The alarm stays on (latched, like a real panel) until the scenario ends ("out" or panel closed).
- Playing the fire in the web drives the B035 heat detector; the dashboard shows the alarm within about a second.

## Non-goals
- Rate-of-rise detection (8.3 °C/min), smoke detectors, multiple floors or buildings.
- Real FDS temperatures (the current FDS output has smoke only).

## Anti-goals
- A real deployment (`SIMULATOR=off`) must not accept scenario input: the endpoint answers 409.

## Approaches
- **A (picked):** tie to the existing FDS fire panel. One story on screen, only QTSC1.
- B: separate button on the dashboard for any building. No smoke on the map.

## Design
- Web `fire-sim`: a small sync service watches `FireSimService` (time, extinguishedAt, status) and sends
  `PUT /api/scenarios/fire` at most once per second: `{ buildingId: 'B035', floor: 'F03', timeS, extinguishedAtS, active }`.
  Scenario time follows the web playback (5x speed, pause and seek included).
- Backend `simulator`: validates the body, computes the detector temperature from scenario time
  (t² fire growth: 30 °C + 0.0075·t², about 57 °C at t = 60 s, capped at 250 °C; after extinguishing it cools
  back to room temperature with a 60 s time constant) and ingests a fire reading for B035 right away.
  `active: false` sends a normal reading and clears the alarm.
- Backend `dashboard`: alarm rule moves from `fire_status === 'alarm'` to `heat_c >= 57`; the SSE stream also
  pushes immediately when an alert starts or ends, not only every 10 s.
- Alert message includes floor and temperature, e.g. "Fire alarm · F03 heat detector 58 °C".

## Left to the builder
Exact throttling code, test layout, wording of the panel hint.
