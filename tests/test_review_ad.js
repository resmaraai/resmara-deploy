#!/usr/bin/env node
'use strict';
/*
 * The campaign ad on the review screen (static/review.js).
 *
 * The owner's report: "We also did not see the ad in there?" — a real staged campaign showed
 * fourteen posts and no ad, while /api/boosts/{id}/ad answered with three hooks and six hook
 * graphics. Cause: the ad and the posts are two independent fetches fired together from
 * details(). The ad prepends itself to r.items; hydrateReviewItems then ASSIGNED the mapped
 * posts over the whole list, dropping the ad. It also set a persisted `_adTried` flag, so the
 * ad was never fetched again — on any later visit, in that browser, forever.
 *
 * Run:  node tests/test_review_ad.js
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

// ---- a fake browser ----------------------------------------------------------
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
  campaignBoostId: c => (c && c.boostId != null ? c.boostId : null),
  campaignBrandProfile: () => ({}),
  normalizeWebLink: v => (v ? v : ''),
  persist() {},
  toast() {},
  mediaPath: p => p,
  esc: s => String(s == null ? '' : s),
  SAMPLE_POSTS: [],
  sampleReviewItems: () => [],
  demoItemImage: () => '',
  demoPropertyHighlights: () => '',
  campaignIsLive: () => false,
  showRerunOffer() {},
  show() {},
  untilSoldPanel: () => '',
};
sandbox.window = sandbox;
vm.createContext(sandbox);
vm.runInContext(SRC, sandbox, { filename: 'static/review.js' });

sandbox.details = () => {};   // re-render is not what these checks are about

// ---- the real payload, trimmed to what reviewAdItem reads ---------------------
const AD = {
  boost_id: 44, address: '1753 Milo Ave Redding Ca', kind: 'photo', format: 'carousel',
  status: 'draft', primary_text: 'From the easy front approach to the covered patio…',
  headline: 'See 1753 Milo Ave', description: '', cta_button: 'Learn more',
  placements: 'Facebook and Instagram feeds', hours: '6 AM to 11 PM',
  images: ['/uploads/a.png', '/uploads/b.png', '/uploads/c.png', '/uploads/d.png', '/uploads/e.png', '/uploads/f.png'],
  hooks: [
    { hook: 'There’s another kitchen here.', primary_text: 'p1', headline: 'h1', image_45: '/uploads/a.png', image_916: '/uploads/b.png' },
    { hook: 'This patio has its own moment.', primary_text: 'p2', headline: 'h2', image_45: '/uploads/c.png', image_916: '/uploads/d.png' },
    { hook: 'Vaulted living, slider to the patio.', primary_text: 'p3', headline: 'h3', image_45: '/uploads/e.png', image_916: '/uploads/f.png' },
  ],
  card_count: 0, video_url: '', locked: false,
};
const POSTS = Array.from({ length: 14 }, (_, i) => ({
  id: 500 + i, day: i + 1, slot: 1, kind: 'photo', title: 'Post ' + (i + 1),
  image_url: '/uploads/post-' + String(i + 1).padStart(2, '0') + '.png', caption: 'c', kicker: '',
  overlay_text: '', photo_room: '', client_status: 'approved', publish_status: '', publish_at: '',
}));

function freshReview(extra) {
  sandbox.state.campaigns = [{ address: '1753 Milo Ave Redding Ca', boostId: 44, scopeFirst: false, posts_total: 14 }];
  sandbox.state.reviews = {
    'review-boost-44': Object.assign({
      v: 5, approved: false, scopeConfirmed: true, calendarApproved: false, items: [],
      scope: { address: '1753 Milo Ave Redding Ca', start: '2026-12-05', time: '10:00', zone: 'America/Los_Angeles', budget: '50' },
    }, extra || {}),
  };
  sandbox.ReviewStudio.active = 0;
  return sandbox.state.reviews['review-boost-44'];
}
const kinds = r => (r.items || []).map(i => i.kind);
const adCount = r => (r.items || []).filter(i => i.kind === 'Meta ad').length;

async function run() {
  console.log('Campaign ad on the review screen  ·  static/review.js\n');

  console.log('the payload becomes one ad item');
  const built = sandbox.reviewAdItem(AD);
  ok('reviewAdItem accepts a real /ad payload', !!built);
  ok('  it is a Meta ad', built && built.kind === 'Meta ad', built && built.kind);
  ok('  all six hook graphics are carried', built && built.images.length === 6, built && built.images.length);
  ok('  all three hooks are carried', built && built.hooks.length === 3, built && built.hooks.length);
  ok('  the first graphic is the calendar image', built && built.image === '/uploads/a.png', built && built.image);
  ok('  a payload with no boost id is not an ad', sandbox.reviewAdItem({ images: ['x'] }) === null);

  console.log('\nthe posts refresh must not drop an ad that already landed');
  // details() fires both fetches; the ad is small and can resolve first. The posts fetch used to
  // assign over the whole list, taking the ad with it.
  {
    const r = freshReview();
    sandbox.RM = {
      ad: () => new Promise(res => setTimeout(() => res(AD), 1)),
      posts: () => new Promise(res => setTimeout(() => res(POSTS), 15)),
    };
    const items = sandbox.hydrateReviewItems(r);
    const ad = sandbox.hydrateReviewAd(r);
    await Promise.all([items, ad]);
    await new Promise(res => setTimeout(res, 30));
    ok('the ad is on the calendar after both fetches settle', adCount(r) === 1, 'kinds ' + kinds(r).join(','));
    ok('the ad comes first, as the calendar draws it', kinds(r)[0] === 'Meta ad', kinds(r)[0]);
    ok('all fourteen posts are still there', kinds(r).filter(k => k !== 'Meta ad').length === 14, kinds(r).length);
    ok('the ad is not duplicated', adCount(r) === 1, adCount(r));
  }

  console.log('\na second posts refresh keeps the ad in place');
  {
    const r = freshReview();
    r.items = [sandbox.reviewAdItem(AD)].concat(POSTS.map(p => ({ id: p.id, postId: p.id, day: p.day, title: p.title, kind: 'Photo post', image: p.image_url })));
    sandbox.RM = { posts: () => Promise.resolve(POSTS), ad: () => Promise.resolve(AD) };
    await sandbox.hydrateReviewItems(r);
    ok('the ad survives the refresh', adCount(r) === 1, 'kinds ' + kinds(r).join(','));
    ok('  and is still first', kinds(r)[0] === 'Meta ad', kinds(r)[0]);
    ok('  and is still not duplicated', adCount(r) === 1, adCount(r));
  }

  console.log('\na persisted "we tried once" flag cannot hide the ad forever');
  {
    // State saved by the broken build carries _adTried: true with no ad on the list.
    const r = freshReview({ _adTried: true });
    let asked = 0;
    sandbox.RM = { ad: () => { asked++; return Promise.resolve(AD); }, posts: () => Promise.resolve(POSTS) };
    await sandbox.hydrateReviewAd(r);
    ok('the ad is fetched despite the stale flag', asked === 1, 'fetches ' + asked);
    ok('the ad is drawn', adCount(r) === 1, 'kinds ' + kinds(r).join(','));
    await sandbox.hydrateReviewAd(r);
    ok('a second open does not fetch again once the ad is there', asked === 1, 'fetches ' + asked);
  }

  console.log('\na video can be uploaded, not only linked');
  {
    const r = freshReview({ items: [
      { kind: 'Meta ad', day: 1, title: 'Photo ad', adType: 'photo' },
      { id: 1, day: 1, title: 'Just listed', kind: 'Photo post' },
    ] });
    const calls = [];
    sandbox.RM = {
      uploadPhoto: (file, boostId, kind) => { calls.push(['upload', kind, boostId]); return Promise.resolve({ url: 'https://cdn.example/v.mp4' }); },
      setLaunchDetails: (boostId, data) => { calls.push(['details', boostId, data.video_url]); return Promise.resolve({}); },
    };
    await sandbox.uploadCampaignVideo({ files: [{ size: 1024, name: 'tour.mp4' }], value: 'x' });
    ok('the video file is uploaded as a video asset', calls.some(c => c[0] === 'upload' && c[1] === 'video' && c[2] === 44), JSON.stringify(calls));
    ok('the uploaded URL is saved on the boost', calls.some(c => c[0] === 'details' && c[2] === 'https://cdn.example/v.mp4'), JSON.stringify(calls));
    ok('the campaign now has a video ad', r.videoUrl === 'https://cdn.example/v.mp4' && (r.items.find(i => i.kind === 'Meta ad') || {}).adType === 'video', r.videoUrl);
  }
  ok('a pasted video link is saved on the boost, not just in the browser',
     /setLaunchDetails\(boostId,\{video_url/.test(SRC));

  console.log('');
  console.log(checks + ' checks, ' + failures + ' failed.');
  if (failures) { console.log('REVIEW-AD TESTS FAILED'); process.exit(1); }
  console.log('ALL REVIEW-AD CHECKS PASSED');
}

run();
