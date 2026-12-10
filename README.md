# Horizon Board

A single-file wall display for an old iPad: sky, weather and countdowns for three places, a garden panel, SpaceX launches, and four radio buttons. See `horizon-board-ipad-agent.md` for the full agent instructions.

## Device

- iPad model: **not yet recorded** (Settings, General, About)
- iOS version: **not yet recorded**. The code targets Safari on iOS 12 or later; tell the agent if it is older.

## Setup on the iPad (plain Safari tab)

1. One time, in the GitHub repo: Settings, Pages, Source: "GitHub Actions". Then merge this work to `main`. Every push to `main` and every hour the site is rebuilt and deployed.
2. On the iPad, open `https://patwater.github.io/local-horizons/` in Safari and leave that tab open. No home-screen install is needed (the home-screen option still works).
3. Keep the iPad on power and set Auto-Lock to Never (Settings, Display & Brightness).
4. The second sky card defaults to Park City. Tap its city name to search for another city; the choice is remembered in that browser.
5. The page reloads itself around 3:30 a.m. and refreshes whenever Safari wakes the tab.

## Changing things

- Radio stations: `config/radio.json` (the same defaults are built into `index.html`).
- Water supply panel: the deploy job downloads Met's one-page Water Supply Conditions Report PDF each hour, parses it with `pdftotext`, and publishes the numbers in `status.json`. If a download fails, the last good numbers are kept and the panel dims after 36 hours. `config/water_seed.json` holds the December 8, 2026 snapshot as a first-deploy fallback.
- Demo mode: `?demo=1&now=2026-12-09T20:00:00Z` shows sample data for every panel.

- The big panel cycles every 42 seconds through water supply, electricity (CAISO), natural gas (EIA weekly storage), liquid fuels (EIA California pump prices), the California economy (Department of Finance chronology of significant economic events) and markets (California Water Index NQH2O plus comparators from Nasdaq) local news (RSS headlines for La Crescenta, Pasadena and Los Angeles) and upcoming events (CVWD, FMWD and Met board meetings with summarized agendas; Civitas is members-only, so add its events by hand to `config/events.json`). Tap it to jump to the next face.

## Checks

```
npm install
node scripts/check_compat.mjs
node tests/screenshot.mjs
```
