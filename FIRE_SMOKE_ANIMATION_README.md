# Fire Smoke animation update for ArcGIS QTSC

Source: uploaded original `Fire_Smoke(3).glb`. 16 snapshots were baked from its `Fire_Burning_Loop` and `Smoke_Puffs_Loop` at t=0...3.75 seconds, using v2's ArcGIS-compatible material/binary base. The originals were not deleted.

The SceneView's native `GraphicsLayer` still performs genuine 3D depth occlusion (the fire does not render through buildings). The service cycles the 16 baked GLBs every 250 ms. Note: this is a frame-swap approximation of the animation, NOT native embedded glTF playback; it may briefly hitch while frames are first loaded. The Smoke_Puffs_Loop original duration is 20 s, so this 4-second shortened loop is not identical to the complete clip.

Updated files:

- `src/app/features/scenarios/flood/config/building-fire.config.ts`
- `src/app/features/scenarios/flood/services/animated-fire-smoke-overlay.service.ts`
- `src/app/features/scenarios/flood/services/flood-scenario.service.ts`
- `src/app/features/scenarios/flood/fire-camera-editor.component.ts`
- `public/models/effects/fire-animated-frames/fire-frame-00.glb` ... `fire-frame-15.glb`

Test: `npm install`, `npm start`, then start scenario or use Fire Camera Editor -> Preview fire. The position, scale, heading, elevation, and camera values are unchanged.

For strictly smooth native 20-second glTF animation + complete depth testing, future work requires a custom Three.js + ArcGIS RenderNode renderer; just switching `modelPath` to the original animated GLB does not enable animation in ArcGIS.
