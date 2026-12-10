// Bonpreu Esclat card: search past and new products, add them to a to-do list.
import "./list-card.js";
import { day, el, eur, plain } from "./dom.js";
import { detail } from "./detail.js";
import { receiptNodes } from "./receipts.js";
import { parseItem } from "./list.js";
import { row } from "./row.js";
import { CSS } from "./styles.js";

class BonpreuCard extends HTMLElement {
  static getStubConfig() { return { entity: "todo.shopping_list" }; }

  setConfig(config) {
    this._list = config.entity || "todo.shopping_list";
    if (this.shadowRoot) return;
    this._query = "";
    this._products = null;
    this._catalog = [];
    this._open = null;
    this.attachShadow({ mode: "open" }).append(el("style", { textContent: CSS }));
    const input = el("input", { className: "q", type: "search", placeholder: "Search or add a product" });
    input.setAttribute("aria-label", "Search or add a product");
    input.oninput = () => { this._query = input.value.trim(); this._search(); this._render(); };
    this._out = el("div");
    this._receipts = el("div");
    this.shadowRoot.append(el("ha-card", {}, input, this._out, this._receipts));
  }

  set hass(hass) {
    this._hass = hass;
    const stamp = hass.states["sensor.bonpreu_esclat_price_changes"]?.last_updated ?? "";
    if (stamp !== this._stamp) { this._stamp = stamp; this._load(); }
  }

  async _ws(type, data = {}) { return this._hass.callWS({ type: `bonpreu_esclat/${type}`, ...data }); }

  async _load() {
    try { this._products = await this._ws("products"); this._error = null; }
    catch (e) { this._error = e.message || "Bonpreu Esclat is not available"; }
    this._render();
    try {
      const list = await this._ws("receipts"), open = new Map([...this._receipts.querySelectorAll("details")].map((d) => [d.id, d.open]));
      this._receipts.replaceChildren(...receiptNodes(list, this._products || [], (text, b, id) => this._add(text, b, id), open));
    } catch (e) { /* the message above already says it */ }
  }

  _search() {
    clearTimeout(this._timer);
    const q = this._query;
    this._catalog = [];
    this._status = q.length < 3 ? "" : "searching";
    if (q.length < 3) return;
    this._timer = setTimeout(async () => {
      try {
        const hits = await this._ws("catalog", { query: q.slice(0, 100) });
        if (q !== this._query) return;
        this._catalog = hits.items;
        this._status = !hits.live ? "Bonpreu's search is not answering. These match by name only, without prices."
          : hits.items.length ? "" : "Bonpreu found nothing for this.";
      } catch (e) {
        if (q !== this._query) return;
        this._status = `Search failed: ${e.message || "Home Assistant did not answer"}`;
      }
      this._render();
    }, 300);
  }

  // with the shop's id of the product, if we are sure of it
  async _add(text, btn, product) {
    btn.disabled = true;
    try {
      if (product) await this._ws("add", { entity: this._list, text, name: parseItem(text).name, product });
      else await this._hass.callService("todo", "add_item", { item: text }, { entity_id: this._list });
      btn.textContent = "✓"; btn.classList.add("done");
    } catch (e) { btn.textContent = "!"; btn.title = e.message || "Could not add"; }
    setTimeout(() => { btn.disabled = false; btn.textContent = "+"; btn.classList.remove("done"); }, 1500);
  }

  _past(p) {
    const kg = p.name.endsWith("(kg)") ? "/kg" : "";
    const sub = el("div", { className: "sub" }, `${eur(p.price)}${kg} · ${day(p.date)} · bought ${p.bought}×`);
    if (p.change) sub.append(el("span", { className: p.change > 0 ? "up" : "down", textContent: ` ${p.change > 0 ? "▲" : "▼"} ${eur(Math.abs(p.change))}` }));
    const nodes = [row({
      name: p.full_name, sub, image: p.image, icon: p.icon,
      onAdd: (b) => this._add(`${p.full_name.replace(/ \(kg\)$/, "")} (${eur(p.price)}${kg})`, b, p.sure ? p.shop_id : ""),
      onOpen: () => { this._open = this._open === p.name ? null : p.name; this._render(); },
    })];
    if (this._open === p.name) nodes.push(detail(p, this._products, {
      onVariable: async (on) => { await this._ws("variable", { name: p.name, on }); this._load(); },
      onMerge: async (into) => { await this._ws("merge", { name: p.name, into }); this._open = null; this._load(); },
    }));
    return nodes;
  }

  _render() {
    const out = [];
    if (this._error) out.push(el("div", { className: "msg", textContent: this._error }));
    else if (!this._products) out.push(el("div", { className: "msg", textContent: "Loading…" }));
    const words = plain(this._query).split(/\s+/).filter(Boolean);
    const past = (this._products || []).filter((p) => words.every((w) => plain(`${p.full_name} ${p.name}`).includes(w))).slice(0, this._query ? 5 : 15);
    if (this._query) {
      out.push(row({ name: `Add “${this._query}”`, onAdd: (b) => this._add(this._query, b) }));
    }
    if (past.length) out.push(el("h3", { textContent: this._query ? "Bought before" : "Most bought" }), ...past.flatMap((p) => this._past(p)));
    const known = new Set((this._products || []).map((p) => plain(p.full_name)));
    const fresh = this._catalog.filter((p) => !known.has(plain(p.name)));
    if (this._status) {
      const busy = this._status === "searching";
      const note = el("div", { className: "status", textContent: busy ? "Searching Bonpreu…" : this._status });
      if (busy) note.prepend(el("span", { className: "spin" }));
      note.setAttribute("role", "status");
      out.push(note);
    }
    if (fresh.length) {
      out.push(el("h3", { textContent: "At Bonpreu" }), ...fresh.map((p) => row({
        name: p.name, image: p.image, sub: el("div", { className: "sub", textContent: [p.price != null ? eur(p.price) : "Tap to see it in the shop", ...(p.offers || []).map((o) => o.text)].join(" · ") }),
        onOpen: () => window.open(`https://www.compraonline.bonpreuesclat.cat/products/${encodeURIComponent(p.slug)}/${p.id}`, "_blank", "noopener"),
        onAdd: (b) => this._ws("pick", { name: p.name, product: p.id }).catch(() => {}).then(() => this._add(p.price != null ? `${p.name} (${eur(p.price)})` : p.name, b, p.id)),
      })));
    }
    this._out.replaceChildren(...out);
    this._receipts.hidden = !!this._query;
  }

  getCardSize() { return 8; }
}
if (!customElements.get("bonpreu-esclat-card")) customElements.define("bonpreu-esclat-card", BonpreuCard);
window.customCards = window.customCards || [];
window.customCards.push({ type: "bonpreu-esclat-card", name: "Bonpreu Esclat", description: "Search products and add them to a list" });
