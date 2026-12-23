// Loan rules and sums of the 예산 검토 tab. When a rule or an average rate changes, change it here.
// Banks only. Money is in 만원, rates are in percent a year.

export const RULES = {
  checked: '2026-12-23',
  dsr: 40, // 은행권
  // A loan to buy a home anywhere in 수도권 stops at `cap` for a price up to `to`.
  caps: [{ to: 150000, cap: 60000 }, { to: 250000, cap: 40000 }, { to: Infinity, cap: 20000 }],
  // Lower bound of the stress rate for 수도권 and 규제지역, added to the rate for the DSR only.
  stress: 3,
  // Part of the stress rate that counts, by the share of the loan term with a fixed rate: [share below, 혼합형, 주기형].
  stressShare: [[0.3, 0.8, 0.4], [0.5, 0.6, 0.3], [0.7, 0.4, 0.2], [Infinity, 0, 0]],
  maxYears: 30,
  // LTV in percent: [규제지역, the rest of 수도권]. `limits` are the income and price up to which it counts.
  buyers: {
    none: { name: '무주택', ltv: [40, 70] },
    first: { name: '생애최초', ltv: [70, 70], note: '생애최초는 6개월 안에 전입해야 합니다.' },
    modest: { name: '서민·실수요자', ltv: [60, 70], limits: { income: 9000, price: 90000 }, note: '서민·실수요자는 무주택 세대주이고 부부 합산 연소득 9천만원 이하, 집값 9억 이하일 때만 60%입니다. 넘으면 무주택 기준을 씁니다.' },
    moving: { name: '1주택, 6개월 안에 처분', ltv: [40, 70], note: '기존 집을 6개월 안에 팔기로 약정하는 경우입니다.' },
    owner: { name: '주택 보유, 처분 안 함', ltv: [0, 0], note: '집을 팔지 않고 더 사면 수도권에서는 주택구입 대출이 나오지 않습니다.' },
  },
  sources: [
    ['금융위원회 2025-10-15: 규제지역 LTV 40%, 집값별 한도, 스트레스 금리 3%', 'https://www.fsc.go.kr/po010105/85432'],
    ['금융위원회 2025-10-17: 서민·실수요자 LTV 60%, DSR 40%', 'https://fsc.go.kr/po020201/85466'],
    ['금융위원회 2025-06-27: 만기 30년, 생애최초 70%, 추가 구입 0%', 'https://www.fsc.go.kr/po010103/84824'],
    ['금융위원회 2022-11-10: 서민·실수요자 요건', 'https://www.fsc.go.kr/no010101/78887'],
    ['금융위원회 2026-08-14: 위 LTV, DSR, 한도 유지', 'https://www.korea.kr/news/policyNewsView.do?newsId=148970085'],
    ['규제지역, 뉴시스 2025-10-15: 서울 전역과 경기 12곳', 'https://www.newsis.com/view/NISX20251015_0003363453'],
    ['국토교통부 2026-06-30: 동탄구, 기흥구, 구리시 추가', 'https://www.korea.kr/news/policyNewsView.do?newsId=148967354'],
    ['스트레스 금리 적용 비율, 데일리팝', 'http://www.dailypop.kr/news/articleView.html?idxno=105706'],
    ['토지거래허가구역 연장, 서울경제 2026-12-18', 'https://m.sedaily.com/article/20128478'],
  ],
};

/** 한국은행 금융기관 가중평균금리: new loans of 예금은행. */
export const AVERAGE = {
  month: '2026년 10월', published: '2026-11-25', all: 4.98, fixed: 5.13, variable: 4.90,
  source: 'https://biz.heraldcorp.com/article/10949211',
};

