const assert = require('node:assert/strict');
const ts = require('typescript');
const fs = require('node:fs');
function load(path) {
  const code = ts.transpileModule(fs.readFileSync(path, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  const mod = { exports: {} };
  new Function('exports', 'module', code)(mod.exports, mod);
  return mod.exports;
}
const { FrameScheduler } = load('src/app/core/simulation/frame-scheduler.ts');
const { AdaptiveQuality } = load('src/app/core/performance/frame-monitor.ts');
let next = 0;
const frames = new Map();
const scheduler = new FrameScheduler(
  (cb) => {
    frames.set(++next, cb);
    return next;
  },
  (id) => frames.delete(id),
);
const tick = () => {
  const batch = [...frames.values()];
  frames.clear();
  batch.forEach((cb) => cb(100));
};
const calls = [];
let second;
scheduler.schedule(() => {
  calls.push(1);
  scheduler.remove(second);
  scheduler.schedule(() => calls.push(3));
});
second = scheduler.schedule(() => calls.push(2));
assert.equal(frames.size, 1);
tick();
assert.deepEqual(calls, [1]);
assert.equal(frames.size, 1);
tick();
assert.deepEqual(calls, [1, 3]);
assert.equal(frames.size, 0);
const id = scheduler.schedule(() => assert.fail('cancelled callback'));
scheduler.remove(id);
assert.equal(frames.size, 0);
const adaptive = new AdaptiveQuality();
let q = 'balanced';
for (let i = 0; i < 2; i++) q = adaptive.sample(20, q);
assert.equal(q, 'balanced');
q = adaptive.sample(20, q);
assert.equal(q, 'low');
for (let i = 0; i < 9; i++) q = adaptive.sample(55, q);
assert.equal(q, 'low');
q = adaptive.sample(55, q);
assert.equal(q, 'balanced');
console.log(
  'PASS shared frame scheduling, cancellation, next-frame isolation, adaptive hysteresis',
);
