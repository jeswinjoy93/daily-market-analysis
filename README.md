# Daily Market Analysis

A dashboard of **sector and industry breadth** for **India (NSE/BSE)** and the **US (NYSE/NASDAQ)**: for every sector and
industry, the % of stocks within N% of their 52-week high. It records one snapshot per trading session in SQLite and shows which groups strengthened since the previous session,
which are strongest now, and the stocks driving them. It can also export those stocks as a TradingView watchlist.
During market hours the numbers are **live**, calculated from current prices.

**Public site:** https://jeswinjoy93.github.io/daily-market-analysis/ (India and US, updated by GitHub Actions, see below).

India's data comes from [Trendvue Segment Analysis](https://trendvue.in/segment-analysis?groupBy=sector_performance&sectorDrillMode=industries&metric=near_52w_high&p_near_52w_high=near_52w_10);
the US data from TradingView's stock screener.
It has no dependencies beyond the macOS system `python3` (3.9+). Optional: `pypdf` lets the Technical setups triage read
concall transcripts itself, and a DeepSeek API key adds its AI notes (see [Triage notes](#triage-notes-setups-page)).

## Run

```bash
python3 server.py                 # http://localhost:8050   (PORT=8051 python3 server.py for another port)
```

Getting data in:

- To fetch right away: `python3 market.py snapshot` (India, about a minute) or `python3 market.py snapshot us` (US, a second or two);
  or `curl -X POST "localhost:8050/api/snapshot?market=us"` while the server runs.
- While the server is running, it fetches each market on its own weekdays: live data every 5 minutes during market hours
  (India 09:15–15:50 IST, US 09:30–16:05 New York time; `LIVE_REFRESH_MIN=15 python3 server.py` to change), then every 30 minutes
  after the close (India from 17:00 IST, US from 16:20 New York time) until that day's final data is stored.
  The page reloads a live session every 2 minutes.
- To record even when the server isn't running, run `./install_schedule.sh`. It installs a launchd job for weekdays at 17:30 and 21:00, logging to `data/snapshot.log`.
  To uninstall: `launchctl unload ~/Library/LaunchAgents/com.dailymarket.snapshot.plist` and delete that file.

From the command line (`MARKET` = `in` or `us`, default `in`):
`python3 market.py snapshot [in,us]` · `python3 market.py auto [in,us]` (fetch only if due) ·
`python3 market.py compare [near_52w_10|…] [MARKET]` · `python3 market.py export site [in,us]` (static copy of the dashboard; default: markets with data)

## Public site (GitHub Pages)

The workflow [.github/workflows/update.yml](.github/workflows/update.yml) runs the dashboard without a server,
for free, as a static site on GitHub Pages:

- **Schedule:** runs keep themselves going. Each run ends with a job that waits until the next update is due
  (`market.py next-wait in,us`: every 5 minutes while either market is open or past its close on a weekday, otherwise the
  next open) and then starts the next run. Each run runs `market.py auto in,us`, which fetches each market only when due, using
  the same rule as the local server: every run during that market's hours, then after its close until the day's final data is
  stored. A run where nothing is due takes a few seconds.
  The markets are fetched independently: if one fails, the other's new data is still saved and published.
  GitHub's own cron schedule is kept only as a backup that restarts the chain if it ever stops: on a new repo it didn't fire
  at all for hours. Only one waiting job exists at a time (a newer one cancels the older), so the chain can't multiply.
- **Fetch right away:** Actions tab → *Update dashboard* → **Run workflow** (fetches both markets).
- **Databases:** `market.db.gz` (India) and `market_us.db.gz` (US) are stored as files on a release named `data`. Each run
  downloads them, adds new data and uploads them again. Keeping them out of git avoids repository bloat.
- **Site:** `market.py export site` writes `index.html`, `data/markets.json`, and per market `data/<market>/index.json` plus one
  `data/<market>/<date>.json` per session (about 400 KB for India, 650 KB for the US).
  Each session file holds every threshold's numbers and the stocks within 20%; the page keeps those within the selected %.
  The site is rebuilt only when data changed, or on a push to `main`.
- **Keep-alive:** GitHub pauses schedules in public repos after 60 days without activity, so the workflow makes an empty commit
  if the last commit is more than 50 days old.
- Requires a **public** repository: Pages on private repos needs a paid plan, and public repos get unlimited Actions minutes.
  Settings → Pages → Source must be **GitHub Actions**.

## The dashboard

The top bar holds the **Breadth / Technical setups / Fundamental setups** tabs (each setups tab shows how many stocks it has), the **India / US** switch, a
**LIVE hh:mm** pill for a live session (the time of its last fetch) and the **Export to TradingView** menu. All choices
are remembered between visits. On phones (520px and narrower) Breadth, Technical, Fundamental and Export move to a bar at the bottom.

Everything on the Breadth page follows the **Within 5% / 10% / 15% / 20%** selector ("% of stocks within X% of their
52W high"): the percentages, the stock lists, the counts and the TradingView export.
The page shows the latest session, compared against the session before it. Older sessions stay in the database
(`python3 market.py compare`, or `/api/compare?date=YYYY-MM-DD`). Messages (copied, downloaded, errors) show as a toast
at the bottom.

- **Summary tiles:** the whole market's breadth (every stock in the universe, with its change in pts and a 6-session
  sparkline), how many sectors and industries are rising, falling or flat since the previous session, and (India) the
  number of setups and how many are new, linking to the Technical setups page, and the same for the Fundamental setups.
- **Sectors** and **Industries** tables, side by side (stacked on narrow windows; on phones a Sectors / Industries switch
  shows one). Each has three tabs:

  | Tab | Shows |
  |---|---|
  | **Strongest now** | The top 10 by % right now |
  | **Gaining today** | The top 10 by gain since the previous session (percentage points; 12.1% → 16.9% = +4.8 pts), gainers only |
  | **All** | Every sector or industry, sorted by **Breadth** (highest first); click the **Breadth** or **Change** header to sort (again to reverse) |

  Each row shows the name with its count, e.g. **Textiles** · *14 of 42 stocks* (industries also name their sector), a bar
  with a tick at the previous session's %, the %, the change, and a sparkline of the last 6 sessions. Bars share one
  scale per table (0 to the next 10% above the largest value), noted under the table.
  Click a row to see **its stocks**: every stock within the selected X% of its 52W high (closest first, **At high** when at
  it), with its company name and its 1-day, 1-week and 1-month moves (live during market hours).
- **Rotation map:** each sector (or industry, by its switch) with 10+ stocks plotted by its breadth now (→) against its
  change over the last 5 sessions (↑). The dashed line is the whole market's breadth, so the corners read as Leading
  (strong, rising), Weakening, Lagging and Improving. Hover a dot for its numbers.

The summary tiles, sparklines and map come from two extra fields in the compare data: `overall` (near / total / %, and the
previous session's %) and `history` (the last 6 sessions' % per sector and industry, and overall).

India's NSE stocks carry a chip after the symbol (see [Circuit limits and F&O](#circuit-limits-and-fo)): **20% circuit**
(or 10%, 5%, 2%), or **F&O** for stocks with futures and options, which have no fixed circuit. Hover a chip for the details.
The Technical setups page shows the same chips in its list, in the chart header and on the PNG. BSE-only stocks get no chip.

Long names are shortened with "…" (hover for the full name). On phones the sparklines are hidden to leave more room.

### Rules

| Rule | Value | Setting in `market.py` |
|---|---|---|
| **Universe:** only stocks with market cap of at least | India ₹1,000 cr · US $1B | `MARKETS[...]["min_mcap"]` |
| A sector/industry is ranked (Strongest now, Gaining today) only with at least | 3 stocks in the universe | `MIN_GROUP_STOCKS` |

- The universe rule applies everywhere: to the sector/industry percentages, the (near/total) counts and the stock lists.
  Because of it, the dashboard calculates the percentages itself from stock-level data instead of using Trendvue's own numbers.
  The same calculation without the filter matches Trendvue's numbers exactly.
- The All tabs still list groups that are too small to rank.
- Restart the server after changing a setting. Stored data never needs re-fetching, because the rules are applied when the dashboard reads the data.

## Technical setups page

The **Breadth / Technical setups** switch at the top opens **Technical setups** (also at `…/#setups`): the stocks in any of four Trendvue
daily scans that also pass that scan's filters, **each listed once**:

| Scan | Trendvue scan | Filters |
|---|---|---|
| **High Tight Flag** | High Tight Flag Stocks (`high_tight_flags_stocks`) | Tight Consolidation, above EMA 50 |
| **Near All-Time High** | Stocks Near All-Time Highs (`near_ATH`) | Tight Consolidation, above EMA 50 |
| **Top Movers** | Top Movers (`top_movers`) | Tight Consolidation, above EMA 50 |
| **Base Breakout** | Base Breakouts (`base_breakouts`) | base over 62 days, above EMA 50 |

- **Tight Consolidation:** the stock is also in Trendvue's Tight Consolidation scan (not Consolidation Breakout).
- **Base over 62 days:** the scan's `base_days` (the base the stock broke out of, in trading days since its pivot) is
  more than 62, about 3 calendar months. Base Breakout skips Tight Consolidation: a breakout has just left its range, so
  it's rarely still in it.
- **Above EMA 50:** its last close is above its 50-day EMA, taken from the same daily bars as the chart (so it's live
  during market hours, like the chart's EMA line). Trendvue's own `above_ema_50` flag is used only if a stock has no bars.

Laid out like Trendvue's watchlist, filling the window: on screens wider than 720px the page itself doesn't scroll. The stock
list and the notes scroll inside the card, and the chart is sized to the room left. Narrower (phones), there's no list: swipe the
stock's card left for the next stock and right for the one before (or ‹ › on a narrow desktop window; on touch phones
the header shows just the position, 3 / 47). A swipe changes only the stock: the tab shown (Chart, Notes, PE & EPS,
Fundamentals) and the chart's settings stay. The page scrolls. The same goes for the Fundamental setups page. The top bar says which session's scans these are.

- **Left:** the stocks in one scrolling list, newest in the setups first (stocks of the same age in Tight Consolidation's order,
  tightest first, then the other breakouts, longest base first). Each row is one line: the symbol, its chip and its **age** in the setups, then its
  1D move (a chip is left out only if a long symbol leaves no room; the chart header has it). The scans and sector are
  in the chart header. Age is the number
  of sessions since the stock entered the list, counting the entry session and the latest one: **New** on the session
  it entered, then `2d`, `3d`, … Hover for the date it entered.
  A stock that drops out and comes back starts again at New. Age is worked out from the stored sessions (see below), so it
  counts from the first session stored with the current scans and filters: changing `SETUP_SCANS`, `SETUP_FILTER`,
  `SETUP_ABOVE_EMA`, `BREAKOUT_SCAN` or `BREAKOUT_MIN_BASE` starts every stock again at New.
- **Header (compact, to leave the chart room):** the symbol (linking to its Trendvue page), its chip, company, price,
  1D move, market cap and distance below the 52W high; on the right the **Chart | Notes** switch and **‹ i / N ›**. A second
  line holds the sector › industry and a tag per scan (the tight range is shaded on the chart).
- **Right:** the selected stock's chart: black OHLC bars (open tick left, close tick right) on a log scale with
  EMA 20/50/200 and volume, **Daily** (1M/3M/6M/1Y) or **Weekly** (6M/1Y/3Y/5Y), remembered between visits. The legend
  above it shows the EMAs' values, and a bar's values while you hover. Plus ↓ PNG and a TradingView link.
- **Volume** is coloured after finallynitin's *Simple Volume with Pocket Pivots* TradingView indicator, so only the bars
  that matter stand out: **blue** only for the HVE / HVY / HVQ bars (below), **green** / **red** an up / down bar on
  volume above its 50-bar average, **orange** dry volume (a fifth of that average or less, or the lowest volume in a
  quarter: 63 daily or 13 weekly bars), **grey** everything else. Up and down are the close against the previous close;
  the average isn't drawn. A pocket pivot (an up bar whose volume beats every down bar's volume in the previous 10 bars;
  blue in the indicator) keeps its colour here and is named when you hover it. It's worked out on the stock's whole
  stored history, so the first bars shown have their lookback (the average starts once there are 20 bars). Hover a bar
  for its volume, its multiple of the average and what it is. Settings: `VOL_AVG`, `PPV_LOOKBACK` and `DRY_FRACTION` in
  `static/index.html`.
- **HVE / HVY / HVQ** label (and colour blue) a volume bar that is the highest ever (in the 10 years fetched, as TradingView's lookback), in
  over a year (252 daily / 52 weekly bars) or in a quarter (63 / 13): its volume is above every earlier bar's in that
  period. As in the indicator's default, only the latest of each is labelled, and a bar that is more than one gets the
  highest (HVE over HVY over HVQ). They're worked out when the setups are fetched (`HV_HISTORY`, `HV_PERIODS` in
  `market.py`), from 10 years of bars, since the page has only the last 260; a listing day is never labelled.
- **Base and range on the chart:** a Base Breakout stock's base is shaded Forest green from its pivot (the base's high)
  down to its lowest low, from the pivot to the breakout (the first daily close above the pivot), with a dashed Vivid
  green line at the pivot labelled with the base's length and depth, e.g. `94 days · 17% deep`. A stock in Tight
  Consolidation gets its range shaded light Vivid green in a dashed Vivid green box with barely rounded corners: its last `consolidation_days` daily bars up to the scan's
  session, from their highest high to their lowest low. Trendvue gives only the days, so the range comes from the bars.
  The base is in the legend above the chart too; the range only on the chart (and in the PNG's legend).
- **↓ PNG** downloads the chart as shown (timeframe, range, light or dark theme) as a 3× PNG for sharing, with a header
  (symbol, company, price and 1D move, market cap, sector › industry, scans, timeframe) and the legend.
- **Scans:** after the sector and industry, a tag for each scan the stock is in; Top Movers adds the periods it leads,
  e.g. `Top Movers 1Y`, and Base Breakout the base's length in sessions, e.g. `Base Breakout 94d` (hover for its pivot).
- **Strong sectors:** the sector tag is shaded green, with its rank (e.g. `Healthcare · #1 sector`), when it's one of
  India's 5 strongest sectors overall: the top 5 of the Breadth page's *Strongest now* tab at the selected %, not the
  day's biggest gainers. Hover it for its %.
- **Flip** between stocks with **↑ / ↓** or the **‹ ›** buttons.
- **Export to TradingView → Technical setups** copies or downloads the list as one section, e.g. `###TECHNICAL SETUPS (20),NSE:SHAILY,…`.

The lists are Trendvue's as-is: the dashboard's market-cap universe rule doesn't apply here. The scans are run after each
close, so during market hours they're still the previous session's (the subtitle says which) while the prices and the
last bar are live.

**How it's fetched** (`take_setups` in `market.py`): one request per scan (`/api/daily_scans/<scan>/enriched`, five in
all), then daily and weekly bars for each stock in any setup before the EMA filter, once per stock
(`/api/eod/<symbol>?days=2520[&timeframe=weekly]` (520 weekly), with Trendvue's EMAs; about 40 stocks, so ~80 requests
~1s apart). Ten years are fetched for the highest-volume labels (`_hv_labels`); only the last 260 bars are kept for the chart.
The scans carry no date, so they're dated like the India snapshot: a stock's 1D move is matched to its daily bars.
It runs with every India `snapshot`/`auto` (also `python3 market.py setups`, or on its own in the local server's loop),
and is due during India's market hours, then until the scans of the latest stored session are in.
Results are stored per session in the India database's `setups` table (charts for the latest session only; the
earlier sessions' stock lists give each stock's age: `setups()` walks back through them while the stock is still in
them, then counts its daily bars from that session on, so a session with no stored fetch still counts) and
exported as `data/setups.json` (~650 KB, ~240 KB gzipped). A setups failure doesn't stop the India or US fetch.
To change the scans, edit `SETUP_SCANS` / `SETUP_FILTER`, and `BREAKOUT_SCAN` / `BREAKOUT_MIN_BASE` for the breakouts
(scan ids are in `https://trendvue.in/api/daily_scans`);
`SETUP_ABOVE_EMA` sets the EMA rule (`"ema20"`, `"ema50"`, `"ema200"`, or `None` to turn it off).

