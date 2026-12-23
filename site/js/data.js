// Reads the static files described in docs/PLAN.md section 6.
const BASE = 'data/';
const cache = new Map();
let version = '';

export class MissingFile extends Error {}

async function get(path) {
  if (!cache.has(path)) {
    const load = fetch(`${BASE}${path}${version}`).then((res) => {
      if (res.status === 404) throw new MissingFile(path);
      if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
      return res.json();
    });
    cache.set(path, load);
    load.catch(() => cache.delete(path)); // allow a retry
  }
  return cache.get(path);
}

export async function loadIndex() {
  const res = await fetch(`${BASE}meta.json`, { cache: 'no-cache' });
  if (res.status === 404) throw new MissingFile('meta.json');
  if (!res.ok) throw new Error(`meta.json: HTTP ${res.status}`);
  const meta = await res.json();
  // Building indexes are positions, so files from two builds must never mix.
  version = `?v=${encodeURIComponent(meta.built_at)}`;
  const { regions } = await get('regions.json');
  return { meta, regions };
}

/** The page shows no estimated locations, nor anything worked out from one. */
export const exactOnly = (c) => (c.approx ? { ...c, lat: null, lng: null, school: null, commute: null, road: null } : c);

export const loadComplexes = async (type, code) =>
  (await get(`complexes/${type === 'apt' ? '' : `${type}/`}${code}.json`)).complexes.map(exactOnly);

/** Newer average rates, or null while none have been collected. */
export const loadRates = () => get('rates.json').catch(() => null);

/** Outlines of the areas in groups.js. Part of the page, not of the collected data. */
export async function loadAreas() {
  const res = await fetch('map/areas.json', { cache: 'no-cache' });
  if (!res.ok) throw new Error(`areas.json: HTTP ${res.status}`);
  return res.json();
}

export const loadRail = () => get('commute/rail.json');

/** One file per 시도 (first two digits of the region codes), or a single file from older builds. */
export async function loadSummary(type, codes) {
  const sidos = [...new Set(codes.map((c) => c.slice(0, 2)))];
  try {
    return (await Promise.all(sidos.map((x) => readSummary(`summary/${type}/${x}.json`)))).flat();
  } catch (e) {
    if (e instanceof MissingFile) return readSummary(`summary/${type}.json`);
    throw e;
  }
}

async function readSummary(path) {
  const { cols, rows } = await get(path);
  return rows.map((r) => Object.fromEntries(cols.map((c, i) => [c, r[i]])));
}

/** Every deal of one building, newest first. Throws if a year that should exist fails to load. */
export async function loadDeals(coverage, type, code, buildingIndex) {
  const from = +coverage.from.slice(0, 4);
  const to = +coverage.to.slice(0, 4);
  const jobs = [];
  for (let year = from; year <= to; year++) {
    for (const kind of ['trade', 'rent']) {
      jobs.push(
        get(`deals/${type}/${kind}/${code}/${year}.json`).then((f) => pickDeals(f, kind, year, buildingIndex)),
      );
    }
  }
  const deals = (await Promise.all(jobs)).flat();
  return deals.sort((a, b) => b.year - a.year || b.day - a.day);
}

export function pickDeals(f, kind, year, buildingIndex) {
  const out = [];
  for (let i = 0; i < f.b.length; i++) {
    if (f.b[i] !== buildingIndex) continue;
    const rent = kind === 'rent' ? f.r[i] : 0;
    out.push({
      deal: kind === 'trade' ? 'trade' : rent > 0 ? 'wolse' : 'jeonse',
      a: f.a[i], year, day: f.d[i], floor: f.f[i], price: f.p[i], rent,
      cancelled: !!(f.x[i] & 1), direct: !!(f.x[i] & 2), renewal: !!(f.x[i] & 4),
    });
  }
  return out;
}
