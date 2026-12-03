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

## Rings & Earrings section (gold only, ranked by eBay demand)

- Page: `site/jewellery.html` (linked from the top of `index.html`).
- Daily scan: `jscanner.py` (runs as the `jewellery` job in the same workflow, in parallel with the chains scan).
  - Search terms are in `TERMS` at the top of `jscanner.py`.
  - Writes `data/jewellery.json`, `data/jmeta.json`, and a cache `data/jdetails.json`.
  - Ended lots are removed using the sale date (`sd` earlier than today).
- Matching / classification: `jewel.py`
  - `classify(desc)` decides gold only (no plated, silver, yellow metal, mixed or multi-item lots) and returns
    `kind` (ring/earrings), `gender` (men/women for rings), `gsure` (False = gender guessed from size/weight/type),
    `type` (keys in `TYPES`), `carat` (9ct/14ct/18ct/22ct/gold).
  - Men's vs women's: words like gents/ladies first; then sovereign/gypsy/nugget = men; then ring size (S+ = men, P or smaller = women);
    signet = men; plain 9g+ = men; wide (6mm+) band = men; otherwise women.
- eBay ranking: `data/ebay_demand.json` holds sold counts per `type|carat` (e.g. `m_signet|9ct`).
  The page ranks each tab by `sold` (highest = #1), ties ordered by soonest to sell.
  eBay hides sold data behind sign-in and blocks bots, so this table is NOT updated by the daily job.
  It is collected by hand while signed in to eBay (Terapeak / sold listings) and committed. Editing it redeploys the site.
  Format: `{"updated": ISO, "source": text, "period": text, "rows": {"type|carat": {"q": query, "sold": int, "avg": float}}}`.
- Run only one scan by hand: Actions → Daily refresh → Run workflow → choose `chains` or `jewellery`.

## Wins → Notion STOCK

`wins.py` (workflow "Log wins to Notion", runs 7:30am and 7:30pm) signs in to Easy Live Auction,
reads My Won Lots, and adds every new win as a page under HoH → Database → STOCK, numbered
after the last #A number, with title, purity, weight, length, hammer, cost/retail lines, auction
house, lot link, photos, an Invoice line and SOLD FOR / TRACKING. `data/won_logged.json` stops
duplicates. Needs repo secrets `ELA_EMAIL`, `ELA_PASSWORD`, `NOTION_TOKEN` (a Notion internal
integration connected to the STOCK page).

`invoices.py` runs straight after: it reads the HoH Gmail (secrets `GMAIL_ADDRESS`,
`GMAIL_APP_PASSWORD`), finds the invoice for each won lot (auction house name + lot number,
skipping delivery-only invoices), adds it under the item's line in Receipts & Expenses and sets
the stock page's Cost to the invoice total.
