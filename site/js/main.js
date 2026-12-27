import { $, foldFilters, h } from './dom.js';
import { loadAreas, loadComplexes, loadIndex, loadRail, loadSummary, MissingFile } from './data.js';
import { AREAS, DEFAULTS, findStation, fromHash, hasTransit, KEY_STATIONS, search, toHash, tripTime } from './filter.js';
import { areaShort, count, households, money, nameOf, perUnit, supplyName, TYPE_NAMES } from './format.js';
import { createMap } from './map.js';
import { openDetail, setupDetail } from './detail.js';
import { createTargets } from './targets.js';
import { createBudget, SHARED } from './budget.js';
import { regionsFor } from './groups.js';

const PAGE = 60;
const form = $('filters');
const field = form.elements;
const sort = $('sort');
// 주택 유형 -> 시군구 code -> buildings
const loaded = Object.fromEntries(Object.keys(TYPE_NAMES).map((t) => [t, new Map()]));
const labelExtra = foldFilters(form, $('extra'), () => ['q', 'built', 'dest', 'mins'].filter((k) => state[k] !== DEFAULTS[k]).length);
const complexes = () => loaded[state.type];
let meta, regions, state, open, hits = [], limit = PAGE, map, summary = [], rail = null, run = 0, focused = '', shownSido = null, view = 'search', targets, budget;

const covered = () => regions.filter((r) => meta.coverage[state.type]?.[r.code]);
const inScope = () => covered().filter((r) => (!state.sido || r.sido === state.sido) && (!state.region || r.code === state.region));

/** Names such as 중구 repeat between 시도, so the 시도 is added while several are shown. */
const regionName = (r) => (!state.sido && new Set(covered().map((x) => x.sido)).size > 1 ? `${r.sido} ${r.name}` : r.name);

function options(select, items, all, value) {
  select.replaceChildren(...(all ? [h('option', { value: '' }, all)] : []), ...items.map(([v, label]) => h('option', { value: v }, label)));
  select.value = value;
  if (select.selectedIndex < 0) select.selectedIndex = 0;
  return select.value;
}

/** Fills the dependent selects and drops choices that no longer exist. */
function syncForm() {
  if (!TYPE_NAMES[state.type]) state.type = DEFAULTS.type;
  // A 시/도 stays on the list when this 주택 유형 has no data there, and the result says so.
  const sidos = [...new Set(regions.filter((r) => Object.values(meta.coverage).some((x) => x[r.code])).map((r) => r.sido))];
  state.sido = options(field.sido, sidos.map((x) => [x, x]), '전체', state.sido);
  const inSido = covered().filter((r) => !state.sido || r.sido === state.sido).sort((a, b) => a.name.localeCompare(b.name, 'ko'));
  state.region = options(field.region, inSido.map((r) => [r.code, regionName(r)]), '전체', state.region);
  const dongs = [...new Set((complexes().get(state.region) ?? []).map((c) => c.dong))].sort((a, b) => a.localeCompare(b, 'ko'));
  // Until the 구 has loaded, keep a 동 that came from a shared link.
  if (state.region && !complexes().has(state.region) && state.dong) dongs.push(state.dong);
  state.dong = options(field.dong, dongs.map((x) => [x, x]), state.region ? '전체' : '구 먼저 선택', state.dong);
  field.dong.disabled = !state.region;
  field.area.value = state.area || '';
  for (const k of ['type', 'deal', 'q', 'min', 'max', 'rentMax', 'area', 'built', 'units', 'parking', 'dest', 'mins']) field[k].value = state[k];
  sort.value = state.sort;
  labelExtra();
  $('f-rent').hidden = state.deal !== 'wolse';
  $('price-label').textContent = state.deal === 'trade' ? '최근 거래가 (억원)' : '최근 보증금 (억원)';
}

/** Says what the shown regions really cover, because collection starts at different months. */
function showCoverage(scope, type = state.type) {
  const all = scope.map((r) => meta.coverage[type][r.code]);
  if (!all.length) { $('coverage').textContent = ''; return; }
  const starts = [...new Set(all.map((x) => x.from))].sort();
  const to = all.map((x) => x.to).sort().at(-1);
  const deals = all.reduce((n, x) => n + x.trade + x.rent, 0);
  $('coverage').textContent = `${starts[0]} ~ ${to}${starts.length > 1 ? ' (지역마다 시작 시기 다름)' : ''} / 거래 ${count(deals)}건 / 갱신 ${new Date(meta.built_at).toLocaleDateString('ko-KR', { timeZone: 'Asia/Seoul' })}`;
}

/** Which 시/도 have data for a 주택 유형, said when the chosen one has none. */
function noData(type) {
  const has = [...new Set(regions.filter((r) => meta.coverage[type]?.[r.code]).map((r) => r.sido))];
  return { sido: has[0], text: has.length ? `${TYPE_NAMES[type]} 자료는 ${has.join(', ')}만 있습니다.` : `${TYPE_NAMES[type]} 자료는 아직 없습니다.` };
}

