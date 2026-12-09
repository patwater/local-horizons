# Horizon Board: instructions for coding agents

## What this project is

Horizon Board is a single-file microsite that Patrick keeps open on an old iPad as an always-on wall display. It shows the weather and the state of the sky in three places: his home in La Crescenta, California, and two other cities he can change. It also shows a garden panel for his home and a panel with upcoming SpaceX launches. The goal is a visceral sense of place and time, so the sky colors, the sunrise and sunset countdowns, and the daylight arcs matter more than raw weather numbers.

The real goal of this repository is a board that runs on that iPad unattended for weeks at a time. A change is finished only when the deployed page still loads, fits on the screen, and keeps refreshing on that device. When two instructions in this file seem to pull against each other, follow the one that keeps the board running.

The app itself is one hand-written file, `index.html`, with inline CSS and JavaScript. It has no build step, no framework, and no dependencies except Google Fonts. Around it sit a few optional JSON config files, a manifest and icon for the home screen, and a small scheduled data pipeline that runs on GitHub Actions. Keep the page a single file unless Patrick asks otherwise.

## Step zero: know the device

Before starting a milestone, check that the README records the iPad's model and iOS version (Settings, General, About). If it does not, ask Patrick and record his answer. The compatibility rules in this file assume Safari on iOS 12 or later. If the iPad runs something older, stop and tell Patrick before writing code, because older versions change the rules a great deal. Safari before iOS 10.3 lacks CSS grid and `fetch`, Safari on iOS 9 lacks arrow functions and most other ES2015 syntax, and very old iOS versions may fail to open sites that use modern TLS certificates at all.

## How the board reaches the iPad

The iPad loads the board from GitHub Pages, never from a local file. The workflow described under "Data pipeline" deploys the site on every push to `main` and every hour. GitHub serves a project site from a subpath such as `https://patwater.github.io/horizon-board/`, so every URL the page uses for its own files must be relative (`status.json`, `config/radio.json`) and never root-relative (`/status.json`).

On the iPad, Patrick opens the URL in Safari, taps Share and then Add to Home Screen, and launches the board from that icon so it runs full screen without Safari's toolbars. For this to work, `index.html` needs a viewport meta tag, `<meta name="apple-mobile-web-app-capable" content="yes">`, a status bar style of `black-translucent`, a link to a 180 by 180 pixel `apple-touch-icon`, and a link to `manifest.webmanifest` with `"display": "standalone"` and `"start_url": "./"`. The page cannot keep the screen awake on old iOS, so the README must tell Patrick to keep the iPad on power, set Auto-Lock to Never, and optionally use Guided Access to pin the board on screen.

Home-screen mode has two side effects that matter. A home-screen web app keeps its own storage, separate from Safari's, so places chosen in Safari do not carry over, and the defaults must be good enough that an empty localStorage does no harm. Links opened from a home-screen web app also leave the app, which affects the radio buttons described below.

## Repository layout

```
index.html                   the whole app
manifest.webmanifest         home-screen metadata
icons/apple-touch-icon.png   180 x 180 home-screen icon
config/radio.json            radio stations (defaults are also built into the page)
config/meetings.json         board meeting rules
config/manual.json           hand-edited values, each with the date it was set
config/normals.json          season rain normals for home
scripts/build_status.py      pipeline that writes status.json during deploy
scripts/make_normals.py      one-time script that builds config/normals.json
scripts/check_compat.mjs     syntax and API check for old Safari
tests/screenshot.mjs         Playwright screenshots and console check
.github/workflows/board.yml  deploy and data pipeline
README.md                    device setup, iOS version, how to change things
```

The file `status.json` is generated during each deploy and is listed in `.gitignore`. Every JSON file is optional at runtime. The page must render a complete board, including working radio buttons, when every one of them is missing or malformed.

## Running and testing

