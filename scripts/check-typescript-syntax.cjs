/** Fast syntax validation: `npm run check:syntax`. */
const ts = require('typescript');
const fs = require('node:fs');
const path = require('node:path');
function walk(dir) {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const file = path.join(dir, entry.name);
    return entry.isDirectory() ? walk(file) : file.endsWith('.ts') ? [file] : [];
  });
}
const files = process.argv.slice(2);
const targets = files.length ? files : walk(path.resolve(__dirname, '../src'));
let errors = 0;
for (const file of targets) {
  const parsed = ts.createSourceFile(
    file,
    fs.readFileSync(file, 'utf8'),
    ts.ScriptTarget.Latest,
    true,
  );
  for (const diagnostic of parsed.parseDiagnostics) {
    const position = parsed.getLineAndCharacterOfPosition(diagnostic.start);
    console.error(
      `${file}:${position.line + 1}: ${ts.flattenDiagnosticMessageText(diagnostic.messageText, ' ')}`,
    );
    errors++;
  }
}
console.log(`TypeScript syntax: ${targets.length} files, ${errors} error(s).`);
process.exitCode = errors ? 1 : 0;
