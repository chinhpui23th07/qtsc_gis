# QTSC Digital Twin — Angular Frontend

QTSC 3D GIS and Digital Twin demonstration using **Angular 21** and **ArcGIS Maps SDK for JavaScript**.

## Quick start

**Prerequisites:** Node.js version supported by Angular 21, npm, an ArcGIS Online portal, and an authorized OAuth application/Web Scene.

```bash
npm ci
npm start
```

Open <http://localhost:4200>. Before starting, inspect `src/app/core/arcgis/config/arcgis.config.ts` and configure the ArcGIS portal URL, Web Scene item ID, and OAuth client ID for your account. Register the correct redirect URI in your ArcGIS OAuth settings.

To enable autonomous traffic, install the SUMO runtime once as described in [the simulation guide](./simulation/README.md).

## Quality checks

```bash
npm run typecheck      # TypeScript compilation without emit
npm test -- --watch=false
npm run build:dev      # development build
npm run build          # optimized production build
```

## Features

- Interactive ArcGIS 3D Web Scene and layer visibility controls.
- GIS feature selection with building, camera, and sensor details.
- Camera Tour and editable GeoJSON waypoints.
- Autonomous SUMO traffic on the QTSC Road network with randomized trips and 3D vehicles.
- Live modeled weather (Open-Meteo) and weather scene effects or supported 2D fallback.
- Simulated operations dashboard, clearly labeled as demo data.
- Whitelisted public YouTube videos as **demo camera sources**, not real QTSC security feeds.

## Project organization

See [ARCHITECTURE.md](./ARCHITECTURE.md) for the feature-first source tree, dependency boundaries, data sources, lifecycle, and extension instructions.

**Important:** The public ArcGIS OAuth client ID is not a secret; never commit credentials or tokens. The source ships without `node_modules`. Assets inside `public/` are part of the application and are preserved.
