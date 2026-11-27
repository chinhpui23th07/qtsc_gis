# QTSC Digital Twin — frontend architecture

## Goals

The application uses a **feature-first Angular 21 structure**. It combines the ArcGIS Web Scene, camera tour, weather visualization, autonomous SUMO traffic, live YouTube demo and GIS feature details. The Node server streams simulated vehicle positions from SUMO.

## Source layout

```text
src/app/
├── app.ts, app.html, app.scss        # application shell (HUD, overlays)
├── core/
│   └── arcgis/
│       ├── config/                   # Web Scene, portal and OAuth public client ID
│       ├── models/                   # shared GIS domain models
│       └── services/                 # ArcGIS auth, map, layer, selection, building
├── features/
│   ├── map/                          # SceneView startup and tool-panel coordination
│   ├── camera-tour/                  # camera route, camera animation, panel
│   ├── traffic/                      # 3D vehicles driven by the SUMO stream
│   ├── weather/                      # Open-Meteo, ArcGIS scene effects, panel
│   ├── camera-live/                  # whitelisted YouTube demo source and player
│   ├── dashboard/                    # simulated operations metrics (not sensor data)
│   ├── building-details/            # structured actual ArcGIS attributes
│   ├── feature-details/             # selected feature popup
│   └── layers/                      # layer visibility controls
└── shared/                          # reusable presentation components
```

## Responsibilities and dependency direction

- **Core ArcGIS** can be used by features, but it must not import feature modules.
- **Feature services** handle persistence (localStorage), ArcGIS graphics, route/animation lifecycle, weather API calls and validation.
- **Feature components** handle only the view and user actions. They inject their own feature services and emit events upward when necessary.
- **MapViewComponent** creates one SceneView and coordinates Camera Tour, Traffic Simulation, and Weather panel visibility. It starts automatic traffic after the map loads. The automatic traffic layer is hidden while editing a custom route or running its simulation.
- **App** owns the surrounding dashboard and starts/stops weather polling on the browser side.
- **Shared** components and pure utilities should not inject domain services.
- Use `@core/*`, `@features/*`, `@shared/*`, and `@app/*` aliases rather than deep relative imports for application modules. Imports from a feature's own folder can remain relative.

## Runtime flow

1. `App` renders the map and informational HUD. Weather polling starts after browser rendering.
2. `MapViewComponent` authenticates to the configured ArcGIS portal and loads the existing Web Scene.
3. It starts the low quality scene with Road and Parking. Other operational layers are attached only when selected in Layers. It starts the SUMO stream with the compact vehicle model and loads the camera route and weather visualization.
4. Tool panels inject services; only one is visible at a time. Services retain their state across panel close/reopen.
5. Destroying the map cancels its active integrations and SceneView. Late initialization is rejected by a generation guard.

## Environment and data

- Set `portalUrl`, `webSceneId`, and public OAuth `clientId` in `src/app/core/arcgis/config/arcgis.config.ts`. Register the browser redirect origin with ArcGIS OAuth.
- **Do not put ArcGIS client secrets, API keys or passwords into the frontend.** `clientId` is a public OAuth client identifier, not a secret.
- Camera route: `public/camera-tour/qtsc-road-route.geojson`.
- SUMO road network and vehicle classes: `simulation/`. The server runs one shared simulation for connected viewers. The browser receives positions through `/api/traffic/live`.
- Vehicle GLB assets: `public/models/vehicles/`. The live traffic service defines scale and orientation for each model.
- Live camera videos are explicitly demonstration content, not private campus camera feeds. Config: `features/camera-live/config/camera-live.config.ts`.
- Open-Meteo weather is modeled data; building operations and AQI on the dashboard are simulated. UI labels must not imply live onsite sensors.

## Language policy

All authored UI text, placeholders, validation messages and comments use **English**. Keep incoming GIS property names, proper place names and legacy Vietnamese matching aliases unchanged: those are external data contracts, and translating them could break existing layer recognition. The building panel uses English number formatting and English labels for missing fields.

## How to add a new feature

1. Create `features/<feature-name>/` with `models/`, `services/`, and component files when needed.
2. Place ArcGIS reusable infrastructure in `core/arcgis` only if it is independent of feature-specific behavior.
3. Keep parsing, geometry, and formatting functions pure in `utils/` and cover them with unit tests.
4. Add the feature component to `MapViewComponent.imports`, then compose it via the template.
5. Update this file and relevant tests. Check the browser console and manually test the ArcGIS OAuth / Web Scene integration after each feature change.

## Checks

```bash
npm ci
npm run typecheck
npm test -- --watch=false
npm run build:dev
npm run build
```

The zipped source does not contain `node_modules`. Tests/build require dependency installation and a valid ArcGIS portal/account. Production build budgets might still flag existing stylesheet/ArcGIS bundle sizes, independently of TypeScript correctness.

## Merged from the team branch (2026-11-27)

- `features/pedestrians/`: Three.js pedestrians on drawn routes (`public/pedestrians/routes/`), started with the map.
- `features/scenarios/flood/`: Rain → Flood scenario. Its building fire and fire truck stages are kept in code but
  switched off (`FLOOD_SCENARIO_CONFIG.includeBuildingFireAndTruck = false`); the QTSC1 fire belongs to
  `features/fire-sim/` (FDS + heat alarm) and the planned fire-spread scenario. The Fire & Camera Editor is not mounted.
- `features/scenarios/fire-truck/`: the team's GeoJSON fire truck, only used when the switch above is on.
- Dashboard: incident panel (`scenario-alert.service`), building details card, reverse geocoding. Metrics stay live
  from the NestJS backend.
- Not taken: the team's Three.js vehicles on seven drawn routes; SUMO stays the automatic traffic.
