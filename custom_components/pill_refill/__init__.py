"""Pill Refill Reminder: track medication stock and remind before it runs out."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .frontend import async_register_card
from .services import async_setup_services
from .tracker import PillTracker

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CALENDAR,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.SWITCH,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type PillRefillConfigEntry = ConfigEntry[PillTracker]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions and the dashboard card."""
    async_setup_services(hass)
    await async_register_card(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: PillRefillConfigEntry) -> bool:
    """Set up one medication."""
    tracker = PillTracker(hass, entry)
    await tracker.async_setup()
    entry.runtime_data = tracker
    entry.async_on_unload(tracker.async_shutdown)
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Catch up if Home Assistant was down at reminder time on a reminder day.
    hass.async_create_task(_async_catch_up(tracker))
    return True


async def _async_catch_up(tracker: PillTracker) -> None:
    now = dt_util.now()
    if now.time() >= tracker.settings.reminder_time:
        await tracker.async_check_reminder(now)
    await tracker.async_sync_clearable()


async def async_unload_entry(hass: HomeAssistant, entry: PillRefillConfigEntry) -> bool:
    """Unload a medication."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: PillRefillConfigEntry) -> None:
    """Remove stored stock when a medication is deleted."""
    tracker = PillTracker(hass, entry)
    await tracker.async_remove()


async def _async_reload_entry(hass: HomeAssistant, entry: PillRefillConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
