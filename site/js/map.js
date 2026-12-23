import * as L from '../vendor/leaflet/leaflet-src.esm.js';
import { h } from './dom.js';
import { count, money, moneyShort, nameOf } from './format.js';

const DETAIL_ZOOM = 14; // below this, one marker per 시군구
const MAX_PINS = 250;

/** regions.json may not have a centre, so fall back to the middle of the buildings shown. */
function middle(list) {
  if (!list.length) return null;
  const mean = (k) => list.reduce((sum, x) => sum + x.c[k], 0) / list.length;
  return [mean('lat'), mean('lng')];
}

/** Reserves room for a label of this width around a point, or returns false when it is taken. */
export function claim(taken, p, width, height = 24) {
  const box = [p.x - width / 2, p.y - height / 2, p.x + width / 2, p.y + height / 2];
  if (taken.some((t) => box[0] < t[2] && box[2] > t[0] && box[1] < t[3] && box[3] > t[1])) return false;
  taken.push(box);
  return true;
}

const tiles = () => L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
});

/** A map of one building. `el` must be visible. On touch screens one finger scrolls the page, so only the buttons and a pinch zoom. */
export function placeMap(el, c) {
  const map = L.map(el, { scrollWheelZoom: false, dragging: !L.Browser.mobile }).setView([c.lat, c.lng], 16);
  tiles().addTo(map);
  const icon = L.divIcon({ className: 'pin price', html: h('b', {}, nameOf(c)), iconSize: null });
  L.marker([c.lat, c.lng], { icon, alt: nameOf(c), interactive: false, keyboard: false }).addTo(map);
  return map;
}

export function createMap(el, note, { onOpen, onRegion }) {
  const map = L.map(el).setView([37.55, 126.99], 11);
  tiles().addTo(map);
  const layer = L.layerGroup().addTo(map);
  const pins = new Map();
  let hits = [];
  let regions = [];
  let deal = 'trade';
  let wanted = null; // sets the view once the map is visible

  function pin(latlng, label, title, kind, click) {
    const icon = L.divIcon({ className: `pin ${kind}`, html: h('b', {}, label), iconSize: null });
    return L.marker(latlng, { icon, title, alt: title, zIndexOffset: kind === 'dot' ? -1000 : 0 }).on('click', click).addTo(layer);
  }

  function draw() {
    layer.clearLayers();
    pins.clear();
    const placed = hits.filter((x) => x.c.lat != null && x.c.lng != null);
    const missing = hits.length - placed.length;
    const notes = [];
    if (map.getZoom() < DETAIL_ZOOM) {
      const n = Map.groupBy(hits, (x) => x.region);
      const taken = [];
      let dots = 0;
      for (const r of regions) {
        const c = n.get(r.code)?.length;
        const at = c && (r.center ?? middle(placed.filter((x) => x.region === r.code)));
        if (!at) continue;
        const free = claim(taken, map.latLngToLayerPoint(at), r.name.length * 11 + 12, 36);
        if (!free) dots++;
        pin(at, free ? [r.name, h('br'), `${count(c)}개`] : '', `${r.name} ${count(c)}개 단지`, free ? 'group' : 'dot', () => onRegion(r.code));
      }
      if (dots) notes.push('점은 겹쳐서 이름을 줄인 시군구입니다. 확대하면 이름이 보입니다');
    } else {
      const bounds = map.getBounds().pad(0.1);
      const seen = placed.filter((x) => bounds.contains([x.c.lat, x.c.lng]));
      const taken = [];
      let dots = 0;
      for (const x of seen.slice(0, MAX_PINS)) {
        const label = deal === 'wolse' ? `${moneyShort(x.top.price)}/${x.top.wolse_last_rent}` : moneyShort(x.top.price);
        const at = [x.c.lat, x.c.lng];
        // Where labels would cover each other, the later ones become dots until the map is zoomed in.
        const free = claim(taken, map.latLngToLayerPoint(at), label.length * 8 + 16);
        if (!free) dots++;
        pins.set(x.key, pin(at, free ? label : '', `${nameOf(x.c)} ${money(x.top.price)}`, free ? 'price' : 'dot', () => onOpen(x.key)));
      }
      if (dots) notes.push('점은 겹쳐서 가격을 줄인 단지입니다. 확대하면 가격이 보입니다');
      if (seen.length > MAX_PINS) notes.push(`${count(seen.length)}개 중 ${MAX_PINS}개 표시, 확대하면 더 보입니다`);
    }
    if (missing) notes.push(`좌표 정보 없는 단지 ${count(missing)}개는 목록에서만 보입니다`);
    note.textContent = notes.join(' / ');
  }
  map.on('moveend', draw);

  // On a phone the map starts hidden, and a map without a size cannot work out a zoom.
  function view(set) {
    wanted = set;
    applyView();
  }
  function applyView() {
    if (!wanted || !map.getSize().x) return;
    const set = wanted;
    wanted = null;
    set();
  }

  return {
    update(next, nextRegions, nextDeal) {
      hits = next;
      regions = nextRegions;
      deal = nextDeal;
      draw();
    },
    focusRegion(region) {
      const pts = hits.filter((x) => x.region === region.code && x.c.lat != null).map((x) => [x.c.lat, x.c.lng]);
      if (pts.length) {
        const bounds = L.latLngBounds(pts);
        view(() => map.setView(bounds.getCenter(), Math.max(DETAIL_ZOOM, map.getBoundsZoom(bounds)), { animate: false }));
      } else if (region.center) view(() => map.setView(region.center, DETAIL_ZOOM, { animate: false }));
    },
    /** Shows all of these 시군구 at once. */
    fit(list) {
      const pts = list.map((r) => r.center).filter(Boolean);
      if (pts.length) view(() => map.fitBounds(L.latLngBounds(pts).pad(0.1), { maxZoom: DETAIL_ZOOM - 1, animate: false }));
    },
    highlight: (key, on) => pins.get(key)?.getElement()?.classList.toggle('hot', on),
    resize: () => { map.invalidateSize(); applyView(); },
  };
}
