"""Bonpreu receipts: price history and shopping list."""
from __future__ import annotations

from pathlib import Path

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN, VERSION
from .coordinator import Coordinator

PLATFORMS = ["sensor", "button"]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
CARD = f"/{DOMAIN}/bonpreu-esclat-card.js"


async def async_setup(hass, config):
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD, str(Path(__file__).parent / "www" / "bonpreu-esclat-card.js"), False)])
    add_extra_js_url(hass, f"{CARD}?v={VERSION}")
    for cmd in (ws_products, ws_catalog, ws_merge, ws_variable):
        websocket_api.async_register_command(hass, cmd)
    return True


async def async_setup_entry(hass, entry):
    c = entry.runtime_data = Coordinator(hass, entry)
    await c.async_load()
    await c.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


def _coordinator(hass, connection, msg):
    for e in hass.config_entries.async_loaded_entries(DOMAIN):
        return e.runtime_data
    connection.send_error(msg["id"], "not_ready", "Bonpreu Esclat is not set up")
    return None


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/products"})
@websocket_api.async_response
async def ws_products(hass, connection, msg):
    if c := _coordinator(hass, connection, msg):
        connection.send_result(msg["id"], c.data)


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/catalog", vol.Required("query"): vol.All(str, vol.Length(max=100))})
@websocket_api.async_response
async def ws_catalog(hass, connection, msg):
    if c := _coordinator(hass, connection, msg):
        connection.send_result(msg["id"], await hass.async_add_executor_job(c.catalog.search, msg["query"]))


@websocket_api.async_response
async def ws_price(hass, connection, msg):
    if not (c := _coordinator(hass, connection, msg)):
        return
    if not (p := c.catalog.get(msg["product"])):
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
    if c := _coordinator(hass, connection, msg):
        await c.async_merge(msg["name"], msg["into"])
        connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/variable", vol.Required("name"): str, vol.Required("on"): bool})
@websocket_api.async_response
async def ws_variable(hass, connection, msg):
    if c := _coordinator(hass, connection, msg):
        await c.async_variable(msg["name"], msg["on"])
        connection.send_result(msg["id"])