async function pool(items, size, job) {
  const queue = [...items];
  await Promise.all(Array.from({ length: size }, async () => { while (queue.length) await job(queue.shift()); }));
}

async function refresh() {
  const id = ++run;
  syncForm();
  const scope = inScope();
  showCoverage(scope);
  try {
    const { type } = state;
    const todo = scope.filter((r) => !loaded[type].has(r.code));
    if (todo.length) $('status').textContent = '불러오는 중';
    const [rows] = await Promise.all([
      loadSummary(type, scope.map((r) => r.code)),
      pool(todo, 8, async (r) => loaded[type].set(r.code, await loadComplexes(type, r.code))),
    ]);
    if (id !== run) return;
    summary = rows;
  } catch {
    if (id === run) fail('자료를 불러오지 못했습니다. ', true);
    return;
  }
  syncForm();
  await syncAvailability(scope);
  if (id !== run) return;
  const visible = new Map(scope.map((r) => [r.code, complexes().get(r.code)]));
  hits = search(summary, visible, state, rail);
  limit = PAGE;
  draw();
  saveHash();
}

async function readyRail() {
  if (rail) return;
  const loaded = await loadRail();
  const rest = loaded.stations.map((s) => s.name).filter((n) => !KEY_STATIONS.includes(n)).sort((a, b) => a.localeCompare(b, 'ko'));
  $('stations').replaceChildren(...[...KEY_STATIONS, ...rest].map((n) => h('option', { value: n })));
  rail = loaded;
}

/** A filter stays off until the data behind it exists, so it can never silently hide everything. */
async function syncAvailability(scope) {
  if (!scope.length) { $('pending').hidden = true; return; }
  const all = scope.flatMap((r) => complexes().get(r.code));
  const hasCommute = all.some(hasTransit);
  // The station table is large, so it loads only once someone uses the commute filter.
  let railFailed = false;
  if (hasCommute && state.dest) await readyRail().catch(() => { railFailed = true; });
  const commuteReady = hasCommute && !railFailed;
  field.dest.disabled = field.mins.disabled = !commuteReady;
  if (!commuteReady) { field.dest.value = state.dest = ''; field.mins.value = state.mins = ''; }
  const withCommute = all.filter(hasTransit).length;
  const notes = [];
  if (!hasCommute) notes.push(`통근 시간 자료는 아직 준비 중이라 필터를 쓸 수 없습니다.`);
  const partial = (label, n) => {
    if (n < all.length) notes.push(`${label} 자료가 있는 ${count(n)}개 단지에서만 찾습니다 (전체 ${count(all.length)}개).`);
  };
  if (railFailed) notes.push('통근 시간 자료를 불러오지 못해 필터를 껐습니다. 새로 고쳐 주세요.');
  if (commuteReady && state.dest && state.mins) partial('위치', withCommute);
  if (commuteReady && state.dest && findStation(rail, state.dest) < 0) notes.push(`"${state.dest}" 역을 찾을 수 없습니다. 목록에서 골라 주세요.`);
  else if (commuteReady && !!state.dest !== !!state.mins) notes.push('통근 필터는 도착역과 시간을 모두 골라야 적용됩니다.');
  else if (commuteReady && state.dest && rail.basis) notes.push(`통근 시간: ${rail.basis}`);
  $('pending').textContent = notes.join(' ');
  $('pending').hidden = !notes.length;
}

/** 세대수 when known. With a filter on 세대수 or 주차, also what is missing. */
function home(c) {
  const units = households(c)?.total;
  const cars = perUnit(c.parking);
  return [units ? `${count(units)}세대` : state.units && '세대수 정보 없음',
    state.parking && (cars == null ? '주차 정보 없음' : `세대당 ${cars.toFixed(2)}대`)].filter(Boolean).join(' / ');
}

function drawBlank() {
  const what = [state.units && '세대수', state.parking && '주차'].filter(Boolean).join('나 ');
  $('blank').hidden = !hits.blank;
  $('blank').replaceChildren(`${what} 정보가 없는 단지 ${count(hits.blank)}개를 ${state.blank ? '함께 보여 줍니다' : '뺐습니다'}. `,
    h('button', { type: 'button', onclick: () => { state.blank = state.blank ? '' : '1'; refresh(); } }, state.blank ? '빼고 보기' : '함께 보기'));
}

