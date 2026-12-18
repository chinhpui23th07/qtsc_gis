/** Compile just the real Angular panel and its ArcGIS dependencies for local acceptance. */
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');

const root = path.resolve(__dirname, '../..');
const modules = path.dirname(path.dirname(path.dirname(require.resolve('typescript'))));
const ai = path.join(root, 'geospatial-ai');

async function build(dir) {
  const src = path.join(root, 'src');
  const panel = path.join(dir, 'panel');
  const www = path.join(dir, 'www');
  fs.mkdirSync(www, {recursive: true});
  if (!fs.existsSync(path.join(dir, 'node_modules'))) fs.symlinkSync(modules, path.join(dir, 'node_modules'), 'dir');
  fs.cpSync(path.join(src, 'app/features/spatial-insights'), panel, {recursive: true});
  const sass = require('sass');
  for (const file of fs.readdirSync(panel).filter(s => s.endsWith('.scss'))) {
    const name = path.join(panel, file);
    fs.writeFileSync(name, sass.compile(name).css);
  }
  fs.writeFileSync(path.join(www, 'styles.css'), sass.compile(path.join(src, 'styles.scss')).css);
  fs.copyFileSync(path.join(__dirname, 'host.ts'), path.join(dir, 'host.ts'));
  // Replace only the Portal provider. SceneView, graphics and interaction code are real.
  fs.writeFileSync(path.join(dir, 'provider.ts'),
    "import type SceneView from '@arcgis/core/views/SceneView.js'; export abstract class ArcgisMapService {abstract getView(): SceneView | null;}\n");
  const service = '@core/arcgis/services/arcgis-map.service';
  const ts = {compilerOptions: {
    target: 'ES2022', module: 'preserve', strict: true, experimentalDecorators: true,
    skipLibCheck: true, outDir: 'compiled', baseUrl: '.', paths: {[service]: ['./provider.ts']},
  }, angularCompilerOptions: {strictTemplates: true}, files: ['host.ts']};
  fs.writeFileSync(path.join(dir, 'tsconfig.json'), JSON.stringify(ts));
  execFileSync(process.execPath, ['--max-old-space-size=448',
    'node_modules/@angular/compiler-cli/bundles/src/bin/ngc.js', '-p', 'tsconfig.json'],
    {cwd: dir, stdio: 'inherit'});
  process.env.GOMAXPROCS = '2';
  await require('esbuild').build({
    absWorkingDir: dir, entryPoints: ['compiled/host.js'], bundle: true, splitting: true,
    target: 'es2022', format: 'esm', outdir: www, alias: {[service]: './compiled/provider.js'},
    define: {ngDevMode: 'false'}, logLevel: 'warning', legalComments: 'none',
  });
  await shell(dir);
  console.log('Panel compiled.');
}

async function shell(dir) {
  const www = path.join(dir, 'www');
  // Angular's installed packages have partial declarations, normally linked by the full CLI build.
  await require('esbuild').build({entryPoints: [require.resolve('@angular/compiler')], bundle: true,
    format: 'esm', outfile: path.join(www,'compiler.js'), target: 'es2022'});
  const fonts = [400,500,600,700,800].map(w => '<link rel="stylesheet" href="/fonts/'+w+'.css">').join('');
  fs.writeFileSync(path.join(www, 'index.html'), '<!doctype html><html lang="en"><meta charset="utf-8">' +
    fonts + '<link rel="stylesheet" href="/styles.css"><link rel="stylesheet" href="/assets/esri/themes/light/main.css">' +
    '<style>#map{position:absolute;inset:0}</style><body><div id="map"></div><test-host></test-host>' +
    '<script type="module" src="/compiler.js"></script><script type="module" src="/host.js"></script></body></html>');
}
module.exports = {build, shell, ai, modules};
