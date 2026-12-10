// The button under the list that fills the Bonpreu cart. It shows what it will add first, and never orders anything.
import { appLink } from "./app.js";
import { el, eur } from "./dom.js";

const button = (text, className, onclick) => {
  const b = el("button", { className, textContent: text });
  b.onclick = onclick;
  return b;
};

// state: what the card remembers between redraws. redraw(): draw again. send(cart, items): ask Home Assistant.
export function cartNodes(state, lines, carts, redraw, send) {
  const say = state.message ? [el("div", { className: "msg", textContent: state.message })] : [];
  if (!carts) return say; // not known yet
  if (!carts.length) {
    return [el("div", { className: "ctas" }, button("Sign in to use your Bonpreu cart", "cta", () => window.open("/config/integrations/integration/bonpreu_esclat", "_top")), appLink()),
      el("div", { className: "sub", textContent: "On the page that opens, tap ⋮ next to your name, then Reconfigure." })];
  }
  const ready = lines.filter((l) => l.found && l.found.available), rest = lines.filter((l) => !l.found || !l.found.available);
  if (!state.cart) {
    return [...say, el("div", { className: "ctas" }, ...carts.map((c) => {
      const b = button(carts.length > 1 ? `Add all to ${c.name}'s cart` : "Add all to Bonpreu cart", "cta",
        () => { Object.assign(state, { cart: c.id, off: new Set(), message: "" }); redraw(); });
      b.disabled = !ready.length;
      return b;
    }), appLink())];
  }
  const items = {};
  for (const l of ready) if (!state.off.has(l.found.id)) items[l.found.id] = Math.min(99, (items[l.found.id] || 0) + l.qty);
  const count = Object.values(items).reduce((a, b) => a + b, 0);
  const pick = (l) => {
    const box = el("input", { type: "checkbox", checked: !state.off.has(l.found.id) });
    box.onchange = () => { state.off[box.checked ? "delete" : "add"](l.found.id); redraw(); };
    return el("label", { className: "item pick" }, box, el("div", {},
      el("div", { textContent: `${l.qty} × ${l.found.name}` }),
      el("div", { className: l.found.sure ? "sub" : "sub up", textContent: l.found.sure ? eur(l.found.price) : `${eur(l.found.price)} · best guess for “${l.name}”, check it` })));
  };
  const go = button(state.busy ? "Adding…" : `Add ${count} to cart`, "cta", async () => {
    state.busy = true; redraw();
    try {
      const r = await send(state.cart, items);
      const missing = r.missing.map((id) => ready.find((l) => l.found.id === id)?.found.name || id);
      state.message = (r.added ? `Added ${r.added}.` : "Nothing to add, it was all in the cart.")
        + (r.total != null ? ` Cart total with Bonpreu's offers: ${eur(r.total)}.` : "")
        + (missing.length ? ` Check these in the cart: ${missing.join(", ")}.` : "");
      state.cart = null;
    } catch (e) { state.message = e.message || "Could not fill the cart"; }
    state.busy = false; redraw();
  });
  go.disabled = state.busy || !count;
  return [el("h3", { textContent: "Add to Bonpreu cart" }), ...ready.map(pick),
    ...(rest.length ? [el("div", { className: "sub", textContent: `Not found or sold out, add by hand: ${rest.map((l) => l.name).join(", ")}` })] : []),
    ...say, go, button("Cancel", "clear", () => { state.cart = null; state.message = ""; redraw(); })];
}
