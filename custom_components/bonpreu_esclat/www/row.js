// One product line: picture, name and an add button.
import { el } from "./dom.js";

export function row({ name, sub, image, onAdd, onOpen }) {
  const icon = () => el("div", { className: "ph" }, el("ha-icon", { icon: "mdi:basket-outline" }));
  const pic = image ? el("img", { loading: "lazy", referrerPolicy: "no-referrer", alt: "", src: image }) : icon();
  if (image) pic.onerror = () => pic.replaceWith(icon());
  const main = el(onOpen ? "button" : "div", { className: "main" }, el("div", { className: "n", textContent: name, title: name }), sub);
  if (onOpen) main.onclick = onOpen;
  const btn = el("button", { className: "add", textContent: "+" });
  btn.setAttribute("aria-label", `Add ${name}`);
  btn.onclick = () => onAdd(btn);
  return el("div", { className: "row" }, pic, main, btn);
}
