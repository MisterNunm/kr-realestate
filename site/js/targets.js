// The 매수 후보 tab: 지역 x 가격대, from real 매매 deals of the last 12 months. No score of our own.
import { $, foldFilters, h } from './dom.js';
import { AREAS, commuteTo, findStation, nearestStation, tripTime } from './filter.js';
import { areaShort, count, distance, households, money, nameOf, NONE, perUnit, schoolName, TYPE_NAMES } from './format.js';
import { bandOf, BANDS, groupOf, groupsOf } from './groups.js';

export const TARGET_DEFAULTS = {
  type: 'apt', sido: '서울', group: '', band: '', gu: '', area: '', built: '', units: '', parking: '', station: '', deals: '', dest: '', mins: '', order: 'deals',
};
const PAGE = 50;

/**
 * One entry per building and price range, holding its areas whose 12-month median 매매 price is in that range.
 * A building with an unknown value never passes a filter on that value.
 */
export function targets(rows, complexesByRegion, f, rail = null) {
  const area = AREAS[f.area];
  const dest = rail && f.dest ? findStation(rail, f.dest) : -1;
  const found = new Map();
  const checked = new Map();
  for (const row of rows) {
    if (!row.trade_n12 || row.trade_med12 == null) continue;
    const c = complexesByRegion.get(row.region)?.[row.b];
    if (!c) continue;
    const m2 = c.areas[row.a];
    if (area && !(m2 >= area[0] && m2 < area[1])) continue;
    const building = `${row.region}/${row.b}`;
    if (!checked.has(building)) checked.set(building, facts(c, f, rail, dest));
    const known = checked.get(building);
    if (!known) continue;
    const band = bandOf(row.trade_med12);
    const key = `${building}/${band}`;
    let hit = found.get(key);
    if (!hit) found.set(key, (hit = { ...known, key: building, region: row.region, band, c, rows: [], n: 0, low: Infinity, date: '' }));
    hit.rows.push({ a: row.a, m2, price: row.trade_med12, n: row.trade_n12, last: row.trade_last, date: row.trade_last_date });
    hit.n += row.trade_n12;
    hit.low = Math.min(hit.low, row.trade_med12);
    if (row.trade_last_date > hit.date) { hit.date = row.trade_last_date; hit.last = row.trade_last; hit.lastArea = m2; }
  }
  const hits = [...found.values()].filter((x) => x.n >= (+f.deals || 1));
  for (const x of hits) x.rows.sort((a, b) => b.n - a.n || a.m2 - b.m2);
  return hits.sort(ORDERS[f.order] ?? ORDERS.deals);
}

/** Values of a building that the filters and the list share, or null when a filter rejects it. */
function facts(c, f, rail, dest) {
  const units = households(c)?.total ?? null;
  const near = rail || c.commute?.nearest_stations ? nearestStation(c, rail) : null;
  const cars = perUnit(c.parking);
  if (f.built && !(c.built >= +f.built)) return null;
  if (f.units && !(units >= +f.units)) return null;
  if (f.parking && !(cars >= +f.parking)) return null;
  if (f.station && !(near && near.m <= +f.station)) return null;
  const trip = dest >= 0 ? commuteTo(c, rail, dest) : null;
  if (f.dest && f.mins && !(trip && trip.total <= +f.mins)) return null;
  return { units, near, cars, trip };
}

// Unknown values go last, whichever way the list is sorted.
const up = (get) => (a, b) => (get(a) ?? Infinity) - (get(b) ?? Infinity) || b.n - a.n;
const down = (get) => (a, b) => (get(b) ?? -Infinity) - (get(a) ?? -Infinity) || b.n - a.n;
const ORDERS = {
  deals: (a, b) => b.n - a.n || nameOf(a.c).localeCompare(nameOf(b.c), 'ko'),
  recent: (a, b) => b.date.localeCompare(a.date) || b.n - a.n,
  low: up((x) => x.low),
  high: down((x) => x.low),
  units: down((x) => x.units),
  parking: down((x) => x.cars),
  station: up((x) => x.near?.m),
  built: down((x) => x.c.built),
  commute: up((x) => x.trip?.total),
};

