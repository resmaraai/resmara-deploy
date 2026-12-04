#!/usr/bin/env node
'use strict';
/*
 * Client-workspace test: what a brand-new client sees, and what they can read back.
 *
 * Two owner reports are pinned here:
 *
 *  1. A new client signed up and opened on ANOTHER account's campaigns (the Coggins
 *     listings). The browser's workspace lived in one localStorage key with no owner, so a
 *     second person on the same machine inherited the first one's campaigns. A brand-new
 *     account must open on the two samples, Oakridge and Willow, and nothing else.
 *  2. The password boxes had no way to see what was typed.
 *
 * The real static/homepage.js and static/app.js run inside a vm sandbox with a small fake
 * DOM + localStorage, so this exercises the shipped code, not a copy of it.
 *
 * Run:  node tests/test_client_workspace.js
 */
const fs = require('fs');
const path = require('path');
const vm = require('vm');

let checks = 0;
let failures = 0;
function ok(name, cond, extra) {
  checks++;
  if (cond) console.log('  PASS  ' + name);
  else { failures++; console.log('  FAIL  ' + name + (extra ? '  (' + extra + ')' : '')); }
}

// ---- a small fake browser -------------------------------------------------
function makeEl(tag) {
  const el = {
    tagName: (tag || 'div').toUpperCase(),
    innerHTML: '', textContent: '', value: '', type: '', open: false,
    dataset: {}, style: {}, children: [],
    classList: { add() {}, remove() {}, contains() { return false; } },
    append() {}, appendChild() {}, remove() {}, removeChild() {}, focus() {},
    addEventListener() {}, removeEventListener() {}, setAttribute(k, v) { el[k] = v; },
    getAttribute(k) { return el[k]; }, querySelector() { return null; },
    querySelectorAll() { return []; }, closest() { return null; },
    showModal() { el.open = true; }, close() { el.open = false; },
    insertBefore() {}, setSelectionRange() {},
  };
  return el;
}

const store = {};
const localStorage = {
  getItem: k => (k in store ? store[k] : null),
  setItem: (k, v) => { store[k] = String(v); },
  removeItem: k => { delete store[k]; },
};

let logoutCalls = 0;
// The two elements app.js grabs at load: #app (the page body it paints) and #modal.
const bySelector = { '#app': makeEl('div'), '#modal': makeEl('dialog'), '#content': makeEl('div') };
const sandbox = {
  console,
  localStorage,
  document: {
    body: makeEl('body'),
    documentElement: makeEl('html'),
    createElement: makeEl,
    addEventListener() {}, removeEventListener() {},
    querySelector(sel) { return bySelector[sel] || null; }, querySelectorAll() { return []; },
  },
  MutationObserver: class { constructor() {} observe() {} disconnect() {} },
  setTimeout: () => 0, clearTimeout: () => 0, setInterval: () => 0, clearInterval: () => 0,
  fetch: () => Promise.reject(new Error('no network in this test')),
  location: { href: 'https://www.resmara.com/', hash: '', pathname: '/', search: '' },
  navigator: { userAgent: 'node' },
  SAMPLE_POSTS: [], SAMPLE_AD: {}, SAMPLE_CLOSING: '',
  RM: { isLoggedIn: () => true, logout: () => { logoutCalls++; }, me: () => Promise.resolve(null) },
  addEventListener() {}, removeEventListener() {}, matchMedia: () => ({ matches: false, addEventListener() {} }),
  scrollTo() {}, open() {}, innerWidth: 1280, innerHeight: 800,
};
sandbox.window = sandbox;
sandbox.globalThis = sandbox;
const ctx = vm.createContext(sandbox);

function load(file) {
  const src = fs.readFileSync(path.join(__dirname, '..', 'static', file), 'utf8');
  vm.runInContext(src, ctx, { filename: file });
}
load('homepage.js');
load('app.js');
const run = code => vm.runInContext(code, ctx);
// Painting the dashboard needs the whole page furniture (campaign control, leads, review);
// this test is about the state the dashboard is given, so the drawing itself is stubbed.
run('dashboard = function () {};');

