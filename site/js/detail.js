import { $, h } from './dom.js';
import { loadDeals, loadRail } from './data.js';
import { commuteTo, findStation, hasTransit, KEY_STATIONS, nearestStation, tripTime } from './filter.js';
import { priceChart } from './chart.js';
import { placeMap } from './map.js';
import { area, areaShort, count, DEAL_NAMES, distance, floorName, hasName, households, isoDate, money, nameOf, NONE, parking, schoolName, schoolSplit, TYPE_NAMES } from './format.js';

const FIRST = 10;
const PAGE = 50;
const dialog = $('detail');
let current = 0;
let map = null;

const fact = (label, value) => [h('dt', {}, label), h('dd', { class: value ? null : 'none' }, value || NONE)];
const link = (label, href) => h('a', { href, target: '_blank', rel: 'noopener' }, label);
const naver = (q) => `https://search.naver.com/search.naver?query=${encodeURIComponent(q)}`;
const kakao = (path) => `https://map.kakao.com/link/${path}`;

export function setupDetail(onClose) {
  dialog.addEventListener('close', () => { current++; dropMap(); onClose(); });
  dialog.addEventListener('click', (e) => { if (e.target === dialog) dialog.close(); });
}

function dropMap() {
  map?.remove();
  map = null;
}

export async function openDetail({ c, b, region, type, coverage, deal, areaIndex, dest }) {
  const id = ++current;
  const address = `${region.sido} ${region.name} ${c.dong} ${c.jibun ?? ''}`.trim();
  const commuteBox = h('div', {}, h('p', { class: 'none' }, NONE));
  const station = h('dd', { class: 'none' }, NONE);
  const deals = h('div', {}, h('p', { class: 'empty' }, '거래를 불러오는 중'));

  const hasPoint = c.lat != null && c.lng != null;
  const mapBox = h('div', { id: 'd-map' });

  dropMap();
  dialog.replaceChildren(
    h('div', { class: 'd-head' },
      h('div', {}, h('h2', { id: 'd-name' }, nameOf(c)), h('p', { class: 'sub' }, `${TYPE_NAMES[type]} / ${address}`)),
      h('button', { type: 'button', onclick: () => dialog.close() }, '닫기')),
    h('div', { class: 'd-body' },
      h('dl', { class: 'facts main' }, homeFacts(c), h('dt', {}, '가장 가까운 역'), station, busStop(c)),
      c.lat == null && h('p', { class: 'sub' }, '정확한 위치 자료가 없는 단지라 학교와 정류장을 표시하지 않습니다. 직접 확인: ',
        link('학구도안내서비스', SCHOOL_ZONES)),
      h('dl', { class: 'facts' },
        fact('준공', c.built && `${c.built}년`),
        fact('주차', parking(c.parking)),
        fact('면적', areaList(c))),
      h('h3', {}, '위치'),
      hasPoint ? [mapBox, inexact(c) && h('p', { class: 'sub' }, EXACT_NOTE[c.point])]
        : h('p', { class: 'none' }, NONE, ' / ', link('카카오맵에서 주소로 보기', kakao(`search/${encodeURIComponent(address)}`))),
      h('h3', {}, '실거래가'), deals,
      h('h3', {}, '대중교통'), commuteBox,
      h('h3', {}, '도로와 운전 시간'), roads(c.road),
      h('h3', {}, '바깥에서 보기'), links(c, address),
      h('p', { class: 'sub' }, '호가와 리뷰는 이 페이지에 모으지 않고 검색으로 연결합니다.')));
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
  if (hasPoint) map = placeMap(mapBox, c);

  if (c.commute?.stations) {
    station.replaceChildren('불러오는 중');
    loadRail().then((rail) => {
      const near = nearestStation(c, rail);
      station.className = near ? '' : 'none';
      station.replaceChildren(...(near
        ? [`${near.name} (${near.lines.join(', ')}), 직선거리 ${distance(near.m)}`, source(rail.stations_basis, c)]
        : ['2km 안에 역이 없습니다.']));
    }, () => station.replaceChildren('역 자료를 불러오지 못했습니다.'));
  }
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

/** Places that are not the building itself: a shop, a playground or a charging station at the same road address. */
const EXACT_NOTE = {
  shop: '같은 주소의 상가 좌표라 건물 위치와 조금 다를 수 있습니다.',
  facility: '같은 도로명주소의 놀이시설이나 전기차 충전소 좌표라 건물 위치와 조금 다를 수 있습니다.',
};
const inexact = (c) => c?.point in EXACT_NOTE;
const SCHOOL_ZONES = 'https://schoolzone.emac.kr';

/** Where a value comes from, under the value. */
function source(text, c) {
  const parts = [text && `출처: ${text.replace(/^(역 위치|정류장): /, '')}`, inexact(c) && `${EXACT_NOTE[c.point]} 거리가 조금 다를 수 있습니다.`].filter(Boolean);
  return parts.length ? h('span', { class: 'sub' }, parts.join(' / ')) : '';
}

const sourced = (label, value, ...notes) => [h('dt', {}, label), h('dd', { class: value ? null : 'none' }, value || NONE, value && notes)];

function homeFacts(c) {
  const home = households(c);
  const school = schoolName(c.school);
  const checkSchool = h('span', { class: 'sub' }, '한 학교로 정할 수 없는 위치입니다. ', link('학구도안내서비스', SCHOOL_ZONES), '에서 주소로 확인하세요.');
  return [
    sourced('세대수', home && `${count(home.total)}세대`, home && source(home.basis),
      home?.other && h('span', { class: 'sub' }, `${home.other.source}에는 ${count(home.other.total)}세대로 나옵니다. 한쪽은 함께 등록된 단지나 임대 동을 포함한 수일 수 있습니다.`)),
    !school && c.lat != null ? [h('dt', {}, '배정 초등학교'), h('dd', { class: 'none' }, NONE, checkSchool)] : sourced('배정 초등학교', school, schoolSplit(c.school).map((x) => h('span', { class: 'sub' }, x)),
      c.school?.near?.length > 0 && h('span', { class: 'sub warn' }, `가까이에 다른 통학구역(${c.school.near.join(', ')})이 있습니다. 사려는 동의 학교를 꼭 확인하세요.`),
      source(c.school?.basis),
      h('span', { class: 'sub' }, '단지 위치를 통학구역 지도에 맞춰 찾은 결과이고, 큰 단지는 동마다 학교가 다를 수 있습니다. 계약 전에 ', link('학구도안내서비스', SCHOOL_ZONES), '에서 주소로 확인하세요.')),
  ];
}

function busStop(c) {
  const stop = c.commute?.bus?.stops?.[0];
  // Files with measured stations have looked for a stop within 3 km, so none listed means there is none.
  if (!stop) return sourced('가장 가까운 정류장', c.commute?.nearest_stations && c.commute.bus === null ? '3km 안에 정류장이 없습니다.' : null);
  const routes = stop.routes && stop.routes.map((r) => r.name);
  return sourced('가장 가까운 정류장', `${stop.name}${stop.no ? ` (${stop.no})` : ''}, ${stop.m == null ? `도보 약 ${stop.walk}분` : `직선거리 ${distance(stop.m)}`}`,
    h('span', { class: 'sub' }, routes?.length ? `버스 ${routes.join(', ')}` : routes ? '서는 노선이 자료에 없습니다.' : '노선 정보 없음'), source(c.commute.bus.stops_basis, c));
}

function areaList(c) {
  const all = c.areas.map((m2, i) => area(m2, c.supply?.[i])).join(' / ');
  if (c.areas.length <= 6) return all;
  const span = `전용 ${areaShort(c.areas[0])} ~ ${areaShort(c.areas.at(-1))}, ${c.areas.length}개 면적`;
  return h('details', {}, h('summary', {}, span), all);
}

function dealView(all, c, coverage, deal, areaIndex, host) {
  if (!all.length) return h('p', { class: 'empty' }, '수집 기간 안에 거래가 없습니다.');
  const kindsHere = Object.keys(DEAL_NAMES);
  const n = Object.fromEntries(kindsHere.map((k) => [k, c.areas.map(() => 0)]));
  for (const d of all) n[d.deal][d.a]++;
  const has = (k) => (areaIndex == null ? n[k].some(Boolean) : n[k][areaIndex] > 0);
  let kind = [deal, ...kindsHere].find((k) => n[k] && has(k)) ?? all[0].deal;
  // Without a chosen area, start with the one that has the most deals of this kind.
  const options = c.areas.map((_, i) => kindsHere.some((k) => n[k][i]) && h('option', { value: i }));
  const select = h('select', { onchange: draw }, options);
  select.value = kindsHere.some((k) => n[k][areaIndex]) ? areaIndex : n[kind].indexOf(Math.max(...n[kind]));
  const mode = h('fieldset', { class: 'seg' }, h('legend', {}, '거래 유형'), kindsHere.map((k) => h('label', {},
    h('input', { type: 'radio', name: 'd-kind', value: k, checked: k === kind, onchange: () => { kind = k; draw(); } }), h('span', {}, DEAL_NAMES[k]))));
  const renewals = h('input', { type: 'checkbox', onchange: draw });
  const chart = h('div');
  const table = h('div');

  function draw() {
    options.forEach((o, i) => { if (o) o.textContent = `${area(c.areas[i], c.supply?.[i])} - ${count(n[kind][i])}건`; });
    // 매매 and 전세 share one chart, so that the gap between them shows. The table holds only the chosen kind.
    const kinds = kind === 'wolse' ? ['wolse'] : ['trade', 'jeonse'];
    const shown = all.filter((d) => d.a === +select.value && kinds.includes(d.deal) && !(renewals.checked && d.renewal));
    chart.replaceChildren(priceChart(shown, kinds, coverage, (host.clientWidth || dialog.clientWidth - 48)));
    table.replaceChildren(dealTable(shown.filter((d) => d.deal === kind), c, DEAL_NAMES[kind]));
  }
  draw();
  return h('div', {}, h('div', { class: 'controls' },
    h('label', {}, '면적', select),
    h('label', { class: 'check' }, renewals, '갱신 계약 제외')), chart, h('div', { class: 'controls' }, mode), table);
}

function dealTable(deals, c, name) {
  if (!deals.length) return h('p', { class: 'empty' }, `이 면적의 ${name} 거래가 없습니다.`);
  const body = h('tbody');
  const more = h('button', { type: 'button', class: 'more', onclick: add });
  let at = 0;
  function add() {
    const to = at + (at ? PAGE : FIRST);
    for (const d of deals.slice(at, to)) {
      const notes = [d.cancelled && '해제', d.renewal && '갱신', d.direct && '직거래'].filter(Boolean).join(', ');
      body.append(h('tr', { class: d.cancelled ? 'cancelled' : null },
        h('td', {}, isoDate(d.year, d.day)),
        h('td', { class: 'n' }, d.deal === 'wolse' ? `${money(d.price)} / ${count(d.rent)}만` : money(d.price)),
        h('td', { class: 'n' }, floorName(d.floor)),
        h('td', { class: 'n' }, areaShort(c.areas[d.a])), h('td', {}, notes)));
    }
    at = to;
    more.hidden = at >= deals.length;
    more.textContent = `더보기 (남은 ${count(deals.length - at)}건)`;
  }
  add();
  const note = deals.some((d) => d.cancelled)
    && h('p', { class: 'sub' }, '해제된 거래 옆에 같은 금액의 거래가 있으면, 해제 뒤 다시 신고된 계약일 수 있습니다.');
  return h('div', {}, note, h('div', { class: 'tablewrap' }, h('table', {},
    h('thead', {}, h('tr', {}, h('th', {}, '계약일'), h('th', { class: 'n' }, '금액'), h('th', { class: 'n' }, '층'), h('th', { class: 'n' }, '전용'), h('th', {}, '비고'))), body)), more);
}

function commute(c, rail, dest) {
  const near = h('table', {}, h('thead', {}, h('tr', {}, h('th', {}, '가까운 역'), h('th', { class: 'n' }, '도보 (추정)'), h('th', {}, '노선과 배차 간격'))),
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
  return h('div', {}, c.commute.stations?.length > 0 && h('div', { class: 'tablewrap' }, near), buses(c.commute.bus), h('br'),
    h('div', { class: 'tablewrap wrap' }, h('table', {}, h('thead', {}, h('tr', {}, h('th', {}, '도착역'), h('th', { class: 'n' }, '평일 아침 소요'), h('th', {}, '경로'))), out)),
    h('br'), form, rail.basis && h('p', { class: 'sub' }, rail.basis));
}

function route({ walk, ride, from, bus, estimated }, rail) {
  const station = rail.stations[from].name;
  const first = bus ? `${station}까지 버스 ${bus}번 이용 ${walk}분 (추정)` : `${station}까지 도보 ${walk}분`;
  return ride ? `${first}, 열차 ${ride}분 (${estimated ? '추정, ' : ''}대기 포함)` : first;
}

function buses(bus) {
  if (!bus?.stops?.length) return null;
  const name = (r) => (r.every == null ? r.name : `${r.name} (${r.every}분)`);
  return h('div', {}, h('br'), h('div', { class: 'tablewrap wrap' }, h('table', {},
    h('thead', {}, h('tr', {}, h('th', {}, '가까운 정류장'), h('th', { class: 'n' }, '직선거리'), h('th', { class: 'n' }, '도보 (추정)'), h('th', {}, '버스와 평일 배차 간격'))),
    h('tbody', {}, bus.stops.map((x) => h('tr', {}, h('td', {}, x.name), h('td', { class: 'n' }, x.m == null ? '-' : distance(x.m)), h('td', { class: 'n' }, `${x.walk}분`), h('td', {}, !x.routes?.length ? NONE : x.routes.map((r, i) => [i ? ', ' : '', h('span', { class: 'keep' }, name(r))]))))))),
  bus.basis && h('p', { class: 'sub' }, bus.basis));
}

function headway(l) {
  const t = [l.peak != null && `출퇴근 ${l.peak}분`, l.offpeak != null && `평시 ${l.offpeak}분`].filter(Boolean);
  return t.length ? `${l.name} (${t.join(', ')})` : l.name;
}

function roads(road) {
  const near = road?.near ?? [];
  const drive = road?.drive ?? [];
  if (!near.length && !drive.length) return h('p', { class: 'none' }, road?.note || NONE);
  const mins = (v) => (v == null ? '-' : `${v}분`);
  return h('div', {},
    near.length > 0 && h('p', {}, near.map((r) => `${r.name} ${count(r.m)}m`).join(' / ')),
    drive.length > 0 && h('div', { class: 'tablewrap' }, h('table', {}, h('thead', {}, h('tr', {}, h('th', {}, '도착지'), h('th', { class: 'n' }, '17-19시 (추정)'), h('th', { class: 'n' }, '10-16시 (추정)'))),
      h('tbody', {}, drive.map((d) => h('tr', {}, h('td', {}, d.to), h('td', { class: 'n' }, mins(d.peak)), h('td', { class: 'n' }, mins(d.offpeak))))))),
    road.note && h('p', {}, road.note),
    road.basis && h('p', { class: 'sub' }, road.basis));
}

// 호가 and reviews are linked, never copied: see docs/PLAN.md phase 4.
function links(c, address) {
  const q = hasName(c) ? `${c.dong} ${c.name}` : address;
  const hasPoint = c.lat != null && c.lng != null;
  const place = `${encodeURIComponent(nameOf(c).replaceAll(',', ' '))},${c.lat},${c.lng}`;
  return h('div', { class: 'links' },
    link('네이버에서 매물 찾기', naver(`${q} 매물`)),
    link('네이버에서 호갱노노 리뷰 찾기', naver(`호갱노노 ${q}`)),
    link('네이버에서 후기 찾기', naver(`${q} 후기`)),
    link('카카오맵', kakao(hasPoint ? `map/${place}` : `search/${encodeURIComponent(address)}`)),
    hasPoint && link('카카오맵 길찾기', kakao(`to/${place}`)));
}
