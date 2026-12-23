// Regions and price ranges of the 가격별 검색 tab. Change them here.

// The 25 구 of 서울 in our own grouping.
export const SEOUL_GROUPS = [
  ['강서권', ['강서구', '양천구']],
  ['서남권', ['영등포구', '구로구', '금천구']],
  ['동작·관악', ['동작구', '관악구']],
  ['강남권', ['강남구', '서초구', '송파구']],
  ['강동권', ['강동구']],
  ['동부권', ['광진구', '중랑구']],
  ['동북권', ['동대문구', '성북구', '성동구']],
  ['북부권', ['노원구', '도봉구', '강북구']],
  ['시내', ['종로구', '중구', '용산구']],
  ['서북권', ['은평구', '서대문구', '마포구']],
];

/**
 * Areas with a name of their own, taken out of the 시 or 구 they lie in. The first match counts.
 * A place is [시도, 시군구, 법정동, rule]. Without 법정동 the whole 시군구 belongs to the area. Where a 법정동 is
 * only partly inside, `only` or `except` picks 단지 by name. The names were checked against the 도로명 of each 단지.
 * A 단지 that no rule places stays in its 시 or 구.
 */
export const NAMED_AREAS = [
  ['위례', [
    ['서울', '송파구', '장지동', { only: /^위례|송파위례|^송파더센트레|^송파와이즈더샵/ }],
    ['서울', '송파구', '거여동', { only: /^위례|송파위례|^송파레이크|^포레나송파/ }],
    ['경기', '성남시 수정구', '창곡동'], ['경기', '하남시', '학암동'],
  ]],
  ['서판교', [['경기', '성남시 분당구', '판교동'], ['경기', '성남시 분당구', '운중동'], ['경기', '성남시 분당구', '하산운동']]],
  ['동판교', [['경기', '성남시 분당구', '삼평동'], ['경기', '성남시 분당구', '백현동']]],
  ['판교대장', [['경기', '성남시 분당구', '대장동']]],
  ['분당', [['경기', '성남시 분당구']]],
  ['복정동', [['경기', '성남시 수정구', '복정동']]],
  ['죽전', [['경기', '용인시 수지구', '죽전동']]],
  ['광교', [
    ['경기', '수원시 영통구', '이의동'], ['경기', '수원시 영통구', '하동'],
    ['경기', '수원시 영통구', '원천동', { only: /^광교/ }],
    ['경기', '용인시 수지구', '상현동', { only: /^광교(경남아너스빌|더힐|자이더클래스|레이크포레|마을4)|^휴먼시아41단지/ }],
  ]],
  // The 상현동 단지 that are not in 광교 above.
  ['상현지구', [['경기', '용인시 수지구', '상현동', {}]]],
  ['구리', [['경기', '구리시']]],
  ['별내', [['경기', '남양주시', '별내동']]],
  ['미사', [['경기', '하남시', '망월동'], ['경기', '하남시', '선동'], ['경기', '하남시', '풍산동', { only: /미사|^신안인스빌/ }]]],
  ['일산', [['경기', '고양시 일산동구'], ['경기', '고양시 일산서구']]],
  ['김포', [['경기', '김포시']]],
  ['과천', [['경기', '과천시']]],
  ['평촌신도시', [
    ['경기', '안양시 동안구', '평촌동', { only: /^(꿈마을|초원|향촌|귀인마을)/ }],
    ['경기', '안양시 동안구', '호계동', { only: /^(목련|무궁화|샘마을)/ }],
    ['경기', '안양시 동안구', '비산동', { only: /^(샛별|은하수|관악)/ }],
    ['경기', '안양시 동안구', '관양동', { only: /^(공작|한가람)/ }],
  ]],
  ['동탄', [['경기', '화성시 동탄구']]],
  ['운정신도시', ['와동동', '야당동', '목동동', '동패동', '다율동']
    .map((dong) => ['경기', '파주시', dong, ['동패동', '다율동'].includes(dong) ? { except: /^(책향기|숲속길|청석)마을/ } : undefined])],
  ['중동', [['경기', '부천시 원미구', '중동']]],
  ['검단', [['인천', '검단구']]],
  ['검암', [['인천', '서해구', '검암동']]],
  ['청라', [['인천', '서해구', '청라동']]],
  ['송도', [['인천', '연수구', '송도동']]],
  ['작전', [['인천', '계양구', '작전동']]],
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

const inPlace = ([sido, region, dong, rule], r, c) => r.sido === sido && r.name === region && (!dong || c.dong === dong)
  && (!rule?.only || rule.only.test(c.name ?? '')) && (!rule?.except || !rule.except.test(c.name ?? ''));

/** 서울 groups 구, 경기 is by 시 or 군, 인천 by 구 or 군. */
function plain(r) {
  if (r.sido === '서울') return SEOUL_GROUPS.find(([, parts]) => parts.includes(r.name))?.[0] ?? r.name;
  return r.sido === '경기' ? r.name.split(' ')[0] : r.name;
}

/** The one region of the tab that a building belongs to. */
export const groupOf = (r, c) => NAMED_AREAS.find(([, places]) => places.some((p) => inPlace(p, r, c)))?.[0] ?? plain(r);

/** Regions whose data one 시도 needs: its own, and those that share an area with it, such as 위례. */
export function regionsFor(sido, regions) {
  const shared = NAMED_AREAS.filter(([, places]) => places.some((p) => p[0] === sido)).flatMap(([, places]) => places);
  return regions.filter((r) => r.sido === sido || shared.some((p) => p[0] === r.sido && p[1] === r.name));
}

const short = (name) => name.split(' ').at(-1).replace(/(.)구$/, '$1');

/** Areas taken out of the 시군구 that an area covers whole, such as 판교 out of 분당구. */
function carved(name, places) {
  const whole = places.filter((p) => !p[2]);
  const before = NAMED_AREAS.slice(0, NAMED_AREAS.findIndex(([x]) => x === name));
  return before.filter(([, others]) => others.some((o) => whole.some((p) => p[0] === o[0] && p[1] === o[1]))).map(([x]) => x);
}

/** Rows of the grid for one 시도: named areas first, then the rest: [{name, without, parts, named}]. */
export function groupsOf(sido, regions) {
  const own = regions.filter((r) => r.sido === sido);
  const has = (p) => regions.some((r) => r.sido === p[0] && r.name === p[1]);
  const named = NAMED_AREAS.filter(([, places]) => places.some((p) => p[0] === sido && has(p))).map(([name, places]) => ({
    name, named: true, without: carved(name, places),
    parts: places.filter(has).map(([, region, dong, rule]) => (dong ? `${dong}${rule ? ' 일부' : ''}` : region)),
  }));
  const rest = new Map(sido === '서울' ? SEOUL_GROUPS.map(([name]) => [name, null]) : []);
  for (const r of [...own].sort((a, b) => a.name.localeCompare(b.name, 'ko'))) {
    const inside = NAMED_AREAS.filter(([, places]) => places.some((p) => p[0] === sido && p[1] === r.name));
    const name = plain(r);
    if (!rest.get(name)) rest.set(name, { name, named: false, without: new Set(), parts: [] });
    const g = rest.get(name);
    inside.forEach(([x]) => g.without.add(x));
    const whole = inside.some(([, places]) => places.some((p) => p[0] === sido && p[1] === r.name && !p[2]));
    if (!whole) g.parts.push(short(r.name));
  }
  return [...named, ...[...rest.values()].filter((g) => g?.parts.length).map((g) => ({
    ...g, without: [...g.without], parts: g.parts.length > 1 || sido === '서울' ? g.parts : [],
  }))];
}
