// 내집마련 디딤돌대출 and its 신생아 특례, for homes in 수도권. Money is in 만원. When a rule changes, change it here.
import { dtiLimit } from './loan.js';

export const DIDIMDOL = {
  assets: 51100,
  ltv: 70,
  dti: 60,
  years: [30, 20, 15, 10],
  // Yearly rates before any 우대금리: [income up to, 10, 15, 20, 30 years].
  rates: [[2000, 2.85, 2.95, 3.05, 3.1], [4000, 3.2, 3.3, 3.4, 3.45], [7000, 3.55, 3.65, 3.75, 3.8], [8500, 3.9, 4, 4.1, 4.15]],
  birthRates: [
    [2000, 1.8, 1.9, 2, 2.05], [4000, 2.15, 2.25, 2.35, 2.4], [6000, 2.4, 2.5, 2.6, 2.65], [8500, 2.65, 2.75, 2.85, 2.9], [10000, 2.9, 3, 3.1, 3.2],
    [13000, 3.2, 3.3, 3.4, 3.5], [15000, 3.5, 3.6, 3.7, 3.8], [17000, 3.85, 3.95, 4.05, 4.15], [20000, 4.2, 4.3, 4.4, 4.5],
  ],
  sources: [
    ['디딤돌 조건, 한도, 금리, 머니로안 2026-12-16 (주택도시기금 안내 인용)', 'https://moneyroan.com/didimdol-loan-conditions-newlywed-2026/'],
    ['신생아 특례 조건, KB국민은행', 'https://kbthink.com/loan-guide/newborn-special.html'],
    ['신생아 특례 금리표, MAKE2T (국민은행 2026-08-11 공시 인용)', 'https://www.make2t.kr/2026/10/newborn-loan-income-interest-rate-table.html'],
    ['수도권 아파트 방공제, 비즈워치 2024-11-06', 'https://news.bizwatch.co.kr/article/real_estate/2024/11/06/0009'],
    ['방공제 금액과 지역, 집토스 2026-09', 'https://report.ziptoss.com/guide/146'],
  ],
};

const CROWDED = /^(의정부|구리|남양주|하남|고양|수원|성남|안양|부천|광명|과천|의왕|군포|시흥|용인|화성|김포)시/;
/** 방공제. Where only a part of a 시 or 구 is in the higher class, the higher amount counts for all of it. */
export function deductOf({ sido, name }) {
  if (sido === '서울') return 5500;
  if (sido === '인천') return name.endsWith('군') ? 2500 : 4800;
  if (CROWDED.test(name)) return 4800;
  return /^(안산|광주|파주|이천|평택)시/.test(name) ? 2800 : 2500;
}

const rateOf = (table, income, years) => {
  const row = table.find(([to]) => income <= to) ?? table.at(-1);
  return row[{ 10: 1, 15: 2, 20: 3, 30: 4 }[years]];
};
const won = (x) => (x >= 10000 ? `${+(x / 10000).toFixed(2)}억` : `${x.toLocaleString('ko-KR')}만`);

/** One product with its conditions: [{name, ok, text}], where ok is null while an answer is missing. */
function product(p, birth) {
  const alone = p.home !== 'family' && !p.newlywed;
  const wide = p.newlywed || p.kids >= 2;
  const years = DIDIMDOL.years.find((y) => y <= p.years);
  const checks = [
    { name: '무주택', ok: ['none', 'first', 'modest'].includes(p.buyer), text: '세대원 모두 집이 없어야 합니다' },
    { name: '순자산', ok: p.assets == null ? null : p.assets <= DIDIMDOL.assets, text: `${won(DIDIMDOL.assets)} 이하` },
  ];
  if (birth) {
    // Above 1.3억 only for two incomes, each up to 1.3억.
    const two = p.single != null && p.single > 0 && p.single < p.income && p.single <= 13000 && p.income - p.single <= 13000;
    checks.push({ name: '소득', ok: p.income <= 13000 || (p.income <= 20000 && (p.single == null ? null : two)), text: '부부 합산 1.3억 이하, 맞벌이는 2억 이하이고 각자 1.3억 이하' });
    return { name: '신생아 특례 디딤돌', checks, years, cap: 40000, home: { price: 90000, m2: 85 }, rate: rateOf(DIDIMDOL.birthRates, p.income, years), income: p.income, deduct: false };
  }
  const limit = p.newlywed ? 8500 : p.buyer === 'first' || p.kids >= 2 ? 7000 : 6000;
  // Since 2026-10-19 a newly married applicant can apply with the own income alone.
  const own = p.newlywed && p.income > limit && p.single != null && p.single <= 6000;
  checks.push({
    name: '소득', ok: p.income <= limit || own || (p.newlywed && p.single == null ? null : false),
    text: `${p.newlywed ? '신혼 ' : p.buyer === 'first' ? '생애최초 ' : p.kids >= 2 ? '2자녀 이상 ' : ''}부부 합산 ${won(limit)} 이하${p.newlywed ? ', 넘으면 신청하는 한 사람이 6,000만 이하' : ''}`,
  });
  if (alone) checks.push({ name: '단독세대주', ok: p.home === 'alone30', text: '만 30세 이상' });
  const base = own ? DIDIMDOL.rates.at(-1)[{ 10: 1, 15: 2, 20: 3, 30: 4 }[years]] + 0.3 : rateOf(DIDIMDOL.rates, p.income, years) - (p.newlywed && p.buyer === 'first' ? 0.3 : 0);
  return {
    name: p.newlywed && p.buyer === 'first' && !own ? '신혼부부전용 디딤돌' : '디딤돌', checks, years,
    cap: alone ? (p.buyer === 'first' ? 20000 : 15000) : wide ? 32000 : p.buyer === 'first' ? 24000 : 20000,
    home: alone ? { price: 30000, m2: 60 } : { price: wide ? 60000 : 50000, m2: 85 },
    rate: Math.round(base * 100) / 100, income: own ? p.single : p.income, deduct: true,
  };
}

/** The product that fits best, with `ok` when no condition fails. An unanswered one is asked for, not counted as a failure. */
export function didimdol(p) {
  const done = (d) => ({ ...d, ok: d.checks.every((x) => x.ok !== false), open: d.checks.some((x) => x.ok == null) });
  const plain = done(product(p, false));
  if (!p.birth) return plain;
  const birth = done(product(p, true));
  return birth.ok || !plain.ok ? birth : plain;
}

/** The loan at one price: {loan, limits, by}. */
export function didimLoan(p, d, place, price) {
  if (!d.ok || price > d.home.price) return { loan: 0, limits: {}, by: 'price', deduct: 0 };
  // Low incomes buying a home of up to 3억 keep the full LTV.
  const deduct = d.deduct && !(p.income <= 4000 && price <= 30000) ? place.deduct : 0;
  const limits = { cap: d.cap, ltv: Math.max(0, (price * DIDIMDOL.ltv) / 100 - deduct), dti: dtiLimit({ income: d.income, interest: p.interest }, d.rate, d.years, DIDIMDOL.dti) };
  const loan = Math.min(...Object.values(limits));
  return { loan, limits, by: ['ltv', 'cap', 'dti'].find((k) => limits[k] === loan), deduct };
}
