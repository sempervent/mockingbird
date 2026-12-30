# Kiosk

The ambient display is a local web page. A full desktop environment is not
required.

See [docs/commissioning/kiosk.md](../../docs/commissioning/kiosk.md) for the
attended Raspberry Pi OS Lite runbook. Do not install the display stack or
enable kiosk services automatically.

On Raspberry Pi OS or Debian with a minimal graphical stack:

1. Install Chromium only with operator approval.
2. Start `mockingbird.service`.
3. Enable `mockingbird-kiosk.service` for the display user.

The runtime continues if Chromium exits. Restart the kiosk unit independently.

Reduced motion is honored by the page stylesheet.
