# QTSC Digital Twin — Latest Source Cleanup Report

**Source reviewed:** `qtsc_gis_digitaltwin-feature-3d_city_engine_2.zip` (current user upload).

## Outcome

- **35 unused/legacy files removed** (30 TypeScript, 4 UI resources, 1 obsolete asset).
- Removed unused `@shared/*` alias from `tsconfig.json` after deleting the entire unused `shared` component folder.
- Kept all **6 test (`*.spec.ts`) files**, active runtime code, Angular SSR entry points, all referenced styles/templates, and 3D/GeoJSON assets used by the application.
- No dependency was removed from `package.json`; the remaining packages are used by Angular, ArcGIS, SSR, or tests.
- No active application logic or ArcGIS config IDs were modified.

## Audit method

1. Extracted the **uploaded** ZIP and parsed every TypeScript file using the installed TypeScript compiler parser.
2. Started at the actual client/server entry points (`src/main.ts`, `src/main.server.ts`, `src/server.ts`) and recursively followed static ES imports/exports and literal dynamic imports, resolving `@app`, `@core`, `@features`, and relative paths.
3. Matched Angular `templateUrl`/`styleUrl`/`styleUrls` resources, component selectors, and Sass `@use` references; separately checked public assets loaded by string URLs at runtime.
4. Compared file contents by SHA-256 to identify byte-for-byte duplicates; **near-duplicate services** were removed only when their imports were unreachable from application/test entry points.
5. Kept all unit tests and developer/build configuration rather than confusing development-only files with dead source.

## Removed files (35)

### Unused ArcGIS building feature (2)

- `src/app/core/arcgis/models/building.model.ts`
- `src/app/core/arcgis/services/arcgis-building.service.ts`

### Legacy duplicated configuration (5)

- `src/app/core/config/arcgis.config.ts`
- `src/app/core/config/camera-live.config.ts`
- `src/app/core/config/camera-tour.config.ts`
- `src/app/core/config/traffic-elevation.config.ts`
- `src/app/core/config/weather.config.ts`

### Legacy interfaces and utilities (3)

- `src/app/core/interfaces/camera-tour-route.interface.ts`
- `src/app/core/utils/camera-tour-route.util.ts`
- `src/app/core/utils/weather.util.ts`

### Legacy duplicated core services (12)

- `src/app/core/services/arcgis-auth.service.ts`
- `src/app/core/services/arcgis-building.service.ts`
- `src/app/core/services/arcgis-feature-selection.service.ts`
- `src/app/core/services/arcgis-layer.service.ts`
- `src/app/core/services/arcgis-map.service.ts`
- `src/app/core/services/camera-live.service.ts`
- `src/app/core/services/camera-tour-route.service.ts`
- `src/app/core/services/camera-tour.service.ts`
- `src/app/core/services/traffic-route.service.ts`
- `src/app/core/services/traffic-simulation.service.ts`
- `src/app/core/services/weather-visualization.service.ts`
- `src/app/core/services/weather.service.ts`

### Legacy application models and services (6)

- `src/app/models/building.model.ts`
- `src/app/models/dashboard.model.ts`
- `src/app/models/feature-info.model.ts`
- `src/app/models/layer.model.ts`
- `src/app/models/weather.model.ts`
- `src/app/services/dashboard-mock.service.ts`

### Unused shared UI components (6)

- `src/app/shared/components/metric-card/metric-card.component.ts`
- `src/app/shared/components/sparkline-chart/sparkline-chart.component.ts`
- `src/app/shared/components/metric-card/metric-card.component.html`
- `src/app/shared/components/metric-card/metric-card.component.scss`
- `src/app/shared/components/sparkline-chart/sparkline-chart.component.html`
- `src/app/shared/components/sparkline-chart/sparkline-chart.component.scss`

### Unreferenced static asset (1)

- `public/models/vehicles/car.glb`

## Preserved intentionally (important)

- `public/models/vehicles/family-suv.glb`: the active Traffic Simulation refers to it via `new URL(...)`.
- `public/camera-tour/qtsc-road-route.geojson` and `public/traffic/qtsc-vehicle-route.geojson`: they are currently **byte-identical empty FeatureCollections**, but must remain separate because each feature reads a different URL and users may populate different routes later. **Do not deduplicate them.**
- `src/app/features/map/_map-ui.styles.scss`: referenced by Sass `@use` in `src/styles.scss`; not imported by TypeScript.
- `src/index.html`, `src/styles.scss`, all SSR bootstraps/routes and `.vscode` configs: build/application/development support, not orphaned application source.
- `ARCHITECTURE.md`, `REFACTOR_REPORT.md`, `README.md`: documentation of the existing refactor; retained rather than discarding project history.

## Static validation performed after cleanup

- Parsed **49 TypeScript files**: **0 syntax diagnostics**.
- Resolved **all internal TypeScript imports** and Angular component templates/styles: **0 missing files**.
- Checked application entry-point reachability: **43 runtime TS modules reachable**, with only the **6 intentionally separate `*.spec.ts` files** outside the runtime graph.
- Verified that the global Sass `@use` file exists, that the `family-suv.glb` and two GeoJSON route assets are referenced and present, and that the favicon is included.
- Verified `package.json` matches the root dependency entries in `package-lock.json`.
- Compared remaining file SHA-256 hashes: the **only exact duplicate pair** is the intentional pair of empty GeoJSON route files described above.

## Important limitations

**Static audit is not a substitute for running the Angular build and testing in a browser.** This sandbox does not have this project's `node_modules`, so the Angular template compiler, Vitest, browser render, and actual ArcGIS/3D runtime could not be run here. Runtime-constructed URLs and future feature flags must still be checked in the app.

Run locally:

```bash
npm ci
npm run typecheck
npm test -- --watch=false
npm run build:dev
npm start
```

Then manually exercise: ArcGIS sign-in/map loading, feature selection/building details, layer toggles, live camera, camera tour, weather, and traffic simulation with `family-suv.glb`.
