from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


class _Entity(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, key, scope, name):
        super().__init__(coordinator)
        self.household = coordinator.household
        self._attr_translation_key = key
        self._attr_unique_id = f"{scope}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, scope)}, name=name, manufacturer="Bonpreu Esclat",
                                            entry_type=DeviceEntryType.SERVICE)


class HouseholdEntity(_Entity):
    """Covers every account together."""

    def __init__(self, coordinator, key):
        super().__init__(coordinator, key, DOMAIN, "Bonpreu Esclat")

    @property
    def available(self):
        return True  # saved receipts stay valid when one account cannot refresh


class AccountEntity(_Entity):
    """Covers one person's account."""

    def __init__(self, coordinator, key):
        self.account = coordinator.config_entry.unique_id
        super().__init__(coordinator, key, self.account, f"Bonpreu Esclat {coordinator.config_entry.title}")
