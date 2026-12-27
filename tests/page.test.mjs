import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { area, floorName, isoDate, money, nameOf, parking, supplyName, distance, households, schoolName, schoolSplit } from '../site/js/format.js';
import { AREAS, commuteTo, DEFAULTS, findStation, fromHash, search, toHash, tripTime, nearestStation } from '../site/js/filter.js';
import { median, monthly, niceTicks, tickDigits } from '../site/js/chart.js';
import { exactOnly, pickDeals } from '../site/js/data.js';
import { bandOf, groupOf, groupsOf, NAMED_AREAS, regionsFor, SEOUL_GROUPS } from '../site/js/groups.js';
import { TARGET_DEFAULTS, targets } from '../site/js/targets.js';
import { readMoney, stepOf, withinReach } from '../site/js/budget.js';
import { bankLoan, budget, dsrLimit, isRegulated, maxPrice, monthly as payment, RULES, stressRate } from '../site/js/loan.js';
import { costsOf } from '../site/js/costs.js';
import { deductOf, didimdol, didimLoan } from '../site/js/didimdol.js';

const c = (o) => ({ name: '테스트', dong: '시험동', built: 2010, areas: [59.9, 84.9], parking: null, commute: null, ...o });
const row = (b, a, o) => ({ region: '1', b, a, trade_last: 100000, trade_last_date: '2026-01-01', ...o });
const run = (list, rows, f, rail) => search(rows, new Map([['1', list]]), { ...DEFAULTS, ...f }, rail).map((x) => x.b);

test('the name search also matches other names of a building', () => {
  const list = [c({ name: '주공19단지(창동리버타운)', dong: '창동', alt: ['창동주공19단지'] }), c({ name: '다른집', dong: '창동' })];
  const rows = [row(0, 0), row(1, 0)];
  assert.deepEqual(run(list, rows, { q: '창동주공' }), [0]);
  assert.deepEqual(run(list, rows, { q: '창동' }).sort(), [0, 1]);
});

test('money and area', () => {
  assert.equal(money(123400), '12억 3,400');
  assert.equal(money(120000), '12억');
  assert.equal(money(8500), '8,500만');
  assert.equal(money(0), '0만');
  assert.equal(money(-0.0001), '0만');
  assert.equal(money(-500), '-500만');
  assert.equal(money(-10000), '-1억');
  assert.equal(money(-15000), '-1억 5,000');
  assert.equal(money(9999.5), '1억');
  assert.equal(money(19999.5), '2억');
  assert.equal(money(19999.6), '2억');
  assert.equal(money(19999.4), '1억 9,999');
  assert.equal(area(84.99), '전용 84.99㎡ (25.7평)');
  assert.equal(area(84.99, 112.4), '전용 84.99㎡ (25.7평), 공급 34평형');
});

test('day of year handles leap years', () => {
  assert.equal(isoDate(2024, 60), '2024-02-29');
  assert.equal(isoDate(2025, 60), '2025-03-01');
});

test('basement floors', () => {
  assert.equal(floorName(-1), '지하 1층');
  assert.equal(floorName(12), '12층');
  assert.equal(floorName(null), '-');
});

test('평형 only when 공급면적 is known, address for a building without a name', () => {
  assert.equal(supplyName(112.4), '34평형');
  assert.equal(supplyName(null), null);
  assert.equal(nameOf({ name: null, dong: '시험동', jibun: '12-3' }), '시험동 12-3');
  assert.equal(nameOf({ name: '시험아파트', dong: '시험동', jibun: '12-3' }), '시험아파트');
  assert.equal(nameOf({ name: '(12-3)', dong: '시험동', jibun: '12-3' }), '시험동 12-3');
  assert.equal(nameOf({ name: '.', dong: '시험동', jibun: '12-3' }), '시험동 12-3');
});

test('parking says nothing when the total is unknown', () => {
  assert.equal(parking(null), null);
  assert.equal(parking({ total: null, units: 100 }), null);
  assert.equal(parking({ total: 150, units: 100, above: null, below: null }), '총 150대 / 세대당 1.50대');
});

