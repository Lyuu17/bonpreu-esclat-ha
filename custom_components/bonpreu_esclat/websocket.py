"""Commands the dashboard card uses."""
from __future__ import annotations

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import callback

from .const import DOMAIN
from .household import get_household


@callback
def async_register(hass):
    for cmd in (ws_products, ws_receipts, ws_catalog, ws_merge, ws_variable):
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
        connection.send_result(msg["id"], await hass.async_add_executor_job(home.catalog.search, msg["query"]))


@websocket_api.async_response
async def ws_price(hass, connection, msg):
    if not (c := _coordinator(hass, connection, msg)):
        return
    if not (p := home.catalog.get(msg["product"])):
        connection.send_error(msg["id"], "not_found", "Unknown product")
        return
    try:
        connection.send_result(msg["id"], await c.client.price(p["slug"], p["id"]))
    except ApiError as e:
        connection.send_error(msg["id"], "failed", str(e))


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
