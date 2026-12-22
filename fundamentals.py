"""Fundamental setups (India): NSE stocks with a market cap over ₹1,000 cr whose latest quarter grew both EPS and
revenue by more than 20% year on year, from TradingView's stock screener, and whose trailing-12-month EPS
(screener.in's) is the highest of its last 12 quarters, each with a price chart (Trendvue's bars,
as on the Technical setups page), a PE vs TTM EPS chart (screener.in's, up to 10 years) and the financials charts of
Trendvue's stock page (yearly and quarterly sales, net profit, margin, debt).

    python3 market.py fundamentals [force]   # fetch now (force: the screen again even if this session's is stored)

When: once per session, after India's final data is stored (`due`), from `market.py auto` and the local server's loop.
The screen is one request. The charts take one Trendvue request per stock per session (10 years of daily bars, from
which the weekly bars are built) and, about once a week per stock, one Trendvue request for its financials and one
screener.in request (two the first time, to find its company id), so a first run over ~480 stocks takes about half an hour: `take` stops starting stocks after
`budget` seconds, each stock is stored when done, and the next run carries on (`due` stays true).

Stored in the India database: `fundamentals` (the screen per session; full rows for the latest only), `fund_charts`
(each listed stock's charts, latest only) and `screener_ids` (symbol -> screener.in company id).
"""
import json
import re
import sys
import time
import urllib.error
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import market as M

SCAN_URL = "https://scanner.tradingview.com/india/scan"
EXCHANGE = "NSE"
MIN_MCAP_CR = 1000   # ₹ crore
MIN_EPS_YOY = 20     # %, diluted EPS of the latest quarter against the same quarter a year earlier
MIN_REV_YOY = 20     # %, revenue, the same way
# REIT and InvIT units: TradingView lists them as common stock (KRT.RR, NHIT), but they aren't companies. Its industry
# doesn't tell them apart (GROWW, a company, shares "Investment Trusts/Mutual Funds" with the InvITs), their names do.
UNITS = re.compile(r"\b(trust|reit|invit)\b", re.I)
COMPANY = re.compile(r"\b(limited|ltd)\b", re.I)


def _is_unit(r):
    name = r.get("description") or ""
    return r["name"].endswith(".RR") or bool(UNITS.search(name) and not COMPANY.search(name))
COLUMNS = ["name", "description", "exchange", "sector", "industry", "close", "change", "Perf.W", "Perf.1M",
           "price_52_week_high", "market_cap_basic",
           "earnings_per_share_diluted_yoy_growth_fq", "total_revenue_yoy_growth_fq",
           "earnings_per_share_diluted_fq", "total_revenue_fq", "earnings_per_share_diluted_ttm", "price_earnings_ttm",
           "fiscal_period_end_fq", "earnings_release_date", "earnings_release_next_date"]

TRENDVUE_GAP = 0.5   # s between Trendvue requests (it allows 120 a minute; each takes ~1s)
SCREENER_GAP = 2.0   # s between screener.in requests (as triage.py)
FIN_URL = "https://trendvue.in/api/stock_bundle/{}?parts=financials"  # the 8 charts of Trendvue's Financials widget
SCREENER_SEARCH = "https://www.screener.in/api/company/search/?q={}&v=3&fts=1"
SCREENER_CHART = "https://www.screener.in/api/company/{}/chart/?q=Price+to+Earning-Median+PE-EPS&days={}{}"
VAL_DAYS = 3652      # 10 years of PE and TTM EPS (the page shows 3Y, 5Y or 10Y)
VAL_MAX_AGE = 7      # days before a stock's PE history is fetched again (the page extends it with the daily closes)
VAL_AFTER_RESULTS = 3  # days after a stock's results during which its PE history is fetched daily (new TTM EPS)
ID_MAX_AGE = 90      # days before a screener.in company id lookup is redone
EPS_HIGH_QUARTERS = 12  # the page lists only stocks whose latest TTM EPS is the highest of this many quarters' (itself included)
EPS_REVISION_DAYS = 45  # a TTM EPS within this many days of a quarter's first figure revises it (the page's bars do the same)
MAX_FAILS = 3        # failed chart fetches per stock and session before it waits for the next session
BUDGET_SEC = 600     # `market.py auto`: no stock is started after this
IST = ZoneInfo(M.MARKETS["in"]["tz"])