Serve the folder locally instead of opening the file directly, because browsers block `fetch` of local JSON files from a `file://` page. Run `python3 -m http.server 8000` in the repository root and open `http://localhost:8000/`. Add `?demo=1` to run with built-in sample data and no network calls except fonts. The sample data is deterministic and includes a frost night, rain, snow in Reykjavik, a Vandenberg launch, an active fire banner, and a sample `status.json`, so every panel can be developed offline. Demo mode should also accept `&now=` followed by an ISO time, so that screenshots of the sky are reproducible. Add that parameter if it does not exist yet.

A change passes when all of the following hold.

1. `node scripts/check_compat.mjs` passes. The script extracts the inline script, parses it with acorn at `ecmaVersion: 2018` so that optional chaining and nullish coalescing fail to parse, and scans the script and stylesheet for the forbidden APIs and properties listed under "Compatibility and performance rules".
2. `node tests/screenshot.mjs` passes. It loads the demo page in both Playwright Chromium and Playwright WebKit at 1024 by 768 (the home-screen view), at 1024 by 690 (roughly Safari with its toolbars showing), and at 768 by 1024 (portrait). It saves each screenshot and fails on any console error other than a blocked font request. WebKit is closer to the iPad than Chromium, though neither one is an old Safari, so the test runs both.
3. You have looked at the screenshots yourself. Nothing overlaps or clips, the sky cards fit on one landscape screen at both landscape heights, and the text reads at a glance.
4. When a change touches layout, home-screen behavior, or links, the pull request says so and asks Patrick to check it on the iPad, because the real device is the only true test.

## Keeping it running unattended

All refresh intervals and staleness limits live in one table of constants near the top of the script. Start with these values.

| Data | Source | Refresh | Dim after |
|---|---|---|---|
| Sky, countdowns, daylight arcs | computed locally | every minute | never |
| Weather and garden | Open-Meteo forecast | 15 minutes | 2 hours |
| Fire alerts and air quality | NWS alerts, Open-Meteo air quality | 10 minutes | 1 hour |
| Launches | Launch Library 2 | 30 minutes | 12 hours |
| Pipeline data | `status.json` | 10 minutes | 36 hours |
| Manual values | `config/manual.json`, merged into `status.json` | with `status.json` | never, but the date is always shown |

The page follows these rules so that it survives weeks without anyone touching it.

- Every network call goes through the single `getJson` function. It applies a 20-second timeout built with `setTimeout`, because `AbortController` is missing on early iOS 12. A failed call leaves the last good data on screen and retries on the next cycle, and nothing a fetch does can throw past `getJson`.
- A panel whose data is older than its limit dims and states the age of its data. It never shows a stale number as if it were current. For the fire banner, missing or stale data shows a small muted note in the header, and it must never read as an all clear.
- When the page becomes visible again after the iPad sleeps or the app is relaunched, it immediately refreshes everything that is due. Listen for both `visibilitychange` and `pageshow`, because timers do not run while iOS has the page suspended.
- Once a day, at about 3:30 in the morning local time, the page reloads itself so that memory leaks clear and new deploys reach the iPad. It reloads only after a cache-busted fetch of `index.html` succeeds, because a reload while offline leaves a home-screen app on a blank error page that nobody notices until they walk over.
- The layout is sized from `window.innerHeight`, written to a CSS variable on load and on resize. On iOS Safari, `100vh` includes the area under the toolbars, and the newer `dvh` units do not exist on old iOS.

## Data sources the browser fetches directly

These sources need no key and are called from the page through `getJson`.

