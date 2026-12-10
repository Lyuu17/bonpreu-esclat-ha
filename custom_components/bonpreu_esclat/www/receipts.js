// The list of receipts, whoever bought them.
import { day, el, eur } from "./dom.js";
import { picture } from "./row.js";

// One line per product and price, however many times the receipt repeats it.
export function unify(items) {
  const lines = new Map();
  for (const i of items) {
    const key = JSON.stringify([i.name, i.price, i.per_kg]), old = lines.get(key);
    if (!old) lines.set(key, { ...i });
    else {
      old.qty = Math.round((old.qty + i.qty) * 1000) / 1000;
      old.amount = Math.round((old.amount + i.amount) * 100) / 100;
    }
  }
  return [...lines.values()];
}

// [{month: "2026-12", total, receipts}], in the order given (newest first).
export function byMonth(list) {
  const months = new Map();
  for (const r of list) {
    const month = r.when.slice(0, 7), m = months.get(month) || { month, total: 0, receipts: [] };
    m.receipts.push(r);
    m.total = Math.round((m.total + r.total) * 100) / 100;
    months.set(month, m);
  }
  return [...months.values()];
}

export const monthName = (month) => new Date(`${month}-15T12:00`).toLocaleDateString("en", { month: "long", year: "numeric" });

// How the delivery differs from what was ordered.
export function changeText({ what, ordered, came }) {
  const one = (p) => `${p.qty} × ${p.name} (${eur(p.price)})`;
  if (what === "replaced") return `Replaced: ${one(ordered)} → ${came.map(one).join(" + ")}`;
  return `${what === "missing" ? "Not delivered" : "Returned"}: ${one(ordered)}`;
}

// `open`: Map of what was open or closed before drawing again.
export function receiptNodes(list, products, onAdd, open = new Map()) {
  // what the shop calls it; plain receipt text when the product is not found
  const found = new Map(products.flatMap((p) => p.receipt_names.map((n) => [n, p])));
  const cell = (text) => el("td", { textContent: text });
  const line = (i) => {
    const p = found.get(i.name);
    const text = p ? p.labels[i.name] : i.name;
    const name = p?.icon && !p.shop_name ? el("div", { className: "prod" }, picture("", p.icon), el("div", { textContent: text })) : p?.shop_name ? el("div", { className: "prod" }, picture(p.image), el("div", {},
      el("div", { textContent: p.shop_name }), el("div", { className: "sub", textContent: p.labels[i.name] }))) : el("div", { textContent: text });
    const add = el("button", { className: "add", textContent: "+" });
    add.setAttribute("aria-label", `Add ${p?.shop_name || i.name}`);
    const title = p ? p.full_name.replace(/ \(kg\)$/, "") : i.name;
    add.onclick = () => onAdd(`${title} (${eur(i.price)}${i.per_kg ? "/kg" : ""})`, add, p?.sure ? p.shop_id : "");
    return el("tr", {}, el("td", {}, name), cell(i.per_kg ? `${i.qty} kg` : i.qty), cell(eur(i.price) + (i.per_kg ? "/kg" : "")), cell(eur(i.amount)), el("td", {}, add));
  };
  const table = (items) => el("table", {}, el("thead", {}, el("tr", {}, ...["Product", "Qty", "Price", "Total", ""].map((t) => el("th", { textContent: t, scope: "col" })))),
    el("tbody", {}, ...unify(items).map(line)));
  const extra = (name, n, style = "") => (n ? [el("div", { className: `extra ${style}` }, el("span", { textContent: name }), el("span", { textContent: eur(n) }))] : []);
  const people = new Set(list.map((r) => r.who)).size > 1;
  const receipt = (r) => el("details", { id: r.when },
    el("summary", {}, `${day(r.when.slice(0, 10))} · ${people && r.who ? `${r.who} · ` : ""}${eur(r.total)}${r.changes.length ? ` · ${r.changes.length} ${r.changes.length === 1 ? "change" : "changes"}` : ""}`),
    el("div", { className: "sub", textContent: r.ok ? r.store : `${r.store} · could not be read completely` }),
    ...(r.changes.length ? [el("ul", { className: "changes" }, ...r.changes.map((c) => el("li", { textContent: changeText(c) })))] : []),
    ...(r.items.length ? [table(r.items)] : []), el("div", { className: "extras" }, ...extra("Delivery", r.service),
      ...extra("Discount", r.discount, "down"), ...extra("Total", r.total, "sum")));
  const isOpen = (id, first) => (open.has(id) ? open.get(id) : first);
  const groups = byMonth(list).map((m, n) => el("details", { className: "month", id: m.month, open: isOpen(m.month, n === 0) },
    el("summary", {}, el("span", { className: "monthline" }, el("span", { textContent: monthName(m.month) }),
      el("span", { textContent: `${m.receipts.length} ${m.receipts.length === 1 ? "receipt" : "receipts"} · ${eur(m.total)}` }))),
    ...m.receipts.map((r) => Object.assign(receipt(r), { open: isOpen(r.when, false) }))));
  return [...(list.length ? [el("h3", { textContent: "Receipts" })] : []), ...groups];
}
