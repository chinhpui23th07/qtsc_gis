# QTSC feature and operations guide

This is the single current guide. Historical one-off fix notes were consolidated during the refactor; the TypeScript source and its configuration files remain the authoritative behavior specification.

## Running and operating the 3D scene

1. Configure ArcGIS OAuth and Web Scene under `core/arcgis/config/`.
2. Run `npm ci` and `npm start`.
3. Use the quick-action launcher on the map for Camera Tour, Traffic, Weather, Flood Scenario and Fire/Camera Editor.
4. Use the Layer Manager to toggle existing Web Scene layers. The desktop browser must support WebGL for the 3D GLB and RenderNode effects.

## Scenario: rain → flooding → building fire → emergency vehicle

- `features/scenarios/flood/config/flood-scenario.config.ts`: rain delay, three WGS84 flood locations, geometry sizes, scene-relative elevation and demo depth.
- `features/scenarios/flood/config/flood-rise.config.ts`: puddle growth timing.
- `features/scenarios/flood/config/building-fire.config.ts`: B084 label, fire coordinates/placement, animation, camera and stage delays.
- `features/scenarios/flood/services/flood-scenario.service.ts`: phase transitions, dashboard alerts, camera focus and restoration.
- `features/scenarios/flood/services/animated-fire-smoke-overlay.service.ts` and `fire-render-node.ts`: GLB animation and occlusion. They are 3D browser code, not screen-space sprites.
- `features/scenarios/fire-truck/config/fire-truck-scenario.config.ts`: vehicle GLB, route URL, dimension settings, speeds, and camera presets.
- `features/scenarios/fire-truck/utils/fire-truck-route.util.ts`: strict WGS84 GeoJSON parsing and route interpolation.
- `public/scenarios/fire-truck-route.geojson`: fixed truck route; distinct from the editable Traffic Simulation route.

**Depth/occlusion:** `FireRenderNode` uses native ArcGIS depth when possible and a separate building-visibility fallback for Blender scene metadata. Keep the tested occlusion and startup-fade behavior when editing this code. Run the offline checks under `scripts/test-fire-depth-startup.cjs` and `scripts/test-fire-blender-occlusion.cjs`, then visually verify with Blender building layers both on and off. Static checks cannot establish that a mesh renders behind a real building.

**Fire editor:** Open the Fire & Camera Editor to pick a position, adjust world-space dimensions, preview the model, apply changes to active fire without restarting animation, capture a camera, save settings and copy JSON. The next scenario uses persisted editor settings. Do not translate persisted config keys such as `roofOffsetMeters`, `calibratedCamera`, or `headingDegrees`.

## Other simulations

- **Camera Tour**: editable road GeoJSON under `public/camera-tour/`; route smoothing and flight-plan math live under `features/camera-tour/utils/`.
- **Traffic**: editable road GeoJSON under `public/traffic/`; uses `public/models/vehicles/family-suv.glb`. It is a browser-side visual demonstration, not SUMO traffic-flow simulation.
- **Pedestrians**: four referenced GLB models, nine configured route files and a dedicated RenderNode for animated walkers; the `route-08.geojson` asset was not supplied.
- **Weather**: Open-Meteo modeled weather. Do not label weather readings as on-site sensor telemetry.
- **Reverse geocoding**: addresses can be looked up via Nominatim when the demo fallback is enabled. Nearest map addresses may not match surveyed street/property records.

## Safe maintenance workflow

```bash
npm run check:syntax
npm run audit
npm run test:core
node scripts/test-fire-depth-startup.cjs
node scripts/test-fire-blender-occlusion.cjs
npm run typecheck
npm test -- --watch=false
npm run build:dev
npm start
```

Check browser Console/Network for model 404s or ArcGIS OAuth errors, then manually test start/pause/stop, UI panel close/reopen, building-layer toggles, camera focus, pedestrian visibility and emergency response. Use production settings only after runtime QA.
