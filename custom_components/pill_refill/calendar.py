"""Calendar: reminder and run-out dates as all-day events."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import PillRefillConfigEntry
from .entity import PillRefillEntity

TEXTS = {
    "en": {
        "order": "Order {name}",
        "reminder": "{name}: {days} days left",
        "reminder_one": "{name}: 1 day left",
        "out": "{name} runs out",
        "order_desc": "{days} days of {name} left. Order a refill now.",
        "reminder_desc": "{days} days of {name} left. Has the refill been ordered?",
        "out_desc": "The last {name} pills are used up today.",
    },
    "de": {
        "order": "{name} bestellen",
        "reminder": "{name}: noch {days} Tage",
        "reminder_one": "{name}: noch 1 Tag",
        "out": "{name} geht aus",
        "order_desc": "Noch {days} Tage {name}. Jetzt Nachschub bestellen.",
        "reminder_desc": "Noch {days} Tage {name}. Ist der Nachschub bestellt?",
        "out_desc": "Heute werden die letzten {name}-Tabletten aufgebraucht.",
    },
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PillRefillConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the calendar."""
    async_add_entities([RefillCalendar(entry.runtime_data, "calendar")])


class RefillCalendar(PillRefillEntity, CalendarEntity):
    """Upcoming reorder reminders and the run-out date."""

    def _events(self) -> list[CalendarEvent]:
        t = self.tracker
        name = t.settings.name
        texts = TEXTS.get(self.hass.config.language.split("-")[0], TEXTS["en"])
        events: list[CalendarEvent] = []
        if not t.is_ordered:
            for i, (day, days_left) in enumerate(t.reminder_dates()):
                kind = "order" if i == 0 else "reminder"
                summary_key = "reminder_one" if kind == "reminder" and days_left == 1 else kind
                events.append(
                    _all_day(
                        day,
                        texts[summary_key].format(name=name, days=days_left),
                        texts[f"{kind}_desc"].format(name=name, days=days_left),
                        f"{t.entry.entry_id}-{day.isoformat()}-remind",
                    )
                )
        out = t.run_out_date
        events.append(
            _all_day(
                out,
                texts["out"].format(name=name),
                texts["out_desc"].format(name=name),
                f"{t.entry.entry_id}-{out.isoformat()}-out",
            )
        )
        return sorted(events, key=lambda e: e.start)

    @property
    def event(self) -> CalendarEvent | None:
        """The current or next event."""
        today = dt_util.now().date()
        return next((e for e in self._events() if e.end > today), None)

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Events overlapping the requested range."""
        return [
            e
            for e in self._events()
            if e.start_datetime_local < end_date and e.end_datetime_local > start_date
        ]


def _all_day(day: date, summary: str, description: str, uid: str) -> CalendarEvent:
    return CalendarEvent(
        start=day,
        end=day + timedelta(days=1),
        summary=summary,
        description=description,
        uid=uid,
    )
