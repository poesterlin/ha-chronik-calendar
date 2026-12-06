"""Binary sensor: is it time to order a refill?"""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PillRefillConfigEntry
from .entity import PillRefillEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PillRefillConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensor."""
    async_add_entities([ReorderNeededSensor(entry.runtime_data, "reorder_needed")])


class ReorderNeededSensor(PillRefillEntity, BinarySensorEntity):
    """On from the reorder date until the refill is ordered or added."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool:
        """Return whether a refill should be ordered."""
        return self.tracker.reorder_needed()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Extra details for automations."""
        return {
            "days_left": self.tracker.days_left(),
            "run_out_date": self.tracker.run_out_date.isoformat(),
        }
