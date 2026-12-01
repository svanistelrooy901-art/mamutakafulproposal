// Tester-added: covers gaps found by mutation checks on the builder's tests.
// CI over-cover capping, youngest-age rounding, and labels on the Analisis Keperluan pages.
// Expected values worked out by hand from the formulas in src/tools.js.
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { load } = require('./load.js');

const { api, ctx } = load();
const { ffBlank, ffCalc, gaugeSVG, renderFactFind } = api;
const form = over => Object.assign(ffBlank(), over);
const render = (over, lang = 'en') => { ctx.S.lang = lang; ctx.S.f = form(over); return renderFactFind(); };
const has = (html, s) => assert.ok(html.includes(s), `expected HTML to contain: ${s}`);
const count = (html, s) => html.split(s).length - 1;

const A = {
  incomeM: '5000', expensesM: '3500', hibahX: '10', ciX: '5', budgetP: '10',
  debts: [{ type: 'house', amt: '300000' }, { type: 'car', amt: '50000' }],
  dreams: [{ type: 'edu', name: '', amt: '150000', yrs: '15' }, { type: 'haji', name: '', amt: '50000', yrs: '10' }],
  exLife: '200000', exCI: '50000', savings: '10000', kids: '2', youngest: '4',
};

test('ffCalc: critical illness cover above need is capped (gap 0, covered uses need)', () => {
  const c = ffCalc(form({ incomeM: '3000', expensesM: '2000', hibahX: '5', ciX: '3', debts: [], dreams: [],
    exLife: '0', exCI: '200000', savings: '0' }));
  assert.equal(c.ciNeed, 108000);           // 36k x 3
  assert.equal(c.ciGap, 0);
  assert.equal(c.covered, 36);              // 108k / (180k + 108k + 12k)
});

test('ffCalc: youngest age is rounded to nearest year', () => {
  const c = ffCalc(form({ kids: '1', youngest: '4.6' }));
  assert.equal(c.youngest, 5);
  assert.equal(c.indepYrs, 18);
});

test('render A: gap results, total gap and emergency months', () => {
  const html = render(A);
  has(html, '<div class="gres bad"><span>Protection gap</span><b>RM900,000</b></div>');
  has(html, '<div class="gres bad"><span>Protection gap</span><b>RM250,000</b></div>');
  has(html, '<div class="gres bad"><span>Protection gap</span><b>RM11,000</b></div>');
  has(html, 'Total gap: RM1,161,000');      // 900k + 250k + 11k
  has(html, 'Current savings last about <b>2.9 months</b>');   // 10000 / 3500
  has(html, '6 months of expenses (RM3,500/mth)');
});

test('render A: dependants note', () => {
  has(render(A), 'Youngest child is 4: needs support for about <b>19 more years</b> (to age 23).');
  has(render(A, 'bm'), 'Anak bongsu berumur 4: perlukan sokongan kira-kira <b>19 tahun</b> lagi (hingga umur 23).');
});

test('render A: dream monthly savings, debt ratio and cash flow', () => {
  const html = render(A);
  has(html, '≈ RM833/mth');                 // 150000 / 180, rounded
  has(html, '≈ RM417/mth');                 // 50000 / 120
  has(html, '≈ RM1,250/mth to save');
  has(html, '5.8× annual income');          // 350k / 60k
  // 5000 - 3500 - 500 budget - 1250 dreams = -250
  has(html, 'Short by<b>RM250</b>');
  has(html, 'Commitments + dreams exceed income.');
});

test('render A: hibah and CI option chips', () => {
  const html = render(A);
  has(html, '<div class="">5×<b>RM300k</b></div><div class="on">10×<b>RM600k</b></div><div class="">15×<b>RM900k</b></div>');
  has(html, '<div class="">3×<b>RM180k</b></div><div class="on">5×<b>RM300k</b></div>');
});

test('render: custom hibah and budget chips', () => {
  const html = render({ incomeM: '4000', hibahX: 'c', hibahC: '20', budgetP: 'c', budgetC: '15' });
  has(html, '<div class="on">20×<b>RM960k</b></div>');
  has(html, '<div class="chip on"><div class="p">15%</div><b>RM600</b>');
});

test('render: spouse income adds to household', () => {
  const html = render({ incomeM: '5000', spouseIncomeM: '3000', expensesM: '3000', dreams: [] });
  has(html, 'Household<b>RM96k</b>');       // 8000 x 12
  has(html, 'Household cash flow / month · RM8,000');
  has(html, 'Left over<b>RM4,500</b>');     // 8000 - 3000 - 500
});

test('render: covered needs say so, blank need asks for income', () => {
  const ok = render({ incomeM: '3000', expensesM: '2000', hibahX: '5', ciX: '3', debts: [], dreams: [],
    exLife: '500000', exCI: '0', savings: '50000' });
  assert.equal(count(ok, 'Need is covered'), 2);   // death + emergency
  has(ok, '<div class="gres bad"><span>Protection gap</span><b>RM108,000</b></div>');
  const blank = render({});
  assert.equal(count(blank, 'Enter income to calculate'), 3);
  has(blank, 'No major gap found');
});

test('gaugeSVG: clamps to 0-100 and colours by threshold', () => {
  assert.ok(gaugeSVG(150).includes('>100%<'));
  assert.ok(gaugeSVG(-5).includes('>0%<'));
  assert.ok(gaugeSVG(80).includes('#0E8A7E'));
  assert.ok(gaugeSVG(79).includes('#C99A2E'));
  assert.ok(gaugeSVG(50).includes('#C99A2E'));
  assert.ok(gaugeSVG(49).includes('#C8102E'));
});
