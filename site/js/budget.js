// The 예산 검토 tab: what a buyer can pay under the loan rules, and where homes sold within that price.
import { $, foldFilters, h, s } from './dom.js';
import { findStation, tripTime } from './filter.js';
import { areaShort, count, distance, households, money, nameOf, NONE, perUnit, schoolName } from './format.js';
import { groupOf } from './groups.js';
import { AVERAGE, averageRate, check, isRegulated, maxPrice, monthly, RATE_TYPES, RULES, stressRate } from './loan.js';
import { TARGET_DEFAULTS, targets } from './targets.js';

const PAGE = 50;
const SAVED = 'kr-budget';
const MONEY = { buyer: 'none', cash: '', costs: '', income: '', debts: '', type: 'variable', rate: '', years: '30', price: '' };
/** The filters this tab shares with the 가격별 검색 tab. */
export const SHARED = ['area', 'units', 'parking', 'built', 'station', 'deals', 'dest', 'mins'];
const EXTRA = ['built', 'station', 'deals', 'dest', 'mins'];

// Colour steps of the map: [from, colour]. Fixed, so two budgets can be compared.
const STEPS = [[1, '#dcefe1'], [30, '#a3d2b1'], [100, '#62b07a'], [200, '#25874a'], [400, '#14532d']];
export const stepOf = (n) => STEPS.findLast(([from]) => n >= from) ?? null;
const VIEWS = {
  near: ['서울과 주변', ['강서권', '북부권', '별내', '남동구', '청라', '검단', '미사', '일산', '광교', '분당', '복정동']],
  seoul: ['서울', ['강서권', '서북권', '북부권', '강동권', '강남권', '동작·관악', '위례']],
  south: ['경기 남부', ['과천', '광명시', '분당', '판교대장', '복정동', '광교', '동탄', '수원시', '군포시', '위례']],
  incheon: ['인천·부천', ['검단', '청라', '송도', '남동구', '중동', '부천시', '제물포구']],
  all: ['수도권 전체', null],
};

const won = (manwon) => money(manwon >= 10000 ? Math.floor(manwon / 100) * 100 : Math.floor(manwon));

/** The numbers of the form, or null while cash or income is missing. */
export function readMoney(m) {
  if (m.cash === '' || m.income === '') return null;
  const n = (x) => Math.max(0, +x || 0);
  return {
    buyer: m.buyer, type: m.type, years: +m.years, income: n(m.income), debts: n(m.debts),
    cash: Math.max(0, (n(m.cash) - n(m.costs)) * 10000), rate: m.rate === '' ? averageRate(m.type) : n(m.rate),
  };
}

/** Rows that sold for no more than the buyer can pay there. The limit depends on whether the 시군구 is a 규제지역. */
export function withinReach(rows, regions, p) {
  if (!p) return rows;
  const top = [false, true].map((regulated) => maxPrice(p, regulated).price);
  const limit = new Map(regions.map((r) => [r.code, top[+isRegulated(r)]]));
  return rows.filter((row) => row.trade_med12 != null && row.trade_med12 <= limit.get(row.region));
}

