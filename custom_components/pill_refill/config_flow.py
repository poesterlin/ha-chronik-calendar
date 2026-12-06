"""Config and options flow: one entry per medication.

Adding a medication takes two short steps: the medication itself (name,
intake pattern, stock) and then the reminders. The options flow mirrors it.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TimeSelector,
)
from homeassistant.util import slugify

from .const import (
    CLEARABLE_DOMAIN,
    CONF_CLEARABLE_NOTIFICATION,
    CONF_CUSTOM_DOSES,
    CONF_CUSTOM_EVERY_DAYS,
    CONF_INITIAL_STOCK,
    CONF_NOTIFY_SERVICES,
    CONF_PACK_SIZE,
    CONF_PATTERN,
    CONF_PERSISTENT_NOTIFICATION,
    CONF_PILLS_PER_DOSE,
    CONF_REMINDER_DAYS,
    CONF_REMINDER_TIME,
    DEFAULT_PACK_SIZE,
    DEFAULT_PATTERN,
    DEFAULT_PILLS_PER_DOSE,
    DEFAULT_REMINDER_DAYS,
    DEFAULT_REMINDER_TIME,
    DEFAULT_STOCK,
    DOMAIN,
    PATTERN_CUSTOM,
    PATTERN_OPTIONS,
    REMINDER_DAY_CHOICES,
)
from .model import parse_reminder_days


def _pills(min_value: float = 0) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(
            min=min_value,
            max=10000,
            step=1,
            mode=NumberSelectorMode.BOX,
            unit_of_measurement="pills",
        )
    )


def _schedule_fields(defaults: dict[str, Any]) -> dict[vol.Marker, Any]:
    return {
        vol.Required(
            CONF_PATTERN, default=defaults.get(CONF_PATTERN, DEFAULT_PATTERN)
        ): SelectSelector(
            SelectSelectorConfig(
                options=PATTERN_OPTIONS,
                mode=SelectSelectorMode.DROPDOWN,
                translation_key="pattern",
            )
        ),
        vol.Required(
            CONF_PILLS_PER_DOSE,
            default=defaults.get(CONF_PILLS_PER_DOSE, DEFAULT_PILLS_PER_DOSE),
        ): NumberSelector(
            NumberSelectorConfig(
                min=0.25,
                max=50,
                step=0.25,
                mode=NumberSelectorMode.BOX,
                unit_of_measurement="pills",
            )
        ),
    }


def _pack_field(defaults: dict[str, Any]) -> dict[vol.Marker, Any]:
    return {
        vol.Required(
            CONF_PACK_SIZE, default=defaults.get(CONF_PACK_SIZE, DEFAULT_PACK_SIZE)
        ): _pills(1),
    }


def _reminder_schema(hass: HomeAssistant, defaults: dict[str, Any]) -> vol.Schema:
    notify = sorted(
        f"notify.{name}"
        for name in hass.services.async_services_for_domain("notify")
        if name not in ("send_message", "persistent_notification")
    )
    days = defaults.get(CONF_REMINDER_DAYS, DEFAULT_REMINDER_DAYS)
    if isinstance(days, str):  # entries created by 0.1.x stored "14, 7, 3, 1"
        days = [str(d) for d in parse_reminder_days(days)]
    fields: dict[vol.Marker, Any] = {
        vol.Required(CONF_REMINDER_DAYS, default=days): SelectSelector(
            SelectSelectorConfig(
                options=REMINDER_DAY_CHOICES,
                multiple=True,
                custom_value=True,
                mode=SelectSelectorMode.DROPDOWN,
                translation_key="reminder_days",
            )
        ),
        vol.Required(
            CONF_REMINDER_TIME,
            default=defaults.get(CONF_REMINDER_TIME, DEFAULT_REMINDER_TIME),
        ): TimeSelector(),
        vol.Optional(
            CONF_NOTIFY_SERVICES, default=defaults.get(CONF_NOTIFY_SERVICES, [])
        ): SelectSelector(
            SelectSelectorConfig(options=notify, multiple=True, custom_value=True)
        ),
        vol.Required(
            CONF_PERSISTENT_NOTIFICATION,
            default=defaults.get(CONF_PERSISTENT_NOTIFICATION, True),
        ): BooleanSelector(),
    }
    # Only offer the link when Clearable Notifications is set up (or already linked).
    if hass.config_entries.async_entries(CLEARABLE_DOMAIN) or defaults.get(
        CONF_CLEARABLE_NOTIFICATION
    ):
        key = vol.Optional(
            CONF_CLEARABLE_NOTIFICATION,
            description={"suggested_value": defaults.get(CONF_CLEARABLE_NOTIFICATION)},
        )
        fields[key] = EntitySelector(
            EntitySelectorConfig(integration=CLEARABLE_DOMAIN, domain="binary_sensor")
        )
    return vol.Schema(fields)


CUSTOM_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_CUSTOM_DOSES, default=1): NumberSelector(
            NumberSelectorConfig(min=1, max=50, step=1, mode=NumberSelectorMode.BOX)
        ),
        vol.Required(CONF_CUSTOM_EVERY_DAYS, default=2): NumberSelector(
            NumberSelectorConfig(
                min=1, max=365, step=1, mode=NumberSelectorMode.BOX, unit_of_measurement="d"
            )
        ),
    }
)


def _clean_reminders(user_input: dict[str, Any]) -> tuple[dict[str, str], dict[str, Any]]:
    """Normalize the reminder step; return (errors, cleaned input)."""
    errors: dict[str, str] = {}
    cleaned = dict(user_input)
    try:
        days = parse_reminder_days([str(d).strip() for d in cleaned[CONF_REMINDER_DAYS]])
    except (ValueError, TypeError):
        errors[CONF_REMINDER_DAYS] = "invalid_reminder_days"
    else:
        cleaned[CONF_REMINDER_DAYS] = [str(d) for d in days]
    cleaned[CONF_NOTIFY_SERVICES] = [
        s if s.startswith("notify.") else f"notify.{s}"
        for s in (x.strip() for x in cleaned.get(CONF_NOTIFY_SERVICES, []))
        if s
    ]
    if not cleaned.get(CONF_CLEARABLE_NOTIFICATION):
        cleaned.pop(CONF_CLEARABLE_NOTIFICATION, None)
    return errors, cleaned


class PillRefillConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a medication."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._data: dict[str, Any] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return PillRefillOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 1: the medication, how often it is taken and the stock."""
        if user_input is not None:
            await self.async_set_unique_id(slugify(user_input[CONF_NAME]))
            self._abort_if_unique_id_configured()
            self._data = dict(user_input)
            if user_input[CONF_PATTERN] == PATTERN_CUSTOM:
                return await self.async_step_custom()
            return await self.async_step_reminders()

        schema = vol.Schema(
            {
                vol.Required(CONF_NAME): TextSelector(),
                **_schedule_fields({}),
                vol.Required(CONF_INITIAL_STOCK, default=DEFAULT_STOCK): _pills(),
                **_pack_field({}),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_custom(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Custom pattern: N doses every M days."""
        if user_input is not None and CONF_CUSTOM_DOSES in user_input:
            self._data.update(user_input)
            return await self.async_step_reminders()
        return self.async_show_form(step_id="custom", data_schema=CUSTOM_SCHEMA)

    async def async_step_reminders(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: when and how to remind."""
        errors: dict[str, str] = {}
        if user_input is not None and CONF_REMINDER_DAYS in user_input:
            errors, cleaned = _clean_reminders(user_input)
            if not errors:
                self._data.update(cleaned)
                return self._create()
        schema = _reminder_schema(self.hass, {})
        if user_input:
            schema = self.add_suggested_values_to_schema(schema, user_input)
        return self.async_show_form(
            step_id="reminders",
            data_schema=schema,
            errors=errors,
            description_placeholders={"name": self._data.get(CONF_NAME, "")},
        )

    def _create(self) -> ConfigFlowResult:
        data = {
            CONF_NAME: self._data[CONF_NAME],
            CONF_INITIAL_STOCK: self._data[CONF_INITIAL_STOCK],
        }
        options = {
            k: v for k, v in self._data.items() if k not in (CONF_NAME, CONF_INITIAL_STOCK)
        }
        return self.async_create_entry(title=data[CONF_NAME], data=data, options=options)


class PillRefillOptionsFlow(OptionsFlow):
    """Change the schedule and reminders of a medication."""

    def __init__(self) -> None:
        """Initialize the options flow."""
        self._options: dict[str, Any] = {}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Step 1: intake pattern and pack size."""
        current = dict(self.config_entry.options)
        if user_input is not None:
            self._options = {**current, **user_input}
            if user_input[CONF_PATTERN] == PATTERN_CUSTOM:
                return await self.async_step_custom()
            for key in (CONF_CUSTOM_DOSES, CONF_CUSTOM_EVERY_DAYS):
                self._options.pop(key, None)
            return await self.async_step_reminders()
        schema = vol.Schema({**_schedule_fields(current), **_pack_field(current)})
        return self.async_show_form(step_id="init", data_schema=schema)

    async def async_step_custom(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Custom pattern: N doses every M days."""
        if user_input is not None and CONF_CUSTOM_DOSES in user_input:
            self._options.update(user_input)
            return await self.async_step_reminders()
        schema = self.add_suggested_values_to_schema(CUSTOM_SCHEMA, self._options)
        return self.async_show_form(step_id="custom", data_schema=schema)

    async def async_step_reminders(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: when and how to remind."""
        errors: dict[str, str] = {}
        if user_input is not None and CONF_REMINDER_DAYS in user_input:
            errors, cleaned = _clean_reminders(user_input)
            if not errors:
                options = {**self._options, **cleaned}
                if CONF_CLEARABLE_NOTIFICATION not in cleaned:
                    options.pop(CONF_CLEARABLE_NOTIFICATION, None)
                return self.async_create_entry(data=options)
        return self.async_show_form(
            step_id="reminders",
            data_schema=_reminder_schema(self.hass, self._options),
            errors=errors,
        )
