// The 예산 검토 tab: what a buyer can pay under the loan rules, and where homes sold within that price.
import { $, foldFilters, h, s } from './dom.js';
import { findStation, tripTime } from './filter.js';
import { areaShort, count, distance, households, money, nameOf, NONE, perUnit, schoolName } from './format.js';
import { groupOf } from './groups.js';
import { COSTS } from './costs.js';
import { DIDIMDOL, didimdol, didimLoan } from './didimdol.js';
import { AVERAGE, averageRate, bankLoan, budget, dsrLimit, isRegulated, maxPrice, monthly, placeOf, RATE_TYPES, reachOf, RULES, stressRate, typical } from './loan.js';
import { TARGET_DEFAULTS, targets } from './targets.js';

const PAGE = 50;
const SAVED = 'kr-budget';
const MONEY = {
  buyer: 'none', first: '', modest: '', home: 'family', kids: '0', newlywed: '', birth: '', cash: '', costs: '', repair: '', discount: '', appraisal: '', scrivener: '', assets: '', income: '', single: '', debts: '', interest: '',
  type: 'variable', rate: '', years: '30', price: '',
};
const SIZE = 84; // ㎡, while no 단지 is chosen. The taxes only change above 85㎡.
/** The filters this tab shares with the 가격별 검색 tab. */
export const SHARED = ['area', 'units', 'parking', 'built', 'station', 'deals', 'dest', 'mins'];
const EXTRA = ['built', 'station', 'deals', 'dest', 'mins'];
/** 주택 유형. Only this tab has it; 오피스텔 deals exist for 서울 only. */
const HOUSING = {
  apt: '아파트 전체',
  pure: '아파트 (오피스텔이 같은 지번에 있는 단지 제외)',
  offi: '오피스텔 (서울만)',
};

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

/** The numbers of the form, or null while cash or income is missing. Null inside means not answered. */
export function readMoney(m) {
  if (m.cash === '' || m.income === '') return null;
  const n = (x) => Math.max(0, +x || 0);
  const some = (x, times = 1) => (x === '' ? null : n(x) * times);
  return {
    buyer: m.buyer === 'none' ? (m.first ? 'first' : m.modest ? 'modest' : 'none') : m.buyer, home: m.home, kids: +m.kids, newlywed: !!m.newlywed, birth: !!m.birth, type: m.type, years: +m.years,
    cash: n(m.cash), moving: n(m.costs) + n(m.repair), mover: n(m.costs), repair: n(m.repair), assets: some(m.assets, 10000), income: n(m.income), single: some(m.single),
    // Without the interest of the other loans, their whole payment counts, which can only lower the result.
    discount: m.discount === '' ? COSTS.defaults.discount : n(m.discount), appraisal: m.appraisal === '' ? COSTS.defaults.appraisal : n(m.appraisal), scrivener: m.scrivener === '' ? null : n(m.scrivener),
    debts: n(m.debts), interest: some(m.interest) ?? n(m.debts), rate: m.rate === '' ? averageRate(m.type) : n(m.rate),
  };
}

/** Rows that sold for no more than the buyer can pay for them, by a bank loan or 디딤돌, with taxes and fees. */
export function withinReach(rows, regions, complexes, p) {
  if (!p) return rows;
  const reach = reachOf(p);
  const places = new Map(regions.map((r) => [r.code, r]));
  return rows.filter((row) => {
    if (row.trade_med12 == null) return false;
    const m2 = complexes.get(row.region)?.[row.b]?.areas[row.a];
    return m2 != null && row.trade_med12 <= reach(places.get(row.region), m2).top;
  });
}

