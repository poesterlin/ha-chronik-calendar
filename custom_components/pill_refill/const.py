"""Constants for Pill Refill Reminder."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "pill_refill"

CONF_PATTERN: Final = "pattern"
CONF_PILLS_PER_DOSE: Final = "pills_per_dose"
CONF_CUSTOM_DOSES: Final = "custom_doses"
CONF_CUSTOM_EVERY_DAYS: Final = "custom_every_days"
CONF_INITIAL_STOCK: Final = "initial_stock"
CONF_PACK_SIZE: Final = "pack_size"
CONF_REMINDER_DAYS: Final = "reminder_days"
CONF_REMINDER_TIME: Final = "reminder_time"
CONF_NOTIFY_SERVICES: Final = "notify_services"
CONF_PERSISTENT_NOTIFICATION: Final = "persistent_notification"
CONF_CLEARABLE_NOTIFICATION: Final = "clearable_notification"

PATTERN_CUSTOM: Final = "custom"

# Doses per day for each built-in intake pattern.
PATTERNS: Final[dict[str, float]] = {
    "once_daily": 1.0,
    "twice_daily": 2.0,
    "three_times_daily": 3.0,
    "four_times_daily": 4.0,
    "every_other_day": 1 / 2,
    "every_third_day": 1 / 3,
    "twice_weekly": 2 / 7,
    "weekly": 1 / 7,
}
PATTERN_OPTIONS: Final = [*PATTERNS, PATTERN_CUSTOM]

DEFAULT_PATTERN: Final = "once_daily"
DEFAULT_PILLS_PER_DOSE: Final = 1.0
DEFAULT_STOCK: Final = 100
DEFAULT_PACK_SIZE: Final = 100
DEFAULT_REMINDER_DAYS: Final = ["14", "7", "3", "1"]
REMINDER_DAY_CHOICES: Final = ["30", "21", "14", "10", "7", "5", "3", "2", "1", "0"]
DEFAULT_REMINDER_TIME: Final = "09:00:00"

MAX_REMINDER_DAYS: Final = 120

EVENT_REMINDER: Final = f"{DOMAIN}_reminder"

SERVICE_ADD_PILLS: Final = "add_pills"
SERVICE_SET_STOCK: Final = "set_stock"
ATTR_CONFIG_ENTRY_ID: Final = "config_entry_id"
ATTR_PILLS: Final = "pills"

CLEARABLE_DOMAIN: Final = "clearable_notifications"
# Severity of the linked clearable notification by days left.
SEVERITY_WARNING_DAYS: Final = 7
SEVERITY_CRITICAL_DAYS: Final = 3

CARD_FILENAME: Final = "pill-refill-card.js"
CARD_URL_BASE: Final = f"/{DOMAIN}"