_last = {}  # host -> time of its last request


def _wait(host, gap):
    """Space requests to one host `gap` seconds apart (Trendvue's and screener.in's requests interleave)."""
    pause = _last.get(host, 0) + gap - time.monotonic()
    if pause > 0:
        time.sleep(pause)
    _last[host] = time.monotonic()


def _norm(sym):  # TradingView writes NSE's "-" as "_" (BAJAJ_AUTO) and keeps "&" (M&M)
    return re.sub(r"[^A-Z0-9]", "_", sym.upper())


def _day(ts, tz=IST):
    return datetime.fromtimestamp(ts, tz).date().isoformat() if ts else None


def _r(v, n=2):
    return None if v is None else round(v, n)


# ---- the screen (TradingView) -------------------------------------------------------------------------------------

def fetch_screen():
    """(rows, how many matched): every NSE stock passing the screen, largest first."""
    body = {
        "markets": ["india"],
        "options": {"lang": "en"},
        "filter": [
            {"left": "type", "operation": "equal", "right": "stock"},
            {"left": "exchange", "operation": "equal", "right": EXCHANGE},
            {"left": "market_cap_basic", "operation": "greater", "right": MIN_MCAP_CR * 1e7},
            {"left": "earnings_per_share_diluted_yoy_growth_fq", "operation": "greater", "right": MIN_EPS_YOY},
            {"left": "total_revenue_yoy_growth_fq", "operation": "greater", "right": MIN_REV_YOY},
        ],
        "columns": COLUMNS,
        "sort": {"sortBy": "market_cap_basic", "sortOrder": "desc"},
        "range": [0, 5000],
    }
    data = M.fetch_json(SCAN_URL, body=body)
    rows = [dict(zip(COLUMNS, r["d"])) for r in data.get("data") or []]
    if not rows:
        raise RuntimeError("TradingView's screener returned no stocks; stored screen left unchanged")
    return rows, data.get("totalCount", len(rows))


def _session(con):
    """The latest final India session: the screen is dated by it (it's fetched after that session's close)."""
    return con.execute("SELECT MAX(snap_date) AS d FROM snapshots WHERE provisional = 0").fetchone()["d"]


def take_screen(con, session):
    rows, matched = fetch_screen()
    known = {}  # Trendvue's symbol, sector and industry from the latest India snapshot (NSE first)
    sid = con.execute("SELECT id FROM snapshots WHERE snap_date = (SELECT MAX(snap_date) FROM snapshots)").fetchone()
    if sid:
        for r in con.execute("SELECT symbol, exchange, sector, industry FROM stock_values WHERE snapshot_id = ?"
                             " ORDER BY exchange = 'NSE'", (sid["id"],)):
            known[_norm(r["symbol"])] = dict(r)
    stocks, excluded = [], []
    for r in rows:
        if _is_unit(r):
            excluded.append(r["name"])
            continue
        k = known.get(_norm(r["name"]), {})
        close, high = r.get("close"), r.get("price_52_week_high")
        mcap, rev = r.get("market_cap_basic"), r.get("total_revenue_fq")
        stocks.append({
            "symbol": k.get("symbol") or r["name"].replace("_", "-"), "company": r.get("description"), "exchange": EXCHANGE,
            "sector": k.get("sector") or r.get("sector"), "industry": k.get("industry") or r.get("industry"),
            "close": _r(close), "change_1d": _r(r.get("change")), "change_1w": _r(r.get("Perf.W")),
            "change_1m": _r(r.get("Perf.1M")),
            "from_high": _r((close / max(high, close) - 1) * 100) if close and high else None,
            "mcap": round(mcap / 1e7, 1) if mcap else None,
            "eps_yoy": _r(r.get("earnings_per_share_diluted_yoy_growth_fq"), 1),
            "rev_yoy": _r(r.get("total_revenue_yoy_growth_fq"), 1),
            "eps_q": _r(r.get("earnings_per_share_diluted_fq")), "rev_q": round(rev / 1e7) if rev else None,
            "eps_ttm": _r(r.get("earnings_per_share_diluted_ttm")), "pe": _r(r.get("price_earnings_ttm"), 1),
            "quarter_end": _day(r.get("fiscal_period_end_fq"), timezone.utc),
            "results": _day(r.get("earnings_release_date")), "next_results": _day(r.get("earnings_release_next_date")),
        })
    # freshest results first (the newest qualifiers), then the fastest EPS growth
    stocks.sort(key=lambda st: (st["results"] or "", st["eps_yoy"] or 0), reverse=True)
    data = {"criteria": {"exchange": EXCHANGE, "min_mcap_cr": MIN_MCAP_CR, "min_eps_yoy": MIN_EPS_YOY,
                         "min_rev_yoy": MIN_REV_YOY},
            "matched": matched, "excluded": excluded, "stocks": stocks}
    digest = M._digest(data)
    have = con.execute("SELECT data_hash FROM fundamentals WHERE snap_date = ?", (session,)).fetchone()
    if have and have["data_hash"] == digest:
        return {"screen_stored": False, "stocks": len(stocks)}
    with con:
        # older sessions keep only their symbols (which stocks were listed), so the table stays small
        for r in con.execute("SELECT snap_date, data FROM fundamentals WHERE snap_date < ?", (session,)).fetchall():
            old = json.loads(r["data"])
            if "stocks" in old:
                con.execute("UPDATE fundamentals SET data = ? WHERE snap_date = ?",
                            (json.dumps({"symbols": [st["symbol"] for st in old["stocks"]]}), r["snap_date"]))
        con.execute("INSERT OR REPLACE INTO fundamentals (snap_date, fetched_at, data_hash, data) VALUES (?, ?, ?, ?)",
                    (session, datetime.now().isoformat(timespec="seconds"), digest, json.dumps(data)))
        listed = [st["symbol"] for st in stocks] or [""]  # charts of stocks no longer listed are dropped
        con.execute(f"DELETE FROM fund_charts WHERE symbol NOT IN ({', '.join('?' * len(listed))})", listed)
    return {"screen_stored": True, "stocks": len(stocks), "excluded": len(excluded)}


