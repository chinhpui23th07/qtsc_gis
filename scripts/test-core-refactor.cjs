/**
 * Offline regression smoke tests for extracted pure TypeScript modules.
 * Uses the project's TypeScript devDependency, but does not require Angular/ArcGIS or a GPU.
 */
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const ts = require('typescript');
const root = path.resolve(__dirname, '..');
const cache = new Map();
function load(file) {
  let absolute = path.resolve(file);
  if (!absolute.endsWith('.ts')) absolute += '.ts';
  if (cache.has(absolute)) return cache.get(absolute).exports;
  const source = fs.readFileSync(absolute, 'utf8');
  const transpiled = ts.transpileModule(source, {
    fileName: absolute,
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS },
    reportDiagnostics: true,
  });
  assert.equal(transpiled.diagnostics?.length ?? 0, 0, absolute + ' must transpile');
  const current = { exports: {} };
  cache.set(absolute, current);
  function localRequire(specifier) {
    if (specifier.startsWith('@core/'))
      return load(path.join(root, 'src/app/core', specifier.slice(6)));
    if (specifier.startsWith('@features/'))
      return load(path.join(root, 'src/app/features', specifier.slice(10)));
    if (specifier.startsWith('.')) return load(path.resolve(path.dirname(absolute), specifier));
    return require(specifier);
  }
  const fn = vm.runInThisContext(`(function(exports,require,module){${transpiled.outputText}\n})`, {
    filename: absolute,
  });
  fn(current.exports, localRequire, current);
  return current.exports;
}
const geometry = load(path.join(root, 'src/app/core/geo/route-geometry.util.ts'));
const a = [106.62, 10.85],
  b = [106.63, 10.85];
const metres = geometry.distanceBetweenCoordinates(a, b);
assert(metres > 1000);
assert(
  Math.abs(geometry.sampleRouteCoordinates([a, b], [0, metres], metres, metres / 2)[0] - 106.625) <
    1e-7,
);
assert(
  Math.abs(geometry.headingAtRouteDistance([a, b], [0, metres], metres, metres / 2, 1, 0.35) - 90) <
    0.01,
);
assert.equal(geometry.normalizeHeadingDegrees(-90), 270);
console.log('PASS Shared pedestrian/traffic/fire-truck route geometry');

const tourGeometry = load(
  path.join(root, 'src/app/features/camera-tour/utils/camera-tour-geometry.util.ts'),
);
const origin = { longitude: 106.62, latitude: 10.85 };
const local = tourGeometry.toLocal(106.625, 10.855, 30, origin);
assert(Math.abs(tourGeometry.toGeographic(local, origin).longitude - 106.625) < 1e-8);
const v = (x, y, z) => ({ x, y, z });
const plan = load(
  path.join(root, 'src/app/features/camera-tour/utils/camera-tour-flight-plan.util.ts'),
);
const segments = plan.createCameraTourFlightPlan({
  current: v(0, 0, 100),
  currentFocus: v(0, 0, 0),
  qtscFocus: v(20, 20, 10),
  tmaFocus: v(80, 70, 30),
  overview: v(40, 40, 220),
  overviewTilt: 60,
  points: [v(0, 0, 4), v(20, 30, 4)],
  orbitStart: v(100, 70, 80),
  orbitEnd: v(100, 70, 80),
  radius: 20,
  altitude: 80,
  approachAngle: 0,
});
assert.equal(segments.length, 6);
assert.deepEqual(segments.at(-1).sample(1).position, v(40, 40, 220));
console.log('PASS Camera geometry and deterministic flight plan');

const truck = load(
  path.join(root, 'src/app/features/scenarios/fire-truck/utils/fire-truck-route.util.ts'),
);
const route = truck.parseFireTruckRoute({
  type: 'FeatureCollection',
  features: [{ geometry: { type: 'LineString', coordinates: [a, b] } }],
});
assert(route.lengthMeters > 1000);
assert(Math.abs(truck.sampleFireTruckRoute(route, route.lengthMeters / 2)[0] - 106.625) < 1e-7);
assert(Math.abs(truck.headingForFireTruck(route, route.lengthMeters / 2) - 90) < 0.01);
console.log('PASS Fixed fire truck route parser and sampler');

const Formatter = load(
  path.join(root, 'src/app/core/arcgis/utils/feature-attribute-formatter.util.ts'),
).FeatureAttributeFormatter;
const format = new Formatter();
const layer = {
  title: 'QTSC Buildings',
  objectIdField: 'OBJECTID',
  fields: [{ name: 'Building_Name', alias: 'Building Name' }],
  popupTemplate: {
    title: '{Building_Name}',
    fieldInfos: [{ fieldName: 'Building_Name', label: 'Name' }],
  },
};
const attrs = { BUILDING_NAME: 'QTSC 1', Building_ID: 'B084' };
assert.equal(format.getFeatureTitle(attrs, 'building', layer), 'QTSC 1');
assert.equal(format.getFeatureId(attrs, layer, 'building'), 'B084');
assert.equal(format.formatValue(true), 'True');
console.log('PASS ArcGIS metadata/attribute formatter');
