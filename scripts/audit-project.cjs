/**
 * Static project audit for Angular source imports, templates, Sass partials and dead modules.
 * Run `npm run audit`; also works without network access after npm ci.
 * Dynamic runtime URLs and external ArcGIS resources require manual browser QA.
 */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
const root = path.resolve(__dirname, '..');
const appRoot = path.join(root, 'src/app');
const sourceRoot = path.join(root, 'src');
const failures = [];
function allFiles(dir) {
  if (!fs.existsSync(dir)) return [];
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const file = path.join(dir, entry.name);
    return entry.isDirectory() ? allFiles(file) : [file];
  });
}
const modules = allFiles(sourceRoot).filter((f) => f.endsWith('.ts'));
const moduleSet = new Set(modules.map((f) => path.normalize(f)));
const graph = new Map();
function fileForImport(from, specifier) {
  let base;
  if (specifier.startsWith('@core/')) base = path.join(appRoot, 'core', specifier.slice(6));
  else if (specifier.startsWith('@features/'))
    base = path.join(appRoot, 'features', specifier.slice(10));
  else if (specifier.startsWith('@app/')) base = path.join(appRoot, specifier.slice(5));
  else if (specifier.startsWith('.')) base = path.resolve(path.dirname(from), specifier);
  else return null;
  const candidates = [
    base,
    base + '.ts',
    base + '.tsx',
    path.join(base, 'index.ts'),
    base.replace(/\.js$/, '.ts'),
    base.replace(/\.mjs$/, '.ts'),
  ];
  return candidates.find((candidate) => moduleSet.has(path.normalize(candidate))) || base;
}
for (const file of modules) {
  const source = fs.readFileSync(file, 'utf8');
  const ast = ts.createSourceFile(file, source, ts.ScriptTarget.Latest, true);
  for (const diagnostic of ast.parseDiagnostics) {
    failures.push(
      `${path.relative(root, file)}: ${ts.flattenDiagnosticMessageText(diagnostic.messageText, ' ')}`,
    );
  }
  const refs = [];
  function visit(node) {
    if (
      (ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) &&
      node.moduleSpecifier &&
      ts.isStringLiteral(node.moduleSpecifier)
    )
      refs.push(node.moduleSpecifier.text);
    if (
      ts.isCallExpression(node) &&
      node.expression.kind === ts.SyntaxKind.ImportKeyword &&
      node.arguments.length === 1 &&
      ts.isStringLiteral(node.arguments[0])
    )
      refs.push(node.arguments[0].text);
    ts.forEachChild(node, visit);
  }
  visit(ast);
  const edges = new Set();
  for (const name of refs) {
    const resolved = fileForImport(file, name);
    if (!resolved) continue;
    if (!moduleSet.has(path.normalize(resolved))) {
      failures.push(`${path.relative(root, file)}: unresolved import "${name}"`);
    } else {
      edges.add(path.normalize(resolved));
    }
  }
  graph.set(path.normalize(file), [...edges]);
  for (const match of source.matchAll(/\b(?:templateUrl|styleUrl)\s*:\s*['"]([^'"]+)['"]/g)) {
    if (!fs.existsSync(path.resolve(path.dirname(file), match[1]))) {
      failures.push(`${path.relative(root, file)}: missing Angular resource "${match[1]}"`);
    }
  }
  for (const match of source.matchAll(/\bstyleUrls\s*:\s*\[([^\]]*)\]/g)) {
    for (const url of match[1].matchAll(/['"]([^'"]+)['"]/g)) {
      if (!fs.existsSync(path.resolve(path.dirname(file), url[1]))) {
        failures.push(`${path.relative(root, file)}: missing Angular stylesheet "${url[1]}"`);
      }
    }
  }
}
for (const file of allFiles(sourceRoot).filter((name) => name.endsWith('.scss'))) {
  const source = fs.readFileSync(file, 'utf8');
  for (const match of source.matchAll(/@(?:use|forward)\s+['"]([^'"]+)['"]/g)) {
    if (!match[1].startsWith('.')) continue;
    const base = path.resolve(path.dirname(file), match[1]);
    const partial = path.join(path.dirname(base), '_' + path.basename(base) + '.scss');
    if (![base + '.scss', partial, base].some(fs.existsSync)) {
      failures.push(`${path.relative(root, file)}: missing Sass reference "${match[1]}"`);
    }
  }
}
function reachableFrom(entries) {
  const visited = new Set();
  const queue = entries.map((f) => path.join(root, f)).filter(fs.existsSync);
  while (queue.length) {
    const item = path.normalize(queue.shift());
    if (visited.has(item)) continue;
    visited.add(item);
    queue.push(...(graph.get(item) || []));
  }
  return visited;
}
const appGraph = reachableFrom(['src/main.ts', 'src/main.server.ts', 'src/server.ts']);
const testEntries = modules.filter((name) => name.endsWith('.spec.ts'));
const testGraph = reachableFrom(testEntries.map((name) => path.relative(root, name)));
const deadModules = modules.filter(
  (name) => !appGraph.has(path.normalize(name)) && !testGraph.has(path.normalize(name)),
);
if (deadModules.length) {
  failures.push(
    `Unreachable modules (review before deletion):\n${deadModules.map((f) => '  - ' + path.relative(root, f)).join('\n')}`,
  );
}
const assets = allFiles(path.join(root, 'public')).filter((f) => /\.(glb|geojson)$/i.test(f));
const sourceText = allFiles(sourceRoot)
  .filter((f) => /\.(ts|html)$/i.test(f))
  .map((f) => fs.readFileSync(f, 'utf8'))
  .join('\n');
const unreferencedAssets = assets.filter((f) => !sourceText.includes(path.basename(f)));
console.log(
  `Modules: ${modules.length}; application reachability: ${appGraph.size}; test-only: ${testGraph.size - [...testGraph].filter((f) => appGraph.has(f)).length}`,
);
console.log(
  `3D/route assets: ${assets.length}; not explicitly referenced in source: ${unreferencedAssets.length}`,
);
if (unreferencedAssets.length) {
  console.log('Unused or reserved assets (kept until manually confirmed):');
  for (const file of unreferencedAssets) console.log('  ' + path.relative(root, file));
}
if (failures.length) {
  console.error(`Audit failed (${failures.length} issue(s)):\n${failures.join('\n')}`);
  process.exitCode = 1;
} else {
  console.log('Static project audit passed.');
}
