# Cleanup and reachability audit — 23 November 2026

## Policy

Remove only source artifacts that are convincingly obsolete. Preserve active Angular entry points, `*.spec.ts` tests, all referenced templates/Sass, and Web Scene/GeoJSON/GLB assets. Do not infer that a static model is safe to delete merely because its filename is absent from the current import graph.

## Confirmed removal

- **`apply_geocode.py` (1 unused code file):** a one-time source-rewriting script hardcoded to another temporary `/mnt/data/...` workspace. It was never part of the Angular/npm entry points or imported by the application.
- **24 obsolete patch-note markdown files:** one-off historical README and camera/fire notes, consolidated into `README.md`, `ARCHITECTURE.md`, `docs/FEATURES_AND_OPERATIONS.md` and `REFACTOR_REPORT.md`. These were not executable source files.

## Result after refactoring

- 77 `*.ts` source/test modules, all reachable through application bootstraps or unit test entry points
- 66 modules reachable from the three Angular browser/server entry points
- 11 test modules reachable from the test entry points
- No missing internal TypeScript imports, Angular template/style paths, or Sass `@use` partials
- 23 GeoJSON or GLB model/route assets retained, including the following three **not explicitly referenced** from active source:
  - `public/models/effects/Fire_Smoke1.glb`
  - `public/models/effects/fire.glb`
  - `public/models/vehicles/car.glb`

Those three assets can be removed in a **separate, explicitly approved** binary-asset cleanup after confirming they are not used by an external route, optional runtime selection, or planned simulation. The vehicle `car.glb` may be relevant to future traffic-model work.

## Verification

```bash
npm run check:syntax
npm run audit
npm run test:core
npm run test:render
```

These checks passed. Full Angular builds/SSR and WebGL/ArcGIS interactions still require `npm ci` and real browser validation. The output archive does **not** contain `node_modules/`.
