"""Linking a medication to a Clearable Notifications entity."""

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
import pytest

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.pill_refill.const import DOMAIN

TARGET = "binary_sensor.mesalazin_refill"


@pytest.fixture
async def setup(hass: HomeAssistant, freezer: FrozenDateTimeFactory):
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to(dt_util.as_utc(dt_util.parse_datetime("2026-12-06T08:00:00+01:00")))
    calls = async_mock_service(hass, "clearable_notifications", "set_active")
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"name": "Mesalazin", "initial_stock": 100},
        options={
            "pattern": "once_daily", "pills_per_dose": 1, "pack_size": 100,
            "reminder_days": ["14", "7", "3", "1"], "reminder_time": "09:00:00",
            "notify_services": [], "persistent_notification": False,
            "clearable_notification": TARGET,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry, calls


async def day(hass: HomeAssistant, freezer: FrozenDateTimeFactory, days: float = 1) -> None:
    freezer.tick(timedelta(days=days))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_lifecycle(hass: HomeAssistant, freezer: FrozenDateTimeFactory, setup) -> None:
    entry, calls = setup
    # Setup pushes the initial (inactive) state once.
    assert [c.data["active"] for c in calls] == [False]
    assert calls[0].data["entity_id"] == [TARGET] or calls[0].data["entity_id"] == TARGET

    # Ten-minute refreshes with nothing changed push nothing.
    await day(hass, freezer, 1 / 24)
    await day(hass, freezer, 1 / 24)
    assert len(calls) == 1

    # Reorder date (14 days left): info.
    await day(hass, freezer, 86)  # 2027-03-02 10:00
    last = calls[-1].data
    assert last["active"] is True
    assert last["severity"] == "info"
    assert last["title"] == "Order Mesalazin"
    assert "14" in last["message"]

    # 7 days left: warning; 3 days left: critical.
    await day(hass, freezer, 7)
    assert calls[-1].data["severity"] == "warning"
    await day(hass, freezer, 4)
    assert calls[-1].data["severity"] == "critical"

    # Ordering clears it.
    n = len(calls)
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.mesalazin_refill_ordered"}, blocking=True
    )
    assert len(calls) == n + 1
    assert calls[-1].data["active"] is False

    # Refill: still inactive, no duplicate push.
    await hass.services.async_call(
        DOMAIN, "add_pills", {"config_entry_id": entry.entry_id, "pills": 100}, blocking=True
    )
    assert len(calls) == n + 1


async def test_no_clearable_integration(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Linked entity but Clearable Notifications not installed: nothing breaks."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"name": "Mesalazin", "initial_stock": 5},
        options={
            "pattern": "once_daily", "pills_per_dose": 1, "pack_size": 100,
            "reminder_days": ["14"], "reminder_time": "09:00:00",
            "notify_services": [], "persistent_notification": True,
            "clearable_notification": TARGET,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.mesalazin_reorder_needed").state == "on"
