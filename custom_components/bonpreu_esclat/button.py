from homeassistant.components.button import ButtonEntity

from .entity import BonpreuEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Refresh(entry.runtime_data, "refresh")])


class Refresh(BonpreuEntity, ButtonEntity):
    _attr_icon = "mdi:refresh"

    async def async_press(self):
        await self.coordinator.async_request_refresh()
