# QTSC 1 (B084): Fixed fire & front-facing camera update

Updated from the uploaded source `qtsc_gis_digitaltwin-feature-scenario_flood(4).zip`.

## Changes

1. When the fire starts, `FloodScenarioService.focusOnBuildingFire()` moves the ArcGIS SceneView to a low-angle, approximately frontal shot of QTSC 1. The heading (65°) is based on the road to the south-west of the calibrated hotspot; it may be tuned for the exact facade in WebScene.
2. `AnimatedFireSmokeOverlayService` still loads the **original** `public/models/effects/Fire_Smoke.glb` and plays its ignition and burning animations. It computes animated bounds **once**, then stops refitting the GLB's moving bounding box each frame. This prevents the animated geometry from constantly re-centering.
3. Fire strength gradually scales from 0.70× to 1.55× over 6500 ms, with subtle flicker. **The WGS84 anchor, elevation and bottom origin never change**. A larger reserved canvas prevents flicker-related resize jank.
4. When the truck starts, the flood scenario asks `FireTruckScenarioService.start()` to **keep the current camera** rather than jumping to the route overview, which used to move the fire out of view. The truck continues to animate along its full original GeoJSON route and will enter the camera shot near QTSC 1; it may not be visible at the distant start of the route.
5. The Focus button now reads **Focus QTSC 1 Fire** during the fire stage and can re-centre the facade. Stop & Restore Map still clears the temporary effects and restores the previous camera/weather.

## Settings to tune

Edit `src/app/features/scenarios/flood/config/building-fire.config.ts`:

| Setting                                           | Updated value | Purpose                                                                   |
| ------------------------------------------------- | ------------- | ------------------------------------------------------------------------- |
| `focusHeading`                                    | `65`          | Horizontal camera direction; tune ±10–30° if facade faces a different way |
| `focusTilt`                                       | `81`          | Nearly horizontal eye-level perspective (90 = horizon)                    |
| `focusScale`                                      | `450`         | Framing and distance; increase to move farther away                       |
| `focusTargetOffsetYMeters`                        | `12`          | Focus towards the building body in metres from the calibrated hotspot     |
| `focusBuildingCenterHeightMeters`                 | `23`          | Approx. target height above terrain                                       |
| `fireGrowthDurationMs`                            | `6500`        | How quickly fire becomes strong                                           |
| `fireInitialIntensity`                            | `0.7`         | Initial size multiplier                                                   |
| `firePeakIntensity`                               | `1.55`        | Full-blaze size multiplier                                                |
| `fireFlickerAmount`                               | `0.025`       | Subtle size flicker                                                       |
| `keepFireCameraDuringTruck`                       | `true`        | Keep the fire in camera view while the truck drives                       |
| `rooftopCenter` and `roofHeightAboveGroundMeters` | **Unchanged** | Fixed WGS84 hotspot and approximate height                                |

## Run

```bash
npm ci
npm start
```

Open the scenario panel, click **Start Scenario**, and allow the rain/flood phase to finish. The camera moves to QTSC 1 and the fire grows around the fixed world anchor. During the fire, click **Focus QTSC 1 Fire** at any time to re-centre it.

## Important rendering limitation

The original fire is a Three.js **screen-space overlay** projected by `SceneView.toScreen()`, not an ArcGIS external renderer with shared depth testing. The anchor is fixed in WGS84 and follows the camera projection, but 3D buildings cannot occlude the flame/smoke geometry correctly at all camera angles. For perfect facade depth/occlusion and physical lighting, a future ArcGIS external renderer or native 3D integration would be necessary. Verify the facade heading and roof height in a running WebScene.

## Verification status

The uploaded GLB binary was inspected and has these three animation clips: `Fire_Ignition`, `Fire_Burning_Loop`, `Fire_Extinguish`. Source syntax and the presence of the fixed-anchor/skip-overview logic were checked locally. Full `npm run build` / visual runtime verification was not possible in the offline environment without the project dependencies.