## Fundamental setups page

**Fundamental setups** (also at `…/#fundamentals`) lists the India stocks that pass this screen on
[TradingView's stock screener](https://shner-elmo.github.io/TradingView-Screener/3.0.0/tradingview_screener.html)
(`scanner.tradingview.com/india/scan`), in the same card as Technical setups:

| Criterion | TradingView field | Setting in `fundamentals.py` |
|---|---|---|
| Exchange is NSE | `exchange` | `EXCHANGE` |
| Market cap over ₹1,000 cr | `market_cap_basic` | `MIN_MCAP_CR` |
| EPS growth, latest quarter YoY, over 20% (diluted) | `earnings_per_share_diluted_yoy_growth_fq` | `MIN_EPS_YOY` |
| Revenue growth, latest quarter YoY, over 20% | `total_revenue_yoy_growth_fq` | `MIN_REV_YOY` |

Of those, the page lists only the stocks whose latest trailing-12-month EPS is a profit and the highest of its last
**12 quarters** (`EPS_HIGH_QUARTERS`; a tie counts): screener.in's TTM EPS, the bars of PE & EPS below (one a quarter,
a revision within 45 days replacing its quarter's figure). A stock with fewer than 12 quarters of it (a recent listing,
gaps in screener's data) needs the highest of those it has. One with no EPS history (screener.in has no page for it) is
left out, and so is one whose PE history isn't fetched yet, until it is. The stored screen
keeps every stock TradingView returns, since each one's charts (which hold the EPS history) are fetched; the rule is
applied when the list is served (`_eps_high` in `fundamentals.py`), and the top bar's tooltip says how many it left out.
**New** still means new to TradingView's screen.

REIT and InvIT units (KRT.RR, NHIT, IndiGrid…) are left out: TradingView lists them as common stock, but they aren't
companies (told apart by name: Trust / REIT / InvIT without Limited / Ltd). They're named in the top bar's tooltip.
The dashboard's market-cap universe isn't applied on top: the screen has its own.

- **Left:** one line per stock: symbol, an F&O chip for F&O stocks (no circuit limits on this page), then **New** if it wasn't in the list the session before, else the date
  of its latest results (hover for the quarter and the next expected date), then its 1D move. Latest results first, then
  the fastest EPS growth.
- **Header:** as on Technical setups (price, 1D, market cap, distance below the 52W high), then sector › industry
  (Trendvue's, as elsewhere; TradingView's for a stock Trendvue's snapshot doesn't have yet) and why it's listed:
  `EPS +63.6% YoY`, `Revenue +35.4% YoY`, `PE 99.5`, `Results 7 Nov` (hover for the quarter's EPS and revenue), and a
  **Screener ↗** link.
- **Chart | PE & EPS | Fundamentals** (remembered; **P** opens PE & EPS and **F** Fundamentals, again to go back to the
  chart) in place of Chart | Notes. There are no notes or AI analysis here.
  - **Chart:** the same price chart as Technical setups (Daily/Weekly, EMAs, volume colours, HVE/HVY/HVQ, ↓ PNG).
  - **PE & EPS:** screener.in's PE chart, over **3Y / 5Y / 10Y** (remembered): the PE line (weekly) with its
    **median** over the range shown, dashed (as screener shows it), and the trailing-12-month EPS below it as bars, one
    a quarter at its results date (as screener.in draws it; a figure screener revises within 45 days, usually from the
    annual report, replaces that quarter's bar rather than adding one), green, or red for a loss, each with its % change
    on the quarter before (QoQ, a whole number, green or red) on top (on a crowded 10Y, a label that can't be placed
    clear of the others is left out: hovering its bar gives it in the legend), on one time axis (two panes rather than two scales on one plot). The legend has the PE now and how far it is
    from the median, the median, TTM EPS and its growth over the range (₹a → ₹b, %/yr); hover for a week's values.
    The PE line is left blank while TTM EPS is a loss (a PE means nothing then; screener has none) and across gaps in
    screener's data. Consolidated figures when that's the company's default page on screener.in.
  - **Fundamentals:** the 8 charts of the Financials section on Trendvue's stock pages, laid out the same way, 4 to a
    row: **Annual** (the last 9 years: Sales, Net Profit, Net Profit Margin %, Total Debt) and **Quarterly** (the last
    9 quarters: QoQ Sales and QoQ Net Profit, on the quarter before; YoY Sales and YoY Net Profit, on the same quarter
    a year earlier). Each bar carries its % change (not the margin's), and is green, or red when it fell (Total Debt, where less is better, the other way round: red when debt rose, and its % green for a fall, red for a rise); hover a bar for its
    value and what it's compared with. ₹ crore; the bars start at zero (Trendvue's margin chart doesn't), and a % label
    is lifted a line when it would run into the one before. Two to a row on narrower windows.
- **Export to TradingView → Fundamental setups** copies or downloads the list as one section.

**How it's fetched** (`fundamentals.py`; also `python3 market.py fundamentals [force]`): after India's close, once the
session's final data is stored (`market.py auto` and the local server's loop), and never during India's market hours,
so it doesn't hold up the live refreshes.

- **The screen:** one TradingView request per session. Stored in the India database's `fundamentals` table (the full
  list for the latest session, only the symbols for earlier ones, which gives **New**).
- **Price chart:** one Trendvue request per stock per session: 10 years of daily bars (for the highest-volume labels);
  the **weekly bars are built from them** (each week dated by its last session, with that session's EMAs, a weekend
  special session counted in the next week), which matches Trendvue's own weekly bars exactly and saves a request.
- **PE & EPS:** screener.in's chart API (`/api/company/<id>/chart/?q=Price+to+Earning-Median+PE-EPS&days=3652`), 10
  years in one request. The company id comes from screener's search API once and is kept (`screener_ids`, rechecked
  every 90 days). A stock's PE history is fetched again after 7 days (`VAL_MAX_AGE`), or daily for 3 days after its
  results (`VAL_AFTER_RESULTS`), for the new TTM EPS; in between, the page's PE is carried on to the latest daily close
  (close ÷ the latest TTM EPS). Requests are 2s apart; if screener.in refuses one (429/403), no more are made that
  run. Its terms may not allow automated use (see the triage limits below).
- **Financials:** Trendvue's `/api/stock_bundle/<symbol>?parts=financials` (10 years, 13 quarters), on the same
  schedule as the PE history (weekly, or daily for 3 days after results). A stock Trendvue has no statements for
  (a recent listing) says so.
- **Pace:** about 1.5s a stock on a normal day (~12 minutes for ~475 stocks), about 4s the first time (with the
  screener lookups). `market.py auto` starts no stock after 10 minutes (`FUND_BUDGET_SEC`) and each stock is stored
  when done, so the first fill takes 3–4 runs and a normal day 1–2. Stocks without charts go first. A stock whose
  bars fail 3 times waits for the next session.
- Stored per stock in `fund_charts` (latest only; a stock leaving the list loses its charts), about 50 KB each.
  The static site gets `data/fundamentals.json` (the list, ~200 KB) and `data/fundamentals/<SYMBOL>.json` per stock;
  the page loads a stock's charts when it's shown (and its neighbours', for ↑ ↓). The local server fetches a stock's
  charts on the spot if they aren't stored yet.

## Triage notes (Technical setups page)

The **Chart | Notes** switch above the chart (or the **N** key; remembered between visits) swaps the chart for each
setup stock's notes, at the same full width, scrolling inside the card. A band on top holds the AI summary with chips
for the sector and industry status, growth, the next results date, the guidance count and earnings quality. Below it, the
story on the left (what's driving it with its sources and what to watch, the latest concall and the 2 before it folded,
sector and industry), the numbers on the right (results, guidance track record with its first 3 points and the rest
folded, earnings quality, ownership, financial health); one column on narrow windows. A Screener link sits in the header. The notes are written once per setups session after India's close by `triage.py`. Code does the numbers; [DeepSeek](https://api-docs.deepseek.com/) (`deepseek-flash`)
does the reading.

| Note | From | How |
|---|---|---|
| **Sector / Industry Strong, Neutral or Weak** (↑/↓ = rising/falling) | This dashboard's own data | Rank on % of stocks within **15%** of their 52W high (₹1,000 cr universe): top third Strong, bottom third Weak. Arrow: a change of 3+ pts over the last 5 sessions. Hover for the numbers, the 1M–1Y returns and % above EMA 200 (Trendvue's sector/industry rows). |
| **What's driving it**: a summary, up to 4 drivers (results, order, capacity, policy, geopolitics, sector, fund raise, corporate, rating) and what to watch | DeepSeek, from the filings and the headlines it picked (below) | Each driver links the filing or headline it came from, or names the sector or industry status when it comes from those numbers; a driver the model can't tie to one is dropped. |
| **Sector and industry story**: short term (2 weeks) and long term (6 months) | DeepSeek, from Google News headlines | Same, with sources. |
| **Quarterly results, ownership, financial health**, growth (Accelerating / Slowing / Mixed / Declining), red flags, next results date | Trendvue (`/api/stock_bundle/<symbol>`) | Computed in code. The results date is Trendvue's estimate, not a confirmed board meeting: marked red within 14 days. |
| **Earnings quality**: Red flag / Check / OK | The stock's screener.in financials (consolidated when reported and up to date), and its other-income breakdown into exceptional items and normal other income | Computed in code, latest quarter vs the previous 4 and the year-ago quarter; yearly for cash. **Red:** an exceptional gain ≥ 10% of pre-tax profit (PBT); other income ≥ 50% of PBT, or ≥ 2× its 4-quarter average; PBT growth ≥ 20 pts ahead of growth without other income, or a core loss behind a reported profit; operating cash flow < 50% of net profit over 3 years, or negative with a profit; debtor days up ≥ 30% and ≥ 15 days over 2 years. **Check:** other income ≥ 30% of PBT; a year-ago exceptional gain; tax < 10% when usually ≥ 20%; operating margin ≥ 5 pts above its 4-quarter average; sales ≥ 1.5× the 4-quarter average and ≥ +50% YoY; cash conversion < 80%. Cash and receivable checks are skipped for lenders. Thresholds at the top of `earnings_quality` in `triage.py`. The AI note is given the results and mentions a red one that bears on the move. |
| **Concall guidance** | The latest 3 concall transcripts (BSE/NSE PDFs linked on screener.in; one per month) | All 3 on the left, latest first (the note reads the latest). Read with `pypdf` if installed, else DeepSeek's fetch API; summarised by DeepSeek once per transcript (reused in later sessions). |
| **Guidance track record** | DeepSeek, from the 2 earlier calls' guidance, the quarterly results since each call, the fiscal year so far (added up by code) and the latest call | Each earlier guidance point is tagged Delivered, Ahead, On track, Behind or Can't tell, with the numbers, and a count of how many are delivered or on track, behind, or can't tell (counted by code). The model compares, thinking it through first; it doesn't compute. Redone only when a new call or a new quarter's results come in. |
| **Filings** (read by the note) | The stock's screener.in page (its 5 latest BSE/NSE announcements, with screener's one-line summaries) | Dividend declarations, record dates and analyst/institutional investor meet intimations are dropped by code (a results filing that also declares a dividend stays), and the note is told never to cite them. The page shows the ones the note's drivers cite; all 5 are listed only when there is no note. |
| **Headlines** (read by the note) | Google News (India), last 14 days (28 if needed); code filters, DeepSeek picks | Searched by the company's name, short name, symbol and apostrophe form. Code keeps up to 36 that name the company in the headline itself, drops templated price, rating and list pages and dividend or analyst/investor meet items (as for filings), and keeps one copy of a story. First DeepSeek reads the newest 12 and picks up to 6 worth reading, most important first, leaving out other companies or people with a similar name. If it picks fewer than 6, it is shown the next 12 older ones, up to 2 more times; when the 14 days run out, the search is run once more over 28 days for older headlines. The note is then written from the picks, and the page shows the ones its drivers cite. If picking fails, the note reads the newest 12; without a note, the newest 6 are listed. |

