// Pins down today's results of num / pickVal / ffCalc (src/tools.js + helpers in src/app.js).
// Expected numbers are worked out by hand from the formulas, not copied from the code's output.
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { load } = require('./load.js');

const { api } = load();
const { num, pickVal, ffCalc, ffBlank, FACTS } = api;
// Objects made inside the sandbox have their own prototypes; turn them into plain data before deep compares.
const plain = x => JSON.parse(JSON.stringify(x));
const form = over => Object.assign(ffBlank(), over);

test('num: parses money-style input', () => {
  assert.equal(num('5000'), 5000);
  assert.equal(num('RM5,000'), 5000);
  assert.equal(num(' 5 000 '), 5000);
  assert.equal(num('3.5'), 3.5);
  assert.equal(num(0), 0);
});

test('num: empty or junk input gives 0', () => {
  assert.equal(num(''), 0);
  assert.equal(num(null), 0);
  assert.equal(num(undefined), 0);
  assert.equal(num('abc'), 0);
});

test('num: current behaviour, minus sign is stripped', () => {
  assert.equal(num('-500'), 500);
});

test('num: current behaviour, extra dots are ignored after the first number', () => {
  assert.equal(num('1.2.3'), 1.2);
});

test('pickVal: preset or custom', () => {
  assert.equal(pickVal('10', ''), 10);
  assert.equal(pickVal('15', '99'), 15);
  assert.equal(pickVal('c', '20'), 20);
  assert.equal(pickVal('c', ''), 0);
  assert.equal(pickVal('c', '3.5'), 3.5);
});

// A realistic client
const A = () => form({
  incomeM: '5000', expensesM: '3500', hibahX: '10', ciX: '5', budgetP: '10',
  debts: [{ type: 'house', amt: '300000' }, { type: 'car', amt: '50000' }],
  dreams: [{ type: 'edu', name: '', amt: '150000', yrs: '15' }, { type: 'haji', name: '', amt: '50000', yrs: '10' }],
  exLife: '200000', exCI: '50000', savings: '10000', kids: '2', youngest: '4',
});

test('ffCalc case A: realistic client', () => {
  const c = ffCalc(A());
  assert.equal(c.incM, 5000);
  assert.equal(c.annual, 60000);            // 5000 x 12
  assert.equal(c.hibahYrs, 10);
  assert.equal(c.ciYrs, 5);
  assert.equal(c.budgetP, 10);
  assert.equal(c.budgetM, 500);             // 5000 x 10%
  assert.equal(c.debtTotal, 350000);        // 300k + 50k
  assert.equal(c.eduTotal, 150000);
  assert.equal(c.dreamTotal, 200000);       // 150k + 50k
  assert.equal(c.debts.length, 2);
  assert.equal(c.dreams.length, 2);
  assert.equal(c.hibahNeed, 600000);        // 60k x 10
  assert.equal(c.deathNeed, 1100000);       // 600k + 350k + 150k
  assert.equal(c.deathHave, 200000);
  assert.equal(c.deathGap, 900000);
  assert.equal(c.ciNeed, 300000);           // 60k x 5
  assert.equal(c.ciHave, 50000);
  assert.equal(c.ciGap, 250000);
  assert.equal(c.exp, 3500);
  assert.equal(c.emNeed, 21000);            // 3500 x 6
  assert.equal(c.emHave, 10000);
  assert.equal(c.emGap, 11000);
  assert.equal(c.kids, 2);
  assert.equal(c.youngest, 4);
  assert.equal(c.indepYrs, 19);             // 23 - 4
  assert.equal(c.covered, 18);              // (200k+50k+10k) / (1.1M+300k+21k) = 18.3%
});

test('ffCalc case B: blank form', () => {
  const c = ffCalc(ffBlank());
  assert.equal(c.incM, 0);
  assert.equal(c.annual, 0);
  assert.equal(c.hibahYrs, 10);
  assert.equal(c.ciYrs, 5);
  assert.equal(c.budgetP, 10);
  assert.deepEqual(plain(c.debts), []);
  assert.deepEqual(plain(c.dreams), []);
  for (const k of ['debtTotal', 'eduTotal', 'dreamTotal', 'hibahNeed', 'deathNeed', 'deathHave', 'deathGap',
    'ciNeed', 'ciHave', 'ciGap', 'exp', 'emNeed', 'emHave', 'emGap', 'budgetM', 'kids', 'covered']) {
    assert.equal(c[k], 0, k);
  }
  assert.equal(c.youngest, null);
  assert.equal(c.indepYrs, null);
});

