// Small helpers for building and formatting the page.
export const el = (tag, props = {}, ...kids) => {
  const n = Object.assign(document.createElement(tag), props);
  n.append(...kids.filter((k) => k != null));
  return n;
};
export const plain = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
export const eur = (n) => `${n.toFixed(2)} €`;
export const day = (d) => d.split("-").reverse().join("/");