// ---- 0. the invite-code box follows the server's gate --------------------
console.log('\n[the invite code box only exists while the server asks for one]');
ok('open signup renders no invite field', run("inviteField('name=\"inviteCode\"')") === '');
run('window.RESMARA_SIGNUP = {gated: true, code_required: false};');
ok('an allowlist-only gate renders no code box', run("inviteField('id=\"fbInvite\"')") === '');
run('window.RESMARA_SIGNUP = {gated: true, code_required: true};');
const box = run("inviteField('name=\"inviteCode\"')");
ok('a code gate brings the box back', /name="inviteCode"/.test(box) && /invite code/i.test(box), box);
run('delete window.RESMARA_SIGNUP;');

// ---- 1. the samples -------------------------------------------------------
console.log('\n[the samples are Oakridge and Willow, and only those]');
const addresses = run('examples.map(e => e.address)');
ok('two samples', addresses.length === 2, JSON.stringify(addresses));
ok('Oakridge present', addresses.some(a => /1248 Oakridge Drive/.test(a)), JSON.stringify(addresses));
ok('Willow present', addresses.some(a => /76 Willow Lane/.test(a)), JSON.stringify(addresses));
ok('no Coggins listing in the samples', !addresses.some(a => /coggins/i.test(a)), JSON.stringify(addresses));
ok('no other addresses sneaked in',
   !addresses.some(a => /Juniper|Cedar|Harpole|Sycamore/i.test(a)), JSON.stringify(addresses));

// ---- 2. a different person signing in ------------------------------------
console.log('\n[a different account on this browser starts clean]');
function signInAs(email, priorEmail, campaigns, extra) {
  const opts = extra || {};
  const prior = priorEmail || 'previous.owner@example.com';
  const rows = campaigns || [{ address: '892 Coggins Street Redding CA', boostId: 11, live: true }];
  run(`state = ${JSON.stringify({ name: 'Previous Person', email: prior, clientSignedIn: true,
        campaigns: rows, leads: { x: 1 }, brand: opts.brand || { agent: 'Someone Else' },
        brandMedia: opts.brandMedia || {}, reviews: { r: 1 },
        hiddenSamples: ['1248 Oakridge Drive'] })}`);
  const form = makeEl('form');
  form.elements = {
    clientEmail: { value: email }, clientPassword: { value: 'Password123' },
    firstName: { value: 'New' }, lastName: { value: 'Client' }, inviteCode: { value: '' },
    agreeTerms: { checked: true },
  };
  form.querySelector = () => makeEl('p');
  sandbox.RM.register = () => Promise.resolve({ id: 99, email, name: 'New Client' });
  sandbox.RM.login = () => Promise.resolve({ access_token: 'tok', name: 'New Client' });
  sandbox.RM.setToken = () => 'tok';
  sandbox.RM.brandProfile = () => Promise.resolve(opts.serverBrand || {});
  sandbox.submitTestClient(form, !!opts.creating);
  return email;
}

signInAs('new.client@example.com');
// submitTestClient is async; give its microtasks a turn.
setTimeout(() => {}, 0);

async function after(promiseDelay) {
  await new Promise(r => setTimeout(r, promiseDelay || 20));
  return run('state');
}

