"""Shared by the Home Assistant tests."""
import asyncio

from homeassistant.config_entries import ConfigEntryState

DOMAIN = "bonpreu_esclat"
LOADED = ConfigEntryState.LOADED


def person(name, password="good"):
    return {"email": f"{name}@example.invalid", "password": password}


def eq(got, want, what):
    assert got == want, f"{what}: got {got!r}, want {want!r}"


async def menu(hass, choice, entry=None):
    flows = hass.config_entries.flow
    if entry:
        flow_id = next(f["flow_id"] for f in flows.async_progress() if f["context"]["source"] == "reauth")
    else:
        flow_id = (await flows.async_init(DOMAIN, context={"source": "user"}))["flow_id"]
    r = await flows.async_configure(flow_id, {"next_step_id": choice})
    return lambda data: flows.async_configure(r["flow_id"], data)


async def idle(hass, seconds=0):
    await asyncio.sleep(seconds)
    await hass.async_block_till_done()
