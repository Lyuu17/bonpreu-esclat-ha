// The list of receipts, whoever bought them.
import { day, el, eur } from "./dom.js";

export function receiptNodes(list) {
  const line = (i) => {
    const amount = i.per_kg ? `${i.qty} kg × ${eur(i.price)}` : i.qty > 1 ? `${i.qty} × ${eur(i.price)}` : "";
    return el("div", { className: "line" }, el("span", { textContent: i.name }), el("span", { textContent: `${amount}  ${eur(i.amount)}` }));
  };
  const extra = (name, n) => (n ? [line({ name, qty: 1, amount: n })] : []);
  const people = new Set(list.map((r) => r.who)).size > 1;
  return [...(list.length ? [el("h3", { textContent: "Receipts" })] : []), ...list.map((r) => el("details", {},
    el("summary", {}, `${day(r.when.slice(0, 10))} · ${people && r.who ? `${r.who} · ` : ""}${eur(r.total)}`),
    el("div", { className: "sub", textContent: r.ok ? r.store : `${r.store} · could not be read completely` }),
    ...r.items.map(line), ...extra("Delivery", r.service), ...extra("Discount", r.discount)))];
}