/** Wires the tab. `load(sido, type)` gives {rows, complexes, regions, none}, `getRail()` the station table. */
export function createTargets({ load, getRail, onOpen, onChange }) {
  const form = $('t-filters');
  const field = form.elements;
  let f = { ...TARGET_DEFAULTS };
  let data, hits = [], rail = null, limit = PAGE, run = 0, timer;

  const labelExtra = foldFilters(form, $('t-extra'), () => ['built', 'station', 'deals', 'dest', 'mins'].filter((k) => f[k] !== TARGET_DEFAULTS[k]).length);

  for (const [k, v] of Object.entries(AREAS)) field.area.append(h('option', { value: k }, v[2]));

  function sync() {
    for (const k of Object.keys(TARGET_DEFAULTS)) {
      if (field[k]) field[k].value = f[k];
    }
    $('t-order').value = f.order;
    labelExtra();
  }

  async function refresh() {
    const id = ++run;
    sync();
    onChange();
    $('t-status').textContent = '불러오는 중';
    let next;
    try {
      next = await load(f.sido, f.type);
      if (f.dest) rail = await getRail();
    } catch {
      if (id !== run) return;
      $('t-status').replaceChildren('자료를 불러오지 못했습니다. ', h('button', { type: 'button', onclick: refresh }, '다시 시도'));
      return;
    }
    if (id !== run) return;
    data = next;
    const missing = syncFilters();
    select();
    limit = PAGE;
    if (data.none) {
      const { sido, text } = data.none;
      $('t-status').replaceChildren(`${text} `, sido ? h('button', { type: 'button', onclick: () => { f = { ...f, sido, group: '', band: '', gu: '' }; refresh(); } }, `${sido} 보기`) : '');
      $('t-grid').replaceChildren();
      $('t-list').hidden = true;
      return;
    }
    const unknown = f.dest && findStation(rail, f.dest) < 0;
    $('t-status').textContent = unknown ? `"${f.dest}" 역을 찾을 수 없습니다. 목록에서 골라 주세요.`
      : f.dest && !f.mins ? '통근 시간까지 고르면 그 시간 안의 단지만 셉니다.' : '칸을 누르면 아래에 단지 목록이 나옵니다.';
    if (missing.length) $('t-status').append(` ${f.sido} ${TYPE_NAMES[f.type]}: ${missing.join(', ')} 자료가 없어 그 조건을 쓸 수 없습니다.`);
    drawGrid();
    drawList();
  }

  /** A filter is off while nothing here has the data behind it, so it can never silently hide everything. */
  function syncFilters() {
    const all = data.regions.filter((r) => r.sido === f.sido).flatMap((r) => data.complexes.get(r.code));
    const missing = [];
    for (const [k, name, has] of [['units', '세대수', (c) => households(c)], ['parking', '주차', (c) => perUnit(c.parking) != null]]) {
      const off = !all.some(has);
      field[k].disabled = off;
      if (off) { missing.push(name); f[k] = field[k].value = ''; }
    }
    if (missing.length) onChange();
    return missing;
  }

  /** Finds the hits and puts each building in its one region. */
  function select() {
    const byCode = new Map(data.regions.map((r) => [r.code, r]));
    hits = targets(data.rows, data.complexes, f, f.dest ? rail : null);
    for (const x of hits) x.group = groupOf(byCode.get(x.region), x.c);
  }

  const label = (g) => g.name + (g.without.length ? ` (${g.without.join(', ')} 제외)` : '');

  function drawGrid() {
    const groups = groupsOf(f.sido, data.regions);
    const shown = new Set(groups.map((g) => g.name));
    const n = new Map();
    for (const x of hits) {
      if (!shown.has(x.group)) continue;
      const k = `${x.group}/${x.band}`;
      n.set(k, (n.get(k) ?? 0) + 1);
    }
    const top = Math.max(1, ...n.values());
    const cell = (g, band) => {
      const c = n.get(`${g.name}/${band}`) ?? 0;
      const on = f.group === g.name && f.band === String(band);
      return h('td', {}, c ? h('button', {
        type: 'button', class: on ? 'on' : null, 'aria-pressed': String(on), style: `--w:${Math.round((c / top) * 100)}%`,
        'aria-label': `${g.name} ${BANDS[band][2]} ${c}개 단지`, onclick: () => pick(g.name, band),
      }, count(c)) : h('span', { class: 'none' }, '-'));
    };
    $('t-grid').replaceChildren(
      h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, '지역'), BANDS.map((b) => h('th', { scope: 'col' }, b[2])))),
      h('tbody', {}, groups.map((g) => h('tr', {},
        h('th', { scope: 'row' }, g.name, g.without.length > 0 && h('span', { class: 'sub' }, `${g.without.join(', ')} 제외`),
          g.parts.length > 0 && h('span', { class: 'sub' }, g.parts.join(', '))),
        BANDS.map((_, i) => cell(g, i))))));
  }

  function pick(group, band) {
    f = { ...f, group, band: String(band), gu: '' };
    limit = PAGE;
    drawGrid();
    drawList();
    onChange();
    $('t-list').scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
  }

  function drawList() {
    const group = f.band !== '' && groupsOf(f.sido, data.regions).find((g) => g.name === f.group);
    $('t-list').hidden = !group;
    if (!group) return;
    const names = new Map(data.regions.map((r) => [r.code, r.name]));
    const inCell = hits.filter((x) => x.band === +f.band && x.group === group.name);
    const codes = [...new Set(inCell.map((x) => x.region))].sort((a, b) => names.get(a).localeCompare(names.get(b), 'ko'));
    if (!codes.includes(f.gu)) f.gu = '';
    $('t-gu').parentElement.hidden = codes.length < 2;
    $('t-gu').replaceChildren(h('option', { value: '' }, '전체'), ...codes.map((code) => h('option', { value: code }, names.get(code))));
    $('t-gu').value = f.gu;
    const shown = f.gu ? inCell.filter((x) => x.region === f.gu) : inCell;
    $('t-title').textContent = `${label(group)} ${BANDS[+f.band][2]}: ${count(shown.length)}개 단지`;
    const withTrip = !!f.dest && findStation(rail, f.dest) >= 0;
    const heads = ['단지', '12개월 중앙값', '거래', '최근 거래', '세대수', '주차', '배정 초등학교', '가까운 역 (직선거리)', withTrip && `${rail.stations[findStation(rail, f.dest)].name}까지`].filter(Boolean);
    const td = (label, value) => h('td', { 'data-l': label, class: value == null ? 'none' : null }, h('div', {}, value ?? NONE));
    $('t-rows').replaceChildren(
      h('thead', {}, h('tr', {}, heads.map((x) => h('th', { scope: 'col' }, x)))),
      h('tbody', {}, shown.length ? shown.slice(0, limit).map((x) => h('tr', { onclick: () => onOpen(x.key, x.rows[0].a) },
        h('td', { class: 'who' }, h('button', { type: 'button', onclick: (e) => { e.stopPropagation(); onOpen(x.key, x.rows[0].a); } }, nameOf(x.c)),
          h('span', { class: 'sub' }, [names.get(x.region), x.c.dong, x.c.built && `${x.c.built}년`].filter(Boolean).join(' '))),
        td('12개월 중앙값', prices(x.rows)),
        td('거래', `${count(x.n)}건`),
        td('최근 거래', [h('span', { class: 'keep' }, money(x.last)), h('span', { class: 'sub' }, `${areaShort(x.lastArea)}, ${x.date}`)]),
        td('세대수', x.units && `${count(x.units)}세대`),
        td('주차', x.cars == null ? null : `세대당 ${x.cars.toFixed(2)}대`),
        td('배정 초등학교', x.c.school?.names?.length ? [schoolName(x.c.school), x.c.school.near?.length > 0 && h('span', { class: 'sub' }, '다른 통학구역이 가까움')] : null),
        td('가까운 역', x.near ? [x.near.name, h('span', { class: 'sub' }, `${x.near.lines.join(', ')} ${distance(x.near.m)}`)] : null),
        withTrip && td('통근', x.trip ? tripTime(x.trip) : null)))
        : h('tr', {}, h('td', { colspan: heads.length, class: 'empty' }, '조건에 맞는 단지가 없습니다.'))));
    $('t-more').hidden = shown.length <= limit;
  }

  function prices(rows) {
    const line = (r) => h('span', { class: 'line' }, h('b', { class: 'keep' }, money(r.price)), ' ', h('span', { class: 'sub keep' }, `${areaShort(r.m2)}, ${count(r.n)}건`));
    return [rows.slice(0, 3).map(line), rows.length > 3 && h('span', { class: 'sub' }, `외 ${rows.length - 3}개 면적`)];
  }

  form.addEventListener('input', (e) => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      const before = f.sido;
      f = { ...f };
      for (const k of Object.keys(TARGET_DEFAULTS)) if (field[k]) f[k] = field[k].value.trim();
      if (f.sido !== before) f = { ...f, group: '', band: '', gu: '' };
      refresh();
    }, e.target.name === 'dest' ? 300 : 0);
  });
  form.addEventListener('submit', (e) => e.preventDefault());
  form.addEventListener('reset', (e) => { e.preventDefault(); clearTimeout(timer); f = { ...TARGET_DEFAULTS, type: f.type, sido: f.sido }; refresh(); });
  $('t-order').addEventListener('change', () => { f = { ...f, order: $('t-order').value }; select(); drawList(); onChange(); });
  $('t-gu').addEventListener('change', () => { f = { ...f, gu: $('t-gu').value }; limit = PAGE; drawList(); onChange(); });
  $('t-more').addEventListener('click', () => { limit += PAGE; drawList(); });

  return {
    refresh,
    type: () => f.type,
    params: () => Object.fromEntries(Object.entries(f).filter(([k, v]) => v !== TARGET_DEFAULTS[k])),
    restore(p) {
      f = { ...TARGET_DEFAULTS };
      for (const k of Object.keys(f)) if (p.has(k)) f[k] = p.get(k);
      if (!TYPE_NAMES[f.type]) f.type = TARGET_DEFAULTS.type;
      if (!BANDS[f.band]) f.band = f.group = '';
    },
  };
}