# ---- the charts: price (Trendvue) and PE vs TTM EPS (screener.in) -------------------------------------------------

def _weekly(daily):
    """Trendvue's weekly bars, built from its daily ones (checked to match /api/eod?timeframe=weekly exactly): each
    week dated by its last session, with that session's (daily) EMAs; a weekend special session (a budget-day
    Saturday, Muhurat Sunday) counts in the following week."""
    weeks, key = [], None
    for b in daily:
        d = date.fromisoformat(b[0])
        k = (d + timedelta(days=2 if d.weekday() >= 5 else 0)).isocalendar()[:2]
        if k != key:
            weeks.append(list(b))
            key = k
            continue
        w = weeks[-1]
        hi, lo = [v for v in (w[2], b[2]) if v is not None], [v for v in (w[3], b[3]) if v is not None]
        w[0], w[2], w[3], w[4] = b[0], max(hi) if hi else None, min(lo) if lo else None, b[4]
        w[5] = (w[5] or 0) + (b[5] or 0)
        w[6:] = b[6:]
    return weeks


def _bars(symbol):
    """Daily and weekly chart bars (the last CHART_BARS of each) and their highest-volume labels, from one request:
    10 years of daily bars, as the Technical setups page's labels use."""
    _wait("trendvue", TRENDVUE_GAP)
    long = M._bars(symbol, "daily", M.HV_HISTORY["daily"])
    if not long:
        raise RuntimeError(f"Trendvue has no bars for {symbol}")
    week = _weekly(long)
    return {"daily": long[-M.CHART_BARS:], "weekly": week[-M.CHART_BARS:],
            "hv": {"daily": M._hv_labels(long, "daily"), "weekly": M._hv_labels(week, "weekly")}}


class ScreenerBlocked(Exception):
    """screener.in refused (429/403): no more screener requests this run."""


def _screener_json(url):
    _wait("screener", SCREENER_GAP)
    try:
        return M.fetch_json(url, retries=1)
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            raise ScreenerBlocked(f"screener.in answered {e.code}") from e
        raise


