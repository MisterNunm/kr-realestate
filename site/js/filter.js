import { households, nameOf, perUnit } from './format.js';

export const DEFAULTS = {
  type: 'apt', deal: 'trade', sido: '서울', region: '', dong: '', q: '',
  min: '', max: '', rentMax: '', area: '', built: '', units: '', parking: '', blank: '', dest: '', mins: '', sort: 'recent',
};

// 전용면적 bands in ㎡: [from, below)
export const AREAS = {
  xs: [0, 50, '50㎡ 미만'],
  s: [50, 60.01, '50~60㎡'],
  m: [60.01, 85.01, '60~85㎡'],
  l: [85.01, 135.01, '85~135㎡'],
  xl: [135.01, Infinity, '135㎡ 초과'],
};

export const KEY_STATIONS = ['삼성역', '강남역', '종각역'];

/** Finds a station by name, with or without the closing 역. Returns -1 when unknown. */
export function findStation(rail, name) {
  const exact = rail.stations.findIndex((s) => s.name === name);
  return exact >= 0 ? exact : rail.stations.findIndex((s) => s.name === `${name}역`);
}

/** Straight-line metres between two places with lat and lng. */
export function metres(a, b) {
  const rad = Math.PI / 180;
  const h = Math.sin(((b.lat - a.lat) * rad) / 2) ** 2
    + Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(((b.lng - a.lng) * rad) / 2) ** 2;
  return 2 * 6371008.8 * Math.asin(Math.sqrt(h));
}

/** The station closest in a straight line, as {name, lines, m}, or null when none is listed for this building. */
export function nearestStation(c, rail) {
  const measured = c.commute?.nearest_stations?.[0];
  if (measured) return measured;
  const all = (c.commute?.stations ?? []).map(([i]) => ({ name: rail.stations[i].name, lines: rail.stations[i].lines.map((l) => l.name), m: metres(c, rail.stations[i]) }));
  return all.length ? all.reduce((a, b) => (b.m < a.m ? b : a)) : null;
}

export const hasTransit = (c) => !!(c.commute?.stations?.length || c.commute?.bus?.stations?.length);

/** Total minutes. Bus trips and lines without a timetable are estimates and say so beside the number. */
export const tripTime = (trip) => `${trip.total}분${trip.bus || trip.estimated ? ' (추정)' : ''}`;

/** Quickest way to a station, on foot or by one bus and then by rail. Null when it cannot be worked out. */
export function commuteTo(c, rail, dest) {
  if (!rail || !c.commute) return null;
  let best = null;
  // For a bus, `walk` is the whole estimated trip to the station: walk, wait and ride.
  for (const [from, walk, bus = null] of [...(c.commute.stations ?? []), ...(c.commute.bus?.stations ?? [])]) {
    const ride = from === dest ? 0 : rail.minutes[from]?.[dest];
    if (ride == null) continue;
    if (!best || walk + ride < best.total) best = { total: walk + ride, walk, ride, from, bus, estimated: !!rail.estimated?.[from]?.includes(dest) };
  }
  return best;
}

export const lastPrice = (row, deal) => (deal === 'wolse' ? row.wolse_last_dep : row[`${deal}_last`]);
export const lastDate = (row, deal) => row[`${deal}_last_date`];

/**
 * Returns one entry per building, holding the areas that match.
 * A building with an unknown value never passes a filter on that value, except that `f.blank` lets buildings without
 * 세대수 or 주차 through. Those left out only for that reason are counted in `hits.blank`.
 */
export function search(rows, complexesByRegion, f, rail = null) {
  const dest = rail && f.dest ? findStation(rail, f.dest) : -1;
  const band = AREAS[f.area];
  const min = f.min === '' ? null : f.min * 10000;
  const max = f.max === '' ? null : f.max * 10000;
  const q = f.q.replace(/\s/g, '').toLowerCase();
  const found = new Map();
  const blank = new Set();

  for (const row of rows) {
    if (f.region && row.region !== f.region) continue;
    const c = complexesByRegion.get(row.region)?.[row.b];
    if (!c) continue;
    const price = lastPrice(row, f.deal);
    if (price == null) continue;
    if (min != null && price < min) continue;
    if (max != null && price > max) continue;
    if (f.deal === 'wolse' && f.rentMax !== '' && row.wolse_last_rent > +f.rentMax) continue;
    const m2 = c.areas[row.a];
    if (band && !(m2 >= band[0] && m2 < band[1])) continue;
    if (f.dong && c.dong !== f.dong) continue;
    if (q && !`${nameOf(c)}${(c.alt ?? []).join('')}${c.dong}`.replace(/\s/g, '').toLowerCase().includes(q)) continue;
    if (f.built && !(c.built >= +f.built)) continue;
    const units = f.units ? households(c)?.total : null;
    const cars = f.parking ? perUnit(c.parking) : null;
    if (units != null && units < +f.units) continue;
    if (cars != null && cars < +f.parking) continue;
    let trip = null;
    if (f.dest && f.mins) {
      trip = commuteTo(c, rail, dest);
      if (!trip || trip.total > +f.mins) continue;
    }

    const key = `${row.region}/${row.b}`;
    if ((f.units && units == null) || (f.parking && cars == null)) {
      blank.add(key);
      if (!f.blank) continue;
    }
    let hit = found.get(key);
    if (!hit) found.set(key, (hit = { key, region: row.region, b: row.b, c, trip, rows: [] }));
    hit.rows.push({ ...row, m2, price, date: lastDate(row, f.deal) });
  }

  const hits = [...found.values()];
  for (const hit of hits) {
    hit.rows.sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : a.m2 - b.m2));
    hit.top = hit.rows[0];
  }
  hits.sort(SORTS[f.sort] ?? SORTS.recent);
  hits.blank = blank.size;
  return hits;
}

const tie = (a, b) => nameOf(a.c).localeCompare(nameOf(b.c), 'ko');
export const SORTS = {
  recent: (a, b) => b.top.date.localeCompare(a.top.date) || tie(a, b),
  low: (a, b) => a.top.price - b.top.price || tie(a, b),
  high: (a, b) => b.top.price - a.top.price || tie(a, b),
  built: (a, b) => (b.c.built ?? 0) - (a.c.built ?? 0) || tie(a, b),
};

export function toHash(f, open) {
  const p = new URLSearchParams();
  for (const k of Object.keys(DEFAULTS)) if (f[k] !== DEFAULTS[k]) p.set(k, f[k]);
  if (open) p.set('id', open);
  return p.toString();
}

export function fromHash(hash) {
  const p = new URLSearchParams(hash.replace(/^#/, ''));
  const f = { ...DEFAULTS };
  for (const k of Object.keys(DEFAULTS)) if (p.has(k)) f[k] = p.get(k);
  for (const k of ['min', 'max', 'rentMax', 'built', 'units', 'parking', 'mins']) if (f[k] !== '' && !(+f[k] >= 0)) f[k] = '';
  return { f, open: p.get('id') };
}
