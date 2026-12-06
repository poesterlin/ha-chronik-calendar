"""Per-medication runtime state: stock, schedule, reminders."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
import logging
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_NAME
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_change, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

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
    DEFAULT_PILLS_PER_DOSE,
    DEFAULT_REMINDER_DAYS,
    DEFAULT_REMINDER_TIME,
    DEFAULT_STOCK,
    DOMAIN,
    EVENT_REMINDER,
    SEVERITY_CRITICAL_DAYS,
    SEVERITY_WARNING_DAYS,
)
from .model import (
    Stock,
    doses_per_day,
    is_reminder_day,
    parse_reminder_days,
    reminder_dates,
    reorder_date,
)

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
REFRESH_INTERVAL = timedelta(minutes=10)

MESSAGES = {
    "en": {
        "title": "Order {name}",
        "message": (
            "{name}: about {pills} pills left, enough for {days} more days "
            "(until {run_out}). Time to order a refill."
        ),
        "message_out": "{name} has run out. Order a refill now.",
    },
    "de": {
        "title": "{name} bestellen",
        "message": (
            "{name}: noch etwa {pills} Tabletten, das reicht noch {days} Tage "
            "(bis {run_out}). Zeit, Nachschub zu bestellen."
        ),
        "message_out": "{name} ist aufgebraucht. Jetzt Nachschub bestellen.",
    },
}


@dataclass(frozen=True)
class Settings:
    """Settings of one medication, read from the config entry."""

    name: str
    pills_per_day: float
    pills_per_dose: float
    pack_size: float
    reminder_days: list[int]
    reminder_time: time
    notify_services: list[str]
    persistent_notification: bool
    clearable_notification: str | None

    @classmethod
    def from_entry(cls, entry: ConfigEntry) -> Settings:
        """Build settings from entry data and options."""
        opts = {**entry.data, **entry.options}
        per_dose = float(opts.get(CONF_PILLS_PER_DOSE, DEFAULT_PILLS_PER_DOSE))
        doses = doses_per_day(
            opts[CONF_PATTERN], opts.get(CONF_CUSTOM_DOSES), opts.get(CONF_CUSTOM_EVERY_DAYS)
        )
        reminder_time = dt_util.parse_time(
            opts.get(CONF_REMINDER_TIME, DEFAULT_REMINDER_TIME)
        ) or time(9, 0)
        return cls(
            name=opts[CONF_NAME],
            pills_per_day=doses * per_dose,
            pills_per_dose=per_dose,
            pack_size=float(opts.get(CONF_PACK_SIZE, DEFAULT_PACK_SIZE)),
            reminder_days=parse_reminder_days(
                opts.get(CONF_REMINDER_DAYS, DEFAULT_REMINDER_DAYS)
            ),
            reminder_time=reminder_time,
            notify_services=list(opts.get(CONF_NOTIFY_SERVICES, [])),
            persistent_notification=bool(opts.get(CONF_PERSISTENT_NOTIFICATION, True)),
            clearable_notification=opts.get(CONF_CLEARABLE_NOTIFICATION) or None,
        )


class PillTracker:
    """Tracks the stock of one medication and sends reminders."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the tracker."""
        self.hass = hass
        self.entry = entry
        self.settings = Settings.from_entry(entry)
        self.stock = Stock(
            float(entry.data.get(CONF_INITIAL_STOCK, DEFAULT_STOCK)), dt_util.utcnow()
        )
        self.ordered_at: datetime | None = None
        self.last_reminder: date | None = None
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self._listeners: list[Callable[[], None]] = []
        # Last state pushed to the linked clearable notification.
        self._clearable_pushed: tuple[bool, str, int] | None = None
        self._unsubs: list[CALLBACK_TYPE] = []

    @property
    def notification_id(self) -> str:
        """Id of the persistent notification for this medication."""
        return f"{DOMAIN}_{self.entry.entry_id}"

    # --- lifecycle -------------------------------------------------------

    async def async_setup(self) -> None:
        """Load stored state and start the timers."""
        data = await self._store.async_load()
        if data is None:
            # First start: the initial stock from the config flow counts from
            # the moment the entry was created.
            self.stock = Stock(self.stock.pills, self.entry.created_at)
            await self._async_save()
        else:
            self.stock = Stock(float(data["pills"]), dt_util.parse_datetime(data["anchor"]))
            self.ordered_at = _parse_dt(data.get("ordered_at"))
            last = data.get("last_reminder")
            self.last_reminder = date.fromisoformat(last) if last else None

        rt = self.settings.reminder_time
        self._unsubs.append(
            async_track_time_change(
                self.hass, self._async_reminder_tick, hour=rt.hour, minute=rt.minute, second=rt.second
            )
        )
        self._unsubs.append(
            async_track_time_interval(self.hass, self._refresh_tick, REFRESH_INTERVAL)
        )
        # Local midnight: dates and the reorder flag change.
        self._unsubs.append(
            async_track_time_change(self.hass, self._refresh_tick, hour=0, minute=0, second=1)
        )

    @callback
    def async_shutdown(self) -> None:
        """Stop the timers."""
        while self._unsubs:
            self._unsubs.pop()()

    async def async_remove(self) -> None:
        """Delete stored state and the notification."""
        await self._store.async_remove()
        persistent_notification.async_dismiss(self.hass, self.notification_id)

    # --- listeners ---------------------------------------------------------

    @callback
    def async_add_listener(self, update: Callable[[], None]) -> CALLBACK_TYPE:
        """Register an entity update callback."""
        self._listeners.append(update)

        @callback
        def remove() -> None:
            self._listeners.remove(update)

        return remove

    @callback
    def _notify_listeners(self) -> None:
        for update in list(self._listeners):
            update()

    @callback
    def _refresh_tick(self, _now: datetime) -> None:
        self._notify_listeners()
        self.hass.async_create_task(self.async_sync_clearable())

    # --- derived values ----------------------------------------------------

    def remaining(self, now: datetime | None = None) -> float:
        """Pills on hand right now (estimated)."""
        return self.stock.remaining(self.settings.pills_per_day, now or dt_util.utcnow())

    @property
    def run_out_at(self) -> datetime:
        """When the stock runs out."""
        return self.stock.run_out_at(self.settings.pills_per_day)

    @property
    def run_out_date(self) -> date:
        """Local date on which the stock runs out."""
        return dt_util.as_local(self.run_out_at).date()

    @property
    def reorder_date(self) -> date:
        """Local date of the first reminder."""
        return reorder_date(self.run_out_date, self.settings.reminder_days)

    def days_left(self, now: datetime | None = None) -> int:
        """Calendar days from today until the run-out date (matches reminder days)."""
        today = dt_util.as_local(now or dt_util.utcnow()).date()
        return max(0, (self.run_out_date - today).days)

    @property
    def capacity_days(self) -> float:
        """How many days the stock lasted at the last refill or correction."""
        return self.stock.pills / self.settings.pills_per_day

    def reminder_dates(self) -> list[tuple[date, int]]:
        """Reminder dates for the current stock."""
        return reminder_dates(self.run_out_date, self.settings.reminder_days)

    @property
    def is_ordered(self) -> bool:
        """Whether a refill has been ordered but not yet added."""
        return self.ordered_at is not None

    def reorder_needed(self, today: date | None = None) -> bool:
        """True from the reorder date on, until a refill is ordered or added."""
        today = today or dt_util.now().date()
        return not self.is_ordered and today >= self.reorder_date

    # --- actions -----------------------------------------------------------

    async def async_add_pills(self, pills: float) -> None:
        """Add a refill to the current stock and stop reminders."""
        now = dt_util.utcnow()
        self.stock = Stock(self.remaining(now) + pills, now)
        self.ordered_at = None
        self.last_reminder = None
        persistent_notification.async_dismiss(self.hass, self.notification_id)
        await self._async_commit()

    async def async_set_stock(self, pills: float) -> None:
        """Correct the number of pills on hand (e.g. after counting)."""
        self.stock = Stock(float(pills), dt_util.utcnow())
        self.last_reminder = None
        if not self.reorder_needed():
            persistent_notification.async_dismiss(self.hass, self.notification_id)
        await self._async_commit()

    async def async_set_ordered(self, ordered: bool) -> None:
        """Mark a refill as ordered (stops reminders) or not."""
        self.ordered_at = dt_util.utcnow() if ordered else None
        if ordered:
            persistent_notification.async_dismiss(self.hass, self.notification_id)
        await self._async_commit()

    async def _async_commit(self) -> None:
        await self._async_save()
        self._notify_listeners()
        await self.async_sync_clearable()

    async def _async_save(self) -> None:
        await self._store.async_save(
            {
                "pills": self.stock.pills,
                "anchor": self.stock.anchor.isoformat(),
                "ordered_at": self.ordered_at.isoformat() if self.ordered_at else None,
                "last_reminder": self.last_reminder.isoformat() if self.last_reminder else None,
            }
        )

    # --- reminders ---------------------------------------------------------

    async def _async_reminder_tick(self, now: datetime) -> None:
        await self.async_check_reminder(now)
        await self.async_sync_clearable()

    async def async_check_reminder(self, now: datetime | None = None) -> bool:
        """Send a reminder if one is due today. Returns True if sent."""
        now = now or dt_util.now()
        today = dt_util.as_local(now).date()
        if self.is_ordered or self.last_reminder == today:
            return False
        if not is_reminder_day(
            today,
            self.run_out_date,
            self.settings.reminder_days,
            reminded_this_cycle=self.last_reminder is not None,
        ):
            return False
        await self.async_send_reminder(now)
        self.last_reminder = today
        await self._async_save()
        return True

    def _texts(self, now: datetime) -> tuple[str, str, int, int]:
        """Title, message, days left and pills left for a reminder."""
        s = self.settings
        days = self.days_left(now)
        pills = round(self.remaining(now))
        texts = MESSAGES.get(self.hass.config.language.split("-")[0], MESSAGES["en"])
        title = texts["title"].format(name=s.name)
        message = (
            texts["message"] if pills > 0 else texts["message_out"]
        ).format(name=s.name, pills=pills, days=days, run_out=self.run_out_date.isoformat())
        return title, message, days, pills

    async def async_sync_clearable(self) -> None:
        """Mirror "reorder needed" to the linked Clearable Notifications entity.

        Active from the reorder date until ordered or refilled; severity rises
        as the run-out date gets closer. Only pushes when something changed.
        """
        target = self.settings.clearable_notification
        if not target or not self.hass.services.has_service(CLEARABLE_DOMAIN, "set_active"):
            return
        now = dt_util.utcnow()
        active = self.reorder_needed()
        title, message, days, _ = self._texts(now)
        severity = (
            "critical"
            if days <= SEVERITY_CRITICAL_DAYS
            else "warning"
            if days <= SEVERITY_WARNING_DAYS
            else "info"
        )
        pushed = (active, severity, days) if active else (False, "", 0)
        if pushed == self._clearable_pushed:
            return
        data: dict[str, Any] = {"entity_id": target, "active": active}
        if active:
            data.update(title=title, message=message, severity=severity)
        try:
            await self.hass.services.async_call(
                CLEARABLE_DOMAIN, "set_active", data, blocking=True
            )
        except Exception:  # noqa: BLE001 - retried on the next refresh
            _LOGGER.warning("Updating clearable notification %s failed", target, exc_info=True)
            return
        self._clearable_pushed = pushed

    async def async_send_reminder(self, now: datetime | None = None) -> None:
        """Send the reminder through all configured channels."""
        now = now or dt_util.utcnow()
        s = self.settings
        title, message, days, pills = self._texts(now)

        self.hass.bus.async_fire(
            EVENT_REMINDER,
            {
                "config_entry_id": self.entry.entry_id,
                "name": s.name,
                "pills_left": pills,
                "days_left": days,
                "run_out_date": self.run_out_date.isoformat(),
                "title": title,
                "message": message,
            },
        )
        if s.persistent_notification:
            persistent_notification.async_create(
                self.hass, message, title=title, notification_id=self.notification_id
            )
        for target in s.notify_services:
            service = target.removeprefix("notify.")
            if not self.hass.services.has_service("notify", service):
                _LOGGER.warning("Notify service notify.%s not found", service)
                continue
            try:
                await self.hass.services.async_call(
                    "notify", service, {"title": title, "message": message}, blocking=True
                )
            except Exception:  # noqa: BLE001 - one broken target must not stop the others
                _LOGGER.exception("Sending reminder via notify.%s failed", service)


def _parse_dt(value: str | None) -> datetime | None:
    return dt_util.parse_datetime(value) if value else None
