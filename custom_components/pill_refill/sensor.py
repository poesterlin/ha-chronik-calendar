"""Sensors: days left, run-out date, reorder date, daily usage."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PillRefillConfigEntry
from .entity import PillRefillEntity
from .tracker import PillTracker


@dataclass(frozen=True, kw_only=True)
class PillSensorDescription(SensorEntityDescription):
    """Describes a pill sensor."""

    value_fn: Callable[[PillTracker], float | int | date | None]


SENSORS: tuple[PillSensorDescription, ...] = (
    PillSensorDescription(
        key="days_left",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.DAYS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda t: t.days_left(),
    ),
    PillSensorDescription(
        key="run_out_date",
        device_class=SensorDeviceClass.DATE,
        value_fn=lambda t: t.run_out_date,
    ),
    PillSensorDescription(
        key="reorder_date",
        device_class=SensorDeviceClass.DATE,
        value_fn=lambda t: t.reorder_date,
    ),
    PillSensorDescription(
        key="daily_usage",
        native_unit_of_measurement="pills/d",
        suggested_display_precision=2,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda t: round(t.settings.pills_per_day, 4),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PillRefillConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    async_add_entities(PillSensor(entry.runtime_data, d) for d in SENSORS)


class PillSensor(PillRefillEntity, SensorEntity):
    """A value derived from the medication's stock."""

    entity_description: PillSensorDescription

    def __init__(self, tracker: PillTracker, description: PillSensorDescription) -> None:
        """Initialize the sensor."""
        super().__init__(tracker, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | int | date | None:
        """Return the current value."""
        return self.entity_description.value_fn(self.tracker)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Expose the reminder plan on the days-left sensor."""
        if self.entity_description.key != "days_left":
            return None
        return {
            "reminder_dates": [d.isoformat() for d, _ in self.tracker.reminder_dates()],
            "config_entry_id": self.tracker.entry.entry_id,
        }
