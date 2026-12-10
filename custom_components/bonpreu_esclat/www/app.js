// Opens Bonpreu's supermarket app, where the cart is. On a computer or iPhone: their website.
import { el } from "./dom.js";

const PACKAGE = "com.bonpreu.mobile.android", SITE = "https://www.compraonline.bonpreuesclat.cat/";

export function appLink() {
  const companion = Boolean(window.externalApp || window.externalAppV2); // Home Assistant's own Android app
  const android = /Android/i.test(navigator.userAgent);
  const link = el("a", { className: "cta plain", textContent: companion || android ? "Open Bonpreu app" : "Open Bonpreu shop" });
  link.href = companion ? `app://${PACKAGE}`
    : android ? `intent:#Intent;action=android.intent.action.MAIN;category=android.intent.category.LAUNCHER;package=${PACKAGE};end` : SITE;
  if (!companion && !android) { link.target = "_blank"; link.rel = "noopener noreferrer"; }
  return link;
}
