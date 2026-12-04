#!/usr/bin/env node
'use strict';
/*
 * The build screen's time estimate (static/review.js).
 *
 * Agreed 1 Dec: the screen tells the agent which step it is on AND roughly how long is left,
 * because "Step 2 of 8 · 41s" was accurate and useless — the build is minutes long and a counter
 * going up reads as a page that has hung. The bar already had the step; the wait was missing.
 *
 * These pin the shipped function: a countdown that only shrinks, in the agent's words, and a build
 * that runs past the table saying "finishing up" rather than a negative number or a number that
 * jumps back up.
 *
 * Run:  node tests/test_build_eta.js
 */
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const SRC = fs.readFileSync(path.join(__dirname, '..', 'static', 'review.js'), 'utf8');

let checks = 0;
let failures = 0;
function ok(name, cond, extra) {
  checks++;
  if (cond) console.log('  PASS  ' + name);
  else { failures++; console.log('  FAIL  ' + name + (extra ? '  (' + extra + ')' : '')); }
}

const document = {
  querySelector() { return null; },
  querySelectorAll() { return []; },
  getElementById() { return null; },
  body: { append() {} },
};
const sandbox = {
  console, JSON, Date, Math, Number, String, Object, Array, Promise, Error, RegExp, Intl, isNaN,
  setTimeout, clearTimeout,
  document,
  localStorage: { getItem() { return null; }, setItem() {}, removeItem() {} },
  location: { hash: '' },
  navigator: { language: 'en-US' },
  state: { campaigns: [], reviews: {} },
  examples: [],
  modal: { open: false, close() {}, querySelector() { return { innerHTML: '' }; } },
  campaignBoostId: () => null,
  campaignBrandProfile: () => ({}),
  normalizeWebLink: v => v,
  persist() {},
  toast() {},
  mediaPath: p => p,
  esc: s => String(s == null ? '' : s),
  SAMPLE_POSTS: [],
  sampleReviewItems: () => [],
  demoItemImage: () => '',
  demoPropertyHighlights: () => '',
  campaignIsLive: () => false,
  hydrateReviewItems() {},
  showRerunOffer() {},
  show() {},
  untilSoldPanel: () => '',
};
sandbox.window = sandbox;
vm.createContext(sandbox);
vm.runInContext(SRC, sandbox, { filename: 'static/review.js' });

// ---- the countdown -----------------------------------------------------------
ok('buildEta is exported on the page', typeof sandbox.buildEta === 'function');
// The table is a top-level const, so it is not on the sandbox object; count it in the source.
const table = (SRC.split('const BUILD_STAGE_SECS={')[1] || '').split('};')[0];
const keys = table.match(/["'][a-z' "]+["']:\s*\d+/g) || [];
ok('the table covers the eight stages the poll reports', keys.length === 8, keys.length);

const start = sandbox.buildEta(0);
ok('at the start it says how many minutes, not seconds', /^about \d+ min left$/.test(start), start);
const startMins = parseInt(start.replace(/\D/g, ''), 10);
ok('the first number is a real build, not "1 min"', startMins >= 8 && startMins <= 20, start);

ok('it shrinks as the build runs', sandbox.buildEta(120) !== start);
const mins = [0, 120, 300, 600, 900].map(s => parseInt(sandbox.buildEta(s).replace(/\D/g, '') || '0', 10));
ok('the number never goes back up', mins.every((m, i) => i === 0 || m <= mins[i - 1]), mins.join(','));

ok('a build past the table is "finishing up", not a negative number',
   sandbox.buildEta(1000) === 'finishing up', sandbox.buildEta(1000));
ok('a long overrun stays "finishing up"', sandbox.buildEta(3600) === 'finishing up');
ok('a garbage elapsed value does not print NaN', /min left|finishing up/.test(sandbox.buildEta(undefined)) &&
   !/NaN/.test(sandbox.buildEta(undefined)), sandbox.buildEta(undefined));

// ---- and the screen actually uses it ----------------------------------------
ok('the status line renders the estimate', /buildEta\(secs\)/.test(SRC));
ok('the status line still says which step it is on', /Step \$\{step\} of \$\{STEPS\.length\}/.test(SRC));
ok('the elapsed-seconds counter is gone from the status line', !/… \$\{secs\}s/.test(SRC));

console.log('\n' + (checks - failures) + '/' + checks + ' checks passed');
process.exit(failures ? 1 : 0);
