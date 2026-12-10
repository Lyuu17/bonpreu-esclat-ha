// Run: node tests/test_list.mjs
import assert from "node:assert";
import { parseItem, readLine, rule, total, withQty } from "../custom_components/bonpreu_esclat/www/list.js";
import { byMonth, changeText, monthName, unify } from "../custom_components/bonpreu_esclat/www/receipts.js";

assert.deepEqual(parseItem("2× Llet (1.25 €)"), { qty: 2, name: "Llet", price: 1.25, kg: false });
assert.deepEqual(parseItem("Pomes (2.40 €/kg)"), { qty: 1, name: "Pomes", price: null, kg: true });
assert.deepEqual(parseItem("Pa (tallat)"), { qty: 1, name: "Pa (tallat)", price: null, kg: false });
assert.equal(withQty("2× Llet (1.25 €)", 3), "3× Llet (1.25 €)");
assert.equal(withQty("2× Llet (1.25 €)", 1), "Llet (1.25 €)");
const products = [{ name: "MARCA Arros", full_name: "Marca arròs rodó", price: 1.5 }];
const offer = (id, text) => [{ id, text }];
const shop = {
  Ous: { id: "1", price: 3, offers: offer("a", "2a unitat 50% de descompte") },
  Vi: { id: "2", price: 6, offers: offer("b", "3x2 Combina'ls com vulguis") },
  Cava: { id: "3", price: 4, offers: offer("b", "3x2 Combina'ls com vulguis") },
  Suc: { id: "4", price: 3, offers: offer("c", "3 unitats a 7.99 EUR") },
  Oli: { id: "5", price: 3.55, offers: offer("d", "Abans 4,19€") },
};
const sums = (...names) => total(names.map((n) => readLine(n, products, shop[parseItem(n).name])));
assert.deepEqual(sums("3× marca arros rodo (2.00 €)", "2× Llet (0.10 €)", "Pomes (2.40 €/kg)", "Sal"), { sum: 4.7, saved: 0, missing: 2, hints: {} });
assert.deepEqual(sums("Ous (9.00 €)"), { sum: 3, saved: 0, missing: 0, hints: { 0: "2a unitat 50% de descompte · add 1 more" } });
assert.deepEqual([sums("2× Ous").saved, sums("3× Ous").saved, sums("2× Ous", "2× Ous").saved], [1.5, 1.5, 3]);
assert.deepEqual([sums("2× Vi", "Cava").saved, sums("Vi", "Cava").hints[1]], [4, "3x2 Combina'ls com vulguis · add 1 more"]);
assert.deepEqual([sums("3× Suc").sum, sums("2× Suc").sum, sums("2× Oli").sum], [7.99, 6, 7.1]);
for (const t of ["Abans 4,19€", "10% de descompte", "20% de bonificació targeta client", "Lot estalvi a 14,95 euros/lot. Clica aquí"]) assert.equal(rule(t), null);

const milk = { name: "LLET", qty: 1, price: 1.1, amount: 1.1, per_kg: false };
assert.deepEqual(unify([milk, { ...milk, qty: 2, amount: 2.2 }, { ...milk, price: 1, amount: 1 }]),
  [{ ...milk, qty: 3, amount: 3.3 }, { ...milk, price: 1, amount: 1 }]);
const ordered = { name: "Pa", qty: 2, price: 1 };
assert.equal(changeText({ what: "replaced", ordered, came: [{ name: "Coca", qty: 2, price: 1.5 }] }), "Replaced: 2 × Pa (1.00 €) → 2 × Coca (1.50 €)");
assert.equal(changeText({ what: "missing", ordered, came: [] }), "Not delivered: 2 × Pa (1.00 €)");
assert.equal(parseItem("99999999999× Llet").qty, 99);
assert.equal(parseItem("0× Llet").qty, 1);
assert.deepEqual(byMonth([{ when: "2026-12-09T11:38", total: 0.1 }, { when: "2026-12-02T10:00", total: 0.2 }, { when: "2026-11-29T12:03", total: 5 }])
  .map((m) => [m.month, m.total, m.receipts.length]), [["2026-12", 0.3, 2], ["2026-11", 5, 1]]);
assert.equal(monthName("2026-12"), "December 2026");
console.log("list ok");
