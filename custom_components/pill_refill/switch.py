"""Switch: refill ordered (silences reminders until the pills are added)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PillRefillConfigEntry
from .entity import PillRefillEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PillRefillConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switch."""
    async_add_entities([OrderedSwitch(entry.runtime_data, "ordered")])


class OrderedSwitch(PillRefillEntity, SwitchEntity):
    """On once a refill is ordered; turns off when pills are added."""

    @property
    def is_on(self) -> bool:
        """Return whether a refill is on its way."""
        return self.tracker.is_ordered

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """When it was ordered."""
        ordered = self.tracker.ordered_at
        return {"ordered_at": ordered.isoformat() if ordered else None}

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Mark as ordered."""
        await self.tracker.async_set_ordered(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Clear the ordered flag."""
        await self.tracker.async_set_ordered(False)
