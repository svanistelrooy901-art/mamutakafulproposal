// Minus signs in number fields: num() treats a leading minus as 0, and the form warns about any minus.
// Expected values worked out by hand from the formulas in src/app.js and src/tools.js.
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { load } = require('./load.js');

// Idaman checks read DATA.hospitals, hospChosen and MAX_HOSP from app.js; stub them here.
const state = {
  S: { lang: 'bm', f: {}, a: { name: 'Mamu', title: '', phone: '' } },
  DATA: { hospitals: { penang: [] } }, hospChosen: () => [], MAX_HOSP: 11,
};
const { api, ctx } = load(state);
const { num, hasMinus, renderFactFind, ffCalc, ffBlank, cmpBlank, toolsWarnings, toolsSample, warnings } = api;
const form = over => Object.assign(ffBlank(), over);
const minusLines = w => [...w].filter(x => x.includes('ada tanda minus'));

test('num: a minus before the first digit gives 0', () => {
  for (const v of ['-500', '- 500', 'RM-500', '−500', '-0', '-.5', '-']) assert.equal(num(v), 0, JSON.stringify(v));
});

test('num: unchanged for other input', () => {
  assert.equal(num('5-00'), 500);           // minus after a digit is still stripped (but warned)
  assert.equal(num('500-'), 500);
  assert.equal(num('RM1,200'), 1200);
  assert.equal(num(' 500 '), 500);
  assert.equal(num('1.2.3'), 1.2);
  assert.equal(num(null), 0);
  assert.equal(num(''), 0);
  assert.equal(num('abc'), 0);
  assert.equal(num(6000), 6000);
});

test('hasMinus', () => {
  for (const v of ['-500', '5-00', '−500']) assert.equal(hasMinus(v), true, v);
  for (const v of ['500', '', null]) assert.equal(hasMinus(v), false, String(v));
});

// En dash, em dash, fullwidth minus, hyphen, non-breaking hyphen, small hyphen-minus (phone keyboards and copy-paste).
const DASHES = ['\u2013', '\u2014', '\uFF0D', '\u2010', '\u2011', '\uFE63'];

test('num + hasMinus: dash look-alikes count as a minus', () => {
  for (const d of DASHES) {
    for (const v of [d + '500', 'RM' + d + '500']) {
      assert.equal(num(v), 0, JSON.stringify(v));
      assert.equal(hasMinus(v), true, JSON.stringify(v));
    }
    assert.equal(num('5' + d + '00'), 500, JSON.stringify(d));
    assert.equal(hasMinus('5' + d + '00'), true, JSON.stringify(d));
  }
  for (const v of ['–500', '—500', '－500', 'RM–500']) assert.equal(num(v), 0, v);
});

test('toolsWarnings ff: en dash in income is flagged', () => {
  ctx.S.prod = 'ff'; ctx.S.f = form({ name: 'Khairil', incomeM: '–6000' });
  assert.deepEqual(minusLines(toolsWarnings()), ['Pendapatan bulanan: ada tanda minus, dikira 0. Semak.']);
});

// The age on the Analisis Keperluan card must match what the warning says it was counted as.
const ageBig = over => { ctx.S.prod = 'ff'; ctx.S.f = form(Object.assign({ name: 'Khairil', incomeM: '6000' }, over));
  return renderFactFind().match(/<div class="big">([^<]*)<small>/)[1]; };

test('renderFactFind: age card prints num() for a minus, raw value otherwise', () => {
  assert.equal(ageBig({ age: '-35' }), '0');
  assert.ok(!renderFactFind().includes('-35'));
  assert.equal(ageBig({ age: '–35' }), '0');
  assert.equal(ageBig({ age: '3-5' }), '35');
  assert.equal(ageBig({ age: '35' }), '35');
  assert.equal(ageBig({ age: '' }), '—');
});

test('ffCalc: negative debt and existing cover count as 0', () => {
  const c = ffCalc(form({ incomeM: '6000', debts: [{ type: 'house', amt: '-50000' }, { type: 'car', amt: '20000' }], exLife: '-100000' }));
  assert.equal(c.debts.length, 1);
  assert.equal(c.debtTotal, 20000);
  assert.equal(c.hibahNeed, 720000);        // 72k x 10
  assert.equal(c.deathNeed, 740000);        // 720k + 20k
  assert.equal(c.deathHave, 0);
  assert.equal(c.deathGap, 740000);
});

test('ffCalc: negative expenses fall back to income, negative kids is 0', () => {
  const c = ffCalc(form({ incomeM: '6000', expensesM: '-4500', kids: '-2', youngest: '3' }));
  assert.equal(c.exp, 6000);
  assert.equal(c.emNeed, 36000);
  assert.equal(c.kids, 0);
  assert.equal(c.indepYrs, null);
});