test('price limits are inclusive and in 억', () => {
  const rows = [row(0, 0), row(1, 0, { trade_last: 100001 })];
  assert.deepEqual(run([c(), c()], rows, { max: '10' }), [0]);
});

test('one result per building, led by the latest deal', () => {
  const hits = search([row(0, 0), row(0, 1, { trade_last_date: '2026-05-01' })], new Map([['1', [c()]]]), DEFAULTS);
  assert.equal(hits.length, 1);
  assert.equal(hits[0].top.m2, 84.9);
});

test('전용면적 bands use 50, 60, 85 and 135 cutoffs in search and targets', () => {
  assert.deepEqual(Object.values(AREAS).map((v) => v[2]), ['50㎡ 미만', '50~60㎡', '60~85㎡', '85~135㎡', '135㎡ 초과']);
  const sizes = [49.99, 50, 59.9, 60, 60.01, 85, 85.01, 135, 135.01];
  const list = sizes.map((m2) => c({ areas: [m2] }));
  const rows = sizes.map((_, i) => row(i, 0, { trade_med12: 60000, trade_n12: 1 }));
  const map = new Map([['1', list]]);
  const expected = {
    xs: [49.99],
    s: [50, 59.9, 60],
    m: [60.01, 85],
    l: [85.01, 135],
    xl: [135.01],
  };
  for (const [key, want] of Object.entries(expected)) {
    const inSearch = search(rows, map, { ...DEFAULTS, area: key }).map((x) => x.top.m2).sort((a, b) => a - b);
    const inTargets = targets(rows, map, { ...TARGET_DEFAULTS, area: key }).map((x) => x.rows[0].m2).sort((a, b) => a - b);
    assert.deepEqual(inSearch, want, `search ${key}`);
    assert.deepEqual(inTargets, want, `targets ${key}`);
  }
});

test('unknown parking, build year and commute never pass their filter', () => {
  const list = [c({ built: null }), c({ parking: { total: 150, units: 100 }, commute: { stations: [[0, 5]] } })];
  const rows = [row(0, 0), row(1, 0)];
  const rail = { stations: [{ name: '가' }, { name: '강남역' }], minutes: [[0, 20], [20, 0]] };
  assert.deepEqual(run(list, rows, { parking: '1' }), [1]);
  assert.deepEqual(run(list, rows, { built: '2000' }), [1]);
  assert.deepEqual(run(list, rows, { dest: '강남역', mins: '30' }, rail), [1]);
  assert.deepEqual(run(list, rows, { dest: '강남역', mins: '20' }, rail), []);
  assert.deepEqual(run(list, rows, { dest: '없는역', mins: '90' }, rail), []);
});

test('commute picks the quickest station, not the nearest', () => {
  const rail = { minutes: [[0, null, 40], [null, 0, 10], [40, 10, 0]] };
  assert.deepEqual(commuteTo({ commute: { stations: [[0, 2], [1, 9]] } }, rail, 2), { total: 19, walk: 9, ride: 10, from: 1, bus: null, estimated: false });
  assert.equal(commuteTo({ commute: { stations: [[0, 2]] } }, rail, 1), null);
});

test('a bus to a station counts when it is quicker, also without a station in walking distance', () => {
  const rail = { minutes: [[0, 30], [30, 0]] };
  const bus = { stations: [[1, 14, '143']] };
  assert.deepEqual(commuteTo({ commute: { stations: [[0, 5]], bus } }, rail, 1), { total: 14, walk: 14, ride: 0, from: 1, bus: '143', estimated: false });
  assert.equal(commuteTo({ commute: { stations: [[1, 6]], bus } }, rail, 1).bus, null);
  assert.equal(commuteTo({ commute: { stations: [], bus } }, rail, 0).total, 44);
});

test('estimated trips say so beside the number', () => {
  const rail = { minutes: [[0, 30, 20], [30, 0, 9], [20, 9, 0]], estimated: [[1], [0], []] };
  const c = { commute: { stations: [[0, 5]] } };
  assert.equal(tripTime(commuteTo(c, rail, 1)), '35분 (추정)');
  assert.equal(tripTime(commuteTo(c, rail, 2)), '25분');
  assert.equal(tripTime({ total: 14, bus: '143' }), '14분 (추정)');
});

