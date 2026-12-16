/** Local acceptance. Run Trees by default, or only B06.9 with --discover. */
const fs = require('node:fs');
const path = require('node:path');
const {build, ai} = require('./build.cjs');
const {run} = require('./session.cjs');

async function main() {
  const discover = process.argv.includes('--discover');
  const check = discover ? require('./discover.cjs') : require('./check.cjs');
  const out = fs.mkdtempSync(path.join(ai, discover ? 'data/demo/b06-browser-' : 'data/demo/b07-browser-'));
  const work = fs.mkdtempSync(path.join(out, 'build-'));
  console.log('Local screenshots:', out);
  try {
    await build(work);
    await run(work, out, check);
  } finally {
    fs.rmSync(work, {recursive: true, force: true});
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
