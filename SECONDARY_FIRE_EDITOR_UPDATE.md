# Secondary Fire Position Editing

## What changed

The Fire & Camera Editor now lets the operator move the second rooftop flame independently from the primary flame.

- The four directional controls in **Move the second flame independently** move only the second flame.
- Directional movement is relative to the current SceneView camera heading. Up/down are projected onto the ground plane; the second flame keeps the same roof elevation.
- **Pick second flame position on map** lets the operator click a location directly in the SceneView.
- East/North offsets and size multiplier remain editable as numeric fields.
- The editor shows the calculated WGS84 latitude/longitude for the second flame.
- The secondary flame is constrained to a 100 m radius around the primary flame.
- The primary flame anchor is not changed by any secondary-flame control.

## Apply and save behavior

- During Preview Fire or after the secondary flame has spawned in the scenario, movement updates the existing secondary RenderNode placement without reloading the GLB animation.
- If the scenario has not spawned the secondary flame yet, choose **Save**. The saved offsets are used when the scenario creates the second flame after the weather changes to cloudy.
- **Reset** restores the defaults from `building-fire.config.ts`.
- **Copy JSON** now includes the `secondaryFire` offset and size settings.

## Files updated

- `src/app/features/scenarios/flood/fire-camera-editor/fire-camera-editor.component.ts`
- `src/app/features/scenarios/flood/fire-camera-editor/fire-camera-editor.component.html`
- `src/app/features/scenarios/flood/fire-camera-editor/fire-camera-editor.component.scss`

The existing settings model and `FloodScenarioService.secondaryFirePlacement()` already supported independent East/North offsets, so no storage schema or scenario timing change was required.
