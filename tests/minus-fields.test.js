// Every number field gets its own minus warning, with the right label.
// One field at a time is set to '-1' on otherwise clean data; exactly one minus line must appear.
// Hidden fields (option not chosen) must not be flagged.
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { load } = require('./load.js');

const state = {
  S: { lang: 'bm', f: {}, a: { name: 'Mamu', title: '', phone: '' } },
  DATA: { hospitals: { penang: [] } }, hospChosen: () => [], MAX_HOSP: 11,
};
const { api, ctx } = load(state);
const { ffBlank, cmpBlank, toolsWarnings, warnings } = api;
const minusLines = w => [...w].filter(x => x.includes('ada tanda minus'));
const line = label => `${label}: ada tanda minus, dikira 0. Semak.`;

// ---------- Analisis Keperluan (ff) ----------
const ffClean = () => Object.assign(ffBlank(), {
  name: 'Khairil', age: '35', incomeM: '6000', spouseIncomeM: '3500', expensesM: '4500',
  dreams: [{ type: 'edu', name: '', amt: '200000', yrs: '15' }, { type: 'haji', name: '', amt: '60000', yrs: '10' }],
  debts: [{ type: 'house', amt: '380000' }, { type: 'car', amt: '65000' }],
  kids: '2', youngest: '3', parentsM: '500', exLife: '100000', exCI: '0', exMed: 'have', exMedLimit: '100000', savings: '15000',
  hibahX: 'c', hibahC: '20', ciX: 'c', ciC: '3', budgetP: 'c', budgetC: '15', bill: '30000',
});
const FF = [
  ['Umur', f => { f.age = '-1'; }],
  ['Pendapatan bulanan', f => { f.incomeM = '-1'; }],
  ['Pendapatan pasangan', f => { f.spouseIncomeM = '-1'; }],
  ['Perbelanjaan isi rumah / bulan', f => { f.expensesM = '-1'; }],
  ['Impian 1: jumlah', f => { f.dreams[0].amt = '-1'; }],
  ['Impian 2: tahun', f => { f.dreams[1].yrs = '-1'; }],
  ['Hutang 1', f => { f.debts[0].amt = '-1'; }],
  ['Hutang 2', f => { f.debts[1].amt = '-1'; }],
  ['Bilangan anak', f => { f.kids = '-1'; }],
  ['Umur anak bongsu', f => { f.youngest = '-1'; }],
  ['Sokongan ibu bapa / bulan', f => { f.parentsM = '-1'; }],
  ['Hayat / hibah sedia ada', f => { f.exLife = '-1'; }],
  ['Penyakit kritikal sedia ada', f => { f.exCI = '-1'; }],
  ['Had tahunan kad sedia ada', f => { f.exMedLimit = '-1'; }],
  ['Simpanan tunai', f => { f.savings = '-1'; }],
  ['Hibah "Lain": bilangan tahun', f => { f.hibahC = '-1'; }],
  ['CI "Lain": bilangan tahun', f => { f.ciC = '-1'; }],
  ['Bajet "Lain": peratus', f => { f.budgetP = 'c'; f.budgetC = '-1'; }],
  ['Contoh bil hospital', f => { f.bill = '-1'; }],
];

test('ff: clean data has no minus lines', () => {
  ctx.S.prod = 'ff'; ctx.S.f = ffClean();
  assert.deepEqual(minusLines(toolsWarnings()), []);
});

for (const [label, set] of FF) {
  test(`ff: minus in "${label}" gives exactly its own line`, () => {
    ctx.S.prod = 'ff'; const f = ffClean(); set(f); ctx.S.f = f;
    assert.deepEqual(minusLines(toolsWarnings()), [line(label)]);
  });
}

test('ff: "Lain" year/percent fields are not checked when a preset is picked', () => {
  ctx.S.prod = 'ff';
  const f = ffClean(); Object.assign(f, { hibahX: '10', hibahC: '-1', ciX: '5', ciC: '-1', budgetP: '10', budgetC: '-1', exMed: 'none', exMedLimit: '-1' });
  ctx.S.f = f;
  assert.deepEqual(minusLines(toolsWarnings()), []);
});

// ---------- Perbandingan Pelan (cmp) ----------
const CMP = [['monthly', 'caruman bulanan'], ['death', 'Kematian / TPD'], ['ci', 'penyakit kritikal'], ['medLimit', 'had tahunan perubatan'], ['rb', 'bilik / hari'], ['ncb', 'Health Wallet NCB']];
const cmpClean = () => {
  const c = cmpBlank();
  c.plans.forEach((p, i) => Object.assign(p, { name: `P${i + 1}`, monthly: '200', death: '100000', ci: '50000', medLimit: '1000000', rb: '200', ncb: '1000' }));
  return c;
};

for (const [k, label] of CMP) {
  for (const i of [0, 2]) {
    test(`cmp: minus in plan ${i + 1} "${k}" gives exactly its own line`, () => {
      ctx.S.prod = 'cmp'; ctx.S.f = Object.assign(ffBlank(), { incomeM: '5000' });
      ctx.S.c = cmpClean(); ctx.S.c.plans[i][k] = '-1';
      assert.deepEqual(minusLines(toolsWarnings()), [line(`Pelan ${i + 1}: ${label}`)]);
    });
  }
}

// ---------- A-Life Idaman ----------
const idaman = over => Object.assign({ family: '', persons: [{ name: 'Khairil', rel: 'self', m: '166' }], sum: '100000', term: '70', plan: '200', ded: 'none', state: 'penang', area: 'all', ptype: 'all', hosp: null }, over);

test('idaman: minus in Kematian / TPD sum is flagged', () => {
  ctx.S.prod = 'idaman'; ctx.S.i = idaman({ sum: '-100000' });
  assert.deepEqual(minusLines(warnings()), [line('Kematian / TPD')]);
});

// ---------- A-Enrich Rezeki ----------
const rezeki = over => Object.assign({ name: 'Aisyah', age: '30', use: 'edu', child: 'Adik', childAge: '2', plan: '5Pay20', basic: '12000', saver: '1000', saverYears: '5', adhoc: '500',
  have: {}, deathMode: 'values', death: [{ y: '2', v: '10000' }, { y: '5', v: '20000' }] }, over);
const REZ = [
  ['Umur', { age: '-1' }],
  ['Umur anak', { childAge: '-1' }],
  ['Caruman asas / tahun', { basic: '-1' }],
  ['Saver-i / tahun', { saver: '-1' }],
  ['Saver-i berapa tahun', { saverYears: '-1' }],
  ['Ad hoc top-up tahun 1', { adhoc: '-1' }],
  ['Seksyen 3 baris 1: tahun', { death: [{ y: '-1', v: '10000' }, { y: '5', v: '20000' }] }],
  ['Seksyen 3 baris 2: nilai', { death: [{ y: '2', v: '10000' }, { y: '5', v: '-1' }] }],
];

test('rezeki: clean data has no minus lines', () => {
  ctx.S.prod = 'rezeki'; ctx.S.r = rezeki({});
  assert.deepEqual(minusLines(warnings()), []);
});

for (const [label, over] of REZ) {
  test(`rezeki: minus in "${label}" gives exactly its own line`, () => {
    ctx.S.prod = 'rezeki'; ctx.S.r = rezeki(over);
    assert.deepEqual(minusLines(warnings()), [line(label)]);
  });
}
