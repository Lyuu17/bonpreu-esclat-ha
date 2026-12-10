// Shopping list maths: quantity and price live in the item's text, like "2× Llet sencera (1.25 €)".
import { plain } from "./dom.js";

export function parseItem(summary) {
  const [, qty, name, price, kg] = /^(?:(\d+)× )?(.*?)(?: \((\d+[.,]\d{2}) €(\/kg)?\))?$/s.exec(summary.trim());
  return { qty: Number(qty || 1), name, price: price && !kg ? Number(price.replace(",", ".")) : null, kg: Boolean(kg) };
}

export const withQty = (summary, qty) => (qty > 1 ? `${qty}× ` : "") + summary.trim().replace(/^\d+× /, "");

// Latest price paid if we know the product, else the price noted on the item. Priced by the kilo: unknown.
export function priceOf(item, products) {
  if (item.kg) return null;
  const name = plain(item.name);
  const p = products.find((x) => plain(x.full_name) === name || plain(x.name) === name);
  return p ? p.price : item.price;
}

export function total(summaries, products) {
  let cents = 0, missing = 0;
  for (const s of summaries) {
    const item = parseItem(s), price = priceOf(item, products);
    if (price == null) missing += 1;
    else cents += Math.round(price * 100) * item.qty;
  }
  return { sum: cents / 100, missing };
}
