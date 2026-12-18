# Phase 2 – Rendering optimization (incremental)

Based on the Phase 1 archive. Header Graphics selector controls isolated overlay resolution and pedestrian animation sampling. Balanced is default; High restores full isolated resolution. Native ArcGIS framebuffer is unchanged. No actors are removed, no route or camera settings changed.

| Mode     | Isolated pixel scale | Near animation Hz (target maximum) | Far animation Hz (target maximum) |
| -------- | -------------------- | ---------------------------------- | --------------------------------- |
| Low      | .65                  | 20                                 | 10                                |
| Balanced | .85                  | 30                                 | 15                                |
| High     | 1                    | 60                                 | 30                                |

Far threshold: approximately 250 m in 3D. Animation sampling is quantized by simulation ticks. Pixel area reductions are theoretical, not measured FPS. Existing per-overlay model cache remains. GLB assets, mesh LOD, instancing and shared renderer are deferred to avoid native ArcGIS compatibility regressions. No dependencies added.

Validation: 83 TypeScript files parsed without syntax errors; core and Blender occlusion tests passed. Full Angular build/typecheck and browser GPU testing not performed (dependencies not installed). Fire depth startup test remains failing from Phase 1. Test all three graphics modes with Building/Blender toggles, camera motion, fire truck arrival and Stop/Replay. Compare FPS and GPU memory using identical camera and scene.
