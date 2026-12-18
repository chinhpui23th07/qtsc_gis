# QTSC – Vehicle GLB Simulation Update

## What changed

This update replaces the old single `family-suv.glb` traffic actor with the ten vehicle models supplied in the request. The traffic renderer now follows the same ArcGIS `RenderNode` + Three.js coordinate pipeline used by the pedestrian GLB renderer.

### Added

- `src/app/features/traffic/config/traffic-vehicle.config.ts` – ten GLB model definitions, physical sizing, speed/count defaults, and crossing-brake settings.
- `src/app/features/traffic/services/traffic-vehicle-overlay.ts` – Three.js GLB renderer integrated into the ArcGIS SceneView RenderNode pipeline. It rebases geographic coordinates near the scene origin, converts GLB +Y-up coordinates to ArcGIS east/north/up, and keeps native ArcGIS GLB symbols visible as a fallback until the Three.js actor has rendered.
- `public/models/vehicles/hatchback.glb`
- `public/models/vehicles/sedan.glb`
- `public/models/vehicles/suv.glb`
- `public/models/vehicles/mpv.glb`
- `public/models/vehicles/pickup.glb`
- `public/models/vehicles/minibus.glb`
- `public/models/vehicles/delivery-van.glb`
- `public/models/vehicles/scooter-rider.glb`
- `public/models/vehicles/electric-scooter-rider.glb`
- `public/models/vehicles/underbone-rider.glb`

### Updated

- `src/app/features/traffic/services/traffic-simulation.service.ts`
  - Uses all ten supplied GLB models.
  - Distributes vehicles over the seven routes, allocating vehicles in proportion to route length while giving each route one vehicle when the count allows it.
  - Samples terrain elevation along the routes.
  - Keeps vehicles on each route moving in the same direction at the same speed, maintaining convoy spacing instead of reversing into oncoming vehicles.
  - Adds a lightweight geographic distance brake at crossing paths.
  - Retains native ArcGIS GLB symbols as a fallback if the Three.js renderer or an individual model fails.
- `src/app/features/traffic/services/traffic-route.service.ts`
  - Changes the browser route cache key from `v1` to `v2`, so an old locally saved route does not silently override the newly bundled seven-route GeoJSON.
- `src/app/features/map/map-view.component.ts`
  - Starts the vehicle simulation automatically after the bundled traffic route has loaded, in the same startup flow as pedestrians.
- `src/app/features/traffic/traffic-controls.component.html`
  - Updates the speed slider to the configured 5–45 km/h range and describes the new one-way route-loop behavior.
- `public/traffic/qtsc-vehicle-route.geojson`
  - Replaces the previous route with one `MultiLineString` containing the seven uploaded paths as seven separate members. Their endpoints are not joined.

## Defaults and tuning

Edit `src/app/features/traffic/config/traffic-vehicle.config.ts`:

- `defaultVehicleCount`: initial number of vehicles (currently 10).
- `defaultSpeedKmH`: initial speed (currently 18 km/h).
- `maxVehicleCount`: UI maximum (currently 30).
- `widthMeters`: uniform GLB scale is derived from the native model width.
- `headingOffsetDegrees`: set to `180` for a model that is visibly facing backwards; default is `0`.
- `elevationOffsetMeters`: small vertical lift above the sampled terrain.
- `crossingSafetyDistanceMeters`: distance threshold for the simple crossing brake.

## Important behavior / limitations

- The seven uploaded paths are open LineStrings. To keep vehicles from reversing into oncoming vehicles, each vehicle follows its route in one direction and wraps back to the route start after reaching the end. A wrap can appear as a position jump if the route endpoints are far apart; the supplied data does not define a connected road network between all route endpoints.
- The crossing brake is a lightweight proximity check, not a complete road-network traffic engine. It does not implement traffic lights, lane topology, right-of-way rules, or a full swept-volume collision solver.
- The ten uploaded GLBs contain no glTF animation clips. Vehicles move and rotate along the roads, but wheel rotation is not animated by the source assets.
- If the Three.js RenderNode fails, native ArcGIS object symbols reference the same GLB files as a fallback.

## Run

From the project folder:

```bash
npm install
npm start
```

The simulation starts automatically after the SceneView and bundled traffic routes are ready. Open the Traffic Simulation panel to change vehicle count or speed, pause, stop, and inspect route distances.

## Validation performed here

- TypeScript syntax transpilation passed for the changed TypeScript files.
- The merged GeoJSON was parsed and checked: one FeatureCollection feature, seven MultiLineString paths, valid WGS84 coordinate ranges.
- All ten newly copied GLB files were checked for the binary `glTF` header.
- A full Angular typecheck/build could not be run in this environment because project npm dependencies were not installed; `npm ci` timed out and offline installation reported a missing npm-cache package. Run `npm install` and `npm run build` locally to complete the project build check.
