// Taxes and fees of buying a home, in 만원. When a rate changes, change it here.

export const COSTS = {
  // 생애최초 and 출산·양육 주택: 취득세 is cut by up to this much, for a price up to `price`.
  relief: { price: 120000, first: 200, birth: 500 },
  // 중개보수: [price below, percent, highest fee]. 부가가치세 comes on top.
  fee: [[5000, 0.6, 25], [20000, 0.5, 80], [90000, 0.4], [120000, 0.5], [150000, 0.6], [Infinity, 0.7]],
  vat: 10,
  // 국민주택채권 (소유권 이전, 주택): 시가표준액 [below, 특별시·광역시 per 1000, 그 밖 per 1000]. Below 2천만원: none.
  bond: [[2000, 0, 0], [5000, 13, 13], [10000, 19, 14], [16000, 21, 16], [26000, 23, 18], [60000, 26, 21], [Infinity, 31, 26]],
  // 할인율 of 제1종 국민주택채권 changes every day: 13.8% on 2026-11-24 (서울경제). 공시가격 is not in the data, so 69% (현실화율 2026) is assumed. Both can be typed in.
  defaults: { discount: 13.8, appraisal: 69 },
  discountDate: '2026-11-24',
  // 인지세 on the sale contract (인지세법 제3조), 원 by price: [up to 만원, 원]. Seller and buyer pay half each by custom (`stampShare`, an assumption).
  stamp: [[1000, 0], [3000, 20000], [5000, 40000], [10000, 70000], [100000, 150000], [Infinity, 350000]],
  stampShare: 50,
  // 법무사 보수 기본보수 for 소유권이전: [up to, base 원, extra per 10,000 above `from`, from]. Agency of the bond, 40,000원, comes on top. 부가세 on top.
  scrivener: [[5000, 210000, 0, 0], [10000, 210000, 10, 5000], [30000, 260000, 9, 10000], [50000, 440000, 8, 30000], [100000, 600000, 7, 50000], [200000, 950000, 5, 100000], [2000000, 1450000, 4, 200000], [Infinity, 8650000, 1, 2000000]],
  bondAgent: 40000,
  // 등기신청수수료, 전자신청, per 부동산.
  filing: 10000,
  sources: [
    ['국민주택채권 매입표, 주택도시기금법 시행령 부표 (법제처)', 'https://www.law.go.kr/LSW/flDownload.do?flSeq=170789201'],
    ['법무사 보수표 2026. 8. 20. 기준, 대한법무사협회 기준 (korea.legal)', 'https://korea.legal/실무자료/법무사-보수표/'],
    ['등기신청수수료, 등기사항증명서 등 수수료규칙 (찾기쉬운 생활법령)', 'https://www.easylaw.go.kr/CSA/template/hwp/csm/666/2-2-3-15/parsed/content.view.html'],
    ['제1종 국민주택채권 할인율 13.8% (2026-11-24), 서울경제', 'https://m.sedaily.com/article/20118457'],
    ['오늘의 할인율 조회, 주택도시기금 포털', 'https://nhuf.molit.go.kr'],
    ['인지세 세액, 인지세법 제3조 (korea.legal)', 'https://korea.legal/wiki/인지세법-제3조/'],
    ['2026년 공시가격 현실화율 69%, 뉴시스 2026-03-17', 'https://www.newsis.com/view/NISX20260317_0003551701?pc_view=1'],
    ['취득세율, 부동산계산기.com (지방세법 제11조, 제13조의2)', 'https://xn--989a00af8jnslv3dba.com/%EC%B7%A8%EB%93%9D%EC%84%B8'],
    ['생애최초 200만원, 출산·양육 500만원 감면 2028년까지, 법률신문', 'https://www.lawtimes.co.kr/news/articleView.html?idxno=216496'],
    ['출산·양육 주택 감면 요건, 금천구청', 'https://geumcheon.go.kr/portal/contents.do?key=4562'],
    ['중개보수 상한요율, 법제처 생활법령', 'https://www.easylaw.go.kr/CSA/template/hwp/csm/649/2-2-2-17/parsed/content.view.html'],
  ],
};

/** 취득세 in percent. `homes` are the homes that stay in the household. */
function taxRate(homes, regulated, price) {
  if (homes >= 2) return regulated ? 12 : 8;
  if (homes === 1 && regulated) return 8;
  if (price <= 60000) return 1;
  if (price > 90000) return 3;
  return Math.round(((price * 2) / 30000 - 3) * 10000) / 10000;
}

/** 법무사 보수 in 만원: 기본보수 of the price and the bond agency, with 부가가치세. */
function scrivenerOf(price) {
  const [, base, per, from] = COSTS.scrivener.find(([upTo]) => price <= upTo);
  return ((base + ((price - from) * per)) + COSTS.bondAgent) * (1 + COSTS.vat / 100) / 10000;
}

/** 국민주택채권: {value, bond, cost}. 시가표준액 is a share of the price, bought at `discount` percent lost on selling it again at once. */
function bondOf(price, metro, appraisal, discount) {
  const value = (price * appraisal) / 100;
  const [, wide, other] = COSTS.bond.find(([below]) => value < below);
  const bond = (value * (metro ? wide : other)) / 1000;
  return { value, bond, cost: (bond * discount) / 100 };
}

/**
 * {tax, relief, education, rural, fee, bond, registry, total, rate}: 취득세 after relief, 지방교육세, 농어촌특별세, 중개보수 with 부가가치세,
 * 채권 할인료, 등기 비용 (법무사 보수 and 등기신청수수료).
 */
export function costsOf({ buyer, birth, discount = COSTS.defaults.discount, appraisal = COSTS.defaults.appraisal, scrivener = null }, { regulated, metro = true }, price, m2) {
  const homes = { owner: 1, owners: 2 }[buyer] ?? 0;
  const rate = taxRate(homes, regulated, price);
  const full = (price * rate) / 100;
  const { relief: r } = COSTS;
  const most = price > r.price || homes || buyer === 'moving' ? 0 : Math.max(birth ? r.birth : 0, buyer === 'first' ? r.first : 0);
  const relief = Math.min(full, most);
  const tax = full - relief;
  const heavy = rate >= 8;
  const education = heavy ? price * 0.004 : tax * 0.1;
  const rural = m2 > 85 ? price * ({ 8: 0.006, 12: 0.01 }[rate] ?? 0.002) : 0;
  const [, percent, top = Infinity] = COSTS.fee.find(([below]) => price < below);
  const fee = Math.min((price * percent) / 100, top) * (1 + COSTS.vat / 100);
  const bond = bondOf(price, metro, appraisal, discount);
  const agent = scrivener ?? scrivenerOf(price);
  const stamp = (COSTS.stamp.find(([upTo]) => price <= upTo)[1] / 10000) * (COSTS.stampShare / 100);
  const registry = agent + COSTS.filing / 10000 + stamp;
  return { stamp, rate, relief, tax, education, rural, percent, fee, bond, agent, own: scrivener != null, registry, total: tax + education + rural + fee + bond.cost + registry };
}
