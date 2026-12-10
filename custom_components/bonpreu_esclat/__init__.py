"""Bonpreu receipts: price history and shopping list."""
from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN, VERSION
from .coordinator import Coordinator
from .household import get_household
from .websocket import async_register

PLATFORMS = ["sensor", "button"]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
WWW = f"/{DOMAIN}/{VERSION}"  # new address per version, so browsers never mix old and new files


async def async_setup(hass, config):
    await hass.http.async_register_static_paths(
        [StaticPathConfig(WWW, str(Path(__file__).parent / "www"), False)])
    add_extra_js_url(hass, f"{WWW}/bonpreu-esclat-card.js")
    async_register(hass)
    return True


async def async_setup_entry(hass, entry):
    c = entry.runtime_data = Coordinator(hass, entry)
    await c.household.async_load()
    await c.async_setup_cart()
    await c.async_config_entry_first_refresh()
    c.household.owner = c.household.owner or entry.entry_id
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    home = get_household(hass)
    if home.owner == entry.entry_id:  # another account takes over the household's sensors
        home.owner = None
        for c in home.accounts:
            if c.config_entry is not entry:
                hass.config_entries.async_schedule_reload(c.config_entry.entry_id)
                break
    return True


async def async_remove_entry(hass, entry):
    others = [e for e in hass.config_entries.async_entries(DOMAIN) if e.entry_id != entry.entry_id]
    await get_household(hass).async_forget(entry.unique_id, last=not others)
