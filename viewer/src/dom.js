/** el('button', { class: 'x', onclick }, 'text', child). Text is always set as text, never HTML. */
export function el(tag, attributes = {}, ...children) {
  return fill(document.createElement(tag), attributes, children);
}
export function svg(tag, attributes = {}, ...children) {
  return fill(document.createElementNS('http://www.w3.org/2000/svg', tag), attributes, children);
}
function fill(node, attributes, children) {
  for (const [key, value] of Object.entries(attributes)) {
    if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
    else if (value === true) node.setAttribute(key, '');
    else if (value !== false && value != null) node.setAttribute(key, value);
  }
  node.append(...children.flat().filter((c) => c != null && c !== false));
  return node;
}

/** Map.groupBy, which iPhones before iOS 17.4 lack. */
export function groupBy(items, keyOf) {
  const groups = new Map();
  for (const item of items) {
    const key = keyOf(item);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(item);
  }
  return groups;
}

const SIGNS = { in: ' in', deg: '°', '°': '°', ratio: '', count: '', '': '' };
export const withUnit = (text, unit = '') => text + (SIGNS[unit] ?? ` ${unit}`);
/** A channel's value as the page writes it. Never "-0.0". */
export const reading = ({ decimals, unit }, value) => withUnit(value.toFixed(decimals).replace(/^-(0(\.0+)?)$/, '$1'), unit);
