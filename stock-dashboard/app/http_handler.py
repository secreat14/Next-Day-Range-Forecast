"""HTTP routes for the dashboard, built on the standard library's ``http.server``.

Handlers only translate HTTP: read the input, call one service method, write
JSON. Business rules live in ``core``.
"""

from __future__ import annotations

from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import mimetypes
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from core.backtest import HistoryBuilder
from core.models import MarketError
from core.service import ForecastService


log = logging.getLogger(__name__)

MAX_BODY_BYTES = 1024


class DashboardServer(ThreadingHTTPServer):
    """HTTP server that holds the services its request handlers use.

    Args:
        address: ``(host, port)``; port 0 picks a free port.
        service: The live forecast service.
        history: Builder of the History view's files.
        page: The HTML page served at ``/``.
        static_dir: Folder served under ``/static/``.

    Example:
        >>> with DashboardServer(('127.0.0.1', 0), service, history, page, static_dir) as server:
        ...     server.serve_forever()
    """

    daemon_threads = True  # Ctrl+C does not wait for open connections

    def __init__(self, address: tuple[str, int], service: ForecastService, history: HistoryBuilder,
                 page: Path, static_dir: Path) -> None:
        super().__init__(address, RequestHandler)
        self.service = service
        self.history = history
        self.page = page
        self.static_dir = static_dir


class RequestHandler(BaseHTTPRequestHandler):
    """Routes requests to the services held by ``DashboardServer``.

    Example:
        >>> urlopen('http://127.0.0.1:18765/api/instruments').status
        200
    """

    server: DashboardServer

    def do_GET(self) -> None:
        """Serve the page, static files and read-only API routes.

        Example:
            >>> urlopen(f'{base}/api/forecast?symbol=AAPL').status
            200
        """
        url = urlsplit(self.path)
        if url.path.startswith('/static/'):
            self.static_file(url.path.removeprefix('/static/'))
            return
        routes: dict[str, Callable[[], None]] = {
            '/': lambda: self.write(self.server.page.read_bytes(), 'text/html; charset=utf-8'),
            '/api/instruments': lambda: self.api(self.server.service.catalog),
            '/api/forecast': lambda: self.api(
                lambda: self.server.service.forecast(parse_qs(url.query).get('symbol', [None])[0])
            ),
            '/api/history/status': lambda: self.api(lambda: {'state': self.server.history.state}),
        }
        routes.get(url.path, self.not_found)()

    def do_POST(self) -> None:
        """Serve the API routes that change state.

        Example:
            >>> post(f'{base}/api/refresh', {'symbol': 'AAPL'}).status
            200
        """
        routes: dict[str, Callable[[], None]] = {
            '/api/instruments': lambda: self.api(lambda: self.server.service.add(self.read_symbol())),
            '/api/refresh': lambda: self.api(lambda: self.server.service.forecast(self.read_symbol(), force=True)),
        }
        routes.get(urlsplit(self.path).path, self.not_found)()

    def api(self, action: Callable[[], Any]) -> None:
        """Run a service call and send its result as JSON.

        ``MarketError`` keeps its own status. Any other exception is logged
        with its traceback and sent as 500 ``internal_error``, so the browser
        always gets a JSON answer.

        Args:
            action: The service call.

        Example:
            >>> handler.api(service.catalog)
        """
        try:
            self.write_json(action())
        except MarketError as error:
            self.write_json({'error': error.code}, error.status)
        except Exception:
            log.exception('unhandled error on %s %s', self.command, self.path)
            self.write_json({'error': 'internal_error'}, 500)

    def static_file(self, relative: str) -> None:
        """Serve a file from the static folder, refusing paths that leave it.

        History files that are still being built get 503 with ``Retry-After``.

        Args:
            relative: Path after ``/static/``.

        Example:
            >>> handler.static_file('history/backtest.json')
        """
        root = self.server.static_dir.resolve()
        target = (root / relative).resolve()
        if not target.is_relative_to(root):
            self.not_found()
            return
        if not target.is_file():
            if relative.startswith('history/') and self.server.history.state == 'building':
                self.write_json({'error': 'history_building'}, 503, {'Retry-After': '5'})
            else:
                self.not_found()
            return
        content_type = mimetypes.guess_type(target.name)[0] or 'application/octet-stream'
        if content_type.startswith('text/') or content_type in {'application/json', 'application/javascript'}:
            content_type += '; charset=utf-8'
        self.write(target.read_bytes(), content_type)

    def read_symbol(self) -> object:
        """Read the ``symbol`` field of a small JSON request body.

        Returns:
            The raw value; the service normalizes and validates it.

        Raises:
            MarketError: ``invalid_request`` (400) for a non-JSON, empty,
                oversized or malformed body.

        Example:
            >>> handler.read_symbol()
            'aapl'
        """
        try:
            if self.headers.get_content_type() != 'application/json':
                raise ValueError('content type')
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= MAX_BODY_BYTES:
                raise ValueError('body size')
            return json.loads(self.rfile.read(length))['symbol']
        except (KeyError, TypeError, ValueError) as error:
            raise MarketError('invalid_request', 400) from error

    def not_found(self) -> None:
        """Send a JSON 404."""
        self.write_json({'error': 'not_found'}, 404)

    def write_json(self, value: Any, status: int = 200, headers: dict[str, str] | None = None) -> None:
        """Send a JSON response.

        Args:
            value: Any JSON-serializable value; NaN is refused.
            status: HTTP status.
            headers: Extra response headers.

        Example:
            >>> handler.write_json({'state': 'ready'})
        """
        body = json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
        self.write(body, 'application/json; charset=utf-8', status, headers)

    def write(self, body: bytes, content_type: str, status: int = 200, headers: dict[str, str] | None = None) -> None:
        """Send a response with the security headers every response carries.

        Args:
            body: Response bytes.
            content_type: The ``Content-Type`` header.
            status: HTTP status.
            headers: Extra response headers.

        Example:
            >>> handler.write(b'ok', 'text/plain')
        """
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        """Send request logs through ``logging`` at debug level instead of stderr."""
        log.debug('%s - %s', self.address_string(), format % args)
