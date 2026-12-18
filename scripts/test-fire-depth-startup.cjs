/** Basic offline regression check for fire startup and depth rendering.
 * Run: node scripts/test-fire-depth-startup.cjs
 * Note: does not substitute for a GPU/SceneView runtime test.
 */
const fs = require('fs');
const path = require('path');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const renderer = fs.readFileSync(
  path.join(root, 'src/app/features/scenarios/flood/services/fire-render-node.ts'),
  'utf8',
);
const service = fs.readFileSync(
  path.join(
    root,
    'src/app/features/scenarios/flood/services/animated-fire-smoke-overlay.service.ts',
  ),
  'utf8',
);
const tests = [
  [
    'ArcGIS composite stage matches the pedestrian renderer',
    () => {
      assert.match(renderer, /node\.bindRenderTarget\(\)/);
      assert.match(renderer, /produces:\s*'composite-color'/);
      assert.match(renderer, /consumes:\s*\{\s*required:\s*\['composite-color'\]/);
    },
  ],
  [
    'Blender fallback is visible until positive building hits',
    () => {
      assert.match(
        renderer,
        /blenderVisible \|\| blockers\.length > 0 \|\| !hasDepth \? 'isolated' : 'native'/,
      );
      assert.match(renderer, /this\.anchor\.visible = !this\.hiddenByBuilding/);
      assert.match(renderer, /blocked\.every\(Boolean\)/);
      assert.match(renderer, /const targetZ = \[0\.26, 0\.55, 0\.82\]/);
      assert.match(renderer, /const samplePoints = \[/);
    },
  ],
  [
    'depth preservation',
    () => {
      assert.match(renderer, /material\.depthTest\s*=\s*true/);
      assert.match(renderer, /material\.depthWrite\s*=\s*false/);
      assert.match(renderer, /autoClear\s*=\s*false/);
      assert.match(renderer, /getAttachment\(node\.gl\.DEPTH_STENCIL_ATTACHMENT\)/);
    },
  ],
  [
    'animation initialized before first render',
    () => {
      const init = service.indexOf('mixer.update(0);');
      const render = service.indexOf('renderer.requestRender();', init);
      assert.ok(init > 0 && render > init);
      assert.match(service, /this\.ignitionAction\.reset\(\)\.play\(\)/);
    },
  ],
  [
    'startup fade avoids full-sized flash',
    () => {
      assert.match(service, /renderer\.setIntensity\(0\.01\);/);
      assert.match(service, /smoothstep\(now - this\.fireStartedAt, 0, 400\)/);
    },
  ],
  [
    'editor/scenario use same renderer',
    () => {
      assert.match(service, /renderer\.setPlacement\(next, this\.absoluteZ\(next\)\)/);
      assert.match(service, /const renderer = RenderNodeClass\.create\(view, gltf\.scene\)/);
    },
  ],
  [
    'second flame can be positioned independently in the Editor',
    () => {
      const editor = fs.readFileSync(
        path.join(
          root,
          'src/app/features/scenarios/flood/fire-camera-editor/fire-camera-editor.component.ts',
        ),
        'utf8',
      );
      assert.match(editor, /async moveSecondaryFire\(/);
      assert.match(editor, /pickSecondaryOnMap\(\)/);
      assert.match(editor, /secondaryOffsetEastMeters: nextEast/);
      assert.match(editor, /secondaryOffsetNorthMeters: nextNorth/);
      assert.match(editor, /applySecondaryFireSettings\(this\.draft\)/);
      const movement = editor.slice(
        editor.indexOf('async moveSecondaryFire('),
        editor.indexOf('pickSecondaryOnMap()'),
      );
      assert.doesNotMatch(movement, /this\.draft\.longitude\s*=/);
      assert.doesNotMatch(movement, /this\.draft\.latitude\s*=/);
    },
  ],
];
let failed = 0;
for (const [name, check] of tests) {
  try {
    check();
    console.log(`PASS ${name}`);
  } catch (error) {
    console.error(`FAIL ${name}:`, error.message);
    failed++;
  }
}
if (failed) process.exitCode = 1;
