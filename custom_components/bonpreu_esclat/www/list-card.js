// The shopping list card: quantities, prices and the total. Items stay in a normal Home Assistant to-do list.
import { cartNodes } from "./cart.js";
import { el, eur } from "./dom.js";
import { parseItem, readLine, total, withQty } from "./list.js";
import { CSS } from "./styles.js";

class BonpreuListCard extends HTMLElement {
  static getStubConfig() { return { entity: "todo.shopping_list" }; }

  setConfig(config) {
    this._list = config.entity || "todo.shopping_list";
    this._items = this._items || [];
    this._products = this._products || [];
    this._shop = this._shop || {};
    this._carts = this._carts || null;
    this._cart = this._cart || { cart: null, off: new Set(), message: "" };
    if (this.shadowRoot) return;
    this._out = el("div");
    this.attachShadow({ mode: "open" }).append(el("style", { textContent: CSS }), el("ha-card", {}, this._out));
  }

  set hass(hass) {
    this._hass = hass;
    const stamp = hass.states["sensor.bonpreu_esclat_price_changes"]?.last_updated ?? "";
    if (stamp !== this._stamp) { this._stamp = stamp; this._loadProducts(); }
    this._subscribe();
  }

  connectedCallback() { if (this._hass) this._subscribe(); }

  disconnectedCallback() {
    this._unsub?.then((off) => off()).catch(() => {});
    this._unsub = null;
  }

  _subscribe() {
    if (this._unsub || this._retry || !this.isConnected) return;
    const sub = this._unsub = this._hass.connection.subscribeMessage(
      (m) => { this._items = m.items || []; this._error = null; this._render(); this._loadShop(); },
      { type: "todo/item/subscribe", entity_id: this._list });
    sub.catch((e) => {
      if (this._unsub !== sub) return;
      this._unsub = null;
      this._retry = setTimeout(() => { this._retry = null; this._subscribe(); }, 10000);
      this._error = e.message || "Cannot open the list";
      this._render();
    });
  }

  async _loadProducts() {
    try { this._products = await this._hass.callWS({ type: "bonpreu_esclat/products" }); }
    catch (e) { /* prices noted on the items still work */ }
    this._render();
    this._loadShop(true);
  }

  // what the shop sells under each item, with today's price and offers
  async _loadShop(force) {
    const items = Object.fromEntries(this._items.filter((i) => i.status !== "completed").slice(0, 300).map((i) => [i.uid, parseItem(i.summary).name.slice(0, 200)]));
    const key = JSON.stringify(Object.entries(items).sort());
    if (key === this._key && !force) return;
    this._key = key;
    try {
      const got = await this._hass.callWS({ type: "bonpreu_esclat/list", items });
      if (key !== this._key) return;
      this._shop = got.items; this._carts = got.carts;
    } catch (e) { this._key = null; /* last prices paid still work */ }
    this._render();
  }

  async _todo(service, data) {
    try { await this._hass.callService("todo", service, data, { entity_id: this._list }); this._error = null; }
    catch (e) { this._error = e.message || "Could not change the list"; this._render(); }
  }

  _setQty(item, qty) {
    return qty < 1 ? this._todo("remove_item", { item: [item.uid] })
      : this._todo("update_item", { item: item.uid, rename: withQty(item.summary, qty) });
  }

  _row(item, it, hint) {
    const done = item.status === "completed", price = it.price, offers = it.found?.offers || [];
    const check = el("input", { type: "checkbox", checked: done });
    check.onchange = () => this._todo("update_item", { item: item.uid, status: check.checked ? "completed" : "needs_action" });
    const main = el("label", { className: `item${done ? " done" : ""}` }, check, el("div", {},
      el("div", { textContent: it.name }),
      ...(done ? [] : hint ? [el("div", { className: "offer", textContent: hint })] : offers.map((o) => el("div", { className: "offer", textContent: o.text })))));
    const step = (sign, label, qty) => {
      const b = el("button", { className: "step", textContent: sign });
      b.setAttribute("aria-label", `${label} ${it.name}`);
      b.onclick = () => { b.disabled = true; this._setQty(item, qty); };
      return b;
    };
    const cell = (...kids) => el("td", {}, ...kids);
    return el("tr", {}, cell(main), cell(done ? String(it.qty) : el("div", { className: "steps" },
      step(it.qty > 1 ? "−" : "×", it.qty > 1 ? "One less" : "Remove", it.qty - 1),
      el("span", { className: "qty", textContent: it.qty }), step("+", "One more", it.qty + 1))),
    cell(price != null ? eur(price) : it.kg ? "by weight" : "–"), cell(price != null ? eur(price * it.qty) : "–"));
  }

  _table(rows) {
    return el("table", {}, el("thead", {}, el("tr", {}, ...["Product", "Qty", "Price", "Total"].map((t) => el("th", { textContent: t, scope: "col" })))),
      el("tbody", {}, ...rows));
  }

  _render() {
    const todo = this._items.filter((i) => i.status !== "completed"), done = this._items.filter((i) => i.status === "completed");
    const lines = todo.map((i) => readLine(i.summary, this._products, this._shop[i.uid]));
    const { sum, saved, missing, hints } = total(lines);
    const out = todo.length ? [this._table(todo.map((i, n) => this._row(i, lines[n], hints[n])))] : [];
    if (this._error) out.unshift(el("div", { className: "msg", textContent: this._error }));
    if (!todo.length) out.push(el("div", { className: "msg", textContent: "Nothing to buy" }));
    if (saved) out.push(el("div", { className: "extra down" }, el("span", { textContent: "Offers" }), el("span", { textContent: eur(-saved) })));
    out.push(el("div", { className: "total" }, el("span", { textContent: "Total" }), el("span", { textContent: eur(sum) })));
    if (missing) out.push(el("div", { className: "sub", textContent: `plus ${missing} ${missing === 1 ? "item" : "items"} without a price` }));
    if (todo.length) {
      out.push(...cartNodes(this._cart, lines, this._carts, () => this._render(),
        (cart, items) => this._hass.callWS({ type: "bonpreu_esclat/fill_cart", cart, items })));
    }
    if (done.length) {
      const clear = el("button", { className: "clear", textContent: "Clear bought items" });
      clear.onclick = () => this._todo("remove_completed_items", {});
      out.push(el("h3", { textContent: "Bought" }), this._table(done.map((i) => this._row(i, readLine(i.summary, this._products, this._shop[i.uid])))), clear);
    }
    this._out.replaceChildren(...out);
  }

  getCardSize() { return 6; }
}
if (!customElements.get("bonpreu-esclat-list-card")) customElements.define("bonpreu-esclat-list-card", BonpreuListCard);
window.customCards = window.customCards || [];
window.customCards.push({ type: "bonpreu-esclat-list-card", name: "Bonpreu Esclat list", description: "Shopping list with quantities and a total" });