test('a station is found with or without 역', () => {
  const rail = { stations: [{ name: '서울역' }, { name: '강남역' }] };
  assert.equal(findStation(rail, '강남'), 1);
  assert.equal(findStation(rail, '강남역'), 1);
  assert.equal(findStation(rail, '서울역'), 0);
  assert.equal(findStation(rail, '없는'), -1);
});

test('deals split into 매매, 전세, 월세 with flags', () => {
  const f = { b: [0, 1, 0], a: [0, 0, 1], d: [1, 1, 2], f: [3, 3, 4], p: [500, 1, 900], r: [0, 0, 50], x: [4, 0, 0] };
  const out = pickDeals(f, 'rent', 2026, 0);
  assert.deepEqual(out.map((d) => [d.deal, d.renewal]), [['jeonse', true], ['wolse', false]]);
  assert.equal(pickDeals({ ...f, x: [3, 0, 0] }, 'trade', 2026, 0)[0].cancelled, true);
});

test('chart maths', () => {
  assert.deepEqual([200, 1000, 20000].map(tickDigits), [2, 1, 1]);
  assert.equal(median([4, 1, 3, 2]), 2.5);
  assert.deepEqual(monthly([{ deal: 'trade', year: 2026, day: 40, price: 5 }], ['trade'], (d) => d.price), [{ m: 2026 * 12 + 1, series: { trade: { median: 5, n: 1 } } }]);
  const t = niceTicks(7000, 7000);
  assert.ok(t[0] < 7000 && t.at(-1) > 7000);
});

test('a shared link restores the filters and rejects junk', () => {
  const f = { ...DEFAULTS, deal: 'jeonse', max: '7.5', q: '테스트 단지' };
  assert.deepEqual(fromHash(`#${toHash(f, '1/a')}`), { f, open: '1/a' });
  assert.equal(fromHash('#max=abc').f.max, '');
});

test('nothing worked out from an estimated location is shown', () => {
  const c = { name: '가', lat: 37.5, lng: 127, school: { names: ['시험초'] }, commute: { stations: [[0, 5]] }, road: {}, parking: { total: 5 } };
  assert.equal(exactOnly(c), c);
  assert.deepEqual(exactOnly({ ...c, approx: true }), { name: '가', approx: true, lat: null, lng: null, school: null, commute: null, road: null, parking: { total: 5 } });
});

test('nearest station by straight line, with a readable distance', () => {
  const rail = { stations: [{ name: '가', lines: [{ name: 'A' }], lat: 37.5, lng: 127 }, { name: '나', lines: [{ name: 'B' }], lat: 37.51, lng: 127 }] };
  const near = nearestStation({ lat: 37.508, lng: 127, commute: { stations: [[0, 3], [1, 4]] } }, rail);
  assert.deepEqual([near.name, near.lines], ['나', ['B']]);
  const measured = { name: '다', lines: ['C'], m: 90 };
  assert.equal(nearestStation({ commute: { stations: [], nearest_stations: [measured] } }, rail), measured);
  assert.equal(distance(near.m), '220m');
  assert.equal(distance(1234), '1.2km');
  assert.equal(nearestStation({ lat: 37.5, lng: 127, commute: { stations: [] } }, rail), null);
});

test('세대수 names its source and is never guessed', () => {
  assert.deepEqual(households({ units: { total: 300, source: '가', date: '2026-01-01' }, parking: { units: 900 } }), { total: 300, other: null, basis: '가, 2026-01-01 기준' });
  assert.deepEqual(households({ parking: { units: 900, source: '나' } }), { total: 900, other: null, basis: '나' });
  assert.equal(households({ parking: null }), null);
});

test('가격별 검색: a price on the line belongs to the range that starts there', () => {
  assert.deepEqual([49999, 50000, 69999, 70000, 80000, 100000, 149999, 150000].map(bandOf), [0, 1, 1, 2, 3, 4, 4, 5]);
});

