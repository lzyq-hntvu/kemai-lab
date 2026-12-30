export const $ = s => document.querySelector(s);
export const h = (t, a, ...c) => { const [n, ...k] = t.split('.'), e = document.createElement(n || 'div'); if (k.length) e.className = k.join(' '); for (const x in a || {}) x.startsWith('on') ? e.addEventListener(x.slice(2), a[x]) : a[x] != null && a[x] !== false && e.setAttribute(x, a[x]); e.append(...c.flat(9).filter(x => x != null && x !== false && x !== '')); return e; };
const P = {
  play: '<path d="M8 5L19 12L8 19Z" fill="currentColor"/>', book: '<path d="M12 6.5C10 5 7 4.6 3.5 5V18.5C7 18 10 18.5 12 20C14 18.5 17 18 20.5 18.5V5C17 4.6 14 5 12 6.500ZM12 6.500V20"/>', pen: '<path d="M4 20L5 15.500L16.5 4L20 7.500L8.5 19L4 20Z"/>',
  help: '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="3.5"/><path d="M6 6L9.5 9.500M18 6L14.5 9.500M6 18L9.5 14.500M18 18L14.5 14.5"/>', ok: '<path d="M5 12.500L10 17.500L19.5 7"/>', here: '<circle cx="12" cy="12" r="6.5"/><circle cx="12" cy="12" r="2" fill="currentColor"/><path d="M12 2V5.500M12 18.500V22M2 12H5.500M18.5 12H22"/>',
  chat: '<path d="M4 5H20V16H11L6.5 20V16H4Z"/>', next: '<path d="M9 5L16 12L9 19"/>', prev: '<path d="M15 5L8 12L15 19"/>', pause: '<path d="M8 5V19M16 5V19"/>', out: '<path d="M10 5H5V19H19V14M13.5 4.500H19.500V10.500M19 5L11 13"/>', map: '<path d="M3.5 6.500L9 4L15 6.500L20.5 4V17.500L15 20L9 17.500L3.5 20ZM9 4V17.500M15 6.500V20"/>',
};
export const ic = n => { const s = h('span.ic', { 'aria-hidden': 'true' }); s.innerHTML = `<svg viewBox="0 0 24 24">${P[n]}</svg>`; return s; };
