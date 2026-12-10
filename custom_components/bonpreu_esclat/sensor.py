from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.util import dt as dt_util

from .entity import BonpreuEntity


async def async_setup_entry(hass, entry, async_add_entities):
    c = entry.runtime_data
    async_add_entities([SpentMonth(c, "spent_month"), LastReceipt(c, "last_receipt"), PriceChanges(c, "price_changes")])


class _Base(BonpreuEntity, SensorEntity):
    @property
    def receipts(self):
        return sorted(self.coordinator.saved["receipts"].values(), key=lambda r: r["when"])


class SpentMonth(_Base):
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_state_class = SensorStateClass.TOTAL
    _attr_native_unit_of_measurement = "EUR"
    _attr_icon = "mdi:cart"

    @property
    def last_reset(self):
        return dt_util.start_of_local_day().replace(day=1)

    @property
    def native_value(self):
        month = dt_util.now().strftime("%Y-%m")
        return round(sum(r["total"] for r in self.receipts if r["when"].startswith(month)), 2)

    @property
    def extra_state_attributes(self):
        months = {}
        for r in self.receipts:
            months[r["when"][:7]] = round(months.get(r["when"][:7], 0) + r["total"], 2)
        return {"months": months, "receipts": len(self.receipts), "unreadable_receipts": sum(not r["ok"] for r in self.receipts)}


class LastReceipt(_Base):
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_native_unit_of_measurement = "EUR"
    _attr_icon = "mdi:receipt-text"

    @property
    def native_value(self):
        return self.receipts[-1]["total"] if self.receipts else None

    @property
    def extra_state_attributes(self):
        if not self.receipts:
            return {}
        r = self.receipts[-1]
        return {"date": r["when"][:10], "store": r["store"], "discount": r["discount"], "lines": len(r["items"])}


class PriceChanges(_Base):
    """Products whose price on the last purchase differs from the purchase before."""

    _attr_icon = "mdi:trending-up"

    @property
    def _changed(self):
        return sorted((p for p in self.coordinator.data if p["change"]), key=lambda p: p["date"], reverse=True)

    @property
    def native_value(self):
        return len(self._changed)

    @property
    def extra_state_attributes(self):
        return {"products": [{"name": p["name"], "price": p["price"], "change": p["change"], "date": p["date"]}
                             for p in self._changed[:30]]}