- **Setup:** put a DeepSeek API key in `DEEPSEEK_API_KEY` (locally: `export DEEPSEEK_API_KEY=…` before `python3 server.py`;
  on GitHub: Settings → Secrets and variables → Actions → New repository secret). Without a key everything except
  the DeepSeek notes is still collected and shown. `DEEPSEEK_MODEL` picks another model.
- **When:** after India's close, once the latest setups are final (`market.py auto`, the local server's loop, or
  `python3 market.py triage [force]`). Only stocks without notes are done, so a run costs nothing once a session is done.
  A stock whose notes fail is retried up to 3 times. The fetches are spaced out: about 15 minutes for ~45 stocks. Stocks
  are done 4 at a time and each batch is stored when done; `market.py` starts no batch after 10 minutes
  (`TRIAGE_BUDGET_SEC`), so a GitHub run (40-minute limit) ends in time to save its data, and the next run carries on.
- **Cost:** about 1,500 tokens per stock or group and ~13,000 per new transcript: roughly US$0.10 the first night
  and US$0.03–0.05 after, at DeepSeek's peak prices. Each run prints its token use and cost estimate.
- **Public:** the notes are exported with the setups (`data/setups.json`), so they're on the public site.
- **Limits:** BSE's and NSE's own APIs block automated requests, so filings come from screener.in, which shows only
  the latest 5 announcements without a login (its "Important" tab and concall summaries need one, and aren't used).
  screener.in's terms may not allow automated use; it's one page per stock per day, spaced 2s apart.
  Pledged shares aren't covered. AI notes can be wrong: check the linked sources before trading.
- Stored in the India database's `triage` table, one row per setups session and stock, sector or industry.

## TradingView export

The **Export to TradingView** menu has a **Copy** and a **↓ .txt** for each list, at the selected X%, as a watchlist
(the file is named e.g. `Market Analysis India 2026-11-17 Strong within 10%.txt`). On the Technical setups page it offers the setups (above).

- **Strongest & gaining:** every stock in the Gaining today and Strongest now tabs (top 10 each) of both tables, one
  header section per list: gaining sectors, gaining industries, strongest sectors, strongest industries.
  ```
  ###STRONG SECTORS TODAY,###Healthcare (40),NSE:GLAND,NSE:APLLTD,…,###STRONG INDUSTRIES TODAY,…
  ```
- **All sectors:** every sector as a header section (in the Sectors All tab's current sort, sectors with no stocks skipped), followed by its industries'
  stocks. A sector's stocks are exactly its industries' stocks, so this covers every sector and industry without repeating a symbol.
  ```
  ###TEXTILES (14),###Textiles & Apparels (14),NSE:WELSPUNLIV,…,###HEALTHCARE (42),###Healthcare Services (15),…
  ```

- TradingView sections are only one level deep, so each list (or sector) becomes a header section followed by one section per sector/industry.
  Section names include the stock count.
- A watchlist can hold each symbol only once. In the Strongest & gaining export a stock can appear in several lists, so it stays in the first
  section it appears in, and later sections note it, e.g. `###Banks (17 - 17 listed above)`. The All sectors export has no repeats.
- Symbols use the stock's exchange. India: `NSE:`/`BSE:`, with `-` and `&` turned into `_` as TradingView does (`NSE:BAJAJ_AUTO`, `NSE:M_M`).
  US: TradingView's own tickers, as-is (`NASDAQ:AAPL`, `NYSE:BRK.B`). The file name includes the market, e.g. `Market Analysis US 2026-11-17 Strong within 10%.txt`.
- To import, choose the watchlist name ▾ → **Import list…** in TradingView and pick the .txt file. This is the documented route and keeps the sections.
  Pasting into "Add symbol" adds the stocks, but may not keep the sections.

## US market

`us.py` fetches the US with **one request** to TradingView's screener (`scanner.tradingview.com/america/scan`). It returns every
stock with its sector, industry, price, 52-week high, 1D/1W/1M moves and market cap, in TradingView's own classification
(20 sectors, ~126 industries in the $1B universe).

- **Common stocks only**, listed on **NYSE, NASDAQ and NYSE American (AMEX)**: no preferreds, ADRs (e.g. TSM, ASML), funds,
  units or OTC listings.
- **One share class per company:** GOOGL/GOOG, BRK.A/BRK.B, FOXA/FOX etc. would count twice, so only the most traded class is
  kept. Classes are matched by TradingView's company logo id plus the first two words of the name and a similar market cap,
  which keeps affiliates such as Coca-Cola and its bottlers, or Cheniere Energy and Cheniere Energy Partners, separate.
- **Prices are 15 minutes delayed** (TradingView's free data), and its 52-week high includes today, so the % from the high is
  computed directly: `price / max(52W high, price) − 1`. No end-of-day estimate is needed.
- **Sessions are dated in New York time.** Before 09:30 a fetch belongs to the previous trading day. Data is live (provisional)
  until 16:20, then final. A market holiday is detected when at least 95% of prices are unchanged from the previous session,
  and nothing is stored.
- Stored in `data/market_us.db` (`MARKET_DB_US` to change), same tables as India; `market_cap_cr` holds US$ million there.
- **Terms:** this is TradingView's unofficial screener endpoint, and their terms restrict automated access and republishing
  their data. The public site publishes only derived numbers (% near the high, 1D/1W/1M moves), no prices, but if TradingView
  objects or blocks the requests, remove `us` from the workflow (`market.py … in`) and the page goes back to India only.

## How data is collected (India)

Each India snapshot fetches the following Trendvue endpoints. They are public JSON, rate-limited to **120 requests/min per IP**,
and the limit is shared with any Trendvue tab open in your browser.

| Endpoint | Used for |
|---|---|
| `/api/segment_analysis/sector_performance`, `/industry_performance` | The list of industries, and Trendvue's own breadth numbers (stored raw for final sessions) |
| `/api/segment_analysis/industry_stocks/<industry>` (×58) | Which stocks are in each industry, and each stock's live 1D/1W/1M moves. A sector's stocks = all the stocks in its industries. |
| `/api/screener-data/stocks?fields=market_cap_basic,close,price_52_week_high,…` | Market cap, exchange, last close and 52W high for every stock (one request) |
| `/api/eod/RELIANCE?days=3` | Daily bars (the last one live) that tell which session each source reflects |

- **All-or-nothing:** the stock-list requests are spaced about 1s apart (`REQUEST_GAP`), and a rate-limited request waits as long as Trendvue asks before retrying.
  If any part still fails, nothing is written and the stored data stays as it was.

### Live vs final

Trendvue updates each stock's 1D move live, but its 52W-high numbers (and the screener's close and 52W high) only after the close.
So during market hours the dashboard calculates them itself:

```
live price  = previous close × (1 + live 1D %)
52W high    = max(previous 52W high, live price)      # a new high today
% from high = live price / 52W high − 1
```

- On end-of-day data this formula reproduces Trendvue's own % from high to within 0.01 for every stock.
- A live snapshot is stored for today and marked provisional. Each fetch replaces it.
  After Trendvue's end-of-day update, a fetch replaces it with Trendvue's final numbers.
- Which session each source reflects is found by matching the reference stock `RELIANCE`'s (`PROBE_SYMBOL`) 1D move in that source
  to the daily bar with the same move. (Matching prices doesn't work: the latest bar's close is derived from the move.) The data
  counts as final only when the listing's and the stock lists' 1D moves agree for at least 90% of stocks.
  If the sources disagree, which only happens while Trendvue is mid-update, the fetch stops with "try again in a few minutes".
- A live fetch also stores the previous session's final data if that session is missing or only provisional.
- **Live limitation:** today's intraday high isn't available in bulk. A stock that set a new 52W high earlier today and then fell back
  is measured against its old high, so it looks a little closer to its high than it is. The final data corrects this.
- A morning fetch before the open stores the previous session's final data. Re-fetching a session overwrites it.

### Circuit limits and F&O

Trendvue has no circuit or F&O data. They come from Dhan's public instrument list (`CIRCUITS_URL`,
`images.dhan.co/api-data/api-scrip-master-detailed.csv`, about 38 MB, updated before each session's open):

- **Circuit limit:** each NSE stock's circuit prices for the session (`SM_UPPER_LIMIT` / `SM_LOWER_LIMIT`). The band is
  (upper − lower) / (upper + lower), snapped to the nearest of 2/5/10/20% (`CIRCUIT_BANDS`). It matches NSE's own band
  file for every stock in the ₹1,000 cr universe; tick rounding can blur it for stocks under about ₹10.
- **F&O:** the NSE stock futures (`FUTSTK`) and their lot sizes. F&O stocks have no fixed band (NSE's dynamic band starts
  at ±10% and is widened during the day), so they show F&O instead of a circuit.
- **Fetching:** checked at most hourly (`CIRCUITS_REFRESH_MIN`) by `market.py auto`/`snapshot` and the local server, or right
  away with `python3 market.py circuits` (`circuits force` downloads even if unchanged). Each check sends If-Modified-Since,
  so the file is downloaded only when Dhan has updated it. It uses `curl`, since Dhan's CDN requires TLS 1.3 and macOS's
  system Python can't do it.
- Only the latest file is kept, attached to stocks when the page reads the data, so a past session shows the current
  limits (the tooltip gives their date). A failed fetch, or a file that doesn't look right, leaves the stored ones as
  they were and doesn't fail the run.
- NSE publishes the same data (and the F&O ban list) at `nsearchives.nseindia.com`, but refuses GitHub's servers (HTTP 403).

## Data

The databases are `data/market.db` (India) and `data/market_us.db` (US). Set `MARKET_DB` / `MARKET_DB_US` to use different files.

| Table | Contents |
|---|---|
| `snapshots` | One row per trading session (`snap_date`, `fetched_at`, `provisional` = 1 for live data) |
| `segment_values` | India only: Trendvue's numbers per sector/industry for all five thresholds, plus the full raw JSON row |
| `setups` | India only: per session, each setup's scan size and stocks after the filters (JSON), plus their chart bars for the latest session |
| `triage` | India only: per setups session, notes on each setup stock and its sector and industry (facts, filings, headlines, DeepSeek notes) |
| `circuit_flags` | India only: each NSE symbol's circuit limit (%) and F&O lot size, from the latest circuit file |
| `stock_values` | Per stock per session: symbol, company, industry, sector, exchange, `pct_from_52w_high`, `change_1d`/`_1w`/`_1m`, `market_cap_cr` (₹ crore; US$ million for the US), plus the `price` and `high_52w` used |

## Files

- `market.py`: per-market settings, India fetching, storage, comparison logic and static export, plus a command-line interface.
- `us.py`: the US fetch from TradingView's screener.
- `triage.py`: the Technical setups triage notes (Trendvue, screener.in, Google News, DeepSeek).
- `server.py`: the web server and the automatic live and end-of-day fetches.
- `.github/workflows/update.yml`: the scheduled GitHub Pages build.
- `static/index.html`: the dashboard (Breadth and Technical setups pages) and the TradingView export.
- `install_schedule.sh`: the optional launchd schedule.