function item(x) {
  const t = x.top;
  const price = state.deal === 'wolse' ? `${money(t.price)} / ${count(t.wolse_last_rent)}만` : money(t.price);
  const region = regions.find((r) => r.code === x.region);
  const size = supplyName(x.c.supply?.[t.a]);
  const others = x.rows.length > 1 ? ` 외 ${x.rows.length - 1}개 면적` : '';
  return h('li', {}, h('button', { type: 'button', onclick: () => show(x.key, t.a), onmouseenter: () => map?.highlight(x.key, true), onmouseleave: () => map?.highlight(x.key, false) },
    h('span', { class: 'name' }, nameOf(x.c)), h('span', { class: 'price' }, price),
    h('span', { class: 'sub' }, [`${regionName(region)} ${x.c.dong}`, x.c.built && `${x.c.built}년`, home(x.c), x.trip && `${rail.stations[findStation(rail, state.dest)].name} ${tripTime(x.trip)}`].filter(Boolean).join(' / ')),
    h('span', { class: 'sub' }, `전용 ${areaShort(t.m2)}${size ? ` (${size})` : ''}${others}, ${t.date}`)));
}

function draw() {
  $('status').textContent = `${count(hits.length)}개 단지`;
  drawBlank();
  $('list').replaceChildren(...(hits.length ? hits.slice(0, limit).map(item) : [h('li', { class: 'empty' }, '조건에 맞는 단지가 없습니다. 조건을 줄여 보세요.')]));
  if (!inScope().length) {
    const none = noData(state.type);
    $('list').replaceChildren(h('li', { class: 'empty' }, `${none.text} `,
      none.sido && h('button', { type: 'button', onclick: () => { state = { ...state, sido: none.sido, region: '', dong: '' }; refresh(); } }, `${none.sido} 보기`)));
  }
  $('more').hidden = hits.length <= limit;
  // Without coordinates a map has nothing to say, so the list takes the full width.
  const placed = inScope().some((r) => complexes().get(r.code).some((c) => c.lat != null));
  $('main').classList.toggle('with-map', placed);
  $('mapwrap').hidden = $('view').hidden = !placed;
  if (!placed) return $('main').classList.remove('show-map');
  map ??= createMap($('map'), $('map-note'), {
    onOpen: (key) => show(key),
    onRegion: (code) => { map.focusRegion(regions.find((r) => r.code === code)); },
  });
  map.resize();
  map.update(hits, inScope(), state.deal);
  if (state.region && state.region !== focused) map.focusRegion(regions.find((r) => r.code === state.region));
  else if (!state.region && state.sido !== shownSido) map.fit(inScope());
  focused = state.region;
  shownSido = state.sido;
}

function saveHash() {
  const tab = { targets, budget }[view];
  history.replaceState(null, '', `#${tab ? new URLSearchParams({ view, ...tab.params(), ...(open && { id: open }) }) : toHash(state, open)}`);
}

async function ensure(code, type) {
  const map = loaded[type];
  if (!map.has(code)) map.set(code, await loadComplexes(type, code));
  return map.get(code);
}

/** The other tabs have their own 주택 유형, deal and commute destination. 예산 검토 is about buying an 아파트. */
const mode = () => ({
  targets: () => ({ type: targets.type(), deal: targets.deal(), dest: targets.dest() }),
  budget: () => ({ type: budget.type(), deal: 'trade', dest: budget.dest() }),
}[view]?.() ?? { type: state.type, deal: state.deal, dest: state.dest });

async function show(key, areaIndex) {
  const { type, deal, dest } = mode();
  const [code, b] = key.split('/');
  const region = regions.find((r) => r.code === code);
  const coverage = meta.coverage[type]?.[code];
  if (!region || !coverage) return;
  let c;
  try {
    c = (await ensure(code, type))[b];
  } catch { return fail('단지 자료를 불러오지 못했습니다. ', true); }
  if (!c) return;
  // Positions change between builds, so links carry the building's own id.
  open = `${code}/${c.id}`;
  saveHash();
  const top = view === 'search' ? hits.find((x) => x.key === key)?.top : null;
  openDetail({ c, b: +b, region, type, coverage, deal, areaIndex: areaIndex ?? top?.a, dest });
}

async function showLinked(link) {
  const at = link.indexOf('/');
  const code = link.slice(0, at);
  const { type } = mode();
  if (!meta.coverage[type]?.[code]) return;
  const b = (await ensure(code, type)).findIndex((c) => c.id === link.slice(at + 1));
  if (b >= 0) show(`${code}/${b}`);
}

function fail(text, retry) {
  $('status').textContent = text;
  if (retry) $('status').append(h('button', { type: 'button', onclick: refresh }, '다시 시도'));
}

function readForm() {
  const before = state;
  state = { ...state };
  for (const k of Object.keys(DEFAULTS)) if (field[k]) state[k] = field[k].value.trim();
  if (state.sido !== before.sido) state.region = '';
  if (state.region !== before.region) state.dong = '';
}

