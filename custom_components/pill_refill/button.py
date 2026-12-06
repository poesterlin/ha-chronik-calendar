"""Button: add one pack of pills."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PillRefillConfigEntry
from .entity import PillRefillEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PillRefillConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the button."""
    async_add_entities([AddPackButton(entry.runtime_data, "add_pack")])


class AddPackButton(PillRefillEntity, ButtonEntity):
    """Adds the configured pack size to the stock."""

    @property
    def translation_placeholders(self) -> dict[str, str]:
        """Show the pack size in the name."""
        return {"pack_size": f"{self.tracker.settings.pack_size:g}"}

    async def async_press(self) -> None:
        """Add one pack."""
        await self.tracker.async_add_pills(self.tracker.settings.pack_size)
