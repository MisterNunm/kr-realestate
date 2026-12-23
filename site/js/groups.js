// Regions and price ranges of the 매수 후보 tab. Change them here.
// Our own grouping of the 25 구, by everyday usage. 경기 and 인천 are shown per 시군구.
export const SEOUL_GROUPS = [
  ['강서권', ['강서구', '양천구']],
  ['서남권', ['영등포구', '구로구', '금천구', '동작구', '관악구']],
  ['강남권', ['강남구', '서초구']],
  ['강동권', ['강동구']],
  ['송파권', ['송파구']],
  ['성동권', ['성동구']],
  ['동대문권', ['동대문구']],
  ['동부권', ['광진구', '중랑구']],
  ['성북권', ['성북구']],
  ['동북권', ['강북구', '도봉구', '노원구']],
  ['시내', ['종로구', '중구', '용산구']],
  ['서북권', ['은평구', '서대문구', '마포구']],
];

// 만원: [from, below). A price on the line belongs to the range that starts there.
export const BANDS = [
  [0, 50000, '5억 미만'],
  [50000, 70000, '5~7억'],
  [70000, 80000, '7~8억'],
  [80000, 100000, '8~10억'],
  [100000, 150000, '10~15억'],
  [150000, Infinity, '15억 이상'],
];

export const bandOf = (price) => BANDS.findIndex(([from, below]) => price >= from && price < below);

/** Rows of the grid for one 시도: [{name, codes, parts}]. Every region lands in exactly one row. */
export function groupsOf(sido, regions) {
  const own = regions.filter((r) => r.sido === sido);
  if (sido !== '서울') {
    return own.map((r) => ({ name: r.name, codes: [r.code], parts: [] })).sort((a, b) => a.name.localeCompare(b.name, 'ko'));
  }
  const rows = SEOUL_GROUPS.map(([name, parts]) => {
    const list = own.filter((r) => parts.includes(r.name));
    return { name, codes: list.map((r) => r.code), parts: list.map((r) => r.name) };
  });
  const rest = own.filter((r) => !SEOUL_GROUPS.some(([, parts]) => parts.includes(r.name)));
  if (rest.length) rows.push({ name: '기타', codes: rest.map((r) => r.code), parts: rest.map((r) => r.name) });
  return rows.filter((g) => g.codes.length);
}
