# QTSC Digital Twin — frontend architecture

## Dependency direction

The application uses an Angular **feature-first** structure. `core/` contains reusable, domain-neutral ArcGIS and geographic utilities; individual `features/` own their UI and simulation lifecycle. A feature can import `core`, but `core` must not depend on features. Application entry points and the map shell compose the features.

## Module map

```text
src/app/
├── app.ts, app.html, app.scss                # Application shell/dashboard visibility
├── core/
│   ├── arcgis/
│   │   ├── config/                          # Public OAuth, portal and Web Scene IDs
│   │   ├── models/                          # GIS feature and layer contracts
│   │   ├── services/                        # Authentication, SceneView, selection, layers
│   │   └── utils/
│   │       ├── feature-kind.util.ts         # Classification; legacy GIS aliases retained
│   │       └── feature-attribute-formatter.util.ts
│   └── geo/
│       └── route-geometry.util.ts           # Shared WGS84 distance, sampling, heading
└── features/
    ├── map/                                 # SceneView orchestration and panel UI
    │   └── styles/                          # Ordered Sass mixins for map child controls
    ├── camera-tour/
    │   ├── utils/camera-tour-geometry.util.ts
    │   ├── utils/camera-tour-flight-plan.util.ts
    │   └── services/                        # Async route loading and playback
    ├── traffic/                             # Editable road and vehicle simulation
    ├── pedestrians/                         # Walkers, GLB animation/occlusion
    ├── weather/                             # Modeled weather and visual effects
    ├── scenarios/
    │   ├── fire-truck/utils/fire-truck-route.util.ts
    │   └── flood/                           # Rain/flood/fire timeline, editor and RenderNode
    ├── dashboard/                           # Demo operations and incident alerts
    ├── camera-live/                         # Whitelisted public demo video sources
    ├── layers/                              # Visibility control
    ├── spatial-insights/                    # Local B03 client, point review panel and evidence layer
    ├── building-details/                    # Building detail panel
    └── feature-details/                     # Selected GIS object attributes
```

## Responsibility boundaries

- **`ArcgisMapService` / `MapViewComponent`** own the scene and map lifecycle. Keep animation/route calculations out of the component.
- **`ArcgisFeatureSelectionService`** owns queries, highlighting and click coordination. `FeatureAttributeFormatter` owns metadata normalization, field selection and text formatting.
- **Camera Tour**: `CameraTourService` owns asynchronous terrain/route preparation, playback, cancellation and status. `camera-tour-geometry.util.ts` is pure vector/path math; `camera-tour-flight-plan.util.ts` builds the ordered shot timeline.
- **Traffic / Pedestrians / Fire Truck**: each service owns its actor life cycle and graphics. Reuse `core/geo/route-geometry.util.ts` for metre conversion, route sampling and heading. Keep the fixed truck GeoJSON parser inside its feature.
- **Flood / Fire**: `FloodScenarioService` owns simulation phases, alerts and restoration. `AnimatedFireSmokeOverlayService` owns animation and `FireRenderNode` owns 3D depth/occlusion. The latter is deliberately not merged with the pedestrian RenderNode: separate timing, geometry and occlusion behavior must remain independently testable.
- **Map styles**: `_map-ui.styles.scss` is an entry point that includes ordered partial mixins. The wrapper preserves original global/scoped selectors and rule order. Modify the relevant file in `features/map/styles/` instead of adding a second global override.

## Runtime and data contracts

1. Angular bootstrap creates `App`, then starts map and UI services in the browser.
2. The authenticated map loads a configured existing Web Scene, then feature selection and layer visibility are initialized.
3. Weather, walk, traffic and scenario services subscribe/start only as needed. Closing a tool panel does not implicitly cancel its running simulation.
4. Stop/Destroy removes transient layers and timers. The ArcGIS `SceneView` is destroyed on map teardown.
5. The incident feed and environmental metrics are simulations/model outputs; not verified on-site sensor data.
6. Static routes/models reside under `public/` and are referenced by relative URLs. Do not rename GeoJSON/GLB files or stored JSON property keys without updating their callers.

## Testing and QA

- Spatial Insights uses the existing SceneView and temporarily takes over point selection. Closing the panel cancels the request and detaches its layer and click listener. The service runs on loopback port 8000. See [B04 setup and checks](geospatial-ai/evaluation/reports/B04.md). Use `npm run test:insights` for isolated checks and add `-- --local-api` for the B03 comparison.

- `npm run audit`: checks the reachability/import graph, Angular external resources, Sass references and explicit asset uses.
- `npm run check:syntax`: parses every TypeScript source/test file.
- `npm run test:core`: executable smoke assertions for extracted pure utilities.
- `npm run typecheck`, `npm test -- --watch=false`, `npm run build:dev`, `npm run build`: full checks after `npm ci`.
- **Manual browser QA is required** for ArcGIS OAuth, Web Scene access, building-layer occlusion, GLB animation depth, pedestrian path alignment, truck dispatch/camera presets and CSS responsiveness.

## Language and security

Write UI strings and developer-facing comments in English. Preserve WGS84 coordinates, external Vietnamese GIS field/layer aliases, proper names and stable saved-configuration keys. ArcGIS OAuth client IDs may be public; do not ship API secrets, access tokens or credentials in Angular source.
