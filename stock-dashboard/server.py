"""Composition root: build every object once, connect them, start the server.

Run ``python server.py`` (or double-click ``run-dashboard.command``) and open
the printed address.
"""

from __future__ import annotations

import logging
import threading

from app.http_handler import DashboardServer
from config import Settings
from core.backtest import Backtester, HistoricalDataset, HistoryBuilder
from core.prediction import NextSessionForecaster
from core.providers import build_provider
from core.service import ForecastService
from core.storage import MarketStore
from core.trading_calendar import TradingCalendar


def main() -> None:
    """Start the dashboard on 127.0.0.1 and serve until interrupted.

    Example:
        >>> main()  # prints http://127.0.0.1:18765/
    """
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    settings = Settings.from_args()

    # The Yahoo store holds the default catalog; Alpaca gets display names from it.
    catalog = MarketStore(settings.database_path('yahoo'))
    provider = build_provider(settings, lookup=catalog.instrument)
    store = MarketStore(settings.database_path(provider.key))
    store.merge_catalog(catalog.instruments())

    forecaster = NextSessionForecaster()  # one instance, shared by the live service and the backtest
    service = ForecastService(store, provider, TradingCalendar(), forecaster)
    history = HistoryBuilder(HistoricalDataset(settings.kaggle_dir), Backtester(forecaster), settings.history_dir)
    threading.Thread(target=history.ensure_fresh, name='history-build', daemon=True).start()

    with DashboardServer(('127.0.0.1', settings.port), service, history, settings.page_path, settings.static_dir) as server:
        logging.getLogger(__name__).info('using %s', provider.name)
        print(f'http://127.0.0.1:{server.server_port}/', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
