import { $, h } from './dom.js';
import { loadDeals, loadRail } from './data.js';
import { commuteTo, findStation, hasTransit, KEY_STATIONS, tripTime } from './filter.js';
import { priceChart } from './chart.js';
import { area, areaShort, count, DEAL_NAMES, floorName, hasName, isoDate, money, nameOf, NONE, parking, TYPE_NAMES } from './format.js';

const PAGE = 50;
const dialog = $('detail');
let current = 0;

const fact = (label, value) => [h('dt', {}, label), h('dd', { class: value ? null : 'none' }, value || NONE)];
const link = (label, href) => h('a', { href, target: '_blank', rel: 'noopener' }, label);
const naver = (q) => `https://search.naver.com/search.naver?query=${encodeURIComponent(q)}`;
const kakao = (path) => `https://map.kakao.com/link/${path}`;

export function setupDetail(onClose) {
  dialog.addEventListener('close', () => { current++; onClose(); });
  dialog.addEventListener('click', (e) => { if (e.target === dialog) dialog.close(); });
}

export async function openDetail({ c, b, region, type, coverage, deal, areaIndex, dest }) {
  const id = ++current;
  const address = `${region.sido} ${region.name} ${c.dong} ${c.jibun ?? ''}`.trim();
  const commuteBox = h('div', {}, h('p', { class: 'none' }, NONE));
  const deals = h('div', {}, h('p', { class: 'empty' }, '거래를 불러오는 중'));

  dialog.replaceChildren(
    h('div', { class: 'd-head' },
      h('div', {}, h('h2', { id: 'd-name' }, nameOf(c)), h('p', { class: 'sub' }, `${TYPE_NAMES[type]} / ${address}`)),
      h('button', { type: 'button', onclick: () => dialog.close() }, '닫기')),
    h('div', { class: 'd-body' },
      h('dl', { class: 'facts' },
        fact('준공', c.built && `${c.built}년`),
        fact('세대수', c.parking?.units && `${count(c.parking.units)}세대`),
        fact('주차', parking(c.parking)),
        fact('배정 초등학교', c.school?.names?.length && `${c.school.names.join(', ')}${c.approx ? ' (추정 위치 기준)' : ''}${c.school.basis ? ` (${c.school.basis})` : ''}`),
        c.approx && fact('위치', '추정값. 같은 도로의 주변 건물 위치로 계산해 실제와 다를 수 있습니다.'),
        fact('면적', areaList(c))),
      h('h3', {}, '실거래가'), deals,
      h('h3', {}, '대중교통'), commuteBox,
      h('h3', {}, '도로와 운전 시간'), roads(c.road, c.approx),
      h('h3', {}, '바깥에서 보기'), links(c, address),
      h('p', { class: 'sub' }, '호가와 리뷰는 이 페이지에 모으지 않고 검색으로 연결합니다.')));
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;

  if (hasTransit(c)) {
    commuteBox.replaceChildren(h('p', { class: 'none' }, '불러오는 중'));
    loadRail().then((rail) => commute(c, rail, dest),
      () => h('p', { class: 'none' }, '통근 자료를 불러오지 못했습니다.')).then((el) => commuteBox.replaceChildren(el));
  }
  const load = async () => {
    try {
      const all = await loadDeals(coverage, type, region.code, b);
      if (id === current) deals.replaceChildren(dealView(all, c, coverage, deal, areaIndex, deals));
    } catch {
      if (id === current) deals.replaceChildren(h('p', { class: 'empty' }, '거래 자료를 불러오지 못했습니다. ', h('button', { type: 'button', onclick: load }, '다시 시도')));
    }
  };
  await load();
}

function areaList(c) {
  const all = c.areas.map((m2, i) => area(m2, c.supply?.[i])).join(' / ');
  if (c.areas.length <= 6) return all;
  const span = `전용 ${areaShort(c.areas[0])} ~ ${areaShort(c.areas.at(-1))}, ${c.areas.length}개 면적`;
  return h('details', {}, h('summary', {}, span), all);
}

