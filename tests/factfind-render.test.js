// Pins down the medical cost projection and budget chips in the Analisis Keperluan page (renderFactFind).
// Expected labels are worked out by hand: bill x 1.12^years, shown in RMk format.
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { load } = require('./load.js');

const { api, ctx } = load();
const { ffBlank, gaugeSVG, renderFactFind } = api;

const render = over => { ctx.S.lang = 'en'; ctx.S.f = Object.assign(ffBlank(), over); return renderFactFind(); };
const projLabels = html => [...html.matchAll(/<div class="c"><span>([^<]*)<\/span>/g)].map(m => m[1]);

test('projection: empty bill uses the RM30,000 default', () => {
  // 30000 x 1.12^{0,5,10,15,20} = 30000, 52870, 93174, 164207, 289389
  assert.deepEqual(projLabels(render({ bill: '' })), ['RM30k', 'RM52.9k', 'RM93.2k', 'RM164k', 'RM289k']);
});

test('projection: bill "0" also uses the default', () => {
  assert.deepEqual(projLabels(render({ bill: '0' })), ['RM30k', 'RM52.9k', 'RM93.2k', 'RM164k', 'RM289k']);
});

test('projection: RM50,000 bill', () => {
  // 50000, 88117, 155292, 273678, 482315
  assert.deepEqual(projLabels(render({ bill: '50000' })), ['RM50k', 'RM88.1k', 'RM155k', 'RM274k', 'RM482k']);
});

test('projection is labelled with the 12% assumption', () => {
  assert.ok(render({}).includes('rise 12% a year'));
});

test('budget chips and gauge for a realistic client', () => {
  const html = render({
    incomeM: '5000', expensesM: '3500', hibahX: '10', ciX: '5', budgetP: '10',
    debts: [{ type: 'house', amt: '300000' }, { type: 'car', amt: '50000' }],
    dreams: [{ type: 'edu', name: '', amt: '150000', yrs: '15' }, { type: 'haji', name: '', amt: '50000', yrs: '10' }],
    exLife: '200000', exCI: '50000', savings: '10000', kids: '2', youngest: '4',
  });
  assert.ok(html.includes('<div class="p">20%</div><b>RM1,000</b>'));
  assert.ok(html.includes('<div class="p">10%</div><b>RM500</b>'));
  assert.ok(html.includes(gaugeSVG(18)));    // covered = 18%
  assert.ok(gaugeSVG(18).includes('>18%<'));
});

test('blank form renders without throwing', () => {
  ctx.S.f = ffBlank();
  assert.doesNotThrow(() => renderFactFind());
});
