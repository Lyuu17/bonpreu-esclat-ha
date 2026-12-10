// The shopping list card: quantities, prices and the total. Items stay in a normal Home Assistant to-do list.
import { el, eur } from "./dom.js";
import { parseItem, priceOf, total, withQty } from "./list.js";
import { CSS } from "./styles.js";

class BonpreuListCard extends HTMLElement {
  static getStubConfig() { return { entity: "todo.shopping_list" }; }

  setConfig(config) {
    this._list = config.entity || "todo.shopping_list";
    this._items = this._items || [];
    this._products = this._products || [];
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
    if (this._unsub || !this.isConnected) return;
    this._unsub = this._hass.connection.subscribeMessage(
      (m) => { this._items = m.items || []; this._error = null; this._render(); },
      { type: "todo/item/subscribe", entity_id: this._list });
    this._unsub.catch((e) => { this._error = e.message || "Cannot open the list"; this._render(); });
  }

  async _loadProducts() {
    try { this._products = await this._hass.callWS({ type: "bonpreu_esclat/products" }); }
    catch (e) { /* prices noted on the items still work */ }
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

  _row(item) {
    const done = item.status === "completed", it = parseItem(item.summary), price = priceOf(it, this._products);
    const check = el("input", { type: "checkbox", checked: done });
    check.onchange = () => this._todo("update_item", { item: item.uid, status: check.checked ? "completed" : "needs_action" });
    const main = el("label", { className: `main item${done ? " done" : ""}` }, check, el("div", {},
      el("div", { textContent: it.name }),
      el("div", { className: "sub", textContent: price != null ? (it.qty > 1 ? `${it.qty} × ${eur(price)} = ${eur(price * it.qty)}` : eur(price)) : it.kg ? "priced by weight" : "no price yet" })));
    const step = (sign, label, qty) => {
      const b = el("button", { className: "step", textContent: sign });
      b.setAttribute("aria-label", `${label} ${it.name}`);
      b.onclick = () => { b.disabled = true; this._setQty(item, qty); };
      return b;
    };
    return el("div", { className: "row" }, main, ...(done ? [] : [
      step(it.qty > 1 ? "−" : "×", it.qty > 1 ? "One less" : "Remove", it.qty - 1),
      el("span", { className: "qty", textContent: it.qty }), step("+", "One more", it.qty + 1)]));
  }

  _render() {
    const todo = this._items.filter((i) => i.status !== "completed"), done = this._items.filter((i) => i.status === "completed");
    const { sum, missing } = total(todo.map((i) => i.summary), this._products);
    const out = todo.map((i) => this._row(i));
    if (this._error) out.unshift(el("div", { className: "msg", textContent: this._error }));
    if (!todo.length) out.push(el("div", { className: "msg", textContent: "Nothing to buy" }));
    out.push(el("div", { className: "total" }, el("span", { textContent: "Total" }), el("span", { textContent: eur(sum) })));
    if (missing) out.push(el("div", { className: "sub", textContent: `plus ${missing} ${missing === 1 ? "item" : "items"} without a price` }));
    if (done.length) {
      const clear = el("button", { className: "clear", textContent: "Clear bought items" });
      clear.onclick = () => this._todo("remove_completed_items", {});
      out.push(el("h3", { textContent: "Bought" }), ...done.map((i) => this._row(i)), clear);
    }
    this._out.replaceChildren(...out);
  }

  getCardSize() { return 6; }
}
if (!customElements.get("bonpreu-esclat-list-card")) customElements.define("bonpreu-esclat-list-card", BonpreuListCard);
window.customCards = window.customCards || [];
window.customCards.push({ type: "bonpreu-esclat-list-card", name: "Bonpreu Esclat list", description: "Shopping list with quantities and a total" });
