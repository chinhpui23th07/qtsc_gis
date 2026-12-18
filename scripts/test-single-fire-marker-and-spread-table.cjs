const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const read = (relative) => fs.readFileSync(path.join(root, relative), 'utf8');
const overlay = read(
  'src/app/features/scenarios/flood/services/animated-fire-smoke-overlay.service.ts',
);
const scenario = read('src/app/features/scenarios/flood/services/flood-scenario.service.ts');
const incidentStore = read('src/app/features/dashboard/services/scenario-alert.service.ts');
const detailsTemplate = read(
  'src/app/features/dashboard/building-details/building-details.component.html',
);

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

assert(
  overlay.includes('options: { showMarker?: boolean } = {}'),
  'Animated fire start must support marker suppression.',
);
assert(
  overlay.includes('if (options.showMarker !== false)'),
  'Only overlays that opt in should create a map marker.',
);
assert(
  (scenario.match(/showMarker: false/g) ?? []).length >= 2,
  'Both secondary-fire preview and scenario must suppress the duplicate marker.',
);
assert(
  incidentStore.includes('fireLocations?: ScenarioFireLocation[]'),
  'Incident store must retain fire spread points.',
);
assert(
  detailsTemplate.includes('Fire spread · Affected building details') &&
    detailsTemplate.includes('@for (point of fireLocations(); track point.id)'),
  'The single building details modal must render the live fire-spread table.',
);

console.log('PASS only the primary fire owns the B084 Details marker');
console.log('PASS secondary flame points update the existing B084 incident table');
