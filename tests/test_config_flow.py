"""Config and options flow tests."""

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.pill_refill.const import DOMAIN

MEDICATION = {
    "name": "Mesalazin",
    "pattern": "twice_daily",
    "pills_per_dose": 1,
    "initial_stock": 100,
    "pack_size": 100,
}
REMINDERS = {
    "reminder_days": ["7", "14", " 3"],
    "reminder_time": "08:30:00",
    "notify_services": ["mobile_app_phone"],
    "persistent_notification": True,
}


async def _start(hass: HomeAssistant):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )


async def test_user_flow_two_steps(hass: HomeAssistant) -> None:
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert "reminder_days" not in result["data_schema"].schema
    result = await hass.config_entries.flow.async_configure(result["flow_id"], MEDICATION)
    assert result["step_id"] == "reminders"
    assert result["description_placeholders"] == {"name": "Mesalazin"}
    # No Clearable Notifications set up: the field is hidden.
    assert "clearable_notification" not in result["data_schema"].schema
    result = await hass.config_entries.flow.async_configure(result["flow_id"], REMINDERS)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Mesalazin"
    assert result["data"] == {"name": "Mesalazin", "initial_stock": 100}
    assert result["options"]["reminder_days"] == ["14", "7", "3"]
    assert result["options"]["notify_services"] == ["notify.mobile_app_phone"]
    assert result["options"]["pattern"] == "twice_daily"
    assert "clearable_notification" not in result["options"]


async def test_custom_flow(hass: HomeAssistant) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**MEDICATION, "pattern": "custom"}
    )
    assert result["step_id"] == "custom"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"custom_doses": 3, "custom_every_days": 2}
    )
    assert result["step_id"] == "reminders"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], REMINDERS)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"]["custom_doses"] == 3


async def test_invalid_reminder_days(hass: HomeAssistant) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], MEDICATION)
    for bad in (["soon"], [], ["500"]):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {**REMINDERS, "reminder_days": bad}
        )
        assert result["type"] is FlowResultType.FORM
        assert result["errors"] == {"reminder_days": "invalid_reminder_days"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**REMINDERS, "reminder_days": ["45", "10"]}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"]["reminder_days"] == ["45", "10"]


async def test_clearable_field_offered(hass: HomeAssistant) -> None:
    MockConfigEntry(domain="clearable_notifications").add_to_hass(hass)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], MEDICATION)
    assert "clearable_notification" in result["data_schema"].schema
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**REMINDERS, "clearable_notification": "binary_sensor.mesalazin_refill"}
    )
    assert result["options"]["clearable_notification"] == "binary_sensor.mesalazin_refill"


async def test_duplicate(hass: HomeAssistant) -> None:
    MockConfigEntry(domain=DOMAIN, unique_id="mesalazin").add_to_hass(hass)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], MEDICATION)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_options_flow(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"name": "Mesalazin", "initial_stock": 100},
        # Old 0.1.x format: reminder days as a string.
        options={"pattern": "twice_daily", "pills_per_dose": 1, "pack_size": 100,
                 "reminder_days": "14, 7, 3, 1", "reminder_time": "09:00:00",
                 "notify_services": [], "persistent_notification": True,
                 "clearable_notification": "binary_sensor.old"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"pattern": "custom", "pills_per_dose": 0.5, "pack_size": 50}
    )
    assert result["step_id"] == "custom"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"custom_doses": 1, "custom_every_days": 1}
    )
    assert result["step_id"] == "reminders"
    schema = result["data_schema"].schema
    days_key = next(k for k in schema if k == "reminder_days")
    assert days_key.default() == ["14", "7", "3", "1"]
    # Clearing the linked notification removes it from the options.
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"reminder_days": ["10"], "reminder_time": "09:00:00", "notify_services": [],
         "persistent_notification": False},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["pills_per_dose"] == 0.5
    assert "clearable_notification" not in entry.options
    assert entry.runtime_data.settings.pills_per_day == 0.5
    assert entry.runtime_data.settings.reminder_days == [10]
