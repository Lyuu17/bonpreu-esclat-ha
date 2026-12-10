// Bonpreu Esclat card: search past and new products, add them to a to-do list.
const el = (tag, props = {}, ...kids) => {
  const n = Object.assign(document.createElement(tag), props);
  n.append(...kids.filter((k) => k != null));
  return n;
};
const plain = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
const eur = (n) => `${n.toFixed(2)} €`;
const day = (d) => d.split("-").reverse().join("/");
const CSS = `
ha-card{padding:16px}
input.q{width:100%;box-sizing:border-box;padding:12px;font:inherit;color:var(--primary-text-color);background:var(--secondary-background-color);border:1px solid var(--divider-color);border-radius:12px}
h3{margin:16px 0 4px;font-size:.9em;font-weight:500;color:var(--secondary-text-color)}
.row{display:flex;align-items:center;gap:12px;min-height:52px}
.row img,.row .ph{width:40px;height:40px;border-radius:8px;object-fit:contain;background:#fff;flex:none}
.row .ph{background:var(--secondary-background-color)}
.main{flex:1;min-width:0;text-align:left;background:none;border:0;font:inherit;color:inherit;padding:6px 0}
button.main{cursor:pointer}
.main .n{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sub{font-size:.85em;color:var(--secondary-text-color)}
.up{color:var(--error-color)}.down{color:var(--success-color)}
.add{width:44px;height:44px;border-radius:50%;border:0;font-size:22px;cursor:pointer;background:var(--primary-color);color:var(--text-primary-color);flex:none}
.add.done{background:var(--success-color)}
.detail{padding:4px 0 12px 52px;font-size:.9em}
.detail svg{width:100%;height:64px}
.detail label{display:flex;gap:8px;align-items:center;margin-top:8px}
.detail select{max-width:100%;font:inherit;margin-top:8px}
.msg{padding:12px 0;color:var(--secondary-text-color)}`;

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
    this.shadowRoot.append(el("ha-card", {}, input, this._out));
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
  }

  _search() {
    clearTimeout(this._timer);
    const q = this._query;
    this._catalog = [];
    if (q.length < 3) return;
    this._timer = setTimeout(async () => {
      try {
        const hits = await this._ws("catalog", { query: q.slice(0, 100) });
        if (q === this._query) { this._catalog = hits; this._render(); }
      } catch (e) { /* past products and free text still work */ }
    }, 300);
  }

  async _add(text, btn) {
    btn.disabled = true;
    try {
      await this._hass.callService("todo", "add_item", { item: text }, { entity_id: this._list });
      btn.textContent = "✓"; btn.classList.add("done");
    } catch (e) { btn.textContent = "!"; btn.title = e.message || "Could not add"; }
    setTimeout(() => { btn.disabled = false; btn.textContent = "+"; btn.classList.remove("done"); }, 1500);
  }

  _row({ name, sub, image, onAdd, onOpen }) {
    const pic = image ? el("img", { src: image, alt: "", loading: "lazy", referrerPolicy: "no-referrer" }) : el("div", { className: "ph" });
    const main = el(onOpen ? "button" : "div", { className: "main" }, el("div", { className: "n", textContent: name, title: name }), sub);
    if (onOpen) main.onclick = onOpen;
    const btn = el("button", { className: "add", textContent: "+" });
    btn.setAttribute("aria-label", `Add ${name}`);
    btn.onclick = () => onAdd(btn);
    return el("div", { className: "row" }, pic, main, btn);
  }

  _past(p) {
    const kg = p.name.endsWith("(kg)") ? "/kg" : "";
    const sub = el("div", { className: "sub" }, `${eur(p.price)}${kg} · ${day(p.date)} · bought ${p.bought}×`);
    if (p.change) sub.append(el("span", { className: p.change > 0 ? "up" : "down", textContent: ` ${p.change > 0 ? "▲" : "▼"} ${eur(Math.abs(p.change))}` }));
    const nodes = [this._row({
      name: p.full_name, sub, image: p.image,
      onAdd: (b) => this._add(`${p.full_name.replace(/ \(kg\)$/, "")} (${eur(p.price)}${kg})`, b),
      onOpen: () => { this._open = this._open === p.name ? null : p.name; this._render(); },
    })];
    if (this._open === p.name) nodes.push(this._detail(p));
    return nodes;
  }

  _detail(p) {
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
    for (const x of [...h].reverse().slice(0, 6)) box.append(el("div", { className: "sub", textContent: `${day(x.date)}  ${eur(x.price)}  ${x.store}` }));
    const weight = el("input", { type: "checkbox", checked: p.variable });
    weight.onchange = async () => { await this._ws("variable", { name: p.name, on: weight.checked }); this._load(); };
    box.append(el("label", {}, weight, "Sold by weight (ignore price changes)"));
    const merge = el("select", {}, el("option", { value: "", textContent: "Same product as…" }),
      ...this._products.filter((o) => o.name !== p.name).map((o) => o.name).sort().map((n) => el("option", { value: n, textContent: n })));
    merge.setAttribute("aria-label", "Same product as");
    merge.onchange = async () => { if (merge.value) { await this._ws("merge", { name: p.name, into: merge.value }); this._open = null; this._load(); } };
    box.append(merge);
    return box;
  }

  _render() {
    const out = [];
    if (this._error) out.push(el("div", { className: "msg", textContent: this._error }));
    else if (!this._products) out.push(el("div", { className: "msg", textContent: "Loading…" }));
    const words = plain(this._query).split(/\s+/).filter(Boolean);
    const past = (this._products || []).filter((p) => words.every((w) => plain(`${p.full_name} ${p.name}`).includes(w))).slice(0, 15);
    if (this._query) {
      out.push(this._row({ name: `Add “${this._query}”`, onAdd: (b) => this._add(this._query, b) }));
    }
    if (past.length) out.push(el("h3", { textContent: this._query ? "Bought before" : "Most bought" }), ...past.flatMap((p) => this._past(p)));
    const known = new Set((this._products || []).map((p) => plain(p.full_name)));
    const fresh = this._catalog.filter((p) => !known.has(plain(p.name)));
    if (fresh.length) {
      out.push(el("h3", { textContent: "New at Bonpreu" }), ...fresh.map((p) => this._row({
        name: p.name, image: p.image, sub: el("div", { className: "sub", textContent: "Tap to see it in the shop" }),
        onOpen: () => window.open(`https://www.compraonline.bonpreuesclat.cat/products/${encodeURIComponent(p.slug)}/${p.id}`, "_blank", "noopener"),
        onAdd: (b) => this._add(p.name, b),
      })));
    }
    this._out.replaceChildren(...out);
  }

  getCardSize() { return 8; }
}
if (!customElements.get("bonpreu-esclat-card")) customElements.define("bonpreu-esclat-card", BonpreuCard);
window.customCards = window.customCards || [];
window.customCards.push({ type: "bonpreu-esclat-card", name: "Bonpreu Esclat", description: "Search products and add them to a list" });