function dealView(all, c, coverage, deal, areaIndex, host) {
  if (!all.length) return h('p', { class: 'empty' }, '수집 기간 안에 거래가 없습니다.');
  const n = c.areas.map((_, i) => all.filter((d) => d.a === i).length);
  const select = h('select', { onchange: draw }, c.areas.map((m2, i) => n[i] > 0 && h('option', { value: i }, `${area(m2, c.supply?.[i])} - ${count(n[i])}건`)));
  const mode = h('select', { onchange: draw }, h('option', { value: 'sale' }, '매매와 전세'), h('option', { value: 'wolse' }, '월세'));
  const wolseOnly = !all.some((d) => d.deal !== 'wolse' && (areaIndex == null || d.a === areaIndex));
  if (deal === 'wolse' || wolseOnly) mode.value = 'wolse';
  // Without a chosen area, start with the one that has the most deals of this kind.
  const inMode = c.areas.map((_, i) => all.filter((d) => d.a === i && (d.deal === 'wolse') === (mode.value === 'wolse')).length);
  select.value = n[areaIndex] ? areaIndex : inMode.indexOf(Math.max(...inMode));
  const renewals = h('input', { type: 'checkbox', onchange: draw });
  const chart = h('div');
  const table = h('div');

  function draw() {
    const kinds = mode.value === 'wolse' ? ['wolse'] : ['trade', 'jeonse'];
    const shown = all.filter((d) => d.a === +select.value && kinds.includes(d.deal) && !(renewals.checked && d.renewal));
    chart.replaceChildren(priceChart(shown, kinds, coverage, (host.clientWidth || dialog.clientWidth - 48)));
    table.replaceChildren(dealTable(shown, c));
  }
  draw();
  return h('div', {}, h('div', { class: 'controls' },
    h('label', {}, '면적', select), h('label', {}, '거래 유형', mode),
    h('label', { class: 'check' }, renewals, '갱신 계약 제외')), chart, table);
}

function dealTable(deals, c) {
  if (!deals.length) return h('span');
  const body = h('tbody');
  const more = h('button', { type: 'button', onclick: add }, '더 보기');
  let at = 0;
  function add() {
    for (const d of deals.slice(at, at + PAGE)) {
      const notes = [d.cancelled && '해제', d.renewal && '갱신', d.direct && '직거래'].filter(Boolean).join(', ');
      body.append(h('tr', { class: d.cancelled ? 'cancelled' : null },
        h('td', {}, isoDate(d.year, d.day)), h('td', {}, DEAL_NAMES[d.deal]),
        h('td', { class: 'n' }, d.deal === 'wolse' ? `${money(d.price)} / ${count(d.rent)}만` : money(d.price)),
        h('td', { class: 'n' }, floorName(d.floor)),
        h('td', { class: 'n' }, areaShort(c.areas[d.a])), h('td', {}, notes)));
    }
    at += PAGE;
    more.hidden = at >= deals.length;
  }
  add();
  const note = deals.some((d) => d.cancelled)
    && h('p', { class: 'sub' }, '해제된 거래 옆에 같은 금액의 거래가 있으면, 해제 뒤 다시 신고된 계약일 수 있습니다.');
  return h('div', {}, note, h('div', { class: 'tablewrap' }, h('table', {},
    h('thead', {}, h('tr', {}, h('th', {}, '계약일'), h('th', {}, '유형'), h('th', { class: 'n' }, '금액'), h('th', { class: 'n' }, '층'), h('th', { class: 'n' }, '전용'), h('th', {}, '비고'))), body)), more);
}

const walkHead = (c) => (c.approx ? '도보 (추정)' : '도보');

function commute(c, rail, dest) {
  const near = h('table', {}, h('thead', {}, h('tr', {}, h('th', {}, '가까운 역'), h('th', { class: 'n' }, walkHead(c)), h('th', {}, '노선과 배차 간격'))),
    h('tbody', {}, (c.commute.stations ?? []).map(([i, walk]) => h('tr', {}, h('td', {}, rail.stations[i].name), h('td', { class: 'n' }, `${walk}분`),
      h('td', {}, rail.stations[i].lines.map(headway).join(' / '))))));
  const out = h('tbody');
  const fullName = (name) => rail.stations[findStation(rail, name)]?.name ?? name;
  const names = [...new Set([...KEY_STATIONS, ...(dest ? [fullName(dest)] : [])])];
  const add = (name) => {
    const to = findStation(rail, name);
    const trip = to < 0 ? null : commuteTo(c, rail, to);
    out.append(h('tr', {}, h('td', {}, name), h('td', { class: 'n' }, trip ? tripTime(trip) : NONE),
      h('td', {}, trip ? route(trip, rail) : '')));
  };
  names.forEach(add);
  const input = h('input', { list: 'stations', placeholder: '다른 역 이름', 'aria-label': '다른 도착역' });
  const form = h('form', { class: 'controls', onsubmit: (e) => {
    e.preventDefault();
    const name = fullName(input.value.trim());
    if (name && !names.includes(name)) { names.push(name); add(name); }
    input.value = '';
  } }, input, h('button', {}, '도착역 추가'));
  return h('div', {}, c.commute.stations?.length > 0 && h('div', { class: 'tablewrap' }, near), buses(c.commute.bus, walkHead(c)), h('br'),
    h('div', { class: 'tablewrap wrap' }, h('table', {}, h('thead', {}, h('tr', {}, h('th', {}, '도착역'), h('th', { class: 'n' }, '평일 아침 소요'), h('th', {}, '경로'))), out)),
    h('br'), form, rail.basis && h('p', { class: 'sub' }, rail.basis));
}

