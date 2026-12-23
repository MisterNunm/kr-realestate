import { h, s } from './dom.js';
import { count, DEAL_NAMES, isoDate, moneyShort } from './format.js';

const COLORS = { trade: '#15803d', jeonse: '#6d5bd0', wolse: '#15803d' };
const PAD = { l: 58, r: 14, t: 12, b: 26 };
const H = 320;

export function median(values) {
  const v = [...values].sort((a, b) => a - b);
  const mid = v.length >> 1;
  return v.length % 2 ? v[mid] : (v[mid - 1] + v[mid]) / 2;
}

/** Monthly medians per series. Months without a deal are absent, never filled in. */
export function monthly(deals, kinds, value) {
  const months = new Map();
  for (const d of deals) {
    if (!kinds.includes(d.deal)) continue;
    const m = d.year * 12 + Number(isoDate(d.year, d.day).slice(5, 7)) - 1;
    if (!months.has(m)) months.set(m, {});
    (months.get(m)[d.deal] ??= []).push(value(d));
  }
  return [...months].sort((a, b) => a[0] - b[0]).map(([m, byKind]) => ({
    m, series: Object.fromEntries(Object.entries(byKind).map(([k, v]) => [k, { median: median(v), n: v.length }])),
  }));
}

/** Decimals in 억 that keep axis labels apart, for a tick step in 만원. */
export const tickDigits = (step) => Math.max(1, 4 - Math.floor(Math.log10(step) + 1e-9));

export function niceTicks(lo, hi, target = 5) {
  if (lo === hi) { lo *= 0.9; hi = hi * 1.1 || 1; }
  const raw = (hi - lo) / target;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].find((k) => k * mag >= raw) * mag;
  const ticks = [];
  for (let t = Math.floor(lo / step); t <= Math.ceil(hi / step); t++) ticks.push(t * step);
  return ticks;
}

/** Dots are single deals, the line joins monthly medians. */
export function priceChart(deals, kinds, coverage, width) {
  const isRent = kinds[0] === 'wolse';
  const value = isRent ? (d) => d.rent : (d) => d.price;
  const shown = deals.filter((d) => !d.cancelled && kinds.includes(d.deal));
  if (!shown.length) return h('p', { class: 'empty' }, '이 조건의 거래가 없습니다.');

  const W = Math.max(320, Math.min(900, width));
  const [y0, y1] = [+coverage.from.slice(0, 4), +coverage.to.slice(0, 4) + 1];
  const vals = shown.map(value);
  const ticks = niceTicks(vals.reduce((a, b) => Math.min(a, b)), vals.reduce((a, b) => Math.max(a, b)));
  const [lo, hi] = [ticks[0], ticks.at(-1)];
  const x = (t) => PAD.l + ((t - y0) / (y1 - y0)) * (W - PAD.l - PAD.r);
  const y = (v) => H - PAD.b - ((v - lo) / (hi - lo)) * (H - PAD.t - PAD.b);
  const months = monthly(shown, kinds, value);
  const monthX = (m) => x((m + 0.5) / 12);
  const fmt = isRent ? (v) => `${count(Math.round(v))}만` : (v) => moneyShort(v, tickDigits(ticks[1] - ticks[0]));

  const svg = s('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', tabindex: '0',
    'aria-label': `${kinds.map((k) => DEAL_NAMES[k]).join(', ')} ${isRent ? '월세액' : '금액'} 추이. 같은 값은 아래 거래 표에 있습니다. 좌우 화살표로 월별 값을 볼 수 있습니다.` });
  for (const t of ticks) {
    svg.append(s('line', { x1: PAD.l, x2: W - PAD.r, y1: y(t), y2: y(t), stroke: '#e3e9e5' }),
      s('text', { x: PAD.l - 8, y: y(t) + 4, 'text-anchor': 'end' }, fmt(t)));
  }
  const every = W < 560 ? 2 : 1;
  for (let yr = y0; yr < y1; yr += every) svg.append(s('text', { x: x(yr + 0.5), y: H - 6, 'text-anchor': 'middle' }, String(yr)));

  for (const d of shown) {
    svg.append(s('circle', { cx: x(d.year + (d.day - 0.5) / 366), cy: y(value(d)), r: 2.5, fill: COLORS[d.deal], 'fill-opacity': 0.28 }));
  }
  // 월세 depends on the deposit, so a median line of rent alone would mislead.
  if (!isRent) {
    for (const k of kinds) {
      const pts = months.filter((m) => m.series[k]).map((m) => `${monthX(m.m)},${y(m.series[k].median)}`);
      svg.append(s('polyline', { points: pts.join(' '), fill: 'none', stroke: COLORS[k], 'stroke-width': 2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }));
    }
  }

  const cross = s('line', { y1: PAD.t, y2: H - PAD.b, stroke: '#14201a', visibility: 'hidden' });
  svg.append(cross);
  const tip = h('div', { class: 'tip', role: 'status', hidden: true });
  const box = h('div', { class: 'chart' }, svg, tip);
  let at = months.length - 1;

  function show(i) {
    at = Math.max(0, Math.min(months.length - 1, i));
    const { m, series } = months[at];
    const px = monthX(m);
    cross.setAttribute('x1', px);
    cross.setAttribute('x2', px);
    cross.setAttribute('visibility', 'visible');
    tip.replaceChildren(h('div', {}, `${Math.floor(m / 12)}년 ${(m % 12) + 1}월 중앙값`),
      ...kinds.filter((k) => series[k]).map((k) => h('div', {},
        h('i', { class: 'key', style: `background:${COLORS[k]}` }), h('b', {}, fmt(series[k].median)), ` ${DEAL_NAMES[k]} ${series[k].n}건`)));
    tip.hidden = false;
    const scale = svg.clientWidth / W;
    const left = px * scale + 10;
    tip.style.left = `${Math.max(0, left + tip.offsetWidth > box.clientWidth ? px * scale - tip.offsetWidth - 10 : left)}px`;
  }
  function hide() { tip.hidden = true; cross.setAttribute('visibility', 'hidden'); }
  svg.addEventListener('pointermove', (e) => {
    const r = svg.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    let best = 0;
    months.forEach((m, i) => { if (Math.abs(monthX(m.m) - px) < Math.abs(monthX(months[best].m) - px)) best = i; });
    show(best);
  });
  svg.addEventListener('pointerleave', hide);
  svg.addEventListener('blur', hide);
  svg.addEventListener('focus', () => { if (svg.matches(':focus-visible')) show(at); });
  svg.addEventListener('keydown', (e) => {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (step) { e.preventDefault(); show(at + step); }
  });

  const legend = h('div', { class: 'legend' },
    kinds.length > 1 && kinds.map((k) => h('span', {}, h('i', { class: 'key', style: `background:${COLORS[k]}` }), DEAL_NAMES[k])),
    h('span', { class: 'sub' }, isRent ? '점 = 개별 계약의 월세액. 보증금은 아래 표에 있습니다.' : '점 = 개별 거래, 선 = 월별 중앙값'));
  return h('div', {}, legend, box);
}