/** Wires the tab. `load()` gives {rows, complexes, regions} of all 수도권, `getAreas()` the outlines of the map. */
export function createBudget({ load, getAreas, getRail, onOpen, onChange }) {
  const form = $('b-money');
  const filters = $('b-filters');
  let m = { ...MONEY };
  let f = { ...TARGET_DEFAULTS };
  let picked = '', view = 'near', limit = PAGE, run = 0, timer;
  let data, areas, rail = null, hits = [], groups = new Map(), unknown = 0;

  try { Object.assign(m, JSON.parse(localStorage.getItem(SAVED) ?? '{}')); } catch { /* a blocked storage only means nothing is remembered */ }
  if (!RULES.buyers[m.buyer]) m.buyer = MONEY.buyer;
  if (!RATE_TYPES[m.type]) m.type = MONEY.type;

  form.elements.buyer.append(...Object.entries(RULES.buyers).map(([k, v]) => h('option', { value: k }, v.name)));
  form.elements.type.append(...Object.entries(RATE_TYPES).map(([k, v]) => h('option', { value: k }, v.name)));
  // The same filters as in 가격별 검색, so a new choice there shows up here too.
  for (const k of SHARED) {
    const label = $('t-filters').elements[k].closest('label').cloneNode(true);
    label.classList.toggle('extra', EXTRA.includes(k));
    filters.insertBefore(label, filters.lastElementChild);
  }
  $('b-order').append(...[...$('t-order').options].map((o) => o.cloneNode(true)));
  $('b-view').append(...Object.entries(VIEWS).map(([k, [name]]) => h('button', { type: 'button', 'data-view': k, onclick: () => { view = k; drawMap(); } }, name)));
  $('b-rate').replaceChildren(`${AVERAGE.month} 은행 신규 주택담보대출 평균: 전체 ${AVERAGE.all.toFixed(2)}%, 고정형 ${AVERAGE.fixed.toFixed(2)}%, 변동형 ${AVERAGE.variable.toFixed(2)}%. `,
    h('a', { href: AVERAGE.source, target: '_blank', rel: 'noopener' }, `한국은행 ${AVERAGE.published} 발표 (헤럴드경제)`));
  $('b-sources').append(...RULES.sources.map(([name, href]) => h('li', {}, h('a', { href, target: '_blank', rel: 'noopener' }, name))));
  const labelExtra = foldFilters(filters, $('b-extra'), () => EXTRA.filter((k) => f[k]).length);

  function sync() {
    for (const k of Object.keys(MONEY)) form.elements[k].value = m[k];
    form.elements.rate.placeholder = `평균 ${averageRate(m.type).toFixed(2)}`;
    for (const k of SHARED) filters.elements[k].value = f[k];
    $('b-order').value = f.order;
    labelExtra();
  }

  // ---- 대출 계산
  function drawLoan() {
    const p = readMoney(m);
    const buyer = RULES.buyers[m.buyer];
    $('b-note').textContent = buyer.note ?? '';
    $('b-note').hidden = !buyer.note;
    $('b-result').hidden = !p;
    $('b-empty').hidden = !!p;
    if (!p) return;
    const asked = m.price !== '' && +m.price > 0 ? +m.price * 10000 : null;
    const sides = [true, false].map((regulated) => {
      const top = maxPrice(p, regulated);
      return { regulated, top, x: check(p, regulated, asked ?? top.price) };
    });
    const row = (name, get, cls) => h('tr', { class: cls }, h('th', { scope: 'row' }, name), sides.map((side) => h('td', {}, get(side))));
    const deciding = (side, key) => (side.x.by === key ? h('span', { class: 'deciding' }, '가장 낮음') : null);
    const pay = (x) => Math.min(x.need, x.loan);
    $('b-table').replaceChildren(
      h('thead', {}, h('tr', {}, h('td'), h('th', { scope: 'col' }, '규제지역', h('span', { class: 'sub' }, '서울 전체, 경기 15곳')), h('th', { scope: 'col' }, '그 외 수도권', h('span', { class: 'sub' }, '인천, 나머지 경기')))),
      h('tbody', {},
        row('살 수 있는 최고 집값', (side) => [h('b', {}, won(side.top.price)), side.top.edge && h('span', { class: 'sub' }, '이 값을 넘으면 대출 기준이 더 낮아집니다')], 'best'),
        asked && row(`집값 ${money(asked)}`, ({ x }) => (x.ok ? h('b', { class: 'yes' }, '가능') : [h('b', { class: 'no' }, '부족'), h('span', { class: 'sub' }, `${won(Math.ceil(x.need - x.loan))} 모자람`)])),
        row('필요한 대출', ({ x }) => won(x.need)),
        row('매달 상환', ({ x }) => [`${count(Math.round(monthly(pay(x), p.rate, p.years)))}만원`, x.ok ? null : h('span', { class: 'sub' }, '가능한 대출까지만 계산')]),
        row('총이자', ({ x }) => won(monthly(pay(x), p.rate, p.years) * p.years * 12 - pay(x))),
        h('tr', { class: 'part' }, h('th', { scope: 'row', colspan: 3 }, `집값 ${asked ? money(asked) : '최고'}일 때 대출 한도`)),
        row('LTV', (side) => [won(side.x.byLtv), h('span', { class: 'sub' }, `집값의 ${side.x.ltv}%`), deciding(side, 'ltv')]),
        row('집값별 한도', (side) => [won(side.x.cap), deciding(side, 'cap')]),
        row('DSR', (side) => [won(side.x.dsr), h('span', { class: 'sub' }, `소득의 ${RULES.dsr}%, 금리 ${(p.rate + stressRate(p.type, p.years)).toFixed(2)}%로 계산`), deciding(side, 'dsr')]),
      ));
  }

  // ---- 지도
  /** Filters on 세대수 and 주차 drop homes without a value. Areas where nothing has one get "자료 없음". */
  function countKnown() {
    const has = [f.units && ((c) => households(c)), f.parking && ((c) => perUnit(c.parking) != null)].filter(Boolean);
    groups = new Map(areas.areas.map((a) => [a.name, { n: 0, known: false, kinds: new Set() }]));
    unknown = 0;
    for (const r of data.regions) {
      for (const c of data.complexes.get(r.code)) {
        const g = groups.get(groupOf(r, c));
        if (!g) continue;
        g.kinds.add(isRegulated(r));
        if (has.every((test) => test(c))) g.known = true;
        else unknown++;
      }
    }
  }

  function select() {
    const byCode = new Map(data.regions.map((r) => [r.code, r]));
    const rows = withinReach(data.rows, data.regions, readMoney(m));
    hits = targets(rows, data.complexes, { ...f, deal: 'trade' }, f.dest ? rail : null, () => 0);
    countKnown();
    for (const x of hits) {
      x.group = groupOf(byCode.get(x.region), x.c);
      const g = groups.get(x.group);
      if (g) g.n++;
    }
  }

  const say = (g) => (g.known ? `${count(g.n)}개 단지` : '자료 없음');
  const kind = (g) => (g.kinds.size > 1 ? '일부 규제지역' : g.kinds.has(true) ? '규제지역' : '규제지역 아님');

  function drawMap() {
    if (!data) return;
    for (const b of $('b-view').children) b.setAttribute('aria-pressed', String(b.dataset.view === view));
    const shown = VIEWS[view][1] ? areas.areas.filter((a) => VIEWS[view][1].includes(a.name)) : areas.areas;
    const pad = 80;
    const x0 = Math.min(...shown.map((a) => a.box[0])) - pad;
    const y0 = Math.min(...shown.map((a) => a.box[1])) - pad;
    const w = Math.max(...shown.map((a) => a.box[2])) + pad - x0;
    const tall = Math.max(...shown.map((a) => a.box[3])) + pad - y0;
    const box = $('b-map');
    const px = Math.min(box.clientWidth || 600, (560 * w) / tall);
    const unit = w / px; // map units in one pixel
    const names = s('g', { class: 'names', 'aria-hidden': 'true' });
    const svg = s('svg', { viewBox: `${x0} ${y0} ${w} ${tall}`, width: px, height: tall / unit, role: 'group', 'aria-label': '지역별 단지 수 지도' });
    // The chosen area is drawn last, so its thick line is not covered.
    for (const a of [...areas.areas].sort((p, q) => (p.name === picked) - (q.name === picked))) {
      const g = groups.get(a.name);
      const path = s('path', { d: a.d, 'fill-rule': 'evenodd', class: a.name === picked ? 'on' : null, fill: g.known ? stepOf(g.n)?.[1] ?? '#fff' : '#e4e7e5' });
      path.addEventListener('click', () => pick(a.name));
      path.addEventListener('pointermove', (e) => tip(e, a.name, g));
      path.addEventListener('pointerleave', () => { $('b-tip').hidden = true; });
      svg.append(path);
      const size = 11 * unit;
      const wide = a.name.length * size * 1.02;
      if (a.room * 2 < wide * 0.86) continue; // no room: the list beside the map has it
      const text = s('text', { x: a.at[0], y: a.at[1], 'font-size': size, class: g.known && g.n >= 200 ? 'light' : null }, a.name);
      const two = a.room * 2 > size * 2.4;
      if (two) text.append(s('tspan', { x: a.at[0], dy: size * 1.2 }, g.known ? count(g.n) : '-'));
      names.append(text);
    }
    svg.append(names);
    box.replaceChildren(svg);
    $('b-legend').replaceChildren(h('li', {}, h('i', { style: 'background:#fff' }), '0'),
      ...STEPS.map(([from, colour], i) => h('li', {}, h('i', { style: `background:${colour}` }), STEPS[i + 1] ? `${from}~${STEPS[i + 1][0] - 1}` : `${from} 이상`)),
      [...groups.values()].some((g) => !g.known) && h('li', {}, h('i', { style: 'background:#e4e7e5' }), '자료 없음') || '');
    const ranked = [...groups].sort((a, b) => b[1].n - a[1].n || a[0].localeCompare(b[0], 'ko'));
    $('b-rank').replaceChildren(...ranked.map(([name, g]) => h('li', {}, h('button', { type: 'button', 'aria-pressed': String(name === picked), onclick: () => pick(name) },
      h('span', {}, name), h('span', { class: 'n' }, g.known ? count(g.n) : '-')))));
  }

  function tip(e, name, g) {
    if (e.pointerType === 'touch') return;
    const box = $('b-map').parentElement.getBoundingClientRect();
    const t = $('b-tip');
    t.hidden = false;
    t.replaceChildren(h('b', {}, name), h('br'), say(g), h('br'), kind(g));
    t.style.left = `${Math.min(e.clientX - box.left + 14, box.width - t.offsetWidth)}px`;
    t.style.top = `${e.clientY - box.top + 14}px`;
  }

  function pick(name) {
    picked = name;
    limit = PAGE;
    drawMap();
    drawList();
    onChange();
    $('b-list').scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
  }

  // ---- 단지 목록
  function drawList() {
    const g = groups.get(picked);
    $('b-list').hidden = !g;
    if (!g) return;
    const p = readMoney(m);
    const names = new Map(data.regions.map((r) => [r.code, r.name]));
    const inside = hits.filter((x) => x.group === picked);
    const to = f.dest ? findStation(rail, f.dest) : -1;
    $('b-title').textContent = `${picked}: ${say(g)}`;
    $('b-kind').textContent = `${kind(g)}${g.kinds.has(true) ? `. ${g.kinds.size > 1 ? '그 부분의 ' : ''}아파트는 토지거래허가를 받아야 살 수 있습니다.` : ''}`;
    const heads = ['단지', '12개월 중앙값', p && '필요한 대출', p && '매달 상환', '거래', '세대수', '주차', '배정 초등학교', '가까운 역 (직선거리)', to >= 0 && `${rail.stations[to].name}까지`].filter(Boolean);
    const td = (label, value) => h('td', { 'data-l': label, class: value == null ? 'none' : null }, h('div', {}, value ?? NONE));
    const line = (r) => h('span', { class: 'line' }, h('b', { class: 'keep' }, money(r.price)), ' ', h('span', { class: 'sub keep' }, `${areaShort(r.m2)}, ${count(r.n)}건`));
    $('b-rows').replaceChildren(
      h('thead', {}, h('tr', {}, heads.map((x) => h('th', { scope: 'col' }, x)))),
      h('tbody', {}, inside.length ? inside.slice(0, limit).map((x) => {
        const main = x.rows[0];
        const loan = p && Math.max(0, main.price - p.cash);
        return h('tr', { onclick: () => onOpen(x.key, main.a) },
          h('td', { class: 'who' }, h('button', { type: 'button', onclick: (e) => { e.stopPropagation(); onOpen(x.key, main.a); } }, nameOf(x.c)),
            h('span', { class: 'sub' }, [names.get(x.region), x.c.dong, x.c.built && `${x.c.built}년`].filter(Boolean).join(' '))),
          td('12개월 중앙값', [x.rows.slice(0, 3).map(line), x.rows.length > 3 && h('span', { class: 'sub' }, `외 ${x.rows.length - 3}개 면적`)]),
          p && td('필요한 대출', [h('span', { class: 'keep' }, loan ? money(Math.ceil(loan)) : '없음'), h('span', { class: 'sub' }, `${areaShort(main.m2)} 기준`)]),
          p && td('매달 상환', loan ? `${count(Math.round(monthly(loan, p.rate, p.years)))}만원` : '없음'),
          td('거래', `${count(x.n)}건`),
          td('세대수', x.units && `${count(x.units)}세대`),
          td('주차', x.cars == null ? null : `세대당 ${x.cars.toFixed(2)}대`),
          td('배정 초등학교', schoolName(x.c.school)),
          td('가까운 역', x.near ? [x.near.name, h('span', { class: 'sub' }, `${x.near.lines.join(', ')} ${distance(x.near.m)}`)] : null),
          to >= 0 && td('통근', x.trip ? tripTime(x.trip) : null));
      }) : h('tr', {}, h('td', { colspan: heads.length, class: 'empty' }, g.known ? '이 예산과 조건에 맞는 단지가 없습니다.' : '고른 조건의 자료가 이 지역에는 아직 없습니다.'))));
    $('b-more').hidden = inside.length <= limit;
  }

  function drawPlaces() {
    select();
    const p = readMoney(m);
    const total = [...groups.values()].reduce((n, g) => n + g.n, 0);
    const status = [p ? `이 예산 안에서 최근 12개월에 거래된 아파트: ${count(total)}개 단지.` : `예산을 넣으면 살 수 있는 단지만 셉니다. 지금은 최근 12개월에 거래된 ${count(total)}개 단지가 모두 보입니다.`];
    if (unknown && (f.units || f.parking)) status.push(`${[f.units && '세대수', f.parking && '주차'].filter(Boolean).join('나 ')} 자료가 없는 ${count(unknown)}개 단지는 셀 수 없어 뺐습니다.`);
    if (f.dest && findStation(rail, f.dest) < 0) status.push(`"${f.dest}" 역을 찾을 수 없습니다. 목록에서 골라 주세요.`);
    else if (f.dest && !f.mins) status.push('통근 시간까지 고르면 그 시간 안의 단지만 셉니다.');
    $('b-status').textContent = status.join(' ');
    drawMap();
    drawList();
  }

  async function refresh() {
    const id = ++run;
    sync();
    drawLoan();
    onChange();
    if (!data) $('b-status').textContent = '수도권 단지를 불러오는 중';
    try {
      const [d, a, r] = await Promise.all([data ?? load(), areas ?? getAreas(), f.dest ? getRail() : rail]);
      if (id !== run) return;
      [data, areas, rail] = [d, a, r];
    } catch {
      if (id === run) $('b-status').replaceChildren('자료를 불러오지 못했습니다. ', h('button', { type: 'button', onclick: refresh }, '다시 시도'));
      return;
    }
    $('b-places').hidden = false;
    drawPlaces();
  }

  const later = (job, ms) => { clearTimeout(timer); timer = setTimeout(job, ms); };
  form.addEventListener('input', () => later(() => {
    for (const k of Object.keys(MONEY)) m[k] = form.elements[k].value.trim();
    try { localStorage.setItem(SAVED, JSON.stringify(m)); } catch { /* as above */ }
    limit = PAGE;
    refresh();
  }, 200));
  form.addEventListener('submit', (e) => e.preventDefault());
  form.addEventListener('reset', (e) => {
    e.preventDefault();
    clearTimeout(timer);
    m = { ...MONEY };
    try { localStorage.removeItem(SAVED); } catch { /* as above */ }
    refresh();
  });
  filters.addEventListener('input', (e) => later(() => {
    for (const k of SHARED) f[k] = filters.elements[k].value.trim();
    limit = PAGE;
    refresh();
  }, e.target.name === 'dest' ? 300 : 0));
  filters.addEventListener('submit', (e) => e.preventDefault());
  filters.addEventListener('reset', (e) => { e.preventDefault(); clearTimeout(timer); f = { ...TARGET_DEFAULTS }; refresh(); });
  $('b-order').addEventListener('change', () => { f.order = $('b-order').value; select(); drawList(); onChange(); });
  $('b-more').addEventListener('click', () => { limit += PAGE; drawList(); });
  new ResizeObserver(() => { if (!$('tab-budget').hidden && data) drawMap(); }).observe($('b-mapbox'));

  const params = () => Object.fromEntries([...SHARED, 'order'].filter((k) => f[k] !== TARGET_DEFAULTS[k]).map((k) => [k, f[k]]));
  return {
    refresh,
    /** For the link. Amounts are left out on purpose: they stay in this browser. */
    params: () => ({ ...params(), ...(picked && { at: picked }) }),
    restore(p) {
      for (const k of [...SHARED, 'order']) f[k] = p.get(k) ?? TARGET_DEFAULTS[k];
      if (p.has('at')) picked = p.get('at');
    },
  };
}
