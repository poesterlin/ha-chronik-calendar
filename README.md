<img src="assets/icon.svg" width="64" height="64" alt="">

# Pill Refill Reminder

A Home Assistant integration that tracks how many pills of a daily medication you
have left and reminds you to order a refill before they run out.

Enter "100 pills, twice a day" and it works out that they last 50 days, puts the
reorder date and the run-out date in a calendar, and reminds you on your phone
14, 7, 3 and 1 days before (configurable). When the new pack arrives, tap
**Received** on the card (or call `pill_refill.add_pills` with 100) and the
cycle starts over.

![The Pill Refill card in light and dark themes](assets/card.png)

## Features

- One entry per medication, added from **Settings → Devices & services**.
- Intake patterns: once, twice, three or four times a day, every other day,
  every third day, twice a week, once a week, or custom (N doses every M days).
  Pills per dose can be fractional (0.5 for half a tablet).
- Reminders on configurable days before running out (default `14, 7, 3, 1`),
  then every day inside the last one, at a time you choose.
- Channels: a Home Assistant notification, any `notify.*` action (e.g. the
  companion app), and a `pill_refill_reminder` event for your own automations.
- **Refill ordered** switch silences reminders until the pills are added.
- Calendar with the reorder reminders and the run-out date.
- Dashboard card, bundled and loaded automatically (see below).
- Optional link to [Clearable Notifications](https://github.com/poesterlin/ha-clearable-notifications).
- English and German translations.

## Setup

**Settings → Devices & services → Add integration → Pill Refill Reminder.**

1. *Medication:* name, how often you take it, pills per dose, pills on hand now
   and pills per pack.
2. *Reminders:* which days before running out to remind you (pick from the list
   or type your own number), the time, phones to notify, and optionally a
   Clearable Notifications entity.

Change both later with **Configure** on the medication's entry. The pill count
itself is changed on the card or the device page, not in the settings.

## Dashboard card

The integration serves its own card, so there is nothing to install. Add it via
**Edit dashboard → Add card → Pill Refill**, or in YAML:

```yaml
type: custom:pill-refill-card
title: Medication        # optional
show: all                # optional: all (default), due (yellow/red only), or due_or_ordered (hide green)
entities:                # optional; leave out to show every medication
  - number.mesalazin_pills_on_hand
```

Setting `show: due` (or picking **Only when time to order (yellow / red)** in the
card editor) shows only medications that need to be ordered and hides the whole
card when nothing is due. `show: due_or_ordered` also keeps ordered refills
visible until you mark them received.

Every medication gets one row, most urgent first:

- a ring with the days left, filled by how much of the last refill is left,
  green → amber (time to order) → red (3 days or less);
- pills on hand and the run-out date;
- the status: when to order, *Time to order*, *Order now*, or *Ordered 2 days ago*;
- one main button: **Mark ordered** when it is time, then **Received**, which
  asks how many pills arrived (prefilled with the pack size). An undo button
  clears an accidental "ordered". When nothing is due, a small button lets you
  log an early refill.

Tapping a row opens the details.

## Clearable Notifications

If [Clearable Notifications](https://github.com/poesterlin/ha-clearable-notifications)
is set up, the reminder step offers **Show as a clearable notification**.
Create a notification there first (e.g. "Mesalazin refill"), then pick its
binary sensor. Pill Refill then drives it with `clearable_notifications.set_active`:

| Situation | Notification |
|---|---|
| Before the reorder date | clear |
| Reorder date until 8 days left | active, `info` |
| 7 to 4 days left | active, `warning` |
| 3 days left or less, or run out | active, `critical` |
| Refill ordered or pills added | clear |

The title and message are filled in (e.g. "Order Mesalazin" / "about 12 pills
left, enough for 12 more days"). Escalating severity makes an acknowledged
notification unread again; acknowledging it on its own does not count as
ordering. Set the notification's auto-clear to empty or 0 so it stays until you
order. You may want to turn off the Home Assistant notification drawer option
in Pill Refill so you are not told twice.

## Entities (per medication)

| Entity | What it shows |
|---|---|
| `number.<name>_pills_on_hand` | Estimated pills left. Set it to correct the count after counting. Attributes `pack_size`, `pills_per_day`, `capacity_days`, `config_entry_id`. |
| `sensor.<name>_days_left` | Days until the run-out date. Attribute `reminder_dates`. |
| `sensor.<name>_runs_out` | Date the last pill is used. |
| `sensor.<name>_reorder_date` | Date of the first reminder. |
| `sensor.<name>_daily_usage` | Pills per day (diagnostic). |
| `binary_sensor.<name>_reorder_needed` | On from the reorder date until you order or refill. |
| `switch.<name>_refill_ordered` | Turn on once ordered; turns off when pills are added. |
| `button.<name>_received_pack_<n>_pills` | Adds one pack (pack size from the settings). |
| `calendar.<name>_refills` | Reminder and run-out events. |

Stock is estimated by spreading the daily usage evenly over the day, so the count
drops a little every few minutes rather than at each dose. Correct it any time
with the number entity or `pill_refill.set_stock`.

## Actions

```yaml
action: pill_refill.add_pills      # a refill arrived
data:
  config_entry_id: <pick the medication in the UI>
  pills: 100

action: pill_refill.set_stock      # after counting
data:
  config_entry_id: <...>
  pills: 37
```

## Event

`pill_refill_reminder` fires with each reminder:

```yaml
config_entry_id: ...
name: Mesalazin
pills_left: 14
days_left: 14
run_out_date: "2027-03-16"
title: Order Mesalazin
message: "Mesalazin: about 14 pills left, enough for 14 more days ..."
```

Example: send it to a phone with a custom sound only on weekdays.

```yaml
triggers:
  - trigger: event
    event_type: pill_refill_reminder
conditions:
  - condition: time
    weekday: [mon, tue, wed, thu, fri]
actions:
  - action: notify.mobile_app_phone
    data:
      title: "{{ trigger.event.data.title }}"
      message: "{{ trigger.event.data.message }}"
```

## Installation

### HACS

Add this repository as a custom repository (category *Integration*), install
**Pill Refill Reminder**, restart Home Assistant, then add the integration.

### Manual

Copy `custom_components/pill_refill` into `<config>/custom_components/` and
restart Home Assistant.

## Development

```sh
pip install -r requirements_test.txt
pytest
```

Tests need Python 3.14 (`pytest-homeassistant-custom-component` pins the Home
Assistant version to the Python version).
