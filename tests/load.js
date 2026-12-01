// Test loader: runs the real calculation code from src/ inside a sandbox, no browser needed.
// Reads src/ only. Never touches dist/.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const SRC = path.join(__dirname, '..', 'src');
const START = '/* ---------------- helpers ---------------- */';
const END = 'function footer1';

function load(state) {
  const app = fs.readFileSync(path.join(SRC, 'app.js'), 'utf8');
  const tools = fs.readFileSync(path.join(SRC, 'tools.js'), 'utf8');
  const a = app.indexOf(START);
  if (a < 0) throw new Error(`tests/load.js: marker not found in src/app.js: "${START}"`);
  const b = app.indexOf(END, a);
  if (b < 0) throw new Error(`tests/load.js: marker not found in src/app.js after helpers: "${END}"`);
  const helpers = app.slice(a, b);
  const code = "'use strict';\n" + helpers + '\n' + tools +
    '\n;({ num, pickVal, ffCalc, ffBlank, FACTS, gaugeSVG, renderFactFind })';
  const ctx = vm.createContext(state || { S: { lang: 'en', f: {}, a: { name: 'Mamu', title: '', phone: '' } } });
  const api = vm.runInContext(code, ctx, { filename: 'src(helpers+tools).js' });
  return { api, ctx };
}

module.exports = { load };