test('세대수 and 주차 filters count buildings without a value and can let them in', () => {
  const list = [
    c({ name: 'a', units: { total: 600 }, parking: { total: 720, units: 600 } }),
    c({ name: 'b', units: { total: 90 }, parking: null }),
    c({ name: 'd', units: { total: 700 }, parking: null }),
    c({ name: 'e', units: null, parking: null }),
  ];
  const go = (f) => search(list.map((_, i) => row(i, 0)), new Map([['1', list]]), { ...DEFAULTS, ...f });
  const got = (f) => { const x = go(f); return [x.map((y) => y.b).sort(), x.blank]; };
  assert.deepEqual(got({}), [[0, 1, 2, 3], 0]);
  assert.deepEqual(got({ units: '500' }), [[0, 2], 1]);
  assert.deepEqual(got({ units: '500', parking: '1' }), [[0], 2]);
  assert.deepEqual(got({ units: '500', parking: '1', blank: '1' }), [[0, 2, 3], 2]);
  assert.deepEqual(got({ parking: '1.5' }), [[], 3]);
});

test('가격별 검색: every 서울 구 is in exactly one region', () => {
  const all = SEOUL_GROUPS.flatMap(([, parts]) => parts);
  assert.equal(all.length, 25);
  assert.equal(new Set(all).size, 25);
});

test('가격별 검색: named areas are taken out of their 시 or 구', () => {
  const at = (sido, name, dong, apt) => groupOf({ sido, name }, { dong, name: apt });
  assert.equal(at('서울', '송파구', '장지동', '위례아이파크'), '위례');
  assert.equal(at('서울', '송파구', '장지동', '송파파인타운1단지'), '강남권');
  assert.equal(at('경기', '하남시', '학암동', null), '위례');
  assert.equal(at('서울', '송파구', '거여동', '우성르보아 위례'), '강남권');
  assert.equal(at('경기', '성남시 분당구', '백현동', '백현마을5단지'), '동판교');
  assert.equal(at('경기', '성남시 분당구', '정자동', '가'), '분당');
  assert.equal(at('경기', '용인시 수지구', '상현동', '광교상떼빌파크뷰'), '상현지구');
  assert.equal(at('경기', '용인시 기흥구', '중동', '가'), '용인시');
  assert.equal(at('경기', '부천시 원미구', '중동', '가'), '중동');
  assert.equal(at('인천', '서해구', '가정동', '가'), '서해구');
  const regions = [['경기', '성남시 분당구'], ['경기', '성남시 수정구'], ['경기', '성남시 중원구'], ['경기', '구리시'], ['경기', '화성시 동탄구'], ['경기', '화성시 병점구'], ['서울', '송파구']]
    .map(([sido, name], i) => ({ sido, name, code: String(i) }));
  const rows = groupsOf('경기', regions);
  assert.deepEqual(rows.filter((g) => !g.named).map((g) => [g.name, g.without, g.parts]), [
    ['성남시', ['서판교', '동판교', '판교대장', '분당', '위례', '복정동'], ['수정', '중원']], ['화성시', ['동탄'], []]]);
  assert.deepEqual(rows.find((g) => g.name === '분당').without, ['서판교', '동판교', '판교대장']);
  assert.ok(rows.some((g) => g.name === '구리') && rows.some((g) => g.name === '위례'));
  assert.deepEqual(regionsFor('경기', regions).length, 7);
  assert.deepEqual(groupsOf('서울', regions).map((g) => g.name), ['위례', '강남권']);
});

test('가격별 검색: one entry per building and range, from 12-month medians only', () => {
  const list = [c({ areas: [59, 60, 84], units: { total: 500 } }), c({ areas: [84], units: null, parking: null })];
  const t = (b, a, med, n) => ({ region: '1', b, a, trade_med12: med, trade_n12: n, trade_last: med, trade_last_date: '2026-10-01' });
  const rows = [t(0, 0, 60000, 2), t(0, 1, 65000, 5), t(0, 2, 90000, 1), t(1, 0, 60000, 4), { ...t(1, 0, null, 0), trade_last: 60000 }];
  const go = (f) => targets(rows, new Map([['1', list]]), { ...TARGET_DEFAULTS, ...f }).map((x) => [x.key, x.band, x.n, x.low]);
  assert.deepEqual(go({}), [['1/0', 1, 7, 60000], ['1/1', 1, 4, 60000], ['1/0', 3, 1, 90000]]);
  assert.deepEqual(go({ units: '300' }).map((x) => x[0]), ['1/0', '1/0']);
  assert.deepEqual(go({ deals: '5' }), [['1/0', 1, 7, 60000]]);
  assert.deepEqual(go({ order: 'units' }).at(-1)[0], '1/1');
  rows.push({ region: '1', b: 1, a: 0, jeonse_med12: 48000, jeonse_n12: 3, jeonse_last: 50000, jeonse_last_date: '2026-11-01' });
  assert.deepEqual(go({ deal: 'jeonse' }), [['1/1', 0, 3, 48000]]);
});