test('toolsWarnings ff: minus in income is flagged', () => {
  ctx.S.prod = 'ff'; ctx.S.f = form({ name: 'Khairil', incomeM: '-6000' });
  const m = minusLines(toolsWarnings());
  assert.equal(m.length, 1);
  assert.ok(m[0].startsWith('Pendapatan bulanan:'), m[0]);
  assert.ok(m[0].includes('dikira 0'), m[0]);
});

test('toolsWarnings ff: labels for rows and conditional fields', () => {
  ctx.S.prod = 'ff';
  ctx.S.f = form({ name: 'A', incomeM: '5000', debts: [{ type: 'house', amt: '1' }, { type: 'car', amt: '-2' }],
    exMed: 'none', exMedLimit: '-1', hibahX: '10', hibahC: '-5' });
  assert.deepEqual(minusLines(toolsWarnings()), ['Hutang 2: ada tanda minus, dikira 0. Semak.']);
  ctx.S.f.exMed = 'have'; ctx.S.f.hibahX = 'c';
  assert.equal(minusLines(toolsWarnings()).length, 3);
});

test('toolsWarnings ff: sample data has no minus lines', () => {
  ctx.S.prod = 'ff'; toolsSample();
  assert.deepEqual(minusLines(toolsWarnings()), []);
});

test('toolsWarnings cmp: minus after a digit is flagged with the value used', () => {
  ctx.S.prod = 'cmp'; ctx.S.f = form({ incomeM: '5000' });
  ctx.S.c = cmpBlank();
  Object.assign(ctx.S.c.plans[0], { name: 'P1', monthly: '5-00' });
  const m = minusLines(toolsWarnings());
  assert.equal(m.length, 1);
  assert.ok(m[0].startsWith('Pelan 1: caruman bulanan:'), m[0]);
  assert.ok(m[0].includes('dikira 500'), m[0]);
});

test('toolsWarnings cmp: hidden third plan is not checked', () => {
  ctx.S.prod = 'cmp'; ctx.S.f = form({ incomeM: '5000' }); ctx.S.c = cmpBlank(); ctx.S.c.n = '2';
  ctx.S.c.plans[2].monthly = '-100';
  assert.deepEqual(minusLines(toolsWarnings()), []);
});

const idaman = persons => ({ family: '', persons, sum: '100000', term: '70', plan: '200', ded: 'none', state: 'penang', area: 'all', ptype: 'all', hosp: null });

test('warnings idaman: minus in a person contribution is flagged by name', () => {
  ctx.S.prod = 'idaman';
  ctx.S.i = idaman([{ name: 'Khairil', rel: 'self', m: '-166' }, { name: '', rel: 'spouse', m: '-50' }]);
  const m = minusLines(warnings());
  assert.deepEqual(m, ['Caruman Khairil: ada tanda minus, dikira 0. Semak.', 'Caruman orang 2: ada tanda minus, dikira 0. Semak.']);
});

test('warnings idaman: clean data has no minus lines', () => {
  ctx.S.prod = 'idaman';
  ctx.S.i = idaman([{ name: 'Khairil', rel: 'self', m: '166' }]);
  assert.deepEqual(minusLines(warnings()), []);
});

const rezeki = over => Object.assign({ name: 'Aisyah', age: '30', use: 'retire', child: '', childAge: '', plan: '5Pay20', basic: '12000', saver: '', saverYears: '', adhoc: '',
  have: {}, deathMode: 'blank', death: [{ y: 2, v: '' }, { y: 5, v: '' }] }, over);

test('warnings rezeki: minus in basic contribution is flagged', () => {
  ctx.S.prod = 'rezeki'; ctx.S.r = rezeki({ basic: '-12000' });
  const w = [...warnings()];
  assert.deepEqual(minusLines(w), ['Caruman asas / tahun: ada tanda minus, dikira 0. Semak.']);
  assert.ok(w.includes('Caruman asas kosong.'));
});

test('warnings rezeki: child age and PI values only checked when used', () => {
  ctx.S.prod = 'rezeki'; ctx.S.r = rezeki({ childAge: '-3', death: [{ y: 2, v: '-1000' }] });
  assert.deepEqual(minusLines(warnings()), []);
  ctx.S.r = rezeki({ use: 'edu', childAge: '-3', deathMode: 'values', death: [{ y: 2, v: '-1000' }] });
  assert.equal(minusLines(warnings()).length, 2);
  ctx.S.r = rezeki({});
  assert.deepEqual(minusLines(warnings()), []);
});