test('ffCalc case C: zero income still counts debts and expenses', () => {
  const c = ffCalc(form({ incomeM: '0', expensesM: '2000', savings: '3000', debts: [{ type: 'house', amt: '100000' }] }));
  assert.equal(c.hibahNeed, 0);
  assert.equal(c.deathNeed, 100000);
  assert.equal(c.deathGap, 100000);
  assert.equal(c.ciNeed, 0);
  assert.equal(c.emNeed, 12000);            // 2000 x 6
  assert.equal(c.emGap, 9000);
  assert.equal(c.budgetM, 0);
  assert.equal(c.covered, 3);               // 3000 / 112000 = 2.7%
});

test('ffCalc case D: empty expenses fall back to income', () => {
  const c = ffCalc(form({ incomeM: '5000', expensesM: '' }));
  assert.equal(c.exp, 5000);
  assert.equal(c.emNeed, 30000);
});

test('ffCalc case E: custom multipliers and budget', () => {
  const f = form({ incomeM: '4000', hibahX: 'c', hibahC: '20', ciX: 'c', ciC: '3.5', budgetP: 'c', budgetC: '15' });
  const c = ffCalc(f);
  assert.equal(c.annual, 48000);
  assert.equal(c.hibahYrs, 20);
  assert.equal(c.hibahNeed, 960000);
  assert.equal(c.ciYrs, 3.5);
  assert.equal(c.ciNeed, 168000);
  assert.equal(c.budgetM, 600);             // 4000 x 15%
  f.hibahC = '';
  const c2 = ffCalc(f);
  assert.equal(c2.hibahYrs, 0);
  assert.equal(c2.hibahNeed, 0);
});

test('ffCalc case F: existing cover above need is capped at need', () => {
  const c = ffCalc(form({ incomeM: '3000', expensesM: '2000', hibahX: '5', ciX: '3', debts: [], dreams: [],
    exLife: '500000', exCI: '0', savings: '50000' }));
  assert.equal(c.deathNeed, 180000);        // 36k x 5
  assert.equal(c.deathGap, 0);
  assert.equal(c.ciNeed, 108000);           // 36k x 3
  assert.equal(c.ciGap, 108000);
  assert.equal(c.emNeed, 12000);
  assert.equal(c.emGap, 0);
  assert.equal(c.covered, 64);              // (180k + 0 + 12k) / 300k
});

test('ffCalc case G: dependants', () => {
  const g = (kids, youngest) => ffCalc(form({ kids, youngest }));
  assert.equal(g('1', '25').indepYrs, 0);   // already past 23
  assert.equal(g('0', '5').indepYrs, null); // no kids
  assert.equal(g('2', '').indepYrs, null);  // age not given
  assert.equal(g('1', '0').indepYrs, 23);   // newborn
  assert.equal(g('1.6', '').kids, 2);       // rounded
});

test('ffCalc case H: empty, zero and junk amounts are dropped', () => {
  const c = ffCalc(form({
    debts: [{ type: 'house', amt: '0' }, { type: 'car', amt: '' }, { type: 'card', amt: 'abc' }, { type: 'personal', amt: '20000' }],
    dreams: [{ type: 'house', name: '', amt: '80000', yrs: '5' }, { type: 'edu', name: '', amt: '', yrs: '' }],
  }));
  assert.equal(c.debts.length, 1);
  assert.equal(c.debtTotal, 20000);
  assert.equal(c.dreams.length, 1);
  assert.equal(c.dreamTotal, 80000);        // non-edu dream counts here
  assert.equal(c.eduTotal, 0);              // but not in education
});

test('FACTS constants (Aon figures + app assumptions; change only on purpose)', () => {
  assert.equal(FACTS.medAssume, 0.12);
  assert.equal(FACTS.indepAge, 23);
  assert.equal(FACTS.medTrend.y26, 16.0);
  assert.equal(FACTS.medTrend.y27, 14.7);
});
