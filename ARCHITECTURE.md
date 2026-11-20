# QTSC Digital Twin — frontend architecture

## Goals

This refactor uses a **feature-first Angular 21 structure**. The application preserves its ArcGIS Web Scene, route editors, camera tour, weather visualization, traffic simulator, live YouTube demo and GIS feature details. No backend or real IoT API is introduced.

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
│   ├── traffic/                      # 3D vehicles, road editor, route ETA, panel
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
- **MapViewComponent** creates one SceneView and coordinates exclusive Camera Tour / Traffic / Weather panel visibility. It does not implement their controls or route metrics.
- **App** owns the surrounding dashboard and starts/stops weather polling on the browser side.
- **Shared** components and pure utilities should not inject domain services.
- Use `@core/*`, `@features/*`, `@shared/*`, and `@app/*` aliases rather than deep relative imports for application modules. Imports from a feature's own folder can remain relative.

## Runtime flow

1. `App` renders the map and informational HUD. Weather polling starts after browser rendering.
2. `MapViewComponent` authenticates to the configured ArcGIS portal and loads the existing Web Scene.
3. It initializes GIS selection/layers and starts route loading and optional weather visualization.
4. Tool panels inject services; only one is visible at a time. Services retain their state across panel close/reopen.
5. Destroying the map cancels its active integrations and SceneView. Late initialization is rejected by a generation guard.

## Environment and data

- Set `portalUrl`, `webSceneId`, and public OAuth `clientId` in `src/app/core/arcgis/config/arcgis.config.ts`. Register the browser redirect origin with ArcGIS OAuth.
- **Do not put ArcGIS client secrets, API keys or passwords into the frontend.** `clientId` is a public OAuth client identifier, not a secret.
- Camera route: `public/camera-tour/qtsc-road-route.geojson`.
- Vehicle route: `public/traffic/qtsc-vehicle-route.geojson`. Browser edits are local until exported and copied to the public asset.
- Vehicle GLB assets: `public/models/vehicles/`. Scale/orientation remain configurable in the existing simulation service.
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