function route({ walk, ride, from, bus, estimated, approx }, rail) {
  const station = rail.stations[from].name;
  const first = bus ? `${station}까지 버스 ${bus}번 이용 ${walk}분 (추정)` : `${station}까지 도보 ${walk}분${approx ? ' (추정)' : ''}`;
  return ride ? `${first}, 열차 ${ride}분 (${estimated ? '추정, ' : ''}대기 포함)` : first;
}

function buses(bus, walkLabel) {
  if (!bus?.stops?.length) return null;
  const name = (r) => (r.every == null ? r.name : `${r.name} (${r.every}분)`);
  return h('div', {}, h('br'), h('div', { class: 'tablewrap wrap' }, h('table', {},
    h('thead', {}, h('tr', {}, h('th', {}, '가까운 정류장'), h('th', { class: 'n' }, walkLabel), h('th', {}, '버스와 평일 배차 간격'))),
    h('tbody', {}, bus.stops.map((x) => h('tr', {}, h('td', {}, x.name), h('td', { class: 'n' }, `${x.walk}분`), h('td', {}, x.routes.map((r, i) => [i ? ', ' : '', h('span', { class: 'keep' }, name(r))]))))))),
  bus.basis && h('p', { class: 'sub' }, bus.basis));
}

function headway(l) {
  const t = [l.peak != null && `출퇴근 ${l.peak}분`, l.offpeak != null && `평시 ${l.offpeak}분`].filter(Boolean);
  return t.length ? `${l.name} (${t.join(', ')})` : l.name;
}

function roads(road, approx) {
  const near = road?.near ?? [];
  const drive = road?.drive ?? [];
  if (!near.length && !drive.length) return h('p', { class: 'none' }, road?.note || NONE);
  const mins = (v) => (v == null ? '-' : `${v}분`);
  return h('div', {},
    near.length > 0 && h('p', {}, near.map((r) => `${r.name} ${count(r.m)}m`).join(' / '), approx && ' (추정)'),
    drive.length > 0 && h('div', { class: 'tablewrap' }, h('table', {}, h('thead', {}, h('tr', {}, h('th', {}, '도착지'), h('th', { class: 'n' }, '17-19시 (추정)'), h('th', { class: 'n' }, '10-16시 (추정)'))),
      h('tbody', {}, drive.map((d) => h('tr', {}, h('td', {}, d.to), h('td', { class: 'n' }, mins(d.peak)), h('td', { class: 'n' }, mins(d.offpeak))))))),
    road.note && h('p', {}, road.note),
    road.basis && h('p', { class: 'sub' }, road.basis));
}

// 호가 and reviews are linked, never copied: see docs/PLAN.md phase 4.
function links(c, address) {
  const q = hasName(c) ? `${c.dong} ${c.name}` : address;
  // An address search is more exact than an estimated point.
  const hasPoint = c.lat != null && c.lng != null && !c.approx;
  const place = `${encodeURIComponent(nameOf(c).replaceAll(',', ' '))},${c.lat},${c.lng}`;
  return h('div', { class: 'links' },
    link('네이버에서 매물 찾기', naver(`${q} 매물`)),
    link('네이버에서 호갱노노 리뷰 찾기', naver(`호갱노노 ${q}`)),
    link('네이버에서 후기 찾기', naver(`${q} 후기`)),
    link('카카오맵', kakao(hasPoint ? `map/${place}` : `search/${encodeURIComponent(address)}`)),
    hasPoint && link('카카오맵 길찾기', kakao(`to/${place}`)));
}
