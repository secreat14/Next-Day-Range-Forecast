"""One place for fetching JSON over HTTPS and mapping failures to MarketError."""

from __future__ import annotations

from collections.abc import Callable, Mapping
import json
import logging
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from core.models import MarketError


log = logging.getLogger(__name__)


class JsonHttpClient:
    """Fetches a JSON document and turns every failure into a ``MarketError``.

    The real cause (an HTTP status, a certificate error, a timeout) is logged
    before it is mapped to a short code, so a failure is never silent. Only the
    host and path are logged; request headers, which may carry API keys, are not.

    Args:
        timeout: Seconds to wait for the server.
        opener: Function that opens a request; tests pass a fake.
        max_bytes: Largest response body read.

    Example:
        >>> client = JsonHttpClient(timeout=5)
        >>> client.get(Request('https://example.com/data.json'))
        {'ok': True}
    """

    def __init__(self, timeout: float = 12, opener: Callable[..., Any] = urlopen, max_bytes: int = 2_000_000) -> None:
        self.timeout = timeout
        self.opener = opener
        self.max_bytes = max_bytes

    def get(self, request: Request, status_errors: Mapping[int, tuple[str, int]] | None = None) -> Any:
        """Send the request and decode the JSON response.

        Args:
            request: The prepared request.
            status_errors: HTTP status to ``(code, status)`` for the error to
                raise, for example ``{404: ('symbol_not_found', 404)}``. Other
                HTTP errors become ``provider_unavailable`` (503).

        Returns:
            The decoded JSON value.

        Raises:
            MarketError: The mapped code for an HTTP error status, or
                ``provider_unavailable`` for network, TLS, timeout or JSON errors.

        Example:
            >>> client.get(request, {401: ('invalid_api_keys', 401)})
            {'bars': {...}}
        """
        where = f'{request.host}{request.selector.split("?")[0]}'
        try:
            with self.opener(request, timeout=self.timeout) as response:
                return json.loads(response.read(self.max_bytes))
        except HTTPError as error:
            log.warning('HTTP %s from %s', error.code, where)
            code, status = (status_errors or {}).get(error.code, ('provider_unavailable', 503))
            raise MarketError(code, status) from error
        except (OSError, ValueError) as error:
            log.warning('request to %s failed: %s', where, error)
            raise MarketError('provider_unavailable') from error