test('가격별 검색: blank counts only qualifying 12-month traded buildings missing 세대수 or 주차', () => {
  const list = [
    c({ areas: [84], built: 2015, units: { total: 500 }, parking: { total: 600, units: 500 } }), // 0: passes
    c({ areas: [84], built: 2015, units: { total: 500 }, parking: null }), // 1: missing parking only
    c({ areas: [84], built: 2015, units: null, parking: null }), // 2: missing both (2 deals)
    c({ areas: [84], built: 2015, units: { total: 100 }, parking: null }), // 3: fails known units >= 300
    c({ areas: [84], built: 2005, units: null, parking: null }), // 4: fails built >= 2010
    c({ areas: [59], built: 2015, units: null, parking: null }), // 5: fails area filter
    c({ areas: [84], built: 2015, units: null, parking: null }), // 6: fails deals >= 3
    c({ areas: [84], built: 2015, units: null, parking: null }), // 7: no 12m trade
  ];
  const t = (b, n, med = 60000) => ({ region: '1', b, a: 0, trade_med12: med, trade_n12: n, trade_last: med, trade_last_date: '2026-10-01' });
  const rows = [t(0, 4), t(1, 4), t(2, 3), t(3, 4), t(4, 4), t(5, 4), t(6, 1), t(7, 0, null)];
  const map = new Map([['1', list]]);
  const got = targets(rows, map, { ...TARGET_DEFAULTS, units: '300', parking: '1', built: '2010', area: 'm', deals: '3' });
  assert.deepEqual(got.map((x) => x.key), ['1/0']);
  assert.equal(got.blank, 2);
  // With two price bands on the same missing building, blank still counts unique buildings.
  const twoBands = [
    c({ areas: [59, 84], built: 2015, units: null, parking: null }),
  ];
  const twoRows = [
    { region: '1', b: 0, a: 0, trade_med12: 40000, trade_n12: 2, trade_last: 40000, trade_last_date: '2026-10-01' },
    { region: '1', b: 0, a: 1, trade_med12: 80000, trade_n12: 2, trade_last: 80000, trade_last_date: '2026-10-01' },
  ];
  assert.equal(targets(twoRows, new Map([['1', twoBands]]), { ...TARGET_DEFAULTS, units: '300' }).blank, 1);
});

test('a 단지 split between schools says so, with its 동', () => {
  const school = { names: ['가초', '나초'], split: true, by: [{ names: ['가초'], count: 2, buildings: ['101', '102동'] }, { names: ['나초'], count: 1, buildings: [] }] };
  assert.equal(schoolName(school), '가초, 나초 (동마다 다름)');
  assert.deepEqual(schoolSplit(school), ['가초: 101동, 102동 (건물 2개)', '나초: (건물 1개)']);
  assert.equal(schoolName({ names: ['가초', '나초'] }), '가초, 나초 (공동통학구역)');
  assert.equal(schoolName(null), null);
});

// Made-up amounts, 만원.
const buyer = (o) => ({ buyer: 'none', home: 'family', kids: 0, newlywed: false, birth: false, cash: 50000, moving: 0, assets: 30000, income: 9000, single: null,
  debts: 0, interest: 0, rate: 5, years: 30, type: 'variable', ...o });
const seoul = { regulated: true, deduct: 5500 };
const incheon = { regulated: false, deduct: 4800 };

