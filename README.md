# Next-Day Range Forecast

A local dashboard that predicts the next trading day's price range (amplitude, `100 × (high − low) / previous close`) for US stocks and ETFs with a random forest. It has two views:

- **Live forecast:** downloads about two years of daily bars from Yahoo Finance or Alpaca, caches them in SQLite, trains a forest per symbol and forecasts the next session. The page refreshes every minute; you can add any US stock or ETF symbol.
- **Historical backtest:** a 2015–2017 out-of-sample evaluation on six symbols (AAPL, MSFT, AMZN, SPY, QQQ, IWM), comparing the forest with two naive baselines (the 5-day average range and the previous day's range) by MAE and RMSE.

Both views show the first three trees of the forest; the live view highlights the path the latest input takes.

## Requirements

- Python **3.11 or newer**
- macOS with Python from python.org: run `/Applications/Python 3.x/Install Certificates.command` once, or every HTTPS request fails with a certificate error

## Run

Double-click `stock-dashboard/run-dashboard.command` (macOS), or:

```sh
cd stock-dashboard
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python server.py
```

Then open the printed address, by default <http://127.0.0.1:18765/>. The page needs the server; opening the HTML file directly does not work. The server binds to 127.0.0.1 only.

Options: `--port 8000`, and `--provider auto|yahoo|alpaca` (default `auto`: Alpaca when keys are set, otherwise Yahoo).

### Alpaca keys (optional)

Create Paper API keys at [Alpaca](https://alpaca.markets/learn/start-paper-trading), then:

```sh
cd stock-dashboard
cp .env.example .env    # then fill in both values
```

`.env` is git-ignored. Automatic and Alpaca modes require a complete key pair when any Alpaca credential is set. Explicit Yahoo mode skips Alpaca configuration. Restart the server after editing `.env`.

### API and data sources

| Caller | Interface | Owner and purpose |
| --- | --- | --- |
| Dashboard browser | `GET /api/instruments`, `POST /api/instruments` | This project's local Python server returns or adds a ticker. |
| Dashboard browser | `GET /api/forecast?symbol=AAPL`, `POST /api/refresh` | This project's local Python server returns a next-session forecast or requests fresh bars. |
| Dashboard browser or tools | `GET /api/history/status` | This project's local Python server reports whether the History files are missing, building, ready or failed. |
| Dashboard browser | `GET /static/history/{backtest,quotes,models}.json` | This project's local Python server provides the precomputed Kaggle backtest. |
| Python Yahoo adapter | `GET https://query1.finance.yahoo.com/v8/finance/chart/{symbol}` | Yahoo Finance chart endpoint for daily U.S. stock and ETF bars. Yahoo is the default without Alpaca credentials. |
| Python Alpaca adapter | `GET https://data.alpaca.markets/v2/stocks/bars` | Alpaca Market Data API for daily stock bars using the SIP feed and a configured Alpaca key pair. |

### Historical data

The backtest reads six files from the Kaggle [Huge Stock Market Dataset](https://www.kaggle.com/datasets/borismarjanovic/price-volume-data-for-all-us-stocks-etfs) by Boris Marjanovic (CC0), placed at:

```
stock-dashboard/data/kaggle/stocks/{aapl,msft,amzn}.us.txt
stock-dashboard/data/kaggle/etfs/{spy,qqq,iwm}.us.txt
```

The generated results are committed in `stock-dashboard/app/static/history/`, so the History view works without the Kaggle files. When the files are present, the server rebuilds the results at startup whenever the data, the pipeline code, the model settings or the library versions change (a few seconds).

## Project layout

```
stock-dashboard/
├── core/                      domain logic, never imports the web layer
│   ├── models.py              Bar, Instrument, MarketError, normalize_symbol
│   ├── trading_calendar.py    TradingCalendar (NYSE sessions, 20-minute close buffer)
│   ├── storage.py             MarketStore (SQLite: instruments, bars, sync_status)
│   ├── prediction.py          NextSessionForecaster: features, training_table, fit, explain, forecast
│   ├── backtest.py            HistoricalDataset, Backtester, HistoryBuilder
│   ├── service.py             ForecastService: when to sync, what to store, when to retrain
│   └── providers/
│       ├── __init__.py        build_provider(): picks Yahoo or Alpaca from the settings
│       ├── provider.py        PriceProvider abstract base class: fetch() and the shared finish() step
│       ├── http.py            JsonHttpClient: HTTP, JSON decoding, error mapping, logging
│       ├── yahoo.py           YahooFinance(PriceProvider)
│       └── alpaca.py          AlpacaDaily(PriceProvider), AlpacaCredentials
├── app/                       standard-library HTTP server, page, CSS, JS and history files
├── data/kaggle/               Kaggle price files for the backtest
├── data/.live/                live SQLite caches (git-ignored)
├── config.py                  Settings: command-line options, paths, Alpaca keys from .env
├── server.py                  composition root: builds every object and starts the server
├── .env                       your Alpaca keys (git-ignored; create it from .env.example)
├── .env.example               the key names with blank values (committed)
└── tests/                     pytest suite, one file per module
```

## Architecture

Requests flow down through two layers. `core/` holds all domain logic and never imports the web layer; `app/` only translates HTTP into service calls. `server.py` is the composition root: it creates every object once at startup and passes it in through constructors, so no class builds its own dependencies.

```mermaid
flowchart TD
    browser["Browser<br/>index.html + dashboard.js"]

    subgraph app["app/ · web layer, standard library only"]
        server["DashboardServer<br/>extends ThreadingHTTPServer"]
        handler["RequestHandler<br/>route table · JSON errors · /static/ guard"]
    end

    subgraph core["core/ · domain logic"]
        service["ForecastService<br/>sync policy · freshness · model cache"]
        history["HistoryBuilder<br/>fingerprint · rebuild when stale"]
        backtester["Backtester<br/>yearly walk-forward"]
        dataset["HistoricalDataset<br/>load + clean with pandas"]
        forecaster["NextSessionForecaster<br/>features · fit · explain"]
        provider["PriceProvider (abstract)<br/>YahooFinance · AlpacaDaily inherit"]
        client["JsonHttpClient<br/>HTTP · error mapping · logging"]
        store["MarketStore<br/>SQLite cache"]
        calendar["TradingCalendar<br/>NYSE sessions"]
    end

    apis[("Yahoo Finance /<br/>Alpaca data API")]
    sqlite[("data/.live/*.sqlite3")]
    kaggle[("data/kaggle/*.us.txt")]
    files[("app/static/history/*.json")]

    browser -- "JSON over HTTP, 127.0.0.1" --> handler
    server -. holds .-> service
    server -. holds .-> history
    handler --> service
    handler --> history
    service --> provider
    service --> store
    service --> calendar
    service --> forecaster
    history --> backtester
    history --> dataset
    backtester --> forecaster
    provider --> client
    client --> apis
    store --> sqlite
    dataset --> kaggle
    history --> files
    browser -- "fetch /static/history/" --> files
```

`ForecastService` and `Backtester` receive the **same** `NextSessionForecaster` instance, so the live forecast and the backtest use one feature definition and one set of forest settings.

### A live forecast request

`GET /api/forecast?symbol=AAPL`, sent by the page every 60 seconds:

1. `RequestHandler` passes the symbol to `ForecastService.forecast()`, which normalizes it and takes that symbol's lock.
2. `TradingCalendar` gives the latest completed session: NYSE close plus 20 minutes.
3. If a sync is due (forced, or the last one is 5+ minutes old with no failure in the last 5 minutes), the provider fetches about two years of bars. Only completed sessions are saved. `MarketStore` raises the data revision only if a bar was new or changed.
4. If the fetch fails but cached bars exist, the cached forecast is returned and marked `cached` or `delayed`.
5. The service reads the latest 505 bars. If the `(revision, latest session)` pair has no cached model, it checks that the last 23 sessions match the NYSE calendar. It aligns the rest of the training history to the same calendar, discards rows whose features or target cross missing bars, and fits a 200-tree forest if enough rows remain.
6. The handler returns the forecast, prices and freshness as JSON. Errors become `{"error": code}` with the matching HTTP status.

### Historical (static) data

The History view reads three pre-built JSON files instead of calling the API. `HistoryBuilder` keeps them up to date on a background thread at startup, so the server answers requests right away:

1. **Check.** `HistoryBuilder.fingerprint()` hashes the six Kaggle files, `backtest.py`, `prediction.py`, the forecaster's settings, the symbols, the years and the scikit-learn, pandas and NumPy versions. A matching manifest and a complete set of history files skip regeneration.
2. **Load and clean.** `HistoricalDataset` reads each file with pandas, sorts by date, drops repeated dates and rows with impossible prices. Zero-volume rows are kept, because volume is not a model input and dropping them would leave gaps in the rolling windows.
3. **Evaluate.** `Backtester` builds features on the full history, labels each row with the session it predicts, and for each of 2015, 2016 and 2017 trains on every earlier day from 2010 (an expanding walk-forward), then predicts that year. Each row keeps the actual range, the forest's forecast and two baselines: the 5-day average and the previous day's range.
4. **Write.** The results go to `app/static/history/` as `backtest.json` (per-day actuals and forecasts), `quotes.json` (prices for the candlestick chart) and `models.json` (training windows and the first three trees per year). Each file is written to a temporary name and moved into place; `manifest.json` is written last, so an interrupted build is redone on the next start.
5. **Serve.** The page fetches the three files from `/static/history/` and computes every statistic in the browser: MAE and RMSE for the heatmap and summary table, the rolling 30-day MAE, the calibration and volatility-lag phase plots, the residual histogram and the `describe()`-style summary statistics. `quotes.json` feeds the candlestick chart and `models.json` the tree explorer. The browser loads history when selected and retries while a first build is running (the server answers `503 history_building`). The live view initializes independently of history.

The Kaggle files and the generated files are both committed, so a fresh clone can serve the History view immediately and rebuild it from source. If the Kaggle files are ever missing, the existing generated files are kept as they are.

## Tests

```sh
cd stock-dashboard
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest -q --cov=core --cov=app --cov=config --cov-report=term-missing
```

Backtest tests that need the Kaggle files are skipped when the files are absent.
