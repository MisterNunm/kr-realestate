export const NONE = '정보 없음';
export const DEAL_NAMES = { trade: '매매', jeonse: '전세', wolse: '월세' };
export const TYPE_NAMES = { apt: '아파트', offi: '오피스텔' };

const num = new Intl.NumberFormat('ko-KR');
export const count = (n) => num.format(n);

/** 만원 -> "12억 3,400" / "8,500만" */
export function money(manwon) {
  if (manwon == null) return '-';
  const n = Math.round(manwon);
  const sign = n < 0 ? '-' : '';
  const abs = Math.abs(n);
  const eok = Math.floor(abs / 10000);
  const rest = abs % 10000;
  if (!eok) return `${sign}${num.format(rest)}만`;
  return rest ? `${sign}${eok}억 ${num.format(rest)}` : `${sign}${eok}억`;
}

/** 만원 -> "12.3억", for map labels and axis ticks */
export function moneyShort(manwon, digits = 1) {
  if (!manwon) return '0';
  if (manwon >= 10000) return `${+(manwon / 10000).toFixed(digits)}억`;
  return `${num.format(Math.round(manwon))}만`;
}

/** The API reports 전용면적 only, so every 평 figure is 전용평, not the marketed 평형. */
export const PYEONG = 3.305785;
export const area = (m2, supply) =>
  `전용 ${m2}㎡ (${(m2 / PYEONG).toFixed(1)}평)${supply ? `, 공급 ${supplyName(supply)}` : ''}`;
export const areaShort = (m2) => `${m2}㎡`;
export const supplyName = (supply) => (supply ? `${Math.round(supply / PYEONG)}평형` : null);

/** Some names in the source are only a 지번 such as "(1237-3)", or a dot. */
export const hasName = (c) => /\p{L}/u.test(c.name ?? '');
/** A building without a name of its own goes by its address. */
export const nameOf = (c) => (hasName(c) ? c.name : `${c.dong} ${c.jibun ?? ''}`.trim());

/** Basement floors come as negative numbers. */
export const floorName = (f) => (f == null ? '-' : f < 0 ? `지하 ${-f}층` : `${f}층`);

export const isoDate = (year, dayOfYear) =>
  new Date(Date.UTC(year, 0, dayOfYear)).toISOString().slice(0, 10);

/** 배정 초등학교 in one line. `split` means the 동 are in different zones, several names without it one shared zone. */
export function schoolName(school) {
  if (!school?.names?.length) return null;
  return school.names.join(', ') + (school.split ? ' (동마다 다름)' : school.names.length > 1 ? ' (공동통학구역)' : '');
}

/** One line per zone of a split 단지, with its 동 as far as the building file names them. */
export const schoolSplit = (school) => (school?.by ?? []).map((z) => {
  const dongs = (z.buildings ?? []).map((x) => (/^\d+$/.test(x) ? `${x}동` : x));
  return `${z.names.join(', ')}: ${dongs.length ? `${dongs.join(', ')} ` : ''}(건물 ${z.count}개)`;
});

/** Household count with its source. The 단지 식별정보 count comes first, then the one behind the 주차 figure. */
export function households(c) {
  if (c.units?.total) return { total: c.units.total, other: c.units.other ?? null, basis: [c.units.source, c.units.date && `${c.units.date} 기준`].filter(Boolean).join(', ') };
  if (c.parking?.units) return { total: c.parking.units, other: null, basis: c.parking.source ?? '' };
  return null;
}

export const distance = (m) => (m < 1000 ? `${Math.round(m / 10) * 10}m` : `${(m / 1000).toFixed(1)}km`);

export const perUnit = (p) => (p?.total != null && p.units > 0 ? p.total / p.units : null);

export function parking(p) {
  if (p?.total == null) return null;
  const parts = [`총 ${num.format(p.total)}대`];
  if (perUnit(p) != null) parts.push(`세대당 ${perUnit(p).toFixed(2)}대`);
  if (p.above != null) parts.push(`지상 ${num.format(p.above)}`);
  if (p.below != null) parts.push(`지하 ${num.format(p.below)}`);
  return parts.join(' / ') + (p.source ? ` (${p.source})` : '');
}