test('예산 검토: monthly payment, DSR and DTI', () => {
  // 1억 at 6% over 30 years is 59.955만 a month.
  assert.equal(payment(10000, 6, 30).toFixed(3), '59.955');
  assert.equal(payment(12000, 0, 10), 100);
  // At the limit, a year of payments at the stressed rate is 40% of the income.
  assert.ok(Math.abs(payment(dsrLimit(buyer()), 8, 30) * 12 - 3600) < 1e-6);
  assert.equal(dsrLimit(buyer({ debts: 3600 })), 0);
  // The DTI has no stress rate and counts only the interest of other loans.
  const { limits } = bankLoan(buyer({ debts: 1000, interest: 300 }), incheon, 50000);
  assert.ok(Math.abs(payment(limits.dti, 5, 30) * 12 - (5400 - 300)) < 1e-6);
});

test('예산 검토: stress rate by loan type and term', () => {
  assert.deepEqual(['variable', 'mixed5', 'mixed10', 'reset5', 'reset10', 'fixed'].map((t) => stressRate(t, 30)), [3, 2.4, 1.8, 1.2, 0.9, 0]);
  assert.equal(stressRate('mixed5', 15), 1.8);
  assert.equal(stressRate('reset10', 10), 0);
});

test('예산 검토: LTV by buyer and place, the cap by price, and the limit that decides', () => {
  const at = (who, place, price) => bankLoan(buyer({ buyer: who, income: 100000 }), place, price);
  assert.deepEqual(['none', 'first', 'modest', 'moving', 'owner', 'owners'].map((w) => [at(w, seoul, 50000).ltv, at(w, incheon, 50000).ltv]), [[40, 70], [70, 70], [40, 70], [40, 70], [0, 0], [0, 0]]);
  assert.deepEqual([150000, 150001, 250000, 250001].map((x) => at('none', seoul, x).limits.cap), [60000, 40000, 40000, 20000]);
  const modest = buyer({ buyer: 'modest', income: 9000 });
  assert.deepEqual([bankLoan(modest, seoul, 90000).ltv, bankLoan(modest, seoul, 90001).ltv], [60, 40]);
  assert.deepEqual([at('none', seoul, 50000).by, at('first', seoul, 120000).by, bankLoan(buyer({ income: 3000 }), incheon, 90000).by], ['ltv', 'cap', 'dsr']);
});

test('예산 검토: taxes and fees', () => {
  // Taxes and the 중개보수 only: the bond and the 등기 비용 have a test of their own.
  const at = (o, place, price, m2 = 84) => { const c = costsOf(buyer(o), place, price, m2); return { ...c, total: c.total - c.bond.cost - c.registry }; };
  const near = (x, y) => assert.ok(Math.abs(x - y) < 0.01, `${x} is not ${y}`);
  assert.deepEqual([60000, 70000, 75000, 90000, 90001].map((x) => at({}, seoul, x).rate), [1, 1.6667, 2, 3, 3]);
  // 5억: 취득세 500, 지방교육세 50, 중개보수 200 and its 부가세 20.
  near(at({}, seoul, 50000).total, 770);
  near(at({}, seoul, 50000, 100).rural, 100);
  // 생애최초 takes off 200, and the 지방교육세 on it.
  near(at({ buyer: 'first' }, seoul, 50000).total, 550);
  assert.equal(at({ buyer: 'first' }, seoul, 120001).relief, 0);
  assert.equal(at({ buyer: 'first', birth: true }, seoul, 50000).relief, 500);
  assert.deepEqual([at({ buyer: 'owner' }, seoul, 50000).rate, at({ buyer: 'owner' }, incheon, 50000).rate, at({ buyer: 'owners' }, seoul, 50000).rate, at({ buyer: 'owners' }, incheon, 50000).rate], [8, 1, 12, 8]);
  assert.deepEqual([19999, 20000, 90000, 120000, 150000].map((x) => at({}, seoul, x).percent), [0.5, 0.4, 0.5, 0.6, 0.7]);
  near(at({}, seoul, 19000).fee, 88);
});

