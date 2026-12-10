// Run: node tests/test_list.mjs
import assert from "node:assert";
import { parseItem, total, withQty } from "../custom_components/bonpreu_esclat/www/list.js";
import { unify } from "../custom_components/bonpreu_esclat/www/receipts.js";

assert.deepEqual(parseItem("2× Llet (1.25 €)"), { qty: 2, name: "Llet", price: 1.25, kg: false });
assert.deepEqual(parseItem("Pomes (2.40 €/kg)"), { qty: 1, name: "Pomes", price: null, kg: true });
assert.deepEqual(parseItem("Pa (tallat)"), { qty: 1, name: "Pa (tallat)", price: null, kg: false });
assert.equal(withQty("2× Llet (1.25 €)", 3), "3× Llet (1.25 €)");
assert.equal(withQty("2× Llet (1.25 €)", 1), "Llet (1.25 €)");
const products = [{ name: "MARCA Arros", full_name: "Marca arròs rodó", price: 1.5 }];
assert.deepEqual(total(["3× marca arros rodo (2.00 €)", "2× Llet (0.10 €)", "Pomes (2.40 €/kg)", "Sal"], products), { sum: 4.7, missing: 2 });

const milk = { name: "LLET", qty: 1, price: 1.1, amount: 1.1, per_kg: false };
assert.deepEqual(unify([milk, { ...milk, qty: 2, amount: 2.2 }, { ...milk, price: 1, amount: 1 }]),
  [{ ...milk, qty: 3, amount: 3.3 }, { ...milk, price: 1, amount: 1 }]);
console.log("list ok");
