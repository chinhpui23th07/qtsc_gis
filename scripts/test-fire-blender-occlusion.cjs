'use strict';
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
const source = path.resolve(
  __dirname,
  '../src/app/features/scenarios/flood/services/fire-render-node.ts',
);
const compiled = ts.transpileModule(fs.readFileSync(source, 'utf8'), {
  fileName: source,
  reportDiagnostics: true,
  compilerOptions: {
    target: ts.ScriptTarget.ES2022,
    module: ts.ModuleKind.CommonJS,
    esModuleInterop: true,
  },
});
assert.equal((compiled.diagnostics || []).length, 0, 'TS syntactic diagnostics');
let clock = 5000;
class Point {
  constructor(obj) {
    Object.assign(this, obj);
  }
}
const sourceExports = {};
const context = {
  exports: sourceExports,
  performance: { now: () => clock },
  console,
  require(name) {
    if (name === '@arcgis/core/geometry/Point.js') return { __esModule: true, default: Point };
    return {
      __esModule: true,
      default: {},
      ...(name === 'three' ? { MathUtils: { degToRad: (v) => (v * Math.PI) / 180 } } : {}),
    };
  },
};
vm.runInNewContext(compiled.outputText, context, { filename: 'fire-render-node.js' });
const FireRenderNode = sourceExports.FireRenderNode;
assert.equal(typeof FireRenderNode, 'function');
const blender = {
  id: 'qtSC_buildings_blender_metadata',
  title: 'QTSC Buildings Blender Metadata',
  type: 'feature',
  visible: true,
};
const road = { id: 'roads', title: 'Roads', type: 'scene', visible: true };
const layers = [blender, road];
let camera = { position: { longitude: 106.628, latitude: 10.851, z: 100 }, heading: 10, tilt: 65 };
let occlude = true;
let nextHitDelay = null;
const view = {
  width: 1200,
  height: 800,
  map: { layers: { toArray: () => layers } },
  get camera() {
    return camera;
  },
  toScreen(p) {
    return { x: 360 + (p.z || 0) * 0.2, y: 280 };
  },
  hitTest(pt, opts) {
    assert.deepEqual(Array.from(opts.include), [blender]);
    if (nextHitDelay) return new Promise((r) => nextHitDelay.push(r));
    return Promise.resolve({
      results: occlude ? [{ type: 'graphic', distance: 10, mapPoint: { z: 28 } }] : [],
    });
  },
};
const fire = Object.create(FireRenderNode.prototype);
Object.assign(fire, {
  view,
  placement: {
    longitude: 106.6274,
    latitude: 10.8542,
    widthMeters: 70,
    heightMeters: 70,
    depthMeters: 70,
    roofHeightAboveGroundMeters: 31.5,
    roofOffsetMeters: 0,
    headingDegrees: 35,
  },
  absoluteZ: 34,
  strength: { scale: { x: 0.3, y: 0.3 } },
  activeMode: 'native',
  hiddenByBuilding: false,
  occlusionEpoch: 0,
  occlusionCandidate: null,
  occlusionPending: false,
  nextOcclusionAt: 0,
  nextOcclusionAllowedAt: 0,
  warnedHitTest: false,
  disposed: false,
  node: { requestRender: () => {} },
});
const tick = async (ms) => {
  clock += ms;
  fire.updateRenderingMode(true);
  await new Promise((r) => setImmediate(r));
};
(async () => {
  fire.updateRenderingMode(true);
  assert.equal(fire.activeMode, 'isolated', 'Blender should switch to isolated');
  assert.equal(fire.hiddenByBuilding, false, 'initial visibility should not be suppressed');
  await new Promise((r) => setImmediate(r));
  assert.equal(fire.hiddenByBuilding, false, 'one hit must not hide');
  await tick(400);
  assert.equal(fire.hiddenByBuilding, true, 'two consistent building hits should hide');
  occlude = false;
  await tick(400);
  assert.equal(fire.hiddenByBuilding, true, 'one unblocked sample must not blink fire');
  await tick(400);
  assert.equal(fire.hiddenByBuilding, false, 'two unblocked samples restore visible fire');
  // A ground-only hit is not a facade and must not hide the fire.
  occlude = true;
  view.hitTest = () =>
    Promise.resolve({ results: [{ type: 'graphic', distance: 10, mapPoint: { z: 0 } }] });
  await tick(400);
  await tick(400);
  assert.equal(fire.hiddenByBuilding, false, 'ground-like hit must be ignored');
  // Mode switch should not retain a stale hidden value or remove the GLB.
  blender.visible = false;
  fire.hiddenByBuilding = true;
  fire.updateRenderingMode(true);
  assert.equal(fire.activeMode, 'native');
  assert.equal(fire.hiddenByBuilding, false);
  blender.visible = true;
  fire.updateRenderingMode(true);
  assert.equal(fire.activeMode, 'isolated');
  assert.equal(fire.hiddenByBuilding, false);
  // A depth-less FBO never silently discards the GLB.
  blender.visible = false;
  fire.updateRenderingMode(false);
  assert.equal(fire.activeMode, 'isolated', 'missing depth should use visible fallback');
  fire.updateRenderingMode(true);
  assert.equal(fire.activeMode, 'native', 'native depth can recover');
  blender.visible = true;
  fire.updateRenderingMode(true);
  // Editor relocation invalidates occlusion history.
  fire.size = { x: 1, y: 1, z: 1 };
  fire.bounds = { min: { y: 0 } };
  fire.centre = { x: 0, z: 0 };
  fire.fit = { scale: { set: () => {} }, position: { set: () => {} } };
  fire.heading = { rotation: { y: 0 } };
  fire.hiddenByBuilding = true;
  const oldEpoch = fire.occlusionEpoch;
  fire.setPlacement({ ...fire.placement, longitude: 106.629 }, 35);
  assert.equal(fire.hiddenByBuilding, false);
  assert.equal(fire.occlusionEpoch, oldEpoch + 1);
  console.log(
    'PASS: Blender mode, stable conceal/reveal, ground filtering, layer toggle, Editor invalidate',
  );
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