def _screener_id(con, symbol, today):
    """(company id, its default page's URL) on screener.in, looked up by NSE symbol and cached; (None, None) if
    screener has no page under that symbol. Its default page is the consolidated one when the company reports one."""
    r = con.execute("SELECT company_id, url, checked FROM screener_ids WHERE symbol = ?", (symbol,)).fetchone()
    if r and (date.fromisoformat(today) - date.fromisoformat(r["checked"])).days < ID_MAX_AGE:
        return r["company_id"], r["url"]
    hits = _screener_json(SCREENER_SEARCH.format(urllib.parse.quote(symbol, safe=""))) or []
    hit = next((h for h in hits if h.get("id") and urllib.parse.unquote(h.get("url", "")).split("/")[2:3] == [symbol]), None)
    cid, url = (hit["id"], urllib.parse.urljoin("https://www.screener.in/", hit["url"])) if hit else (None, None)
    with con:
        con.execute("INSERT OR REPLACE INTO screener_ids (symbol, company_id, url, checked) VALUES (?, ?, ?, ?)",
                    (symbol, cid, url, today))
    return cid, url


def _valuation(con, symbol, today):
    """screener.in's PE chart for the last VAL_DAYS: PE (weekly, and the latest session) and TTM EPS (a point per
    change), consolidated when that's the company's default page. None if screener doesn't know the stock."""
    cid, url = _screener_id(con, symbol, today)
    if not cid:
        return None
    consolidated = "/consolidated/" in url
    d = _screener_json(SCREENER_CHART.format(cid, VAL_DAYS, "&consolidated=true" if consolidated else ""))
    sets = {s.get("metric"): s.get("values") or [] for s in d.get("datasets") or []}
    num = lambda v: None if v in (None, "") else float(v)
    return {"pe": [[dt, num(v)] for dt, v in sets.get("Price to Earning", []) if num(v) is not None],
            "eps": [[dt, num(v)] for dt, v in sets.get("EPS", []) if num(v) is not None],
            "url": url, "consolidated": consolidated, "at": today}


def _financials(symbol, session):
    """Trendvue's financials, as its stock page's Financials charts use them (₹ crore): yearly [year, month the year
    ends, sales, net profit, net profit margin %, total debt] and quarterly [quarter, month it ends ("Sep 2026"), sales,
    net profit], oldest first. Empty lists if Trendvue has no statements for the stock."""
    _wait("trendvue", TRENDVUE_GAP)
    try:
        f = (M.fetch_json(FIN_URL.format(urllib.parse.quote(symbol, safe=""))).get("parts") or {}).get("financials") or {}
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        f = {}
    f = f.get("value", f)  # (the page's API wraps it in "value")
    return {"annual": [[r.get("Year"), r.get("Month"), r.get("Sales"), r.get("Net Profit"), r.get("NPM%"), r.get("Total Debt")]
                       for r in f.get("annual_data") or []],
            "quarterly": [[r.get("Quarter"), r.get("Result_Month"), r.get("Sales"), r.get("Net Profit")]
                          for r in f.get("quarterly_data") or []],
            "at": session}


def _val_due(val, st, today):
    """Whether a stock's PE history (or financials) is due again: after VAL_MAX_AGE days, or daily for
    VAL_AFTER_RESULTS days after its results."""
    if not val:
        return True
    age = (date.fromisoformat(today) - date.fromisoformat(val["at"])).days
    fresh_results = st.get("results") and st["results"] >= (date.fromisoformat(val["at"]) - timedelta(days=VAL_AFTER_RESULTS)).isoformat()
    return age >= VAL_MAX_AGE or bool(fresh_results and age >= 1)


def _todo(con, session, stocks):
    """[(stock, its stored row, needs bars, needs PE history, needs financials)] for the stocks with anything due,
    the ones without a chart first, then in the list's order."""
    rows = {r["symbol"]: r for r in con.execute("SELECT * FROM fund_charts")}
    out = []
    for st in stocks:
        r = rows.get(st["symbol"])
        if r and r["fail_session"] == session and r["fails"] >= MAX_FAILS:
            continue
        rec = json.loads(r["data"]) if r and r["data"] else {}
        val = rec.get("val")
        bars = not r or not r["data"] or (r["session"] or "") < session
        v = not (r and r["val_fail"] == session) and _val_due(val, st, session) \
            and not (r and r["data"] and val is None and r["val_at"] == session)  # screener has no page: once a session
        fin = rec.get("fin_fail") != session and _val_due(rec.get("fin"), st, session)
        if bars or v or fin:
            out.append((st, r, bars, v, fin))
    return sorted(out, key=lambda t: t[1] is not None and bool(t[1]["data"]))


