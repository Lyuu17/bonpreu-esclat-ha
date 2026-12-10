// What opens under a product: price chart, past prices and corrections.
import { day, el, eur } from "./dom.js";

export function detail(p, products, { onVariable, onMerge }) {
  const box = el("div", { className: "detail" });
  const h = p.history;
  if (h.length > 1) {
    const t = h.map((x) => Date.parse(x.date)), v = h.map((x) => x.price);
    const [t0, t1, lo, hi] = [Math.min(...t), Math.max(...t), Math.min(...v), Math.max(...v)];
    const pts = h.map((x, i) => [4 + (292 * (t[i] - t0)) / (t1 - t0 || 1), hi === lo ? 32 : 56 - (48 * (v[i] - lo)) / (hi - lo)]);
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 300 64");
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", `Price from ${eur(lo)} to ${eur(hi)}`);
    const line = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
    line.setAttribute("points", pts.map((q) => q.join(",")).join(" "));
    line.setAttribute("style", "fill:none;stroke:var(--primary-color);stroke-width:2;vector-effect:non-scaling-stroke");
    svg.append(line);
    box.append(svg);
  }
  for (const x of [...h].reverse().slice(0, 6)) box.append(el("div", { className: "sub", textContent: `${day(x.date)}  ${eur(x.price)}  ${x.store}${x.who ? ` · ${x.who}` : ""}` }));
  const weight = el("input", { type: "checkbox", checked: p.variable });
  weight.onchange = () => onVariable(weight.checked);
  box.append(el("label", {}, weight, "Sold by weight (ignore price changes)"));
  const merge = el("select", {}, el("option", { value: "", textContent: "Same product as…" }),
    ...products.filter((o) => o.name !== p.name).map((o) => o.name).sort().map((n) => el("option", { value: n, textContent: n })));
  merge.setAttribute("aria-label", "Same product as");
  merge.onchange = () => merge.value && onMerge(merge.value);
  box.append(merge);
  return box;
}
