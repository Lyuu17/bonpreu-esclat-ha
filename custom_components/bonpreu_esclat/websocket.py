"""Commands the dashboard card uses."""
from __future__ import annotations

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import callback

from .const import DOMAIN
from .errors import ApiError, AuthError
from .household import get_household


@callback
def async_register(hass):
    for cmd in (ws_products, ws_receipts, ws_catalog, ws_list, ws_pick, ws_orders, ws_fill_cart, ws_merge, ws_variable):
        websocket_api.async_register_command(hass, cmd)


def _household(hass, connection, msg):
    if hass.config_entries.async_entries(DOMAIN):
        return get_household(hass)
    connection.send_error(msg["id"], "not_ready", "Bonpreu Esclat is not set up")
    return None


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/products"})
@websocket_api.async_response
async def ws_products(hass, connection, msg):
    if home := _household(hass, connection, msg):
        connection.send_result(msg["id"], home.products)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/receipts"})
@websocket_api.async_response
async def ws_receipts(hass, connection, msg):
    if home := _household(hass, connection, msg):
        keys = ("who", "when", "store", "total", "discount", "service", "items", "ok")
        # ponytail: last 100 receipts, add paging if anyone scrolls that far
        connection.send_result(msg["id"], [{k: r[k] for k in keys} for r in reversed(home.receipts[-100:])])


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/catalog", vol.Required("query"): vol.All(str, vol.Length(max=100))})
@websocket_api.async_response
async def ws_catalog(hass, connection, msg):
    if home := _household(hass, connection, msg):
        connection.send_result(msg["id"], await home.async_search(msg["query"]))


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/list", vol.Required("names"): vol.All([vol.All(str, vol.Length(max=200))], vol.Length(max=300))})
@websocket_api.async_response
async def ws_list(hass, connection, msg):
    if home := _household(hass, connection, msg):
        connection.send_result(msg["id"], {
            "items": await home.async_list(msg["names"]),
            "carts": [{"id": c.config_entry.entry_id, "name": c.config_entry.title} for c in home.accounts if c.cart]})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/pick", vol.Required("name"): vol.All(str, vol.Length(min=1, max=200)), vol.Required("product"): str})
@websocket_api.async_response
async def ws_pick(hass, connection, msg):
    if home := _household(hass, connection, msg):
        if msg["product"] not in home.catalog:
            connection.send_error(msg["id"], "not_found", "Unknown product")
            return
        await home.async_pick(msg["name"], msg["product"])
        connection.send_result(msg["id"])


# For finding out how the shop describes orders. Administrators only, read only, and nothing but orders.
@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/orders", vol.Required("cart"): str,
     vol.Required("path"): vol.Match(r"^v[1-6]/(orders|catalog/regulars)(/[A-Za-z0-9-]{1,40}){0,3}\Z"),
     vol.Optional("params", default={}): {vol.All(str, vol.Length(max=30)): vol.Any(int, vol.All(str, vol.Length(max=60)))}})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_orders(hass, connection, msg):
    if not (home := _household(hass, connection, msg)):
        return
    c = next((c for c in home.accounts if c.config_entry.entry_id == msg["cart"] and c.cart), None)
    if not c:
        connection.send_error(msg["id"], "not_found", "Unknown cart")
        return
    try:
        connection.send_result(msg["id"], await c.cart.orders(msg["path"], msg["params"]))
    except (ApiError, AuthError) as e:
        connection.send_error(msg["id"], "failed", str(e))


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/fill_cart", vol.Required("cart"): str,
     vol.Required("items"): vol.All({vol.Match(r"^\d{1,12}$"): vol.All(int, vol.Range(min=1, max=99))}, vol.Length(min=1, max=200))})
@websocket_api.async_response
async def ws_fill_cart(hass, connection, msg):
    if not (home := _household(hass, connection, msg)):
        return
    c = next((c for c in home.accounts if c.config_entry.entry_id == msg["cart"] and c.cart), None)
    if not c or not all(i in home.catalog for i in msg["items"]):
        connection.send_error(msg["id"], "not_found", "Unknown cart or product")
        return
    try:
        connection.send_result(msg["id"], await c.cart.fill(msg["items"]))
    except AuthError:
        connection.send_error(msg["id"], "signed_out", "The shop sign-in expired. Reconfigure Bonpreu Esclat in Settings to sign in again")
    except ApiError as e:
        connection.send_error(msg["id"], "failed", f"Could not finish, check your cart before trying again ({e})")


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/merge", vol.Required("name"): str, vol.Required("into"): str})
@websocket_api.async_response
async def ws_merge(hass, connection, msg):
    if home := _household(hass, connection, msg):
        await home.async_merge(msg["name"], msg["into"])
        connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/variable", vol.Required("name"): str, vol.Required("on"): bool})
@websocket_api.async_response
async def ws_variable(hass, connection, msg):
    if home := _household(hass, connection, msg):
        await home.async_variable(msg["name"], msg["on"])
        connection.send_result(msg["id"])