def fetch_chart(con, st, session, row=None, bars=True, val=True, fin=True, screener_ok=True):
    """Fetch and store one stock's charts. Returns whether screener.in may still be asked this run."""
    sym, now = st["symbol"], datetime.now().isoformat(timespec="seconds")
    old = json.loads(row["data"]) if row and row["data"] else {}
    try:
        rec = {**old, **(_bars(sym) if bars or not old else {})}
    except Exception as e:
        fails = (row["fails"] if row and row["fail_session"] == session else 0) + 1
        with con:
            con.execute("INSERT INTO fund_charts (symbol, fails, fail_session) VALUES (?, ?, ?) ON CONFLICT(symbol)"
                        " DO UPDATE SET fails = excluded.fails, fail_session = excluded.fail_session", (sym, fails, session))
        print(f"[fundamentals] {sym} bars failed ({fails}/{MAX_FAILS}): {e}", file=sys.stderr)
        return screener_ok
    if fin:
        try:
            rec["fin"] = _financials(sym, session)
            rec.pop("fin_fail", None)
        except Exception as e:  # the old ones stay; tried again next session
            print(f"[fundamentals] {sym} financials failed: {e}", file=sys.stderr)
            rec["fin_fail"] = session
    rec["val"], val_at, val_fail = old.get("val"), row["val_at"] if row else None, None
    if val and screener_ok:
        try:
            rec["val"], val_at = _valuation(con, sym, session), session
        except ScreenerBlocked as e:
            print(f"[fundamentals] {e}: no more PE histories this run", file=sys.stderr)
            screener_ok, val_fail = False, session
        except Exception as e:
            print(f"[fundamentals] {sym} PE history failed: {e}", file=sys.stderr)
            val_fail = session
    with con:
        con.execute("INSERT OR REPLACE INTO fund_charts (symbol, session, fetched_at, val_at, val_fail, fails, fail_session,"
                    " data) VALUES (?, ?, ?, ?, ?, 0, NULL, ?)",
                    (sym, session if bars or not old else row["session"], now, val_at, val_fail,
                     json.dumps(rec, separators=(",", ":"))))
    return screener_ok


def take(con, budget=None, force=False):
    """The screen, if this session's isn't stored (or `force`), then the charts that are due, until `budget` runs out."""
    session = _session(con)
    if not session:
        return {"stored": False, "reason": "No final India session stored yet."}
    out = {"stored": False, "date": session}
    have = con.execute("SELECT snap_date FROM fundamentals ORDER BY snap_date DESC LIMIT 1").fetchone()
    if force or not have or have["snap_date"] < session:
        res = take_screen(con, session)
        out.update(res, stored=res["screen_stored"])
    stocks = _latest(con)[1]
    todo, start, done, screener_ok = _todo(con, session, stocks), time.monotonic(), 0, True
    for st, row, bars, val, fin in todo:
        if budget is not None and time.monotonic() - start >= budget:
            break
        if not bars and not fin and not screener_ok:  # only its PE history was due, and screener.in has refused
            continue
        screener_ok = fetch_chart(con, st, session, row, bars, val, fin, screener_ok)
        done += 1
    left = len(_todo(con, session, stocks))
    out.update(stored=out["stored"] or done > 0, charts_done=done, charts_left=left)
    return out


def due(con):
    """Outside India's market hours (so the charts never hold up the live refreshes), after the latest final India
    session: its screen isn't stored yet, or some of its charts are due."""
    session = _session(con)
    if not session or M.in_market_hours(None, "in"):
        return False
    snap, stocks = _latest(con)
    return not snap or snap < session or bool(_todo(con, session, stocks))


# ---- for the page -------------------------------------------------------------------------------------------------

def _latest(con):
    r = con.execute("SELECT snap_date, data FROM fundamentals ORDER BY snap_date DESC LIMIT 1").fetchone()
    return (r["snap_date"], json.loads(r["data"])["stocks"]) if r else (None, [])