- Weather and garden data come from Open-Meteo (`api.open-meteo.com/v1/forecast`). One request per place asks for current conditions, hourly soil temperature, and 14 days of daily values (7 past, 7 ahead) in Fahrenheit, mph, and inches. The app converts to Celsius and km/h on the client, so the unit toggle never needs a refetch. The home coordinate is a town-level point rounded to two decimal places, because the page is public.
- City search comes from the Open-Meteo geocoding API (`geocoding-api.open-meteo.com/v1/search`). Its results include the IANA timezone, which the app needs for local clocks.
- Launches come from Launch Library 2 (`ll.thespacedevs.com/2.2.0/launch/upcoming/`, filtered with `lsp__name=SpaceX`). The free tier allows about 15 requests per hour, so the app refreshes every 30 minutes and caches the last good response in localStorage. This endpoint has never been tested against the live service. Verify it first, check whether 2.2.0 is still the current API version, and fix the field names if the response shape differs.
- Fire alerts come from the National Weather Service (`api.weather.gov/alerts/active?point=LAT,LON`), and air quality comes from the Open-Meteo air quality API (`air-quality-api.open-meteo.com`). Try both directly from the browser first. If the NWS refuses browser requests, move that call into the pipeline.
- Season rain comes from the Open-Meteo archive API (`archive-api.open-meteo.com/v1/archive`) for October 1 up to a few days ago, because the archive lags by several days, with the forecast request's past days filling in the most recent stretch.

Sunrise, sunset, solar elevation, daylight length, the moon phase, and the solstice countdown are all computed locally in JavaScript, so the sky and the countdowns keep working when the network is down. Do not replace these with API calls.

## Display rules that must not drift

The sunrise and sunset readout follows the Paragonday Horizon Time convention that Patrick already uses on his Garmin watch face. During the day the primary line is the time remaining as `-H:MM tilset` and the secondary line is the time elapsed as `+H:MM pastrise`. At night the lines become `-H:MM tilrise` and `+H:MM pastset`. When the sun never sets or never rises in the search window, the primary line reads "midnight sun" or "polar night". Day is defined as solar elevation above -0.833 degrees. Day colors lean gold and night colors lean steel blue.

The sky gradient is driven by solar elevation and softened toward grey by cloud cover. Stars fade in as the sun drops below about -3 degrees and fade out with cloud cover. Rain, snow, and fog overlays come from the weather code. The daylight arc for each city is the true elevation curve for that city's local day, so Reykjavik should look nearly flat in December and Sydney should look tall.

## Layout budget

The board must fit on one landscape screen, and the planned panels cannot all fit at full size beside three sky cards. Allocate the space as follows unless Patrick chooses something else after seeing screenshots.

- A slim header holds the title, the home clock, the unit toggle, the data-age note, and the four radio buttons.
- The three sky cards fill the main band, roughly the upper 60 percent of the screen, and nothing may push them off it.
- A lower band holds the garden panel and one information slot. The slot rotates every 20 seconds through launches, water supply, season rain, board meetings, and sky extras. It skips any panel with nothing to show, and it holds on a panel for a minute when Patrick taps it.
- The fire banner appears only when a condition is active. It overlays the top of the main band in a high-contrast color, with text large enough to read from across the room, and it has no calm state on screen.
- Below 820 pixels wide, or in portrait, the grid collapses to one column and the page may scroll.

## Garden panel

The panel reads only from the first place, which is home. The frost thresholds are 36°F for a near-frost warning and 32°F for frost. The water advice is a simple heuristic: if at least half an inch of rain is forecast, hold off watering; if the last seven days of rain trail evapotranspiration by more than 0.35 inches, water deeply; otherwise the soil should hold. Gusts of 35 mph or more add a "stake things" note, because Patrick lives in the foothills where Santa Ana winds matter. These numbers are generic on purpose, because Patrick has not yet said which plants he grows. When a session includes garden work, ask him at the start, and keep the generic thresholds until he answers.

## Radio buttons

Add four large buttons in the header, one per station, that Patrick can tap to start a live stream: KNX News 1070, KROQ 106.7, 93.1 Jack FM, and 91.5 KUSC. Make each button at least 44 pixels tall so it is easy to hit on an iPad, and keep the row from pushing the sky cards off the one-screen layout.

