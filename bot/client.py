
import hashlib
import hmac
import time
from urllib.parse import urlencode

import requests

from bot.logging_config import get_logger

logger = get_logger(__name__)


class BinanceAPIError(Exception):
    """Raised when Binance responds with an error payload (4xx status, or a body with a 'code')."""

    def __init__(self, message, code=None, status_code=None):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


class BinanceNetworkError(Exception):
    """Raised for connection issues, timeouts, DNS failures, etc. Basically anything before we got a response."""


class BinanceFuturesClient:
    def __init__(self, api_key: str, api_secret: str, base_url: str = "https://testnet.binancefuture.com", timeout: int = 10):
        if not api_key or not api_secret:
            raise ValueError("API key and secret are required")

        self.api_key = api_key
        self.api_secret = api_secret
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"X-MBX-APIKEY": self.api_key})

    def _sign(self, params: dict) -> str:
        query_string = urlencode(params)
        signature = hmac.new(
            self.api_secret.encode("utf-8"),
            query_string.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return f"{query_string}&signature={signature}"

    def _request(self, method: str, path: str, params: dict = None, signed: bool = False):
        params = dict(params or {})
        url = self.base_url + path

        if signed:
            params["timestamp"] = int(time.time() * 1000)
            params["recvWindow"] = params.get("recvWindow", 5000)
            query_string = self._sign(params)
            full_url = f"{url}?{query_string}"
            request_params = None
        else:
            full_url = url
            request_params = params

        logger.debug("Request: %s %s params=%s", method, path, params)

        try:
            response = self.session.request(
                method,
                full_url,
                params=request_params,
                timeout=self.timeout,
            )
        except requests.exceptions.RequestException as exc:
            logger.error("Network error calling %s: %s", path, exc)
            raise BinanceNetworkError(f"Could not reach Binance ({path}): {exc}") from exc

        try:
            data = response.json()
        except ValueError:
            data = {"raw": response.text}

        logger.debug("Response [%s]: %s", response.status_code, data)

        if response.status_code >= 400:
            code = data.get("code") if isinstance(data, dict) else None
            msg = data.get("msg") if isinstance(data, dict) else str(data)
            logger.error("Binance API error %s (code=%s): %s", response.status_code, code, msg)
            raise BinanceAPIError(msg or "Unknown API error", code=code, status_code=response.status_code)

        return data

    def ping(self):
        """Simple connectivity check, useful before trying to place a real order."""
        return self._request("GET", "/fapi/v1/ping")

    def server_time(self):
        return self._request("GET", "/fapi/v1/time")

    def place_order(self, symbol: str, side: str, order_type: str, quantity: float, price: float = None, time_in_force: str = "GTC"):
        params = {
            "symbol": symbol,
            "side": side,
            "type": order_type,
            "quantity": quantity,
        }

        if order_type == "LIMIT":
            params["price"] = price
            params["timeInForce"] = time_in_force

        return self._request("POST", "/fapi/v1/order", params=params, signed=True)

    def place_algo_order(self, symbol: str, side: str, order_type: str, quantity: float, price: float, trigger_price: float, time_in_force: str = "GTC"):
        """
        Conditional order types (STOP, STOP_MARKET, TAKE_PROFIT, etc.) no
        longer go through /fapi/v1/order. As of Binance's 2025-12-09 API
        change, they're placed through the separate Algo Order API instead
        (POST /fapi/v1/algoOrder), and the trigger price is called
        `triggerPrice` here rather than `stopPrice`.
        """
        params = {
            "algoType": "CONDITIONAL",
            "symbol": symbol,
            "side": side,
            "type": order_type,
            "quantity": quantity,
            "price": price,
            "triggerPrice": trigger_price,
            "timeInForce": time_in_force,
        }

        return self._request("POST", "/fapi/v1/algoOrder", params=params, signed=True)