def _eps_quarters(eps):
    """screener.in's TTM EPS points ([date, value], oldest first) as one value a quarter: a point within
    EPS_REVISION_DAYS of a quarter's first one is a revision and replaces it."""
    qs, first = [], None
    for dt, v in eps or []:
        if v is None:
            continue
        d = date.fromisoformat(dt[:10])
        if first is not None and (d - first).days < EPS_REVISION_DAYS:
            qs[-1] = v
        else:
            qs.append(v)
            first = d
    return qs


def _eps_high(eps):
    """True if the latest TTM EPS is a profit and the highest of the last EPS_HIGH_QUARTERS quarters' (a tie counts;
    with fewer quarters, a recent listing or gaps in screener's data, of those there are), False if not, None with no
    EPS history (no PE history from screener.in)."""
    qs = _eps_quarters(eps)[-EPS_HIGH_QUARTERS:]
    if not qs:
        return None
    return qs[-1] > 0 and qs[-1] >= max(qs)


def screen(con):
    """The latest screen for the page ({"date": None} if none): its stocks whose latest TTM EPS is at a
    EPS_HIGH_QUARTERS-quarter high (_eps_high; the stored screen keeps them all, as their charts, which hold the EPS
    history, are fetched for every one), each with `new` (not in the screen the session before), `chart` (its charts
    are stored) and its NSE circuit/F&O flags. `eps_high` says how many were left out: `missed` (not at a high, or no
    EPS history) and `pending` (charts not fetched yet: they may join when they are)."""
    r = con.execute("SELECT * FROM fundamentals ORDER BY snap_date DESC LIMIT 1").fetchone()
    if not r:
        return {"date": None, "stocks": []}
    data = json.loads(r["data"])
    prev = con.execute("SELECT data FROM fundamentals WHERE snap_date < ? ORDER BY snap_date DESC LIMIT 1",
                       (r["snap_date"],)).fetchone()
    before = None
    if prev:
        p = json.loads(prev["data"])
        before = set(p.get("symbols") or [st["symbol"] for st in p.get("stocks", [])])
    eps = {x[0]: json.loads(x[1]) if x[1] else None
           for x in con.execute("SELECT symbol, json_extract(data, '$.val.eps') FROM fund_charts WHERE data IS NOT NULL")}
    kept = [st for st in data["stocks"] if _eps_high(eps.get(st["symbol"]))]
    pending = sum(st["symbol"] not in eps for st in data["stocks"])
    data["eps_high"] = {"quarters": EPS_HIGH_QUARTERS, "missed": len(data["stocks"]) - len(kept) - pending, "pending": pending}
    data["stocks"] = kept
    flags = M.circuit_flags(con, [st["symbol"] for st in kept])
    for st in kept:
        st.update(flags.get(st["symbol"], {}), new=before is not None and st["symbol"] not in before,
                  chart=st["symbol"] in eps)
    return {"date": r["snap_date"], "fetched_at": r["fetched_at"], "circuits_as_of": M.circuits_as_of(con),
            "bar_fields": M.BAR_FIELDS, **data}


def chart(con, symbol):
    """One stock's charts for the page, or None: daily and weekly bars, highest-volume labels, `fin` (Trendvue's
    financials) and `val`, screener.in's PE and TTM EPS with the PE carried on to the latest daily bar (its close / the
    latest TTM EPS), so it's current between the weekly fetches."""
    r = con.execute("SELECT data FROM fund_charts WHERE symbol = ? AND data IS NOT NULL", (symbol,)).fetchone()
    if not r:
        return None
    rec = json.loads(r["data"])
    rec.pop("fin_fail", None)
    val = rec.get("val")
    if val and val["pe"] and val["eps"] and val["eps"][-1][1] > 0:
        last, eps = val["pe"][-1][0], val["eps"][-1][1]
        val["pe"] += [[b[0], round(b[4] / eps, 1)] for b in rec["daily"] if b[0] > last and b[4]]
    return {"symbol": symbol, **rec}


def chart_now(con, symbol):
    """The local server's fallback for a listed stock whose charts aren't stored yet: fetch them now."""
    snap, stocks = _latest(con)
    st = next((s for s in stocks if s["symbol"] == symbol), None)
    if not st:
        return None
    row = con.execute("SELECT * FROM fund_charts WHERE symbol = ?", (symbol,)).fetchone()
    fetch_chart(con, st, _session(con) or snap, row)
    return chart(con, symbol)
