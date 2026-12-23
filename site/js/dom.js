// Builds elements with text nodes only, so names from the data can never become markup.
export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  apply(el, props);
  el.append(...children.flat(Infinity).filter((c) => c != null && c !== false));
  return el;
}

/** On a phone, a button that opens the less used filters of a form. Returns a function that updates its label. */
export function foldFilters(form, button, applied) {
  const label = () => {
    const n = applied();
    button.textContent = `${form.classList.contains('open') ? '조건 접기' : '조건 더 보기'}${n ? ` (${n}개 적용)` : ''}`;
  };
  button.addEventListener('click', () => { button.setAttribute('aria-expanded', form.classList.toggle('open')); label(); });
  return label;
}

const SVG = 'http://www.w3.org/2000/svg';
export function s(tag, attrs = {}, ...children) {
  const el = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null) el.setAttribute(k, v);
  el.append(...children.flat().filter((c) => c != null));
  return el;
}

function apply(el, props) {
  for (const [k, v] of Object.entries(props)) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
}

export const $ = (id) => document.getElementById(id);
