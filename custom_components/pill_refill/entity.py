"""Base entity for Pill Refill Reminder."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .tracker import PillTracker


class PillRefillEntity(Entity):
    """Entity bound to one medication's tracker."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, tracker: PillTracker, key: str) -> None:
        """Initialize the entity."""
        self.tracker = tracker
        entry = tracker.entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=tracker.settings.name,
            entry_type=DeviceEntryType.SERVICE,
            model="Medication",
        )

    async def async_added_to_hass(self) -> None:
        """Follow tracker updates."""
        self.async_on_remove(self.tracker.async_add_listener(self.async_write_ha_state))
