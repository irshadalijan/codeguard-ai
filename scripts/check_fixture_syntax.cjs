/* Parse fixture excerpts with TypeScript. Do not resolve imports or execute code. */
const fs = require("node:fs");
const path = require("node:path");

const [dataset, compilerPath] = process.argv.slice(2);
if (!dataset || !compilerPath) {
  console.error("Usage: node scripts/check_fixture_syntax.cjs DATASET TYPESCRIPT_MODULE_PATH");
  process.exit(2);
}

const ts = require(path.resolve(compilerPath));
const rows = fs.readFileSync(dataset, "utf8").trimEnd().split("\n").map(JSON.parse);
let snippets = 0;
const failures = [];
for (const row of rows) {
  for (const snippet of row.snippets) {
    const source = ts.createSourceFile(snippet.path, snippet.code, ts.ScriptTarget.ES2022, true);
    snippets++;
    for (const diagnostic of source.parseDiagnostics) {
      failures.push({
        id: row.id,
        file: snippet.path,
        message: ts.flattenDiagnosticMessageText(diagnostic.messageText, "\n"),
      });
    }
  }
}

console.log(JSON.stringify({ typescript: ts.version, records: rows.length, snippets, failures }));
process.exitCode = failures.length ? 1 : 0;
