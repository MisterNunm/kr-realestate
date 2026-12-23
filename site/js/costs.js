// Taxes and fees of buying a home, in 만원. When a rate changes, change it here.

export const COSTS = {
  // 생애최초 and 출산·양육 주택: 취득세 is cut by up to this much, for a price up to `price`.
  relief: { price: 120000, first: 200, birth: 500 },
  // 중개보수: [price below, percent, highest fee]. 부가가치세 comes on top.
  fee: [[5000, 0.6, 25], [20000, 0.5, 80], [90000, 0.4], [120000, 0.5], [150000, 0.6], [Infinity, 0.7]],
  vat: 10,
  sources: [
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

/** {tax, relief, education, rural, fee, total, rate}: 취득세 after relief, 지방교육세, 농어촌특별세, 중개보수 with 부가가치세. */
export function costsOf({ buyer, birth }, { regulated }, price, m2) {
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
  return { rate, relief, tax, education, rural, percent, fee, total: tax + education + rural + fee };
}
