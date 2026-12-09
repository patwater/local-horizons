# Horizon Board

A single-file wall display for an old iPad: sky, weather and countdowns for three places, a garden panel, SpaceX launches, and four radio buttons. See `horizon-board-ipad-agent.md` for the full agent instructions.

## Device

- iPad model: **not yet recorded** (Settings, General, About)
- iOS version: **not yet recorded**. The code targets Safari on iOS 12 or later; tell the agent if it is older.

## Setup on the iPad

1. In the repo settings, set Pages source to "GitHub Actions". Pushing to `main` deploys the site, and it redeploys hourly.
2. Open the Pages URL in Safari, tap Share, then Add to Home Screen, and launch from that icon.
3. Keep the iPad on power, set Auto-Lock to Never (Settings, Display & Brightness), and optionally use Guided Access to pin the board.
4. Places and the unit toggle are stored per app, so a home-screen app starts from the defaults (La Crescenta, Reykjavik, Sydney).

## Changing things

- Radio stations: `config/radio.json` (the same defaults are built into `index.html`).
- State Water Project allocation: edit `config/manual.json` with the value and the date announced.
- Demo mode: `?demo=1&now=2026-12-09T20:00:00Z` shows sample data for every panel.

## Checks

```
npm install
node scripts/check_compat.mjs
node tests/screenshot.mjs
```
