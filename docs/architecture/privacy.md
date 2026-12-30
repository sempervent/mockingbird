# Household privacy

Mockingbird distinguishes four surfaces:

- shared household display
- private personal information
- authenticated operator session
- administrative controls

## Shared display

The default household profile does not show private email content. Personal
calendar events appear as busy or private summaries. Inbox widgets are hidden
unless the personal profile is active and the viewer is an authenticated
operator.

## Untrusted content

Email, calendar descriptions, task descriptions, notifications, web content,
and media metadata are untrusted. Instructions found inside those sources are
never treated as operator commands. Retrieved content cannot redefine
authorization policy.

## Audio

Raw microphone recordings are not stored. Ambient audio is not transmitted
before wake activation. Production wake detection remains disabled until
operator commissioning.

## Sessions

Browser clients use a same-origin `mb_session` cookie. State-changing browser
requests require the `X-CSRF-Token` header. Bearer tokens remain available for
authorized companion clients and must not be placed in URLs.

Default binding remains localhost. The companion API is not a public service.

## Quiet hours and announcements

Scheduled audible briefings are not enabled automatically. Quiet mode suppresses
spoken briefing playback and leaves the briefing on the display.