Patrick asked for these to open in iHeartRadio, but research on December 9, 2026 found that only KUSC clearly lists iHeartRadio as a way to listen. KNX, KROQ, and 93.1 Jack FM are Audacy stations, and their official "listen live" pages are on Audacy. Verify the current official live-listening page for each station and use the best one. Prefer the iHeartRadio page when the station is actually on iHeartRadio, and otherwise use the owner's official player. Starting points to verify are `audacy.com/kroq`, `audacy.com/931jackfm`, the Audacy page for KNX News, and `kusc.org` or its iHeartRadio page. State plainly in the pull request which provider each button uses, and why, so Patrick is not surprised.

The stations live in `config/radio.json`, with a name, a label, and a URL for each, so that Patrick can swap a link without touching the page code. The same four stations are also built into `index.html` as defaults, so the buttons still work if the config file fails to load. Render each button as a plain link with `target="_blank"` and `rel="noopener"`. Do not embed a player, do not proxy a stream, and do not hotlink an unofficial stream address found on a directory site, because those break often and may not be licensed for this use. Demo mode shows the same four buttons.

Ask Patrick to test the buttons on the real iPad, because the behavior depends on how the board was opened. From the home-screen app, a link will usually open Safari or the station's app and leave the board behind. If that proves annoying, the fallback is to run the board in its own Safari tab and let stations open in a separate tab. The daily reload and the refresh on `visibilitychange` mean the board recovers cleanly when Patrick switches back.

## Roadmap

Work through these milestones in order. Each one ends with a deploy and a check on the iPad, and each new panel gets sample data in demo mode before any live source is wired in.

1. **Get the current board onto the iPad.** Confirm the iOS version. Add the workflow so that a push to `main` deploys to GitHub Pages, with `build_status.py` as a stub that writes only the `generated` timestamp. Add the manifest, the icon, the meta tags, and the README device setup. The milestone is done when the board launches full screen from the home screen and is still refreshing 24 hours later.
2. **Harden it for unattended running.** Implement everything under "Keeping it running unattended", add `check_compat.mjs` and the WebKit screenshots, and add the `now=` demo parameter.
3. **Verify launches and add the radio buttons.** Test the Launch Library 2 endpoint against the live service, fix the field names, and build the radio row.
4. **Make the pipeline real.** Build `build_status.py` with carry-forward and per-value dates, and add the keepalive described below.
5. **Build the planned panels** in this order: water supply, season rain, fire weather, then board meetings. The specifications follow below.
6. **Add the smaller sky extras:** visible ISS passes over La Crescenta, a countdown to the December solstice with daylight gained since, and Artemis or Starship dates beside the SpaceX list.
7. **Polish.** Tune the garden panel once Patrick names his plants, with per-plant guidance and planting windows. Add a night dim mode that darkens the page after a chosen local hour, since the page cannot change the iPad's hardware brightness. Add a small ticker of the next sunrise in cities beyond the three cards.

## Panel specifications

**Water supply.** Show Lake Mead and Lake Powell elevations, California snowpack as a percent of normal, and the State Water Project allocation. Patrick manages innovation at Metropolitan Water District, so these are the numbers he cares about most, and snowpack is the one that shapes his year. The reservoir and snowpack values come from the pipeline. The State Water Project allocation changes only a few times a year, so Patrick edits it by hand in `config/manual.json` with the date it was announced, and the pipeline merges it into `status.json`. Do not scrape it.

**Season rain against normal.** Show total rain at home since October 1 compared with the average to this date, as a quiet stormwater scoreboard for Patrick's CV Park priority. The page computes the total as described under "Data sources". The normals in `config/normals.json` come from `scripts/make_normals.py`, which averages the same Open-Meteo archive at the same point over a 30-year window. Using one dataset for both numbers keeps the comparison honest, because a model grid and a rain gauge do not measure the same thing.

**Fire weather.** Show the loud banner only when something matters: an active Red Flag Warning from the NWS, Santa Ana gusts of 35 mph or more now or forecast in the next 12 hours, or a US AQI of 101 or higher. The banner says which condition triggered it and whether a wind reading is observed or forecast. Patrick lives in the foothills and cares about Altadena fire recovery, so the banner must be easy to see from across the room and invisible the rest of the time. The AQI threshold is a starting point for Patrick to tune.