test('예산 검토: 채권 할인료 and 등기 비용', () => {
  const near = (x, y) => assert.ok(Math.abs(x - y) < 0.01, `${x} is not ${y}`);
  const at = (o, place, price) => costsOf(buyer(o), place, price, 84);
  // 5억 at 69%: 시가표준액 3.45억, 26/1000 in 서울 and 21/1000 elsewhere, 13.8% of it lost.
  const a = at({}, { regulated: true, metro: true }, 50000);
  near(a.bond.value, 34500); near(a.bond.bond, 897); near(a.bond.cost, 897 * 0.138);
  near(at({}, { regulated: false, metro: false }, 50000).bond.bond, 724.5);
  // Below 2천만원 of 시가표준액 nothing is bought.
  assert.equal(at({}, { regulated: false, metro: true }, 2800).bond.bond, 0);
  // 법무사 보수 of the table: 5억 is 600,000원, plus 40,000원 for the bond and 10% 부가세, plus 10,000원 filing.
  // plus half of the 인지세 15만원 of a contract between 1억 and 10억.
  near(a.registry, 70.4 + 1 + 7.5);
  near(at({}, { regulated: true, metro: true }, 90000).stamp, 7.5);
  // A quote typed in replaces the table.
  near(costsOf({ ...buyer({}), scrivener: 80 }, { regulated: true, metro: true }, 50000, 84).registry, 88.5);
  near(costsOf({ ...buyer({}), discount: 0 }, { regulated: true, metro: true }, 50000, 84).bond.cost, 0);
});

test('예산 검토: the highest price is the last one that cash and loan cover with all costs', () => {
  for (const cash of [0, 5000, 31000, 97000, 111000]) for (const income of [0, 3000, 9000, 60000]) for (const who of Object.keys(RULES.buyers)) for (const place of [seoul, incheon]) for (const m2 of [84, 120]) {
    const p = buyer({ cash, income, buyer: who, moving: 500 });
    const ok = (price) => budget(p, place, price, m2, bankLoan(p, place, price).loan).ok;
    const price = maxPrice(p, place, m2, (x) => bankLoan(p, place, x).loan);
    const note = JSON.stringify([p, place, price]);
    if (price) assert.ok(ok(price), note);
    for (const more of [1, 500, 20000, 100000]) assert.ok(!ok(price + more), note);
    for (const less of [1, 500, 20000]) if (price > less) assert.ok(ok(price - less), note);
  }
  const p = buyer({ cash: 10000 });
  const b = budget(p, seoul, 60000, 84, 20000);
  assert.ok(!b.ok && Math.abs(b.short - (60000 + b.costs.total - 30000)) < 0.01);
});

test('디딤돌: each condition, the product and its amounts', () => {
  const d = (o) => didimdol(buyer({ income: 5500, ...o }));
  const failed = (o) => d(o).checks.filter((x) => x.ok === false).map((x) => x.name);
  assert.deepEqual([d({}).ok, d({}).cap, d({}).home.price, d({}).rate], [true, 20000, 50000, 3.8]);
  assert.deepEqual([d({ buyer: 'first' }).cap, d({ kids: 2 }).cap, d({ kids: 2 }).home.price], [24000, 32000, 60000]);
  assert.deepEqual([failed({ income: 6001 }), failed({ buyer: 'first', income: 7000 }), failed({ kids: 2, income: 7001 }), failed({ newlywed: true, income: 8500 })], [['소득'], [], ['소득'], []]);
  assert.deepEqual([failed({ assets: 51101 }), failed({ buyer: 'owner' }), failed({ home: 'alone' })], [['순자산'], ['무주택'], ['단독세대주']]);
  assert.deepEqual([d({ home: 'alone30' }).cap, d({ home: 'alone30' }).home], [15000, { price: 30000, m2: 60 }]);
  // An answer that is missing is asked for, not failed.
  assert.deepEqual([d({ assets: null }).ok, d({ assets: null }).open], [true, true]);
  // 신혼: the applicant's own income can count, at the highest rate and 0.3 more.
  assert.deepEqual([failed({ newlywed: true, income: 11000, single: 6001 }), failed({ newlywed: true, income: 11000, single: 6000 }), d({ newlywed: true, income: 11000, single: 6000 }).rate, d({ newlywed: true, income: 11000, single: 6000 }).income], [['소득'], [], 4.45, 6000]);
  assert.deepEqual([d({ newlywed: true, buyer: 'first' }).name, d({ newlywed: true, buyer: 'first' }).rate], ['신혼부부전용 디딤돌', 3.5]);
  const birth = d({ birth: true, income: 12000 });
  assert.deepEqual([birth.name, birth.cap, birth.home.price, birth.rate, birth.ok], ['신생아 특례 디딤돌', 40000, 90000, 3.5, true]);
  assert.deepEqual([failed({ birth: true, income: 19000, single: 13001 }), failed({ birth: true, income: 19000, single: 10000 }), failed({ birth: true, income: 20001, single: 10000 })], [['소득'], [], ['소득']]);
  assert.deepEqual([failed({ birth: true, income: 19000, single: 5000 }), failed({ birth: true, income: 15000, single: 0 }), failed({ birth: true, income: 19000, single: 6000 })], [['소득'], ['소득'], []]);
  assert.equal(d({ years: 25 }).years, 20);
});