/** Wires the tab. `load()` gives {rows, complexes, regions} of all 수도권, `getAreas()` the outlines of the map. */
export function createBudget({ load, getAreas, getRail, onOpen, onChange }) {
  const form = $('b-money');
  const filters = $('b-filters');
  let m = { ...MONEY };
  let f = { ...TARGET_DEFAULTS };
  let side = true, target = null;
  let picked = '', view = 'near', limit = PAGE, run = 0, timer;
  let data, areas, rail = null, housing = 'apt', cache = {}, hits = [], groups = new Map(), unknown = 0;

  try {
    const { target: t = null, unit, ...saved } = JSON.parse(localStorage.getItem(SAVED) ?? '{}');
    // Cash and costs were typed in 억원 before; amounts saved without the unit mark are converted to 만원.
    if (unit !== 'man') for (const k of ['cash', 'costs']) if (saved[k] !== '' && saved[k] != null) saved[k] = String(Math.round(+saved[k] * 10000) || '');
    Object.assign(m, saved);
    target = t;
  } catch { /* a blocked storage only means nothing is remembered */ }
  // Older saved choices had 생애최초 and 서민·실수요자 in the 주택 보유 list.
  if (m.buyer === 'first' || m.buyer === 'modest') { m[m.buyer] = true; m.buyer = 'none'; }
  if (!RULES.buyers[m.buyer]) m.buyer = MONEY.buyer;
  if (!RATE_TYPES[m.type]) m.type = MONEY.type;

  form.elements.buyer.append(...Object.entries(RULES.buyers).filter(([k]) => k !== 'first' && k !== 'modest').map(([k, v]) => h('option', { value: k }, v.name)));
  form.elements.type.append(...Object.entries(RATE_TYPES).map(([k, v]) => h('option', { value: k }, v.name)));
  for (const b of form.querySelectorAll('.perk .info')) b.addEventListener('click', () => {
    const note = b.nextElementSibling;
    note.hidden = !note.hidden;
    b.setAttribute('aria-expanded', String(!note.hidden));
  });
  // The same filters as in 가격별 검색, so a new choice there shows up here too.
  for (const k of SHARED) {
    const label = $('t-filters').elements[k].closest('label').cloneNode(true);
    label.classList.toggle('extra', EXTRA.includes(k));
    filters.insertBefore(label, filters.lastElementChild);
  }
  $('b-order').append(...[...$('t-order').options].map((o) => o.cloneNode(true)));
  $('b-view').append(...Object.entries(VIEWS).map(([k, [name]]) => h('button', { type: 'button', 'data-view': k, onclick: () => { view = k; drawMap(); } }, name)));
  $('b-sources').append(...[...RULES.sources, ...DIDIMDOL.sources, ...COSTS.sources].map(([name, href]) => h('li', {}, h('a', { href, target: '_blank', rel: 'noopener' }, name))));
  const pick1 = h('label', {}, '주택 유형', h('select', { name: 'housing' }, Object.entries(HOUSING).map(([k, v]) => h('option', { value: k }, v))));
  filters.insertBefore(pick1, filters.firstElementChild);
  const labelExtra = foldFilters(filters, $('b-extra'), () => EXTRA.filter((k) => f[k]).length);

  function sync() {
    for (const k of Object.keys(MONEY)) {
      const el = form.elements[k];
      if (el.type === 'checkbox') el.checked = !!m[k]; else el.value = m[k];
    }
    form.elements.first.disabled = form.elements.modest.disabled = m.buyer !== 'none';
    $('b-target').textContent = target ? `목표 단지: ${target.name} ${areaShort(target.m2)}. 집값은 12개월 중앙값입니다.` : '';
    $('b-target').hidden = !target;
    $('b-rate').replaceChildren(`${AVERAGE.month} 은행 신규 주택담보대출 평균: 전체 ${AVERAGE.all.toFixed(2)}%, 고정형 ${AVERAGE.fixed.toFixed(2)}%, 변동형 ${AVERAGE.variable.toFixed(2)}%. `,
    h('a', { href: AVERAGE.source, target: '_blank', rel: 'noopener' }, AVERAGE.published ? `한국은행 ${AVERAGE.published} 발표 (헤럴드경제)` : '한국은행 경제통계시스템'));
    form.elements.rate.placeholder = `평균 ${averageRate(m.type).toFixed(2)}`;
    const offi = housing === 'offi';
    filters.elements.units.disabled = offi;
    if (offi) f.units = '';
    for (const k of SHARED) filters.elements[k].value = f[k];
    $('b-order').value = f.order;
    filters.elements.housing.value = housing;
    $('b-find').disabled = offi;
    if (offi) $('b-found').replaceChildren();
    $('b-housing').textContent = {
      pure: '같은 지번에 오피스텔 거래가 있는 단지를 뺍니다. 오피스텔 거래 자료가 있는 서울만 가려낼 수 있어, 경기와 인천은 모두 남습니다. 국토교통부 신고 기준으로 아파트인 단지도 주상복합이면 빠질 수 있습니다.',
      offi: '오피스텔은 대출과 세금 규칙이 아파트와 달라 위의 대출 계산을 적용하지 않았습니다. 최근 12개월에 거래된 서울 오피스텔을 아래 조건으로 보여 줍니다.',
    }[housing] ?? '';
    $('b-housing').hidden = housing === 'apt';
    labelExtra();
  }

  // ---- 대출 계산
  {
    const dlg = $('b-didim-dlg');
    $('b-didim-box').addEventListener('click', () => dlg.showModal());
    dlg.addEventListener('click', (e) => { if (e.target === dlg) dlg.close(); });
  }
  const pay = (loan, rate, years) => `${count(Math.round(monthly(loan, rate, years)))}만원`;
  const LIMITS = { cap: '집값별 한도', dsr: 'DSR', ltv: 'LTV', dti: 'DTI' };

  function drawLoan() {
    const p = readMoney(m);
    const buyer = RULES.buyers[p?.buyer ?? m.buyer];
    $('b-note').textContent = buyer.note ?? '';
    $('b-note').hidden = !buyer.note;
    $('b-result').hidden = !p;
    $('b-empty').hidden = !!p;
    if (!p) return;
    const asked = +m.price > 0 ? Math.round(+m.price * 10000) : null;
    if (target) side = target.regulated;
    const d = didimdol(p);
    const m2 = target?.m2 ?? SIZE;
    const place = target ? { regulated: target.regulated, deduct: target.deduct, metro: target.metro } : typical(side);

    // Both kinds of place, so the difference is visible at once.
    const top = (regulated) => {
      const at = typical(regulated);
      const bank = maxPrice(p, at, SIZE, (x) => bankLoan(p, at, x).loan);
      const fund = d.ok ? Math.min(d.home.price, maxPrice(p, at, SIZE, (x) => didimLoan(p, d, at, x).loan)) : null;
      return { bank, fund };
    };
    const tops = [top(true), top(false)];
    const row = (name, get, cls) => h('tr', { class: cls }, h('th', { scope: 'row' }, name), tops.map((t) => h('td', {}, get(t))));
    $('b-table').replaceChildren(
      h('thead', {}, h('tr', {}, h('td'), h('th', { scope: 'col' }, '규제지역', h('span', { class: 'sub' }, '서울 전체, 경기 15곳')), h('th', { scope: 'col' }, '그 외 수도권', h('span', { class: 'sub' }, '인천, 나머지 경기')))),
      h('tbody', {}, row('은행 대출로', (t) => h('b', {}, won(t.bank)), 'best'),
        row('디딤돌로', (t) => (t.fund == null ? h('span', { class: 'none' }, '조건에 안 맞음') : h('b', {}, won(t.fund))), 'best')));

    $('b-side').hidden = !!target;
    for (const b of $('b-side').children) b.setAttribute('aria-pressed', String((b.dataset.side === 'yes') === side));

    const best = maxPrice(p, place, m2, (x) => bankLoan(p, place, x).loan);
    const price = asked ?? best;
    const bank = bankLoan(p, place, price);
    const b = budget(p, place, price, m2, bank.loan);
    $('b-verdict').replaceChildren(...verdict(p, b, asked, best));
    $('b-rules').replaceChildren(...rules(p, bank));
    $('b-dsr').replaceChildren(...working(p, bank, b));
    fund(p, d, place, asked, m2);
  }

  /** Whether the price is within reach, a bar of where the money comes from, and the sums. */
  function verdict(p, b, asked, best) {
    const used = b.ok ? b.need : b.loan;
    const cash = Math.min(p.cash, b.total);
    const part = (cls, x) => x > 0 && h('i', { class: cls, style: `width:${(x / b.total) * 100}%` });
    const line = (name, x, cls) => h('tr', { class: cls }, h('th', { scope: 'row' }, name), h('td', {}, x));
    const c = b.costs;
    return [
      h('h3', {}, !asked ? `최고 집값 ${won(b.price)}` : b.ok ? `목표 집값 ${money(b.price)}, 살 수 있습니다` : `목표 집값까지 ${won(Math.ceil(b.short))} 모자랍니다`),
      !asked && h('p', { class: 'how' }, `현금 ${won(p.cash)}${p.moving > 0 ? ` 중 이사비와 수리비 ${won(p.moving)}을 빼고 ${won(Math.max(0, p.cash - p.moving))}이 남습니다` : ''}. 여기에 대출 ${won(used)}을 더한 돈으로 집값 ${won(b.price)}과 세금과 수수료 ${won(b.costs.total)}을 냅니다.`),
      !asked && p.moving > 0 && p.moving >= p.cash * 0.25 && h('p', { class: 'warn' }, `${p.cash > 0 ? `이사비와 수리비가 현금의 ${Math.round((p.moving / p.cash) * 100)}%를 차지합니다.` : '이사비와 수리비가 가진 현금보다 많습니다.'} 이 칸은 만원 단위입니다. 비용이 없다면 비워 두세요.`),
      asked && !b.ok && h('p', {}, `은행 대출로 살 수 있는 최고 집값은 ${won(best)}입니다. 이 집을 사려면 현금이 ${won(Math.ceil(p.cash + b.short))} 있어야 합니다.`),
      b.total > 0 && h('div', { class: 'funds', role: 'img', 'aria-label': `현금 ${won(cash)}, 대출 ${won(used)}, 부족 ${won(b.short)}` }, part('cash', cash), part('loan', used), part('short', b.short)),
      h('ul', { class: 'b-legend' }, h('li', {}, h('i', { class: 'cash' }), `현금 ${won(cash)}`), h('li', {}, h('i', { class: 'loan' }), `대출 ${won(used)}`), b.short > 0 && h('li', {}, h('i', { class: 'short' }), `부족 ${won(Math.ceil(b.short))}`)),
      h('table', { class: 'sums' }, h('tbody', {},
        line('집값', won(b.price)),
        line(['취득세', h('span', { class: 'sub' }, `${+c.rate.toFixed(2)}%${c.relief ? `, 감면 ${won(c.relief)} 뺌` : ''}. 지방교육세${c.rural ? '와 농어촌특별세' : ''} 포함`)], won(c.tax + c.education + c.rural)),
        line(['중개보수', h('span', { class: 'sub' }, `최고 ${c.percent}%, 부가세 포함`)], won(c.fee)),
        line(['채권 할인료 (추정)', h('span', { class: 'sub' }, c.bond.bond > 0 ? `채권 ${won(c.bond.bond)} 매입 (시가표준액 ${won(c.bond.value)}로 가정), 할인율 ${p.discount}%${m.discount === '' ? ` (${COSTS.discountDate} 기준)` : ''}` : '시가표준액 2천만원 미만이라 매입하지 않음')], won(c.bond.cost)),
        line(['등기 비용 (추정)', h('span', { class: 'sub' }, c.own ? '법무사 보수는 직접 넣은 값, 등기신청수수료와 인지세 포함 (인지세는 매도인과 반반)' : '법무사 보수 (부가세, 채권 매입 대행 포함), 등기신청수수료, 계약서 인지세 (매도인과 반반)')], won(c.registry)),
        p.mover > 0 && line('이사비', won(p.mover)),
        p.repair > 0 && line('수리비', won(p.repair)),
        line('모두 더하면', won(b.total), 'sum'),
        line(['매달 상환', h('span', { class: 'sub' }, `대출 ${won(used)}, 연 ${p.rate.toFixed(2)}%, ${p.years}년`)], pay(used, p.rate, p.years)),
        line('총이자', won(Math.max(0, monthly(used, p.rate, p.years) * p.years * 12 - used))))),
    ].filter(Boolean);
  }

  /** Which of the limits decides, how much it takes off, and all of them side by side. */
  function rules(p, bank) {
    const { limits, by, loan } = bank;
    const income = Math.min(limits.dsr, limits.dti);
    const why = by === 'cap' || by === 'ltv'
      ? [h('b', {}, `${LIMITS[by]} 때문에 대출이 ${won(income - loan)} 줄었습니다.`), ` 소득만 보면 ${won(income)}까지 되지만 규제로 ${won(loan)}까지만 나옵니다.`]
      : [h('b', {}, `소득이 대출을 정합니다 (${LIMITS[by]}).`), ` 집값과 지역 기준으로는 ${won(Math.min(limits.cap, limits.ltv))}까지 되지만 소득으로는 ${won(loan)}까지입니다.`];
    const stress = by === 'dsr' && dsrLimit({ ...p, type: 'fixed' }) - limits.dsr;
    const most = Math.max(...Object.values(limits), 1);
    const notes = { cap: '집값 구간별 최고액', dsr: `소득의 ${RULES.dsr}%`, ltv: `집값의 ${bank.ltv}%`, dti: `소득의 ${bank.dti}%` };
    return [
      h('h3', {}, `대출 한도 ${won(loan)}`),
      h('p', {}, why, stress > 0.5 && ` 스트레스 금리가 없다면 ${won(stress)} 더 나옵니다.`),
      h('ul', { class: 'limits' }, Object.entries(LIMITS).map(([k, name]) => h('li', { class: k === by ? 'on' : null },
        h('span', {}, name, h('span', { class: 'sub' }, notes[k])),
        h('span', { class: 'bar-of' }, h('i', { style: `width:${(limits[k] / most) * 100}%` })),
        h('span', { class: 'n' }, won(limits[k]), k === by && h('span', { class: 'sub' }, '적용'))))),
    ];
  }

  function working(p, bank, b) {
    const add = stressRate(p.type, p.years);
    const loan = b.ok ? b.need : b.loan;
    const year = monthly(loan, p.rate + add, p.years) * 12;
    const share = (x) => (p.income ? `${((x / p.income) * 100).toFixed(1)}%` : '-');
    const other = monthly(loan, p.rate, p.years) * 12 + p.interest;
    return [
      h('summary', {}, `계산 과정: DSR ${share(year + p.debts)}, DTI ${share(other)}`),
      h('ol', {},
        h('li', {}, `DSR에 쓰는 금리: ${p.rate.toFixed(2)}% + 스트레스 ${add.toFixed(2)}% = ${(p.rate + add).toFixed(2)}%. ${RATE_TYPES[p.type].name}은 스트레스 금리 ${RULES.stress}%의 ${Math.round((add / RULES.stress) * 100)}%만 더합니다.`),
        h('li', {}, `대출 ${won(loan)}의 1년 원리금: ${won(year)}`),
        h('li', {}, `DSR: (${won(year)} + 다른 대출 원리금 ${won(p.debts)}) / 소득 ${won(p.income)} = ${share(year + p.debts)}. 기준은 ${RULES.dsr}%입니다.`),
        h('li', {}, `DTI: 스트레스 금리 없이, 다른 대출은 이자만 더해 ${share(other)}. 기준은 ${bank.dti}%입니다.`)),
    ];
  }

  /** The 디딤돌 conditions one by one, and what it gives at the target price, or at the highest price it reaches. */
  function fund(p, d, place, asked, m2) {
    const price = asked ?? (d.ok ? Math.min(d.home.price, maxPrice(p, place, m2, (x) => didimLoan(p, d, place, x).loan)) : 0);
    const mark = { true: '충족', false: '안 됨', null: '확인 필요' };
    const checks = [...d.checks,
      { name: '집값', ok: !asked || price <= d.home.price, text: `${won(d.home.price)} 이하` },
      ...(target ? [{ name: '면적', ok: m2 <= d.home.m2, text: `전용 ${d.home.m2}㎡ 이하` }] : [])];
    const fits = checks.every((x) => x.ok !== false);
    const failed = checks.filter((x) => x.ok === false).map((x) => x.name);
    const one = didimLoan(p, d, place, price);
    const b = budget(p, place, price, m2, one.loan);
    const text = !d.ok ? `${failed.join(', ')} 조건이 맞지 않아 받을 수 없습니다.`
      : !asked ? `디딤돌로는 ${won(price)}까지 살 수 있습니다. 그때 대출은 ${won(b.need)}, 매달 ${pay(b.need, d.rate, d.years)}입니다.`
      : !fits ? `내 조건은 맞지만 목표 집값 ${won(price)}은 ${failed.join(', ')} 조건을 넘습니다.`
        : b.ok ? `목표 집값 ${won(price)}에 필요한 ${won(b.need)}을 빌릴 수 있습니다. 매달 ${pay(b.need, d.rate, d.years)}입니다.`
          : `목표 집값 ${won(price)}에는 ${won(one.loan)}까지 나와 ${won(Math.ceil(b.short))} 모자랍니다.`;
    const by = { cap: '상품 최고액', ltv: `집값의 ${DIDIMDOL.ltv}%${one.deduct ? `에서 방공제 ${won(one.deduct)} 뺌` : ''}`, dti: `소득의 ${DIDIMDOL.dti}% (DTI)` }[one.by];
    const state = d.ok && fits ? (d.open || checks.some((x) => x.ok == null) ? '가능성 있음' : '가능') : '불가능';
    const body = [
      h('h3', {}, `${d.name}: ${state}`),
      h('p', {}, text, d.ok && fits && by && ` 한도를 정한 것: ${by}.`),
      h('ul', { class: 'checks' }, checks.map((x) => h('li', { class: x.ok === false ? 'no' : x.ok ? 'yes' : null }, h('b', {}, `${x.name} ${mark[x.ok]}`), ` ${x.text}`))),
      h('p', { class: 'sub' }, `${d.ok ? `금리 연 ${d.rate.toFixed(2)}% (${d.years}년, 우대금리 빼기 전), 최고 ${won(d.cap)}. ` : ''}전용 ${d.home.m2}㎡ 이하 집만 되고, 한 달 안에 전입해 2년 이상 살아야 합니다. 은행 대출과 합쳐서 계산하지 않습니다.`),
    ];
    // A small box with the answer; the details open in a pop-up so the map stays near the top.
    const box = $('b-didim-box');
    box.textContent = `${d.name}: ${state}`;
    box.dataset.state = state;
    const dlg = $('b-didim-dlg');
    dlg.replaceChildren(...body, h('button', { type: 'button', onclick: () => dlg.close() }, '닫기'));
    return [];
  }

  // ---- 목표 단지
  function drawFound() {
    const q = $('b-find').value.replace(/\s/g, '').toLowerCase();
    const box = $('b-found');
    box.replaceChildren();
    if (housing === 'offi' || q.length < 2 || !data) return;
    const names = new Map(data.regions.map((r) => [r.code, r]));
    const found = new Map();
    for (const row of data.rows) {
      if (row.trade_med12 == null) continue;
      const c = data.complexes.get(row.region)?.[row.b];
      if (!c || !`${nameOf(c)}${(c.alt ?? []).join('')}`.replace(/\s/g, '').toLowerCase().includes(q)) continue;
      const key = `${row.region}/${row.b}`;
      if (!found.has(key)) found.set(key, { c, r: names.get(row.region), n: 0, rows: [] });
      const x = found.get(key);
      x.n += row.trade_n12;
      x.rows.push({ m2: c.areas[row.a], price: row.trade_med12, n: row.trade_n12 });
    }
    const list = [...found.values()].sort((a, b) => b.n - a.n).slice(0, 6);
    box.append(...list.map((x) => h('li', {}, h('span', {}, h('b', {}, nameOf(x.c)), h('span', { class: 'sub' }, `${x.r.sido} ${x.r.name} ${x.c.dong}`)),
      h('span', { class: 'sizes' }, x.rows.sort((a, b) => b.n - a.n).slice(0, 4).map((s) => h('button', { type: 'button', onclick: () => aim(x, s) }, `${areaShort(s.m2)} ${money(s.price)}`))))));
    if (!list.length) box.append(h('li', { class: 'sub' }, '최근 12개월에 거래된 아파트 중에는 없습니다.'));
  }

  function aim(x, s) {
    target = { name: nameOf(x.c), m2: s.m2, ...placeOf(x.r) };
    m.price = String(s.price / 10000);
    $('b-find').value = '';
    drawFound();
    save();
    refresh();
  }

  function save() {
    try { localStorage.setItem(SAVED, JSON.stringify({ ...m, target, unit: 'man' })); } catch { /* as above */ }
  }

  // ---- 지도
  /** Filters on 세대수 and 주차 drop homes without a value. Areas where nothing has one get "자료 없음". */
  const skip = (c) => housing === 'pure' && c.mixed;
  const money1 = () => (housing === 'offi' ? null : readMoney(m));
  const label = () => (housing === 'offi' ? '오피스텔' : '아파트');

  function countKnown() {
    const has = [f.units && ((c) => households(c)), f.parking && ((c) => perUnit(c.parking) != null)].filter(Boolean);
    groups = new Map(areas.areas.map((a) => [a.name, { n: 0, known: false, kinds: new Set() }]));
    unknown = 0;
    for (const r of data.regions) {
      for (const c of data.complexes.get(r.code)) {
        const g = groups.get(groupOf(r, c));
        if (!g || skip(c)) continue;
        g.kinds.add(isRegulated(r));
        if (has.every((test) => test(c))) g.known = true;
        else unknown++;
      }
    }
  }

  function select() {
    const byCode = new Map(data.regions.map((r) => [r.code, r]));
    const rows = withinReach(data.rows, data.regions, data.complexes, money1());
    hits = targets(rows, data.complexes, { ...f, deal: 'trade' }, f.dest ? rail : null, () => 0).filter((x) => !skip(x.c));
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
    t.replaceChildren(h('b', {}, name), h('br'), say(g), ...(housing === 'offi' ? [] : [h('br'), kind(g)]));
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
  /** 디딤돌 where it covers this home, because it costs less, and otherwise the bank loan. Taxes and fees are in `need`. */
  function best(p, d, place, { price, m2 }) {
    if (d.ok && m2 <= d.home.m2 && price <= d.home.price && d.rate < p.rate) {
      const b = budget(p, place, price, m2, didimLoan(p, d, place, price).loan);
      if (b.ok) return { need: b.need, name: '디딤돌', rate: d.rate, years: d.years };
    }
    const b = budget(p, place, price, m2, bankLoan(p, place, price).loan);
    // Within reach by 디딤돌 only.
    return b.ok ? { need: b.need, name: '은행', rate: p.rate, years: p.years } : { need: b.need, name: '디딤돌', rate: d.rate, years: d.years };
  }

  function drawList() {
    const g = groups.get(picked);
    $('b-list').hidden = !g;
    if (!g) return;
    const p = money1();
    const d = p && didimdol(p);
    const where = new Map(data.regions.map((r) => [r.code, placeOf(r)]));
    const names = new Map(data.regions.map((r) => [r.code, r.name]));
    const inside = hits.filter((x) => x.group === picked);
    const to = f.dest ? findStation(rail, f.dest) : -1;
    $('b-title').textContent = `${picked}: ${say(g)}`;
    $('b-kind').textContent = housing === 'offi' ? '' : `${kind(g)}${g.kinds.has(true) ? `. ${g.kinds.size > 1 ? '그 부분의 ' : ''}아파트는 토지거래허가를 받아야 살 수 있습니다.` : ''}`;
    const heads = ['단지', '12개월 중앙값', p && '필요한 대출', p && '매달 상환', '거래', '세대수', '주차', '배정 초등학교', '가까운 역 (직선거리)', to >= 0 && `${rail.stations[to].name}까지`].filter(Boolean);
    const td = (label, value) => h('td', { 'data-l': label, class: value == null ? 'none' : null }, h('div', {}, value ?? NONE));
    const line = (r) => h('span', { class: 'line' }, h('b', { class: 'keep' }, money(r.price)), ' ', h('span', { class: 'sub keep' }, `${areaShort(r.m2)}, ${count(r.n)}건`));
    $('b-rows').replaceChildren(
      h('thead', {}, h('tr', {}, heads.map((x) => h('th', { scope: 'col' }, x)))),
      h('tbody', {}, inside.length ? inside.slice(0, limit).map((x) => {
        const main = x.rows[0];
        const loan = p && best(p, d, where.get(x.region), main);
        return h('tr', { onclick: () => onOpen(x.key, main.a) },
          h('td', { class: 'who' }, h('button', { type: 'button', onclick: (e) => { e.stopPropagation(); onOpen(x.key, main.a); } }, nameOf(x.c)),
            h('span', { class: 'sub' }, [names.get(x.region), x.c.dong, x.c.built && `${x.c.built}년`].filter(Boolean).join(' '))),
          td('12개월 중앙값', [x.rows.slice(0, 3).map(line), x.rows.length > 3 && h('span', { class: 'sub' }, `외 ${x.rows.length - 3}개 면적`)]),
          p && td('필요한 대출', [h('span', { class: 'keep' }, loan.need ? won(Math.ceil(loan.need)) : '없음'), h('span', { class: 'sub' }, `${loan.need ? `${loan.name}, ` : ''}${areaShort(main.m2)} 기준`)]),
          p && td('매달 상환', loan.need ? pay(loan.need, loan.rate, loan.years) : '없음'),
          td('거래', `${count(x.n)}건`),
          td('세대수', x.units && `${count(x.units)}세대`),
          td('주차', x.cars == null ? null : `세대당 ${x.cars.toFixed(2)}대`),
          td('배정 초등학교', x.c.school?.names?.length ? [schoolName(x.c.school), x.c.school.near?.length > 0 && h('span', { class: 'sub' }, '다른 통학구역이 가까움')] : null),
          td('가까운 역', x.near ? [x.near.name, h('span', { class: 'sub' }, `${x.near.lines.join(', ')} ${distance(x.near.m)}`)] : null),
          to >= 0 && td('통근', x.trip ? tripTime(x.trip) : null));
      }) : h('tr', {}, h('td', { colspan: heads.length, class: 'empty' }, g.known ? '이 예산과 조건에 맞는 단지가 없습니다.' : '고른 조건의 자료가 이 지역에는 아직 없습니다.'))));
    $('b-more').hidden = inside.length <= limit;
  }

  function drawPlaces() {
    select();
    const p = money1();
    const total = [...groups.values()].reduce((n, g) => n + g.n, 0);
    const status = [p ? `이 예산 안에서 최근 12개월에 거래된 ${label()}: ${count(total)}개 단지.` : housing === 'offi' ? `최근 12개월에 거래된 서울 오피스텔: ${count(total)}개 단지.` : `예산을 넣으면 살 수 있는 단지만 셉니다. 지금은 최근 12개월에 거래된 ${count(total)}개 단지가 모두 보입니다.`];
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
    const type = housing === 'offi' ? 'offi' : 'apt';
    if (!cache[type]) $('b-status').textContent = '단지를 불러오는 중';
    try {
      const [d, a, r] = await Promise.all([cache[type] ?? load(type), areas ?? getAreas(), f.dest ? getRail() : rail]);
      if (id !== run) return;
      cache[type] = d;
      [data, areas, rail] = [d, a, r];
    } catch {
      if (id === run) $('b-status').replaceChildren('자료를 불러오지 못했습니다. ', h('button', { type: 'button', onclick: refresh }, '다시 시도'));
      return;
    }
    $('b-places').hidden = false;
    drawPlaces();
    drawFound();
  }

  const later = (job, ms) => { clearTimeout(timer); timer = setTimeout(job, ms); };
  form.addEventListener('input', (e) => (e.target.id === 'b-find' ? drawFound() : later(() => {
    const before = m.price;
    for (const k of Object.keys(MONEY)) m[k] = form.elements[k].type === 'checkbox' ? (form.elements[k].checked ? '1' : '') : form.elements[k].value.trim();
    if (m.price !== before) target = null;
    save();
    limit = PAGE;
    refresh();
  }, 200)));
  for (const b of $('b-side').children) b.addEventListener('click', () => { side = b.dataset.side === 'yes'; drawLoan(); });
  form.addEventListener('submit', (e) => e.preventDefault());
  form.addEventListener('reset', (e) => {
    e.preventDefault();
    clearTimeout(timer);
    m = { ...MONEY };
    target = null;
    try { localStorage.removeItem(SAVED); } catch { /* as above */ }
    refresh();
  });
  filters.addEventListener('input', (e) => later(() => {
    for (const k of SHARED) f[k] = filters.elements[k].value.trim();
    housing = filters.elements.housing.value;
    picked = '';
    limit = PAGE;
    refresh();
  }, e.target.name === 'dest' ? 300 : 0));
  filters.addEventListener('submit', (e) => e.preventDefault());
  filters.addEventListener('reset', (e) => { e.preventDefault(); clearTimeout(timer); f = { ...TARGET_DEFAULTS }; housing = 'apt'; refresh(); });
  $('b-order').addEventListener('change', () => { f.order = $('b-order').value; select(); drawList(); onChange(); });
  $('b-more').addEventListener('click', () => { limit += PAGE; drawList(); });
  new ResizeObserver(() => { if (!$('tab-budget').hidden && data) drawMap(); }).observe($('b-mapbox'));

  const params = () => Object.fromEntries([...SHARED, 'order'].filter((k) => f[k] !== TARGET_DEFAULTS[k]).map((k) => [k, f[k]]));
  return {
    refresh,
    /** For the link. Amounts are left out on purpose: they stay in this browser. */
    params: () => ({ ...params(), ...(housing !== 'apt' && { kind: housing }), ...(picked && { at: picked }) }),
    /** 'apt' or 'offi': the kind of deals shown, for opening a 단지. */
    type: () => (housing === 'offi' ? 'offi' : 'apt'),
    dest: () => f.dest,
    restore(p) {
      for (const k of [...SHARED, 'order']) f[k] = p.get(k) ?? TARGET_DEFAULTS[k];
      if (p.has('kind')) housing = HOUSING[p.get('kind')] ? p.get('kind') : 'apt';
      if (p.has('at')) picked = p.get('at');
    },
  };
}