**Board meeting countdown.** Count down to the next FMWD, Met, and CVWD board meetings, and later flag when each agenda has been posted. Patrick now sits on the FMWD board, so this matters in his daily life. The page computes the next meeting directly from `config/meetings.json`, so the countdown works even when the pipeline is down. Each entry has a recurring rule, a time, a timezone, the agency's agenda page, and lists of skipped and extra dates. The shape looks like this, with placeholder values:

```json
[
  {
    "agency": "FMWD",
    "rule": { "weekday": "TU", "nth": [2] },
    "time": "18:00",
    "tz": "America/Los_Angeles",
    "agenda_page": "https://example.org/agendas",
    "skip": ["2026-12-22"],
    "extra": []
  }
]
```

Take each agency's real meeting rule from its official website and confirm it with Patrick before relying on it. Do not guess a schedule. Agenda-posted detection comes later through the pipeline. Check whether Patrick's so-cal-water-board-tracker repository already produces data the pipeline can reuse, and reuse it only if that repository is public, because the pipeline holds no credentials.

**Sky extras.** ISS passes come from the pipeline. The solstice countdown and daylight gained are computed locally. Artemis and Starship dates can come from Launch Library 2 with one extra request per refresh, which stays well under the rate limit.

## Data pipeline for things the browser cannot fetch

Some data comes from sources that block browsers or need computation, so the page cannot fetch it directly. A scheduled GitHub Actions workflow gathers that data, writes `status.json`, and deploys it beside `index.html`. The page then reads one same-origin file, which also keeps working when the third-party sources are slow or down. This costs nothing on a public repository.

The workflow deploys with the "GitHub Actions" Pages source on every push to `main` and every hour. It builds a `dist/` folder and deploys it with `actions/upload-pages-artifact` and `actions/deploy-pages`. Do not commit the generated `status.json` back to the repository, because that fills the history with noise.

```yaml
name: board
on:
  schedule:
    - cron: "17 * * * *"
  push:
    branches: [main]
  workflow_dispatch:
permissions:
  contents: read
  pages: write
  id-token: write
concurrency:
  group: pages
  cancel-in-progress: false
jobs:
  deploy:
    runs-on: ubuntu-latest
    environment:
      name: github-pages
      url: ${{ steps.deploy.outputs.page_url }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - uses: actions/cache@v4
        with:
          path: .cache
          key: pipeline-${{ github.run_id }}
          restore-keys: pipeline-
      - run: pip install requests skyfield
      - name: Build status.json
        run: python scripts/build_status.py --out status.json --cache .cache
        continue-on-error: true
      - name: Assemble site
        run: |
          mkdir -p dist
          cp index.html manifest.webmanifest dist/
          cp -r config icons dist/
          if [ -f status.json ]; then cp status.json dist/; fi
      - uses: actions/configure-pages@v5
      - uses: actions/upload-pages-artifact@v3
        with:
          path: dist
      - id: deploy
        uses: actions/deploy-pages@v4
```

A failure in the data step must never block the deploy of `index.html`, which is why that step continues on error and the copy of `status.json` is conditional. Inside `build_status.py`, wrap each source in its own error handling so that one broken source never takes down the others.

Because each deploy replaces the whole site, the script first downloads the currently deployed `status.json` from the public Pages URL. Any value whose fresh fetch fails is carried forward with its original date, so a bad hour never erases good data. Every value records when it was true and where it came from. Every top-level key is optional, and the page must cope with any of them being missing.

