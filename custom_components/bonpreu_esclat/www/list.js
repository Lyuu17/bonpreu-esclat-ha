// Shopping list maths: quantity and price live in the item's text, like "2× Llet sencera (1.25 €)".
import { plain } from "./dom.js";

export function parseItem(summary) {
  const [, qty, name, price, kg] = /^(?:(\d+)× )?(.*?)(?: \((\d+[.,]\d{2}) €(\/kg)?\))?$/s.exec(summary.trim());
  return { qty: Math.min(99, Math.max(1, Number(qty || 1))), name, price: price && !kg ? Number(price.replace(",", ".")) : null, kg: Boolean(kg) };
}

export const withQty = (summary, qty) => (qty > 1 ? `${qty}× ` : "") + summary.trim().replace(/^\d+× /, "");

// One line of the list. `found`: what the shop sells under it. Price: today's in the shop, else the last one paid, else the one noted on the item.
export function readLine(summary, products, found = null) {
  const item = parseItem(summary), name = plain(item.name);
  const past = products.find((x) => plain(x.full_name) === name || plain(x.name) === name);
  return { ...item, found, price: found ? found.price : item.kg ? null : past ? past.price : item.price };
}

// What an offer text means: every `n` units cost less. Other offers ("Abans 4,19€") are already in the price.
export function rule(text) {
  const num = (s) => Number(s.replace(",", "."));
  let m;
  if ((m = /^(\d+) ?x ?(\d+)\b/i.exec(text)) && +m[1] > +m[2] && +m[2] > 0) return { n: +m[1], save: (u) => u.slice(+m[2]).reduce((a, b) => a + b, 0) };
  if ((m = /^2a unitat (\d+) ?%/i.exec(text))) return { n: 2, save: (u) => u[1] * Math.min(+m[1], 100) / 100 };
  if ((m = /^(\d+) unitats a (\d+(?:[.,]\d+)?) ?(?:€|eur)/i.exec(text)) && +m[1] > 1) return { n: +m[1], save: (u) => Math.max(0, u.reduce((a, b) => a + b, 0) - num(m[2])) };
  return null;
}

// Total of the lines, what offers take off, and how many more each offer needs: hints = {line index: text}.
// ponytail: an estimate. Bonpreu decides the real one in the cart (limits, which unit is the cheap one).
export function total(lines) {
  let sum = 0, missing = 0, saved = 0;
  const groups = new Map(), hints = {};
  lines.forEach((l, i) => {
    if (l.price == null) { missing += 1; return; }
    sum += l.price * l.qty;
    const offer = (l.found?.offers || []).find((o) => rule(o.text));
    if (!offer) return;
    const g = groups.get(offer.id) || { rule: rule(offer.text), text: offer.text, units: [], at: [] };
    g.units.push(...Array(l.qty).fill(l.price));
    g.at.push(i);
    groups.set(offer.id, g);
  });
  for (const g of groups.values()) {
    g.units.sort((a, b) => b - a);
    const full = Math.floor(g.units.length / g.rule.n), more = g.units.length % g.rule.n ? g.rule.n - (g.units.length % g.rule.n) : 0;
    for (let k = 0; k < full; k += 1) saved += g.rule.save(g.units.slice(k * g.rule.n, (k + 1) * g.rule.n));
    for (const i of g.at) hints[i] = `${g.text} · ${more ? `add ${more} more` : "applies ✓"}`;
  }
  const cents = (x) => Math.round(x * 100) / 100;
  return { sum: cents(sum - saved), saved: cents(saved), missing, hints };
}
