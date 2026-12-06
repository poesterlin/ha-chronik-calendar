"""Actions: add a refill or correct the stock."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .const import (
    ATTR_CONFIG_ENTRY_ID,
    ATTR_PILLS,
    DOMAIN,
    SERVICE_ADD_PILLS,
    SERVICE_SET_STOCK,
)
from .tracker import PillTracker

SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        vol.Required(ATTR_PILLS): vol.All(vol.Coerce(float), vol.Range(min=0, max=100000)),
    }
)


def _tracker(hass: HomeAssistant, entry_id: str) -> PillTracker:
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="unknown_entry"
        )
    if entry.state is not ConfigEntryState.LOADED:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="entry_not_loaded"
        )
    return entry.runtime_data


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration's actions."""

    async def add_pills(call: ServiceCall) -> None:
        await _tracker(hass, call.data[ATTR_CONFIG_ENTRY_ID]).async_add_pills(
            call.data[ATTR_PILLS]
        )

    async def set_stock(call: ServiceCall) -> None:
        await _tracker(hass, call.data[ATTR_CONFIG_ENTRY_ID]).async_set_stock(
            call.data[ATTR_PILLS]
        )

    hass.services.async_register(DOMAIN, SERVICE_ADD_PILLS, add_pills, schema=SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_SET_STOCK, set_stock, schema=SCHEMA)
