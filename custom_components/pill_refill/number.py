"""Number: pills on hand, settable to correct the count."""

from __future__ import annotations

from typing import Any

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PillRefillConfigEntry
from .entity import PillRefillEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PillRefillConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the stock number."""
    async_add_entities([PillsOnHandNumber(entry.runtime_data, "pills_on_hand")])


class PillsOnHandNumber(PillRefillEntity, NumberEntity):
    """Estimated pills on hand; setting it corrects the stock."""

    _attr_native_min_value = 0
    _attr_native_max_value = 10000
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX
    _attr_native_unit_of_measurement = "pills"

    @property
    def native_value(self) -> int:
        """Return the estimated pills on hand as whole pills."""
        return round(self.tracker.remaining())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Details for the dashboard card and automations."""
        t = self.tracker
        return {
            "config_entry_id": t.entry.entry_id,
            "pack_size": t.settings.pack_size,
            "pills_per_day": round(t.settings.pills_per_day, 4),
            "capacity_days": round(t.capacity_days, 2),
        }

    async def async_set_native_value(self, value: float) -> None:
        """Correct the stock."""
        await self.tracker.async_set_stock(value)
