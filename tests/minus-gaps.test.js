'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { load } = require('./load.js');
const state = { S: { lang: 'bm', prod: 'ff', f: {}, a: { name: 'Mamu', title: '', phone: '' } } };
const { api, ctx } = load(state);
const { hasMinus, num, ffBlank, renderFactFind } = api;
const ageBig = age => {
  ctx.S.prod = 'ff';
  ctx.S.f = Object.assign(ffBlank(), { name: 'Khairil', incomeM: '6000', age });
  const html = renderFactFind();
  const a = html.indexOf('<div class="big">') + '<div class="big">'.length;
  return html.slice(a, html.indexOf('<small>', a));
};
test('age card: positive age text is printed as typed, not converted', () => {
  assert.equal(ageBig('35 tahun'), '35 tahun');
  assert.equal(ageBig('35.5'), '35.5');
  assert.equal(ageBig('035'), '035');
});
test('age card: value is HTML-escaped', () => {
  assert.equal(ageBig('<b>35</b>'), '&lt;b&gt;35&lt;/b&gt;');
  assert.equal(ageBig('35 "x" & y'), '35 &quot;x&quot; &amp; y');
});
test('hasMinus: exactly the listed dash characters count as minus', () => {
  const LISTED = new Set([0x2D, 0x2010, 0x2011, 0x2013, 0x2014, 0x2212, 0xFE63, 0xFF0D]);
  const ranges = [[0x20, 0x7E], [0x2000, 0x206F], [0x2200, 0x22FF], [0xFE50, 0xFE6F], [0xFF00, 0xFF5E]];
  const wrong = [];
  for (const [lo, hi] of ranges) for (let c = lo; c <= hi; c++) {
    if (hasMinus(String.fromCharCode(c) + '5') !== LISTED.has(c)) wrong.push('U+' + c.toString(16).toUpperCase().padStart(4, '0'));
  }
  assert.deepEqual(wrong, []);
});
test('num: a dash after the first digit is still ignored (no false clamp)', () => {
  assert.equal(num('5000-'), 5000);
  assert.equal(num('RM5,000–'), 5000);
});