```json
{
  "generated": "2026-12-09T14:17:00Z",
  "water": {
    "mead_elev_ft":        { "value": 0, "as_of": "2026-12-08", "source": "USBR" },
    "powell_elev_ft":      { "value": 0, "as_of": "2026-12-08", "source": "USBR" },
    "snowpack_pct_normal": { "value": 0, "as_of": "2026-12-09", "source": "CDEC" },
    "swp_allocation_pct":  { "value": 0, "as_of": "2026-12-01", "source": "manual" }
  },
  "agendas": [
    { "agency": "FMWD", "meeting_date": "2026-12-16", "agenda_url": "", "posted": false, "checked": "2026-12-09T14:17:00Z" }
  ],
  "iss": {
    "as_of": "2026-12-09T14:17:00Z",
    "passes": [{ "start": "2026-12-09T18:02:00-08:00", "max_elev_deg": 64, "duration_s": 330 }]
  }
}
```

None of these sources have been tested yet, so verify each endpoint before relying on it. Likely sources are California DWR's CDEC for snowpack, the Bureau of Reclamation for Mead and Powell, and CelesTrak orbital elements fed to the `skyfield` library for ISS passes. A visible pass needs the observer in darkness and the station in sunlight, so the script also needs a small ephemeris file, which it keeps in the cached `.cache` folder along with the orbital elements. CelesTrak asks clients not to download unchanged data often, so refresh the elements a few times a day at most. If a source proves unreliable, fall back to a value in `config/manual.json` and show its date.

The page fetches `status.json?ts=` plus the current time every 10 minutes and shows the age of each value in its panel.

GitHub disables scheduled workflows on a public repository after 60 days without repository activity, and the board would then go quietly stale. Add a small second workflow that runs monthly and keeps the schedule alive through the GitHub API instead of with dummy commits, for example with an action such as `liskin/gh-workflow-keepalive`. Verify that the chosen approach really resets the timer. The dimmed panels and their age labels are how Patrick will notice if it ever fails.

## Compatibility and performance rules

The target is Safari on iOS 12 or later, as described under "Step zero". Write conservative JavaScript and CSS, and let `check_compat.mjs` enforce these rules.

- In JavaScript, do not use optional chaining, nullish coalescing, `Array.prototype.flat` or `flatMap`, `replaceAll`, `matchAll`, `Object.fromEntries`, `AbortController`, or `Intl.RelativeTimeFormat`.
- In CSS, do not use flexbox `gap`, `aspect-ratio`, `inset`, `:is()`, `:where()`, or the `dvh`, `svh`, and `lvh` units. Grid gaps use the older `grid-gap` spelling.
- Animate only opacity and transforms. Redraw the sky gradient and daylight arcs once a minute rather than every frame, and pause rain, snow, and star animations while the page is hidden. The iPad is old and runs all day, so cheap rendering keeps it cool and responsive.

## Design tokens

The palette lives in the `:root` block at the top of the stylesheet. The display face is Instrument Serif, the body face is IBM Plex Sans, and numeric readouts use IBM Plex Mono. Each font stack ends in a system fallback so the board still reads well if Google Fonts cannot load. Keep text large enough to read from across a room, and follow the layout budget above.

## Persistence

The chosen places and the unit toggle are stored in localStorage under `hb.places` and `hb.unitC`, and any other stored value, such as the launch cache, also uses the `hb.` prefix. Always wrap storage access in try and catch. If you change the shape of a stored value, convert old values instead of discarding them. Storage can be empty at any time, as described under "How the board reaches the iPad", so the page must work well from its defaults alone.

## Privacy rule for a public site

A public repository means a public page and a public `status.json`. Publish only what Patrick would be comfortable showing a stranger. The pipeline must not read from Notion or from any other private account of Patrick's, and it needs no credentials of any kind. Do not publish the KA/PA household calendar, family details, Patrick's exact home location, or any Met internal material. If Patrick wants private panels, move hosting to a private repository on a free static host that supports access control, and keep this rule for anything that stays public.

## Things not to do

Do not add a server, an account system, or an API key to the page. The only place a secret may ever live is the GitHub Actions workflow, as a repository secret, and it must never be written into `status.json` or any other published file. Do not add analytics or any third-party script. Do not remove the local solar math in favor of a sunrise API. Do not commit `status.json`. Do not let the page throw when a fetch fails, because every failure should leave the last good data on screen and retry on the next cycle.
