// Test loader: runs the real calculation code from src/ inside a sandbox, no browser needed.
// Reads src/ only. Never touches dist/.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const SRC = path.join(__dirname, '..', 'src');
const START = '/* ---------------- helpers ---------------- */';
const END = 'function footer1';

// Text of src/app.js from `start` up to (not including) the next `end` after it.
function grab(app, start, end) {
  const a = app.indexOf(start);
  if (a < 0) throw new Error(`tests/load.js: marker not found in src/app.js: "${start}"`);
  const b = app.indexOf(end, a + start.length);
  if (b < 0) throw new Error(`tests/load.js: end marker "${end.trim()}" not found after "${start}" in src/app.js`);
  return app.slice(a, b);
}

function load(state) {
  const app = fs.readFileSync(path.join(SRC, 'app.js'), 'utf8');
  const tools = fs.readFileSync(path.join(SRC, 'tools.js'), 'utf8');
  const a = app.indexOf(START);
  if (a < 0) throw new Error(`tests/load.js: marker not found in src/app.js: "${START}"`);
  const b = app.indexOf(END, a);
  if (b < 0) throw new Error(`tests/load.js: marker not found in src/app.js after helpers: "${END}"`);
  const helpers = app.slice(a, b);
  // Also pull the A-Enrich Rezeki plan table and the form-check functions out of src/app.js,
  // so warnings() can be tested. Idaman checks also read DATA, hospChosen and MAX_HOSP: tests give stubs in state.
  const extra = [
    grab(app, 'const PLANS = {', 'const SCEN'),
    grab(app, 'function rezekiInputs()', '\nfunction '),
    grab(app, 'function warnings()', '\nfunction '),
  ].join('\n');
  const code = "'use strict';\n" + helpers + '\n' + extra + '\n' + tools +
    '\n;({ num, hasMinus, pickVal, ffCalc, ffBlank, cmpBlank, FACTS, gaugeSVG, renderFactFind, toolsWarnings, toolsSample, warnings })';
  const ctx = vm.createContext(state || { S: { lang: 'en', f: {}, a: { name: 'Mamu', title: '', phone: '' } } });
  const api = vm.runInContext(code, ctx, { filename: 'src(helpers+tools).js' });
  return { api, ctx };
}

module.exports = { load };