export const RATE_TYPES = {
  variable: { name: '변동형', average: 'variable' },
  mixed5: { name: '혼합형 (5년 고정 뒤 변동)', years: 5, column: 1, average: 'fixed' },
  mixed10: { name: '혼합형 (10년 고정 뒤 변동)', years: 10, column: 1, average: 'fixed' },
  reset5: { name: '주기형 (5년마다 변경)', years: 5, column: 2, average: 'fixed' },
  reset10: { name: '주기형 (10년마다 변경)', years: 10, column: 2, average: 'fixed' },
  fixed: { name: '만기까지 고정', average: 'fixed' },
};

/** 투기과열지구 and 조정대상지역, which cover the same places. 토지거래허가구역 for 아파트 covers them too. */
const REGULATED = new Set(['수원시 장안구', '수원시 팔달구', '수원시 영통구', '성남시 수정구', '성남시 중원구', '성남시 분당구', '안양시 동안구',
  '용인시 수지구', '용인시 기흥구', '과천시', '광명시', '의왕시', '하남시', '구리시', '화성시 동탄구']);
export const isRegulated = (r) => r.sido === '서울' || (r.sido === '경기' && REGULATED.has(r.name));

export const averageRate = (type) => AVERAGE[RATE_TYPES[type].average];

/** Points added to the rate when the DSR is worked out. */
export function stressRate(type, years) {
  const t = RATE_TYPES[type];
  if (type === 'fixed') return 0;
  const share = t.years ? RULES.stressShare.find(([below]) => t.years / years < below)[t.column] : 1;
  return Math.round(RULES.stress * share * 100) / 100;
}

/** Monthly payment for each 만원 borrowed, 원리금균등. */
function perWon(rate, years) {
  const r = rate / 1200;
  const n = years * 12;
  return r ? r / (1 - (1 + r) ** -n) : 1 / n;
}
export const monthly = (loan, rate, years) => loan * perWon(rate, years);

/** Largest loan that keeps all yearly repayments within the DSR. `debts` are the repayments of other loans in a year. */
export function dsrLimit({ income, debts, rate, years, type }) {
  const room = (income * RULES.dsr) / 100 - debts;
  return room <= 0 ? 0 : room / 12 / perWon(rate + stressRate(type, years), years);
}

export function ltvOf({ buyer, income }, regulated, price) {
  const { ltv, limits } = RULES.buyers[buyer];
  const outside = regulated && limits && (income > limits.income || price > limits.price);
  return (outside ? RULES.buyers.none : { ltv }).ltv[regulated ? 0 : 1];
}

const capOf = (price) => RULES.caps.find((c) => price <= c.to).cap;

/** The three limits for one price: {ltv, byLtv, cap, dsr, loan, need, ok, by}. `by` names the limit that decides. */
export function check(p, regulated, price) {
  const ltv = ltvOf(p, regulated, price);
  const byLtv = (price * ltv) / 100;
  const cap = capOf(price);
  const dsr = dsrLimit(p);
  const loan = Math.min(byLtv, cap, dsr);
  const need = Math.max(0, price - p.cash);
  return { price, ltv, byLtv, cap, dsr, loan, need, ok: need <= loan + 0.01, by: loan === byLtv ? 'ltv' : loan === cap ? 'cap' : 'dsr' };
}

/**
 * Highest price that cash and loan cover together. The limits only get tighter as the price goes up, so every lower
 * price is within reach too. `edge` is true when the next 만원 would lead into a tighter limit.
 */
export function maxPrice(p, regulated) {
  const edges = [...new Set([RULES.buyers[p.buyer].limits?.price, ...RULES.caps.map((c) => c.to)].filter(Boolean))].sort((a, b) => a - b);
  const dsr = dsrLimit(p);
  let best = 0;
  let edge = false;
  let from = 0;
  for (const to of edges) {
    const inside = Math.min(to, from + 1);
    const ltv = ltvOf(p, regulated, inside);
    const reach = Math.min(p.cash + Math.min(capOf(inside), dsr), ltv < 100 ? p.cash / (1 - ltv / 100) : Infinity);
    if (reach <= from) break;
    best = Math.min(to, reach);
    edge = reach > to;
    from = to;
  }
  return { price: Math.floor(best + 1e-6), edge };
}
