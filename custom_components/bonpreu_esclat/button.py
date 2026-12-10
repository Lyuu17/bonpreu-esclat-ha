from homeassistant.components.button import ButtonEntity

from .entity import HouseholdEntity


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.runtime_data.household.owner == entry.entry_id:
        async_add_entities([Refresh(entry.runtime_data, "refresh")])


class Refresh(HouseholdEntity, ButtonEntity):
    _attr_icon = "mdi:refresh"

    async def async_press(self):
        for c in self.household.accounts:
            await c.async_request_refresh()
