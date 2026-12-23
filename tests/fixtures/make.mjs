// Writes FAKE data in the format of docs/PLAN.md section 6, for development and tests only.
// Every name says so, and meta.fixture makes the page show a warning. Never deploy this.
import { mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';

let seed = 1;
const rnd = () => ((seed = (seed * 48271) % 2147483647) / 2147483647);
const int = (a, b) => a + Math.floor(rnd() * (b - a + 1));
const median = (v) => { const s = [...v].sort((a, b) => a - b); return s.length ? s[s.length >> 1] : null; };
const iso = (y, d) => new Date(Date.UTC(y, 0, d)).toISOString().slice(0, 10);

export function make(out, { enriched = true } = {}) {
  seed = 1;
  rmSync(out, { recursive: true, force: true });
  const write = (p, v) => { mkdirSync(dirname(join(out, p)), { recursive: true }); writeFileSync(join(out, p), JSON.stringify(v)); };
  const regions = [['99001', '시험가구', 37.50, 127.04], ['99002', '시험나구', 37.55, 126.95], ['99003', '시험다구', 37.60, 127.06]]
    .map(([code, name, lat, lng]) => ({ code, name, sido: '시험시', center: [lat, lng], merged: [] }));
  const all = [...regions, { code: '99004', name: '미수집구', sido: '시험시', center: [37.45, 126.9], merged: [] }];
  const cols = ['region', 'b', 'a', 'trade_last', 'trade_last_date', 'trade_med12', 'trade_n12', 'jeonse_last', 'jeonse_last_date', 'jeonse_med12', 'jeonse_n12',
    'wolse_last_dep', 'wolse_last_rent', 'wolse_last_date', 'wolse_med12_dep', 'wolse_med12_rent', 'wolse_n12'];
  const rows = [];
  const coverage = {};
  const names = ['삼성역', '강남역', '종각역', '시험1역', '시험2역', '시험3역'];

  for (const r of regions) {
    const complexes = Array.from({ length: 40 }, (_, i) => {
      const areas = [59.97, 84.99, 114.5].slice(0, int(1, 3));
      const known = enriched && i % 5 !== 0; // some buildings stay without extra data
      return {
        id: `${r.code}-${i}`, type: 'apt', ...(i % 7 === 3 && { mixed: true }), name: `테스트단지 ${r.name[2]}${i + 1}`, dong: `시험${(i % 4) + 1}동`, jibun: `${i + 1}`,
        lat: known ? r.center[0] + (rnd() - 0.5) * 0.03 : null, lng: known ? r.center[1] + (rnd() - 0.5) * 0.04 : null,
        built: int(1985, 2024), areas, units: { total: int(200, 700), source: '시험 자료', date: '2026-12-01', ...(i % 6 === 4 && { other: { total: 999, source: '다른 시험 자료' } }) }, ...(known && { point: i % 4 ? 'official' : 'shop' }), ...(known && i % 11 === 1 && { approx: true }), ...(known && { supply: areas.map((m) => +(m * 1.32).toFixed(2)) }),
        parking: known ? { total: int(200, 900), above: null, below: int(100, 200), units: int(200, 700), source: '시험 자료' } : null,
        school: known ? { names: i % 7 ? ['시험초등학교'] : ['시험초등학교', '예시초등학교'], basis: '시험 자료',
          ...(i === 7 && { split: true, by: [{ names: ['시험초등학교'], count: 3, buildings: ['101', '102동'] }, { names: ['예시초등학교'], count: 2, buildings: [] }] }),
          ...(i === 4 && { near: ['예시초등학교'] }) } : null,
        commute: known ? { ...(i % 3 && { nearest_stations: [{ name: '시험1역', line: '시험선', lines: ['시험선', '시험2선'], m: 412 }] }), stations: [[3 + (i % 3), int(3, 15)], [3 + ((i + 1) % 3), int(10, 25)]],
          bus: i % 2 ? { stops: [{ name: '시험정류장', no: '99-001', m: 180, walk: 3, routes: i % 5 === 3 ? null : [{ name: '시험1', every: 8 }, { name: '시험2', every: null }] }], stations: [[1, 14, '시험1']], stops_basis: '시험 자료, 2026-12-01 기준', basis: '시험 자료' } : null } : null,
        road: known ? { near: [{ name: '시험대로', m: int(50, 900) }], drive: [{ to: '강남역', peak: int(30, 60), offpeak: int(15, 29) }], note: i % 3 ? null : '시험용 안내 문장입니다.', basis: '시험 자료' } : null,
      };
    });
    const base = complexes.map(() => int(50000, 180000));
    const log = new Map();
    const n = { trade: 0, rent: 0 };
    for (let year = 2017; year <= 2026; year++) {
      for (const kind of ['trade', 'rent']) {
        const f = { b: [], a: [], d: [], f: [], p: [], x: [], ...(kind === 'rent' && { r: [] }) };
        for (let i = 0; i < (kind === 'trade' ? 400 : 900); i++) {
          const b = int(0, 38); // the last building never trades
          const a = int(0, complexes[b].areas.length - 1);
          const full = base[b] * (complexes[b].areas[a] / 84.99) * (0.6 + (year - 2017) * 0.05) * (0.93 + rnd() * 0.14);
          const wolse = kind === 'rent' && rnd() < 0.4;
          const p = Math.round((full * (kind === 'trade' ? 1 : wolse ? 0.2 : 0.55)) / 100) * 100;
          const x = kind === 'trade' ? (rnd() < 0.04 ? 1 : 0) + (rnd() < 0.05 ? 2 : 0) : rnd() < 0.3 ? 4 : 0;
          const d = int(1, year === 2026 ? 350 : 365);
          f.b.push(b); f.a.push(a); f.d.push(d); f.f.push(int(1, 30)); f.p.push(p); f.x.push(x);
          const rent = wolse ? int(5, 40) * 10 : 0;
          if (kind === 'rent') f.r.push(rent);
          n[kind]++;
          if (x & 1) continue;
          const key = `${b}/${a}`;
          if (!log.has(key)) log.set(key, { trade: [], jeonse: [], wolse: [] });
          log.get(key)[kind === 'trade' ? 'trade' : wolse ? 'wolse' : 'jeonse'].push({ date: iso(year, d), p, rent });
        }
        write(`deals/apt/${kind}/${r.code}/${year}.json`, f);
      }
    }
    for (const [key, v] of log) {
      const [b, a] = key.split('/').map(Number);
      const s = {};
      for (const k of ['trade', 'jeonse', 'wolse']) {
        v[k].sort((x, y) => x.date.localeCompare(y.date));
        const year = v[k].filter((x) => x.date > '2025-12-16');
        s[k] = { last: v[k].at(-1), med: median(year.map((x) => x.p)), rent: median(year.map((x) => x.rent)), n: year.length };
      }
      rows.push([r.code, b, a, s.trade.last?.p ?? null, s.trade.last?.date ?? null, s.trade.med, s.trade.n,
        s.jeonse.last?.p ?? null, s.jeonse.last?.date ?? null, s.jeonse.med, s.jeonse.n,
        s.wolse.last?.p ?? null, s.wolse.last?.rent ?? null, s.wolse.last?.date ?? null, s.wolse.med, s.wolse.rent, s.wolse.n]);
    }
    write(`complexes/${r.code}.json`, { complexes });
    coverage[r.code] = { from: '2017-01', to: '2026-12', ...n };
  }
  write('complexes/99004.json', { complexes: [] });
  // As in the real build, not every region has a centre.
  write('regions.json', { regions: all.map((r, i) => (i === 0 ? r : { ...r, center: null })) });
  write('summary/apt/99.json', { cols, rows });
  // 오피스텔: one small region, partly without a name.
  const complexes = Array.from({ length: 5 }, (_, i) => ({ id: `99001-offi${i}`, type: 'offi', name: i % 2 ? null : `테스트오피스텔 ${i + 1}`,
    dong: '시험1동', jibun: `${i + 1}-1`, lat: null, lng: null, built: 2015, areas: [29.5], parking: null, school: null, commute: null, road: null }));
  write(`complexes/offi/99001.json`, { complexes });
  write(`summary/offi/99.json`, { cols, rows: complexes.map((_, b) => ['99001', b, 0, 20000 + b * 1000, '2026-03-01', 20000 + b * 1000, 1, ...Array(10).fill(null)]) });
  const f = { b: [0, 1, 2, 3, 4], a: [0, 0, 0, 0, 0], d: [60, 60, 60, 60, 60], f: [2, -1, 3, 4, 5], p: [20000, 21000, 22000, 23000, 24000], x: [0, 0, 0, 0, 0] };
  write(`deals/offi/trade/99001/2026.json`, f);
  write(`deals/offi/rent/99001/2026.json`, { b: [], a: [], d: [], f: [], p: [], x: [], r: [] });
  const one = { 99001: { from: '2026-01', to: '2026-12', trade: 5, rent: 0 } };
  if (enriched) write('commute/rail.json', { basis: '시험 자료이며 실제 소요 시간이 아닙니다.',
    stations_basis: '시험 자료, 2026-12-01 기준', stations: names.map((name, i) => ({ name, lat: 37.5 + i * 0.02, lng: 127.04, lines: [{ name: '시험선', peak: 4, offpeak: null }] })),
    estimated: names.map((_, i) => (i === 0 ? [] : [0])),
    minutes: names.map((_, i) => names.map((_, j) => (i === j ? 0 : Math.abs(i - j) * 9))) });
  write('meta.json', { built_at: '2026-12-23T00:00:00Z', fixture: true, coverage: { apt: coverage, offi: one } });
}
