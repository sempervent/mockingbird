# Presentation architecture

The display is a shared household instrument. It is useful when nobody is
speaking. A permanent chat transcript does not dominate the screen.

## Views

`HOME`, `WEATHER`, `CALENDAR`, `TASKS`, `CHORES`, `SHOPPING`, `REMINDERS`,
`INBOX`, `NOTIFICATIONS`, `MEDIA`, `GAMEHENDGE`, `KNOWLEDGE`, `SETTINGS`,
`DIAGNOSTICS`.

Every view is reachable by:

- deterministic voice or text capability
- local browser navigation
- the authenticated companion interface

`Show tomorrow's calendar` selects the calendar view and tomorrow's date. The
spoken answer is secondary to the display change.

## Home screen

The ambient home screen shows:

- identity, date, time, wake-detector state, mute, quiet mode, and services
- weather
- agenda
- outstanding chores and reminders
- shopping summary
- notifications
- media
- Gamehendge availability
- a compact voice strip for listening, transcription, reasoning, and speaking

The default household profile hides private email content and replaces personal
calendar titles with a busy summary.

## Profiles

| Profile | Purpose |
| --- | --- |
| `household` | shared display, household privacy |
| `personal` | includes inbox when an operator session is authenticated |
| `infrastructure` | Gamehendge and notifications |
| `evening` | weather, agenda, reminders, media |

Profiles control visible widgets and privacy policy. Widget order and hidden
widgets are configurable through `/api/v1/dashboard/config`.

## Controller behavior

The presentation controller supports view switching, back and home navigation,
temporary overlays, a return-to-home timeout, persistent user-selected views,
day and night appearance, reduced motion, text scaling, and screen dimming.

A non-persistent view returns home after the configured timeout.

## Widgets

Each widget declares identifier, title, data source, refresh policy, sizes,
privacy classification, and interaction capabilities. Rendered widgets report
loading, empty, stale, error, live, cached, simulated, and unavailable states.

The UI never silently substitutes demonstration data when a production
integration fails.