test('디딤돌: 방공제, DTI and the price limit', () => {
  const p = buyer({ income: 5500, kids: 2 });
  const d = didimdol(p);
  assert.deepEqual([didimLoan(p, d, seoul, 40000).loan, didimLoan(p, d, seoul, 40000).by], [22500, 'ltv']);
  assert.equal(didimLoan(p, d, seoul, 60001).loan, 0);
  const birth = buyer({ income: 12000, birth: true });
  assert.equal(didimLoan(birth, didimdol(birth), seoul, 40000).loan, 28000);
  const low = buyer({ income: 4000 });
  assert.equal(didimLoan(low, didimdol(low), seoul, 20000).loan, 14000);
  assert.deepEqual([['서울', '중구'], ['인천', '연수구'], ['인천', '강화군'], ['경기', '용인시 수지구'], ['경기', '광주시'], ['경기', '가평군']].map(([sido, name]) => deductOf({ sido, name })), [5500, 4800, 2500, 4800, 2800, 2500]);
});

test('예산 검토: homes within reach depend on place and size, and nothing is hidden before a budget is given', () => {
  assert.ok(isRegulated({ sido: '서울', name: '중구' }) && isRegulated({ sido: '경기', name: '용인시 기흥구' }));
  assert.ok(!isRegulated({ sido: '경기', name: '용인시 처인구' }) && !isRegulated({ sido: '인천', name: '연수구' }));
  const form = { buyer: 'none', home: 'family', kids: '0', newlywed: '', birth: '', cash: '30000', costs: '600', repair: '400', assets: '', income: '20000', single: '', debts: '500', interest: '', type: 'variable', rate: '', years: '30', price: '' };
  assert.equal(readMoney({ ...form, cash: '' }), null);
  const p = readMoney(form);
  assert.deepEqual([p.cash, p.moving, p.assets, p.interest], [30000, 1000, null, 500]);
  const regions = [{ code: '1', sido: '서울', name: '중구' }, { code: '2', sido: '인천', name: '연수구' }];
  const complexes = new Map([['1', [{ areas: [84, 120] }]], ['2', [{ areas: [84, 120] }]]]);
  const top = (place, m2) => maxPrice(p, place, m2, (x) => bankLoan(p, place, x).loan);
  const rows = [['1', 0, seoul, 84], ['1', 1, seoul, 120], ['2', 0, incheon, 84]].flatMap(([region, a, place, m2]) => [0, 1].map((more) => ({ region, b: 0, a, trade_med12: top(place, m2) + more, fits: !more })));
  assert.deepEqual(withinReach([...rows, { region: '1', b: 0, a: 0, trade_med12: null }], regions, complexes, p), rows.filter((x) => x.fits));
  assert.ok(top(seoul, 120) < top(seoul, 84) && top(seoul, 84) < top(incheon, 84));
  assert.equal(withinReach(rows, regions, complexes, null), rows);
  assert.deepEqual([0, 1, 29, 30, 500].map((n) => stepOf(n)?.[0]), [undefined, 1, 1, 30, 400]);
});

test('예산 검토: every named area and 서울 group has an outline', () => {
  const { areas } = JSON.parse(readFileSync(new URL('../site/map/areas.json', import.meta.url)));
  const names = areas.map((a) => a.name);
  assert.equal(new Set(names).size, names.length);
  for (const [name] of [...NAMED_AREAS, ...SEOUL_GROUPS]) assert.ok(names.includes(name), name);
});