(async () => {
  const s1 = await after(30);
  ok('signed in as the new client', String(s1.email) === 'new.client@example.com', String(s1.email));
  ok('no inherited campaigns', !(s1.campaigns || []).length, JSON.stringify(s1.campaigns));
  ok('no inherited leads', !Object.keys(s1.leads || {}).length, JSON.stringify(s1.leads));
  ok('no inherited brand', !Object.keys(s1.brand || {}).length, JSON.stringify(s1.brand));
  ok('a hidden sample is not inherited', !(s1.hiddenSamples || []).length, JSON.stringify(s1.hiddenSamples));

  // ---- 2b. re-registering an address does not inherit the closed account's kit ----
  // An engine-researched kit only ever exists behind a sign-in, so it belongs to the account it
  // was built for. A deleted test account's kit (a client's name, licence and phone) came back on
  // the fresh sign-up and the form then saved it onto the new account as the agent's own typing.
  console.log('\n[a re-registered address does not inherit the closed account\'s kit]');
  const kit = { agent: 'Dustin Foster', license: '01709563', website: 'https://dustinfoster.com/',
                sources: [['Instagram', '@dustinfosterrealtor']], researched: '4 Dec 2026',
                build: { status: 'done', reason: 'research_again' } };
  signInAs('closed.account@example.com', 'closed.account@example.com', null,
           { brand: kit, brandMedia: { 'logo-1': 'data:image/png;base64,AA' }, creating: true });
  const s2b = await after(30);
  ok('the previous account\'s kit is not carried into the new account',
     !Object.keys(s2b.brand || {}).length, JSON.stringify(s2b.brand));
  ok('nor its logo/headshot', !Object.keys(s2b.brandMedia || {}).length, JSON.stringify(s2b.brandMedia));

  // A brand typed on the sign-up form (no engine provenance) is still the new account's.
  signInAs('draft.brand@example.com', 'draft.brand@example.com', null,
           { brand: { agent: 'Hand Typed', license: '123' }, creating: true });
  const s2c = await after(30);
  ok('a hand-typed brand still carries into the new account',
     String((s2c.brand || {}).agent) === 'Hand Typed', JSON.stringify(s2c.brand));

  // ---- 3. the same person signing back in keeps their own draft -----------
  console.log('\n[the same person signing back in keeps the local draft]');
  signInAs('new.client@example.com', 'new.client@example.com', [{ address: '7 Local Draft Way', live: false }]);
  const s2 = await after(30);
  ok('own draft survives the same address signing in',
     (s2.campaigns || []).some(c => c.address === '7 Local Draft Way'), JSON.stringify(s2.campaigns));

  // ---- 4. signing out empties the browser's copy -------------------------
  console.log('\n[signing out ends the workspace in this browser]');
  run(`state = {...state, campaigns:[{address:'892 Coggins Street Redding CA', boostId:11}], leads:{x:1}, brand:{agent:'A'}, brandMedia:{'logo-1':'data:image/png;base64,AA'}}`);
  run('signOutDemo()');
  const s3 = run('state');
  ok('campaigns gone', !(s3.campaigns || []).length, JSON.stringify(s3.campaigns));
  ok('leads gone', !Object.keys(s3.leads || {}).length, JSON.stringify(s3.leads));
  ok('brand gone', !Object.keys(s3.brand || {}).length, JSON.stringify(s3.brand));
  ok('email forgotten', !s3.email, String(s3.email));
  ok('the logo/headshot copy goes too', !Object.keys(s3.brandMedia || {}).length, JSON.stringify(s3.brandMedia));
  ok('not signed in', s3.clientSignedIn === false, String(s3.clientSignedIn));
  ok('the session token was dropped', logoutCalls > 0, String(logoutCalls));
  ok('stored workspace has no campaigns',
     !(JSON.parse(store.resmara || '{}').campaigns || []).length, store.resmara);

  // ---- 4b. "Start over" empties the kit on both sides ---------------------
  // Clearing the boxes and pressing Save cannot work: agent name and website are required, and a
  // save that got through would still leave every field pinned in the server's `edited` list, which
  // Research again is forbidden to overwrite. Start over empties the row and the browser's copy.
  console.log('\n[start over clears the kit the browser is showing]');
  const calls = [];
  sandbox.RM.request = (url) => {
    calls.push(url);
    if (url.indexOf('/brand/reset') !== -1) return Promise.resolve({ cleared: true, build: { status: 'running' } });
    return Promise.resolve({ build: { status: 'running' }, brand: {} });
  };
  run(`state = {...state, email: 'closed.account@example.com', company: 'Relevant Real Estate',
        brand: { agent: 'Dustin Foster', license: '01709563', sources: [['Instagram', '@x']],
                 researched: '4 Dec 2026', build: { status: 'done' } },
        brandMedia: { 'logo-1': 'data:image/png;base64,AA' }}`);
  run('brandStartOverGo(null)');
  const s4 = await after(20);
  ok('the reset endpoint was called', calls.some(u => u.indexOf('/brand/reset') !== -1), JSON.stringify(calls));
  ok('the kit is gone from the browser', !Object.keys(s4.brand || {}).length, JSON.stringify(s4.brand));
  ok('the logo/headshot copy is gone too', !Object.keys(s4.brandMedia || {}).length, JSON.stringify(s4.brandMedia));
  ok('the stored workspace is empty as well',
     !Object.keys(JSON.parse(store.resmara || '{}').brand || {}).length, store.resmara.slice(0, 120));

  // ---- 4c. the Facebook return trip reconciles with the session -----------
  // The Facebook door comes back to a page that never reloads, so the boot-time check never ran
  // and a new Facebook account opened on the previous owner's campaigns (Adam's new account
  // showed the closed account's 892 Coggins campaign).
  console.log('\n[the Facebook return trip drops the previous owner\'s workspace]');
  sandbox.RM.me = () => Promise.resolve({ email: 'adam@new.example', name: 'Adam French' });
  run(`state = {...state, email: 'old.owner@example.com', clientSignedIn: true,
        campaigns: [{ address: '892 Coggins Street, Redding, CA 96003', boostId: 41, live: true }],
        brand: { agent: 'Previous Person' }, brandMedia: { 'logo-1': 'data:x' }}`);
  run('reconcileSession()');
  const s4d = await after(30);
  ok('the session\'s email is the one the page keeps', s4d.email === 'adam@new.example', String(s4d.email));
  ok('the previous owner\'s campaigns are gone', !(s4d.campaigns || []).length, JSON.stringify(s4d.campaigns));
  ok('so is their brand and logo',
     !Object.keys(s4d.brand || {}).length && !Object.keys(s4d.brandMedia || {}).length,
     JSON.stringify({ brand: s4d.brand, media: s4d.brandMedia }));

  // The same person coming back keeps their own draft.
  sandbox.RM.me = () => Promise.resolve({ email: 'same.person@example.com' });
  run(`state = {...state, email: 'same.person@example.com', campaigns: [{ address: '7 Local Draft Way' }]}`);
  run('reconcileSession()');
  const s4e = await after(30);
  ok('the same account keeps its local draft',
     (s4e.campaigns || []).some(c => c.address === '7 Local Draft Way'), JSON.stringify(s4e.campaigns));

  // ---- 5. the password can be read back ----------------------------------
  console.log('\n[what was typed into a password box can be seen]');
  const input = makeEl('input');
  input.type = 'password';
  const btn = makeEl('button');
  const wrap = { querySelector: () => input };
  btn.closest = sel => (sel === '.pw-wrap' ? wrap : null);
  sandbox.__btn = btn;
  run('togglePw(__btn)');
  ok('first press reveals it', input.type === 'text', input.type);
  ok('the button says Hide', String(btn.textContent) === 'Hide', String(btn.textContent));
  ok('the button reports pressed', String(btn['aria-pressed']) === 'true', String(btn['aria-pressed']));
  run('togglePw(__btn)');
  ok('second press hides it again', input.type === 'password', input.type);
  ok('the button says Show', String(btn.textContent) === 'Show', String(btn.textContent));

  // ---- 6. a researched logo and headshot are shown -----------------------
  console.log('\n[a researched logo and headshot reach My Brand]');
  run(`state = ${JSON.stringify({ name: 'Daniel Lee', clientSignedIn: true,
        brand: { agent: 'Daniel Lee', logoUrl: 'https://example.test/logo.png',
                 headshotUrl: 'https://example.test/face.jpg' }, brandMedia: {} })}`);
  const brandKit = run('brandKitData()');
  ok('the logo found by research is shown', brandKit.logo === 'https://example.test/logo.png', brandKit.logo);
  ok('the headshot found by research is shown', brandKit.headshot === 'https://example.test/face.jpg', brandKit.headshot);
  run(`state = ${JSON.stringify({ name: 'Daniel Lee', clientSignedIn: true,
        brand: { agent: 'Daniel Lee', logoUrl: 'https://example.test/logo.png', logoId: 'logo-1' },
        brandMedia: { 'logo-1': 'data:image/png;base64,AAA' } })}`);
  ok('an uploaded logo still wins over the researched one', run('brandKitData()').logo === 'data:image/png;base64,AAA');

  // ---- 6b. required vs optional on My Brand ------------------------------
  console.log('\n[the five required facts are marked; brokerage and the rest can say they do not have it]');
  run(`state = ${JSON.stringify({ name: 'Daniel Lee', clientSignedIn: true, brand: {
        agent: 'Daniel Lee', email: 'dan@example.com', phone: '530-555-0101', company: 'Shasta SIR',
        license: '02123456', instagram: 'jamiecarterhomes', website: '', build: { status: 'done' }, missing: [] } })}`);
  const kitHtml = run('brandKitSections(brandKitData())');
  ok('exactly five fields are marked Required', (kitHtml.match(/class="mb-field req"/g) || []).length === 5,
     String((kitHtml.match(/class="mb-field req"/g) || []).length));
  ok('  ...and each is required in the browser too', (kitHtml.match(/ required>/g) || []).length === 5,
     String((kitHtml.match(/ required>/g) || []).length));
  ok('the required five are name, phone, email, Instagram and license',
     ['agent', 'phone', 'email', 'instagramLink', 'license'].every(n => new RegExp(`name="${n}"[^>]* required`).test(kitHtml)));
  ok('the brokerage is optional: an independent agent ticks "I’m independent"',
     /name="noBrokerage"/.test(kitHtml) && /I’m independent \(no brokerage\)/.test(kitHtml) &&
     !/name="company"[^>]* required/.test(kitHtml));
  ok('Instagram cannot be declined (a campaign posts there)',
     !/name="noInstagram"/.test(kitHtml) && /Instagram/.test(kitHtml));
  ok('the website is optional and can be answered "I don’t have a website"',
     /name="noWebsite"/.test(kitHtml) && /I don’t have a website/.test(kitHtml) && !/name="website"[^>]* required/.test(kitHtml));
  ok('the broker licence can be answered too', /name="noBrokerLicense"/.test(kitHtml));
  ok('an Instagram handle shows in the box, and a profile link counts as one',
     run(`brandKitData().instagramLink`) === '@jamiecarterhomes',
     String(run('brandKitData().instagramLink')));
  run(`state = ${JSON.stringify({ name: 'Daniel Lee', clientSignedIn: true, brand: {
        agent: 'Daniel Lee', brandLink: 'https://www.instagram.com/danlee.homes' } })}`);
  ok('  ...a kit with only the profile link still fills the box',
     run('brandKitData().instagramLink') === 'https://www.instagram.com/danlee.homes',
     String(run('brandKitData().instagramLink')));
  ok('a required fact that is missing is named in words',
     /We couldn’t find your/.test(run("brandMissingLine(['email','phone'])")));

  const markup = fs.readFileSync(path.join(__dirname, '..', 'static', 'homepage.js'), 'utf8');
  const styles = fs.readFileSync(path.join(__dirname, '..', 'static', 'style.css'), 'utf8');
  ok('My Brand waits, blurred, while the kit is still building',
     /function brandBuildWatch/.test(markup) && /function brandBuilding/.test(markup) &&
     /#content\.mb-waiting form\.mb\{filter:blur/.test(styles));
  ok('saving refuses a kit without the required five',
     /your broker/.test(markup) && /license number/.test(markup) && /noWebsite/.test(markup));
  ok('the marketing tips box starts unticked (pre-ticked consent is illegal in Utah and New York)',
     /id="fbTips"(?![^>]*checked)/.test(markup));
  const homeStyles = fs.readFileSync(path.join(__dirname, '..', 'static', 'homepage.css'), 'utf8');
  const onboarding = fs.readFileSync(path.join(__dirname, '..', 'static', 'onboarding.js'), 'utf8');
  ok('the dashboard tour waits beside the page, not on top of it',
     [markup, onboarding].every(src => /document\.body\.classList\.add\('tour-open'\)/.test(src) &&
                                        /document\.body\.classList\.remove\('tour-open'\)/.test(src)) &&
     /body\.tour-open #content\{margin-right/.test(homeStyles));
  ok('My Brand carries a visible Start over control',
     /class="mb-research mb-startover"[^>]*onclick="brandStartOver\(\)"[^>]*>Start over</.test(markup));
  ok('the sign-in / sign-up password box carries the control',
     /clientPassword" type="password"[\s\S]{0,200}class="pw-eye"/.test(markup));
  ok('the reset screen carries it on both boxes',
     (markup.match(/class="pw-eye"/g) || []).length >= 3,
     String((markup.match(/class="pw-eye"/g) || []).length));
  const billing = fs.readFileSync(path.join(__dirname, '..', 'static', 'billing.js'), 'utf8');
  // Engine 10: Facebook login has no password, so closing asks for the account email instead.
  ok('closing an account asks for the email, not a password',
     /Type your email to confirm/.test(billing) && !/name="password"/.test(billing));

  console.log(`\n${checks - failures}/${checks} passed`);
  if (failures) process.exit(1);
})();
