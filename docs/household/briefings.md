# Briefings

Briefings are composed from structured household data. The language model may
summarize retrieved information later, but it must not invent missing facts.

## Morning briefing

- current weather
- weather alerts
- daily agenda
- outstanding chores
- important reminders
- unread household notifications
- optional infrastructure alerts when available

## Evening briefing

- remaining chores
- tomorrow's agenda
- upcoming reminders
- outstanding shopping items

## Capabilities

- `briefing.morning`
- `briefing.evening`
- `briefing.show`
- `briefing.read`

If weather is unavailable, the briefing says so. It does not invent a
temperature.

Scheduled audible announcements are not enabled automatically. Quiet mode
keeps a requested briefing on the display and suppresses spoken playback.
