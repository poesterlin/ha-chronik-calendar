"""End-to-end tests: stock, reminders, refills, calendar, persistence."""

from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest

from homeassistant.components import persistent_notification
from homeassistant.core import Event, HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.pill_refill.const import DOMAIN, EVENT_REMINDER

OPTIONS = {
    "pattern": "once_daily",
    "pills_per_dose": 1,
    "pack_size": 100,
    "reminder_days": "14, 7, 3, 1",
    "reminder_time": "09:00:00",
    "notify_services": ["notify.mobile_app_phone"],
    "persistent_notification": True,
}


@pytest.fixture
async def entry(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> MockConfigEntry:
    await hass.config.async_set_time_zone("Europe/Berlin")
    # 2026-12-06 08:00 local
    freezer.move_to(dt_util.as_utc(dt_util.parse_datetime("2026-12-06T08:00:00+01:00")))
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Mesalazin",
        data={"name": "Mesalazin", "initial_stock": 100},
        options=OPTIONS,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def state(hass: HomeAssistant, entity_id: str) -> str:
    st = hass.states.get(entity_id)
    assert st is not None, entity_id
    return st.state


def notifications(hass: HomeAssistant) -> dict[str, Any]:
    return persistent_notification._async_get_or_create_notifications(hass)  # noqa: SLF001


async def advance(hass: HomeAssistant, freezer: FrozenDateTimeFactory, delta: timedelta) -> None:
    freezer.tick(delta)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_initial_state(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert state(hass, "number.mesalazin_pills_on_hand") == "100"
    assert state(hass, "sensor.mesalazin_days_left") == "100"
    # 100 days after 2026-12-06 08:00
    assert state(hass, "sensor.mesalazin_runs_out") == "2027-03-16"
    assert state(hass, "sensor.mesalazin_reorder_date") == "2027-03-02"
    assert state(hass, "binary_sensor.mesalazin_reorder_needed") == "off"
    assert state(hass, "switch.mesalazin_refill_ordered") == "off"
    assert hass.states.get("button.mesalazin_received_pack_100_pills") is not None
    assert state(hass, "calendar.mesalazin_refills") == "off"
    attrs = hass.states.get("sensor.mesalazin_days_left").attributes
    assert attrs["reminder_dates"] == ["2027-03-02", "2027-03-09", "2027-03-13", "2027-03-15"]


async def test_reminder_flow(
    hass: HomeAssistant, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    notify_calls = async_mock_service(hass, "notify", "mobile_app_phone")
    events: list[Event] = async_capture_events(hass, EVENT_REMINDER)

    # Day before the reorder date at reminder time: nothing.
    await advance(hass, freezer, timedelta(days=85, hours=1))  # 2027-03-01 09:00
    assert not events
    assert state(hass, "binary_sensor.mesalazin_reorder_needed") == "off"

    # Reorder date 09:00: reminder on all channels.
    await advance(hass, freezer, timedelta(days=1))
    assert len(events) == 1
    assert events[0].data["days_left"] == 14
    assert events[0].data["pills_left"] == 14
    assert len(notify_calls) == 1
    assert "14" in notify_calls[0].data["message"]
    assert f"{DOMAIN}_{entry.entry_id}" in notifications(hass)
    assert state(hass, "binary_sensor.mesalazin_reorder_needed") == "on"
    assert state(hass, "calendar.mesalazin_refills") == "on"
    assert state(hass, "number.mesalazin_pills_on_hand") == "14"

    # Next day: not a reminder day.
    await advance(hass, freezer, timedelta(days=1))
    assert len(events) == 1

    # Mark as ordered: reminders stop, flag clears.
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.mesalazin_refill_ordered"}, blocking=True
    )
    assert state(hass, "binary_sensor.mesalazin_reorder_needed") == "off"
    assert f"{DOMAIN}_{entry.entry_id}" not in notifications(hass)
    await advance(hass, freezer, timedelta(days=6))  # 7-days-left day
    assert len(events) == 1

    # Pick up 100 new pills.
    await hass.services.async_call(
        DOMAIN, "add_pills", {"config_entry_id": entry.entry_id, "pills": 100}, blocking=True
    )
    assert state(hass, "switch.mesalazin_refill_ordered") == "off"
    # 6.96 pills were left at 09:00 on the 7-days-left day.
    assert state(hass, "number.mesalazin_pills_on_hand") == "107"
    assert state(hass, "sensor.mesalazin_days_left") == "107"
    assert state(hass, "sensor.mesalazin_runs_out") == "2027-06-24"


async def test_daily_nag_and_run_out(
    hass: HomeAssistant, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    events = async_capture_events(hass, EVENT_REMINDER)
    async_mock_service(hass, "notify", "mobile_app_phone")
    await advance(hass, freezer, timedelta(days=99, hours=1))  # 2027-03-15 09:00, 1 day left
    await advance(hass, freezer, timedelta(days=1))
    await advance(hass, freezer, timedelta(days=1))
    assert [e.data["days_left"] for e in events] == [1, 0, 0]
    assert events[-1].data["pills_left"] == 0
    assert state(hass, "number.mesalazin_pills_on_hand") == "0"


async def test_button_and_set_stock(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.mesalazin_received_pack_100_pills"}, blocking=True
    )
    assert state(hass, "number.mesalazin_pills_on_hand") == "200"
    await hass.services.async_call(
        "number", "set_value",
        {"entity_id": "number.mesalazin_pills_on_hand", "value": 42}, blocking=True,
    )
    assert state(hass, "sensor.mesalazin_days_left") == "42"
    assert state(hass, "binary_sensor.mesalazin_reorder_needed") == "off"
    await hass.services.async_call(
        DOMAIN, "set_stock", {"config_entry_id": entry.entry_id, "pills": 10}, blocking=True
    )
    assert state(hass, "number.mesalazin_pills_on_hand") == "10"
    assert state(hass, "binary_sensor.mesalazin_reorder_needed") == "on"


async def test_persistence_across_reload(
    hass: HomeAssistant, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    await hass.services.async_call(
        DOMAIN, "set_stock", {"config_entry_id": entry.entry_id, "pills": 30}, blocking=True
    )
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.mesalazin_refill_ordered"}, blocking=True
    )
    await advance(hass, freezer, timedelta(days=10))
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass, "number.mesalazin_pills_on_hand") == "20"
    assert state(hass, "switch.mesalazin_refill_ordered") == "on"


async def test_calendar_events(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    result = await hass.services.async_call(
        "calendar",
        "get_events",
        {"entity_id": "calendar.mesalazin_refills", "duration": {"days": 120}},
        blocking=True,
        return_response=True,
    )
    events = result["calendar.mesalazin_refills"]["events"]
    assert [(e["start"], e["summary"]) for e in events] == [
        ("2027-03-02", "Order Mesalazin"),
        ("2027-03-09", "Mesalazin: 7 days left"),
        ("2027-03-13", "Mesalazin: 3 days left"),
        ("2027-03-15", "Mesalazin: 1 day left"),
        ("2027-03-16", "Mesalazin runs out"),
    ]


async def test_unknown_entry(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    from homeassistant.exceptions import ServiceValidationError

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "add_pills", {"config_entry_id": "nope", "pills": 1}, blocking=True
        )


async def test_remove_entry(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.mesalazin_days_left") is None


async def test_twice_daily_100_pills(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to(dt_util.as_utc(dt_util.parse_datetime("2026-12-06T20:00:00+01:00")))
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"name": "Prednisolon", "initial_stock": 100},
        options={**OPTIONS, "pattern": "twice_daily", "notify_services": []},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass, "sensor.prednisolon_days_left") == "50"
    assert state(hass, "sensor.prednisolon_runs_out") == "2027-01-25"
    assert state(hass, "sensor.prednisolon_reorder_date") == "2027-01-11"
    assert state(hass, "sensor.prednisolon_daily_usage") == "2.0"


async def test_catch_up_after_restart(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """HA started after reminder time on a reminder day: remind once on startup."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to(dt_util.as_utc(dt_util.parse_datetime("2026-12-06T12:00:00+01:00")))
    events = async_capture_events(hass, EVENT_REMINDER)
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"name": "Mesalazin", "initial_stock": 10},
        options={**OPTIONS, "notify_services": []},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert len(events) == 1
    assert events[0].data["days_left"] == 10
    # Reload the same day: no duplicate.
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert len(events) == 1