let timer;
form.addEventListener('input', (e) => {
  clearTimeout(timer);
  timer = setTimeout(() => { readForm(); refresh(); }, e.target.matches('input:not([type=radio])') ? 250 : 0);
});
form.addEventListener('submit', (e) => { e.preventDefault(); readForm(); refresh(); });
form.addEventListener('reset', (e) => { e.preventDefault(); clearTimeout(timer); state = { ...DEFAULTS }; refresh(); });
sort.addEventListener('change', () => { state.sort = sort.value; refresh(); });
$('more').addEventListener('click', () => { limit += PAGE; draw(); });
$('view').addEventListener('click', () => {
  const on = $('main').classList.toggle('show-map');
  $('view').textContent = on ? '목록 보기' : '지도 보기';
  map?.resize();
});
document.addEventListener('focusin', (e) => {
  if (e.target.matches('input[list=stations]')) readyRail().catch(() => {}); // refresh() reports a failure
});
setupDetail(() => { open = null; saveHash(); });

// Only a link pasted into this tab gets here, because saveHash never fires this event.
addEventListener('hashchange', () => location.reload());

async function loadSido(sido, type) {
  const list = regionsFor(sido, regions.filter((r) => meta.coverage[type]?.[r.code]));
  const own = list.filter((r) => r.sido === sido);
  if (view === 'targets') showCoverage(own, type);
  if (!own.length) return { rows: [], regions: [], complexes: loaded[type], none: noData(type) };
  const [rows] = await Promise.all([
    loadSummary(type, list.map((r) => r.code)),
    pool(list, 8, (r) => ensure(r.code, type)),
  ]);
  // A summary file holds a whole 시/도, so keep only the regions asked for.
  const codes = new Set(list.map((r) => r.code));
  return { rows: rows.filter((x) => codes.has(x.region)), regions: list, complexes: loaded[type] };
}

/** Every 아파트 of 수도권 (or every 오피스텔 of 서울), for the 예산 검토 tab. */
async function loadAll(type = 'apt') {
  const list = regions.filter((r) => meta.coverage[type]?.[r.code]);
  const [rows] = await Promise.all([
    loadSummary(type, list.map((r) => r.code)),
    pool(list, 8, (r) => ensure(r.code, type)),
  ]);
  return { rows, regions: list, complexes: loaded[type] };
}

/** 가격별 검색 and 예산 검토 have the same filters, so a choice in one goes along to the other. */
function carryFilters(next) {
  if (view === 'targets' && next === 'budget') budget.restore(new URLSearchParams(targets.params()));
  if (view === 'budget' && next === 'targets') {
    const kept = Object.entries(targets.params()).filter(([k]) => !SHARED.includes(k));
    const chosen = Object.entries(budget.params()).filter(([k]) => SHARED.includes(k));
    targets.restore(new URLSearchParams([...kept, ...chosen]));
  }
}

function showTab(next) {
  carryFilters(next);
  view = next;
  $('tab-search').hidden = view !== 'search';
  $('tab-targets').hidden = view !== 'targets';
  for (const b of $('tabs').children) b.toggleAttribute('aria-current', b.dataset.tab === view);
  $('tab-budget').hidden = view !== 'budget';
  if (view === 'budget') showCoverage(regions.filter((r) => meta.coverage.apt?.[r.code]), 'apt'); // the 오피스텔 view covers part of this
  return { targets, budget }[view]?.refresh() ?? refresh();
}
$('tabs').addEventListener('click', (e) => { if (e.target.dataset.tab && e.target.dataset.tab !== view) showTab(e.target.dataset.tab); });

async function start() {
  try {
    ({ meta, regions } = await loadIndex());
  } catch (e) {
    return fail(e instanceof MissingFile ? '아직 수집된 실거래가 자료가 없습니다.' : '자료를 불러오지 못했습니다. 잠시 뒤 새로 고쳐 주세요.');
  }
  $('fixture').hidden = !meta.fixture;
  const all = Object.values(meta.coverage).flatMap((x) => Object.values(x));
  if (!all.length) return fail('아직 수집된 실거래가 자료가 없습니다.');
  const parsed = fromHash(location.hash);
  state = parsed.f;
  options(field.area, Object.entries(AREAS).map(([k, v]) => [k, v[2]]), '전체', state.area);
  form.hidden = $('tabs').hidden = false;
  targets = createTargets({ load: loadSido, getRail: async () => { await readyRail(); return rail; }, onOpen: show, onChange: saveHash });
  budget = createBudget({ load: loadAll, getAreas: loadAreas, getRail: async () => { await readyRail(); return rail; }, onOpen: show, onChange: saveHash });
  const p = new URLSearchParams(location.hash.slice(1));
  const tab = { targets, budget }[p.get('view')];
  tab?.restore(p);
  await showTab(tab ? p.get('view') : 'search');
  if (parsed.open) showLinked(parsed.open).catch(() => fail('단지 자료를 불러오지 못했습니다. ', true));
}
start();
