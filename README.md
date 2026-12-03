# Hatton of Hull Search Engine

This app finds heavy 9ct gold chains (25g and over) and bracelets (20g and over) on Easy Live Auction (easyliveauction.com). It is free to run: GitHub Actions does the search every morning and GitHub Pages hosts the page.

## How it works

- `.github/workflows/daily-refresh.yml` runs every day at 06:00 UTC. You can also start it by hand from the Actions tab ("Daily refresh", then "Run workflow").
  1. `python scanner.py` runs a headless Chromium (Playwright). It removes lots whose sale has ended, runs about 100 search terms, reads the full lot descriptions, browses the full catalogue of each auction that has a hit, and applies the rules in `judge.py`.
  2. It commits the results in `data/` back to the repo.
  3. It publishes `site/` plus `data/lots.json` and `data/meta.json` to GitHub Pages.
- If you change anything in `site/`, the page is redeployed straight away without running the search.

## Files

| Path | What it is |
|---|---|
| `site/index.html` | The whole page: inline CSS and JS. It loads `data/lots.json` and `data/meta.json`. |
| `site/*.png`, `site/hoh-logo.jpg`, `site/manifest.webmanifest` | The logo, Home Screen icons and app manifest. |
| `scanner.py` | The search. `TERMS` and `BIG` hold the search terms, and `run_refresh()` runs the steps. |
| `judge.py` | The rules that decide whether a lot qualifies and which category it goes in: chain 25g+, bracelet 20g+, charm/coin bracelet 20g+. Only 9ct or yellow metal; plated, higher-carat, watches, beads, pearls, mixed lots and similar are excluded. |
| `data/lots.json` | The current list. |
| `data/meta.json` | Details of the last run. |
| `data/details.json` | A cache of lot descriptions, so later runs are faster. |
| `data/catalogues.json` | Catalogues already browsed, with the date (they are browsed again after 3 days). |

Lot fields: `id`, `cat`, `w` (grams), `desc`, `url`, `img`, `big`, `house`, `sale`, `lot`, `start`, `when`, `est`, `bid`, `note`, `sd` (ISO sale or closing date), `added` and `isNew`.

## Rules for editing (for people and AI assistants)

- **Page changes:** edit `site/index.html`. Keep it one self-contained file, and don't use localStorage or sessionStorage.
- **What counts as a find:** edit `judge.py`.
- **Search terms:** edit `TERMS` and `BIG` in `scanner.py`.
- **Requests to the site:** keep using the Playwright browser fetch. Cloudflare blocks plain HTTP clients such as requests, httpx, aiohttp and curl.
- **Rate limiting:** requests are paced, and the scanner backs off on 429 responses. Don't remove the pacing in `pace()` and `fetch()`.
- **Time limit:** `MAX_HOURS` (default 5) stops fetching early so the run always saves within GitHub's 6-hour job limit.
- **Ended lots:** a finished lot's page has no `atc_date_end`. In that case the lot is removed when its `sd` is before today.
- **Committing:** commit straight to `main`.
