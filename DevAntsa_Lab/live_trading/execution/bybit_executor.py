"""
Bybit Executor
==============
Bybit V5 USDT Perpetual Futures API interface.
Same interface as BinanceExecutor — drop-in replacement for CFT prop firm.

Uses raw `requests` library — no extra dependencies.

Wraps the Bybit V5 API to provide:
    - Connection management (testnet vs production)
    - Market orders, conditional stop orders, amendments
    - Open positions, P&L, margin
    - Equity, daily P&L, health checks
    - OHLCV candles for indicator calculation

Config:
    BYBIT_TESTNET = True   →  api-testnet.bybit.com  (testing)
    BYBIT_TESTNET = False  →  api.bybit.com          (CFT production)

Environment variables (loaded from .env):
    BYBIT_API_KEY
    BYBIT_API_SECRET

Authentication: HMAC SHA256 signature via X-BAPI-SIGN header.

Interface compatibility:
    All public methods match BinanceExecutor exactly.
    Return dicts use Binance-compatible keys (positionAmt, algoId, status)
    so the main_loop can swap executors without code changes.
"""

from __future__ import annotations
from typing import Dict, List, Optional
import os
import logging
import hashlib
import hmac
import time
import json
import math
import requests
import pandas as pd
from dotenv import load_dotenv

from DevAntsa_Lab.live_trading.config import (
    BYBIT_TESTNET,
    BYBIT_BASE_URL,
    BYBIT_MARGIN_TYPE,
    BYBIT_ACCOUNT_TYPE,
)

load_dotenv()
logger = logging.getLogger(__name__)

# Map our internal interval strings to Bybit kline intervals.
# Bybit V5 uses: 1,3,5,15,30,60,120,240,360,720,D,W,M
INTERVAL_MAP = {
    "1": "1",
    "3": "3",
    "5": "5",
    "15": "15",
    "30": "30",
    "60": "60",
    "120": "120",
    "240": "240",
    "360": "360",
    "720": "720",
    "D": "D",
    "W": "W",
    # Also accept Binance-style strings
    "1m": "1", "3m": "3", "5m": "5", "15m": "15", "30m": "30",
    "1h": "60", "2h": "120", "4h": "240", "6h": "360",
    "8h": "480", "12h": "720", "1d": "D", "1w": "W",
}

# Request timeout in seconds
REQUEST_TIMEOUT = 10

# Bybit recv_window (ms) — how long the server accepts the request after timestamp
RECV_WINDOW = "5000"


class BybitExecutor:
    """
    Unified Bybit V5 USDT Perpetual Futures API interface.
    All exchange interaction goes through this class.

    Uses requests library with HMAC SHA256 authentication.
    Interface matches BinanceExecutor for drop-in replacement.
    """

    def __init__(self) -> None:
        self.testnet = BYBIT_TESTNET
        self.base_url = BYBIT_BASE_URL
        self.account_type = BYBIT_ACCOUNT_TYPE
        self.api_key = os.getenv("BYBIT_API_KEY")
        self.api_secret = os.getenv("BYBIT_API_SECRET")
        self._symbol_filters: Dict[str, Dict] = {}
        self._session = requests.Session()
        self._connect()

    # ── Internal Helpers ──────────────────────────────────────────────

    def _timestamp(self) -> str:
        """Current time in milliseconds as string (Bybit requires ms timestamps)."""
        return str(int(time.time() * 1000))

    def _sign(self, timestamp: str, params_str: str) -> str:
        """
        Create HMAC SHA256 signature for Bybit V5.
        Sign string = timestamp + api_key + recv_window + params_string
        """
        sign_str = timestamp + self.api_key + RECV_WINDOW + params_str
        return hmac.new(
            self.api_secret.encode("utf-8"),
            sign_str.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def _signed_headers(self, timestamp: str, params_str: str) -> Dict[str, str]:
        """Build Bybit V5 authentication headers."""
        return {
            "X-BAPI-API-KEY": self.api_key,
            "X-BAPI-SIGN": self._sign(timestamp, params_str),
            "X-BAPI-SIGN-TYPE": "2",
            "X-BAPI-TIMESTAMP": timestamp,
            "X-BAPI-RECV-WINDOW": RECV_WINDOW,
        }

    def _get(self, path: str, params: Optional[Dict] = None, signed: bool = False) -> Dict:
        """
        GET request (public or signed).
        Params go as query string.
        """
        url = f"{self.base_url}{path}"
        params = params or {}
        headers = {}

        if signed:
            ts = self._timestamp()
            query_string = "&".join(f"{k}={v}" for k, v in params.items())
            headers = self._signed_headers(ts, query_string)

        resp = self._session.get(url, params=params, headers=headers, timeout=REQUEST_TIMEOUT)
        return self._handle_response(resp)

    def _post(self, path: str, params: Optional[Dict] = None) -> Dict:
        """
        Signed POST request. Body sent as JSON (Bybit V5 requirement).
        """
        url = f"{self.base_url}{path}"
        params = params or {}
        ts = self._timestamp()
        body_str = json.dumps(params)
        headers = self._signed_headers(ts, body_str)
        headers["Content-Type"] = "application/json"

        resp = self._session.post(url, data=body_str, headers=headers, timeout=REQUEST_TIMEOUT)
        return self._handle_response(resp)

    def _handle_response(self, resp: requests.Response) -> Dict:
        """
        Parse JSON response. Raise on HTTP errors or Bybit error codes.
        Bybit returns {"retCode": 0, "retMsg": "OK", "result": {...}} on success.
        """
        data = resp.json()
        ret_code = data.get("retCode", -1)

        if ret_code != 0:
            ret_msg = data.get("retMsg", "")
            # 110043: "Set leverage not modified" — already at requested leverage
            # 110026: "Cross/isolated margin mode is not modified" — already set
            # 100028: "unified account is forbidden" — UTA manages margin automatically
            if ret_code in (110043, 110026, 100028):
                logger.debug("Bybit API (benign): %s %s", ret_code, ret_msg)
            else:
                logger.error("Bybit API error: %s %s", ret_code, ret_msg)
            raise RuntimeError(f"Bybit API error {ret_code}: {ret_msg}")

        resp.raise_for_status()
        return data.get("result", data)

    def _to_bybit_interval(self, interval: str) -> str:
        """Convert our interval string (e.g. '240') to Bybit format."""
        result = INTERVAL_MAP.get(interval)
        if result is None:
            raise ValueError(f"Unknown interval '{interval}'. Valid: {list(INTERVAL_MAP.keys())}")
        return result

    def _round_qty(self, symbol: str, qty: float) -> float:
        """Round quantity to symbol's step size."""
        filt = self._symbol_filters.get(symbol)
        if filt is None:
            logger.warning("No filters cached for %s — using raw qty", symbol)
            return qty
        step = filt.get("stepSize", 0.001)
        if step <= 0:
            return qty
        precision = int(round(-math.log10(step)))
        return round(math.floor(qty / step) * step, precision)

    def _round_price(self, symbol: str, price: float) -> float:
        """Round price to symbol's tick size."""
        filt = self._symbol_filters.get(symbol)
        if filt is None:
            return round(price, 2)
        tick = filt.get("tickSize", 0.01)
        if tick <= 0:
            return round(price, 2)
        precision = int(round(-math.log10(tick)))
        return round(math.floor(price / tick) * tick, precision)

    def _normalize_position(self, pos: Dict) -> Dict:
        """
        Normalize Bybit position to Binance-compatible format.
        Bybit uses 'size' (always positive) + 'side' ("Buy"/"Sell").
        Binance uses 'positionAmt' (signed: positive=long, negative=short).
        """
        size = float(pos.get("size", 0))
        side = pos.get("side", "")
        # Convert to signed positionAmt
        if side == "Sell":
            position_amt = -size
        else:
            position_amt = size  # "Buy" or "" (no position)

        return {
            "symbol": pos.get("symbol", ""),
            "positionAmt": str(position_amt),
            "entryPrice": pos.get("avgPrice", "0"),
            "unRealizedProfit": pos.get("unrealisedPnl", "0"),
            "leverage": pos.get("leverage", "1"),
            "positionSide": "BOTH",  # one-way mode
            # Preserve original Bybit fields
            "_bybit_side": side,
            "_bybit_size": str(size),
        }

    # ── Connection ────────────────────────────────────────────────────

    def _connect(self) -> None:
        """Validate credentials, ping API, and cache instrument info."""
        if not self.api_key or not self.api_secret:
            logger.error("BYBIT_API_KEY or BYBIT_API_SECRET not set in .env")
            return

        # Ping — check server time
        try:
            self._get("/v5/market/time")
            logger.info("Bybit V5 API reachable (%s)", self.base_url)
        except Exception as e:
            logger.error("Bybit ping failed: %s", e)
            return

        # Fetch instrument info per-symbol. The unfiltered endpoint returns
        # 500 symbols/page; without pagination SOLUSDT silently dropped
        # (2026-05-08 CB97 entry rejected with `Qty invalid`).
        our_symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
        for symbol in our_symbols:
            try:
                info = self._get("/v5/market/instruments-info", params={
                    "category": "linear",
                    "symbol": symbol,
                })
                inst_list = info.get("list", [])
                if not inst_list:
                    logger.error("Instruments-info returned empty list for %s", symbol)
                    continue
                inst = inst_list[0]
                filters = {}
                lot_filter = inst.get("lotSizeFilter", {})
                if lot_filter:
                    filters["stepSize"] = float(lot_filter.get("qtyStep", 0.001))
                    filters["minQty"] = float(lot_filter.get("minOrderQty", 0.001))
                    filters["maxQty"] = float(lot_filter.get("maxOrderQty", 999999))
                price_filter = inst.get("priceFilter", {})
                if price_filter:
                    filters["tickSize"] = float(price_filter.get("tickSize", 0.01))
                    filters["minPrice"] = float(price_filter.get("minPrice", 0))
                self._symbol_filters[symbol] = filters
            except Exception as e:
                logger.error("Failed to fetch instruments info for %s: %s", symbol, e)

        cached = [s for s in our_symbols if s in self._symbol_filters]
        missing = [s for s in our_symbols if s not in self._symbol_filters]
        logger.info("Cached filters for our assets: %s", cached)
        if missing:
            logger.error("FILTER CACHE INCOMPLETE — missing: %s (orders will fail)", missing)

        # Verify account access with a signed request
        try:
            self.get_equity()
            logger.info(
                "BybitExecutor connected (testnet=%s, base_url=%s, account_type=%s)",
                self.testnet,
                self.base_url,
                self.account_type,
            )
        except Exception as e:
            logger.error("Account access check failed: %s", e)

    # ── DataFetcher ───────────────────────────────────────────────────

    def get_ohlcv(
        self,
        symbol: str,
        interval: str = "240",
        limit: int = 200,
    ) -> pd.DataFrame:
        """
        Fetch OHLCV candle data from Bybit V5.

        Args:
            symbol:   e.g. "SOLUSDT"
            interval: Internal interval string ("60", "240") or Binance-style ("1h", "4h")
            limit:    Number of candles (max 1000)

        Returns:
            DataFrame with columns: Timestamp, Open, High, Low, Close, Volume
            Sorted chronologically (oldest first).
        """
        bybit_interval = self._to_bybit_interval(interval)
        params = {
            "category": "linear",
            "symbol": symbol,
            "interval": bybit_interval,
            "limit": min(limit, 1000),
        }
        data = self._get("/v5/market/kline", params=params, signed=False)

        kline_list = data.get("list", [])
        if not kline_list:
            raise RuntimeError(f"Empty klines response for {symbol} {interval}")

        # Response format: list of lists (NEWEST first!)
        # [startTime, openPrice, highPrice, lowPrice, closePrice, volume, turnover]
        rows = []
        for candle in kline_list:
            rows.append({
                "Timestamp": pd.Timestamp(int(candle[0]), unit="ms", tz="UTC"),
                "Open": float(candle[1]),
                "High": float(candle[2]),
                "Low": float(candle[3]),
                "Close": float(candle[4]),
                "Volume": float(candle[5]),
            })

        df = pd.DataFrame(rows)
        # Bybit returns newest-first — reverse to chronological (oldest first).
        df = df.iloc[::-1].reset_index(drop=True)
        # Drop the last row: it's the in-progress candle (not yet closed).
        # Strategies must evaluate on CLOSED bars only, matching backtests.
        if len(df) > 1:
            df = df.iloc[:-1].reset_index(drop=True)
        return df

    def get_funding_history(self, symbol: str, limit: int = 10) -> List[Dict]:
        """
        Fetch recent funding rate settlements from Bybit V5.
        Public endpoint, no auth required.

        Args:
            symbol: e.g. "ETHUSDT"
            limit:  Number of settlements (max 200). Each is 8h apart.

        Returns:
            List of {"timestamp": pd.Timestamp, "fundingRate": float},
            sorted chronologically (oldest first).
        """
        params = {
            "category": "linear",
            "symbol": symbol,
            "limit": min(limit, 200),
        }
        data = self._get("/v5/market/funding/history", params=params, signed=False)
        rows = []
        for item in data.get("list", []):
            rows.append({
                "timestamp": pd.Timestamp(int(item["fundingRateTimestamp"]), unit="ms", tz="UTC"),
                "fundingRate": float(item["fundingRate"]),
            })
        # Bybit returns newest-first — reverse to chronological
        rows.reverse()
        return rows

    def get_ticker(self, symbol: str) -> Dict:
        """
        Get current price, 24h volume, 24h change for a symbol.

        Returns:
            {"price": float, "volume_24h": float, "change_24h_pct": float}
        """
        data = self._get("/v5/market/tickers", params={
            "category": "linear",
            "symbol": symbol,
        })
        tickers = data.get("list", [])
        if not tickers:
            raise RuntimeError(f"No ticker data for {symbol}")
        t = tickers[0]
        return {
            "price": float(t["lastPrice"]),
            "volume_24h": float(t.get("turnover24h", 0)),
            "change_24h_pct": float(t.get("price24hPcnt", 0)) * 100,  # Bybit returns decimal
        }

    # ── OrderManager ──────────────────────────────────────────────────

    def _wait_for_fill(self, symbol: str, order_id: str, max_wait: float = 10.0) -> Dict:
        """
        Poll order status until filled or timeout.
        Returns normalized order dict with Binance-compatible keys.
        """
        import time as _time
        poll_interval = 1.0
        waited = 0.0
        while waited < max_wait:
            _time.sleep(poll_interval)
            waited += poll_interval
            try:
                result = self._query_order(symbol, order_id)
                status = result.get("status", "")
                if status in ("FILLED", "CANCELED", "REJECTED", "EXPIRED"):
                    logger.info("Order %s %s final status: %s avgPrice=%s",
                                order_id, symbol, status, result.get("avgPrice"))
                    return result
            except Exception as e:
                logger.warning("Poll order %s failed: %s", order_id, e)
        logger.warning("Order %s %s still not filled after %.0fs", order_id, symbol, max_wait)
        try:
            return self._query_order(symbol, order_id)
        except Exception:
            return {"status": "UNKNOWN", "avgPrice": "0", "orderId": order_id}

    def _query_order(self, symbol: str, order_id: str) -> Dict:
        """
        Query a single order by ID. Tries realtime first, then history.
        Returns normalized dict with Binance-compatible keys.
        """
        # Try realtime (open/recently filled orders)
        try:
            data = self._get("/v5/order/realtime", params={
                "category": "linear",
                "symbol": symbol,
                "orderId": order_id,
            }, signed=True)
            orders = data.get("list", [])
            if orders:
                return self._normalize_order(orders[0])
        except Exception:
            pass

        # Try history (older filled/cancelled orders)
        data = self._get("/v5/order/history", params={
            "category": "linear",
            "symbol": symbol,
            "orderId": order_id,
        }, signed=True)
        orders = data.get("list", [])
        if orders:
            return self._normalize_order(orders[0])
        return {"status": "UNKNOWN", "avgPrice": "0", "orderId": order_id}

    def _normalize_order(self, order: Dict) -> Dict:
        """
        Normalize Bybit order dict to Binance-compatible format.
        Maps Bybit statuses to Binance-style UPPER_CASE.
        """
        # Bybit → Binance status mapping
        status_map = {
            "New": "NEW",
            "PartiallyFilled": "PARTIALLY_FILLED",
            "Filled": "FILLED",
            "Cancelled": "CANCELED",
            "Rejected": "REJECTED",
            "Deactivated": "CANCELED",  # conditional order deactivated
            "Untriggered": "NEW",       # conditional order waiting for trigger
            "Triggered": "NEW",         # conditional order triggered, executing
        }
        bybit_status = order.get("orderStatus", "")
        normalized_status = status_map.get(bybit_status, bybit_status.upper())

        return {
            "orderId": order.get("orderId", ""),
            "symbol": order.get("symbol", ""),
            "side": order.get("side", "").upper(),
            "status": normalized_status,
            "avgPrice": order.get("avgPrice", "0"),
            "executedQty": order.get("cumExecQty", "0"),
            # Preserve original Bybit fields
            "_bybit_orderStatus": bybit_status,
            "_bybit_orderType": order.get("orderType", ""),
        }

    def place_market_order(
        self,
        symbol: str,
        side: str,
        qty: float,
        reduce_only: bool = False,
        is_entry: bool = False,
    ) -> Dict:
        """
        Place a market order.

        Args:
            symbol:      e.g. "SOLUSDT"
            side:        "BUY" or "SELL"
            qty:         Quantity in base asset (will be rounded to step size)
            reduce_only: If True, order can only reduce an existing position.
            is_entry:    If True, apply CB70 multi-account jitter before
                         submission. Exits / stop replacements / emergency
                         closes pass is_entry=False.

        Returns:
            Normalized order response dict with orderId, status, avgPrice, etc.
        """
        # CB70: deterministic per-account jitter on entries to prevent
        # simultaneous fills across CFT accounts (avoids 9.4% alpha haircut
        # at scale). No-op when ACCOUNT_INDEX/ACCOUNT_ID env vars are unset.
        if is_entry:
            from DevAntsa_Lab.live_trading.risk.multi_account_jitter import (
                apply_jitter, get_account_id, get_account_index,
            )
            apply_jitter(
                account_id=get_account_id(),
                account_index=get_account_index(),
                reason='entry',
            )

        rounded_qty = self._round_qty(symbol, qty)
        if rounded_qty <= 0:
            raise ValueError(f"Qty rounds to 0 for {symbol}: raw={qty}")

        # Bybit side: "Buy" or "Sell" (capitalized, not all-caps)
        bybit_side = "Buy" if side.upper() in ("BUY", "LONG") else "Sell"

        params = {
            "category": "linear",
            "symbol": symbol,
            "side": bybit_side,
            "orderType": "Market",
            "qty": str(rounded_qty),
        }
        if reduce_only:
            params["reduceOnly"] = True

        result = self._post("/v5/order/create", params)
        order_id = result.get("orderId", "")
        logger.info(
            "Market order: %s %s qty=%s orderId=%s",
            side, symbol, rounded_qty, order_id,
        )

        # Query order for fill details (Bybit create response doesn't include avgPrice)
        if order_id:
            import time as _time
            _time.sleep(0.5)  # Brief pause for order to process
            filled = self._query_order(symbol, order_id)
            if filled.get("status") == "FILLED":
                return filled
            # If not yet filled, poll
            logger.info("Order %s status=%s, waiting for fill...", order_id, filled.get("status"))
            return self._wait_for_fill(symbol, order_id, max_wait=10.0)

        return {"orderId": order_id, "status": "UNKNOWN", "avgPrice": "0"}

    def place_stop_loss(
        self,
        symbol: str,
        side: str,
        trigger_price: float,
        qty: float,
    ) -> Dict:
        """
        Place a stop-loss order (conditional STOP_MARKET via V5 order API).

        Args:
            symbol:        e.g. "SOLUSDT"
            side:          "BUY" (to close short) or "SELL" (to close long)
            trigger_price: Price at which stop triggers
            qty:           Quantity to close

        Returns:
            Order response dict with algoId (Binance-compatible key).
        """
        rounded_qty = self._round_qty(symbol, qty)
        rounded_price = self._round_price(symbol, trigger_price)

        # Determine trigger direction:
        # SELL stop (closing long) → triggers when price FALLS → triggerDirection=2
        # BUY stop (closing short) → triggers when price RISES → triggerDirection=1
        bybit_side = "Buy" if side.upper() in ("BUY", "LONG") else "Sell"
        trigger_dir = 1 if bybit_side == "Buy" else 2

        params = {
            "category": "linear",
            "symbol": symbol,
            "side": bybit_side,
            "orderType": "Market",
            "qty": str(rounded_qty),
            "triggerPrice": str(rounded_price),
            "triggerDirection": trigger_dir,
            "triggerBy": "LastPrice",
            "reduceOnly": True,
        }
        result = self._post("/v5/order/create", params)
        order_id = result.get("orderId", "")

        logger.info(
            "Conditional stop loss: %s %s @ %s qty=%s → orderId=%s",
            side, symbol, rounded_price, rounded_qty, order_id,
        )

        # Return with algoId key for Binance compatibility
        return {
            "algoId": order_id,
            "orderId": order_id,
            "symbol": symbol,
            "side": side.upper(),
            "triggerPrice": str(rounded_price),
        }

    def modify_stop_loss(
        self,
        symbol: str,
        stop_order_id: str,
        new_trigger_price: float,
        qty: float,
    ) -> Dict:
        """
        Modify an existing stop-loss trigger price (for trailing stops).
        Bybit V5 supports native order amendment — cleaner than Binance's
        place-new-then-cancel-old workaround.

        Returns:
            Order response dict with algoId (unchanged — same order amended).
        """
        rounded_price = self._round_price(symbol, new_trigger_price)

        params = {
            "category": "linear",
            "symbol": symbol,
            "orderId": stop_order_id,
            "triggerPrice": str(rounded_price),
        }

        try:
            self._post("/v5/order/amend", params)
            logger.info(
                "Amended stop %s on %s → triggerPrice=%s",
                stop_order_id, symbol, rounded_price,
            )
            return {
                "algoId": stop_order_id,
                "orderId": stop_order_id,
                "symbol": symbol,
                "triggerPrice": str(rounded_price),
            }
        except RuntimeError as e:
            # If amend fails (e.g. order already triggered), fall back to
            # place-new-then-cancel-old (same approach as BinanceExecutor)
            logger.warning(
                "Amend failed for stop %s on %s: %s — falling back to replace",
                stop_order_id, symbol, e,
            )
            pos = self.get_position(symbol)
            if pos is None:
                raise RuntimeError(f"No position for {symbol}, cannot set stop loss")
            pos_amt = float(pos["positionAmt"])
            stop_side = "SELL" if pos_amt > 0 else "BUY"
            stop_qty = abs(pos_amt) if qty == 0 else qty

            # Place new stop FIRST (old stays as safety net)
            new_result = self.place_stop_loss(symbol, stop_side, new_trigger_price, stop_qty)

            new_id = new_result.get("algoId")
            if not new_id:
                raise RuntimeError(f"New stop placement returned no orderId: {new_result}")

            # Now safe to cancel old
            try:
                self.cancel_algo_order(symbol, stop_order_id)
            except Exception as cancel_err:
                logger.warning(
                    "Failed to cancel old stop %s on %s: %s (new stop %s is active)",
                    stop_order_id, symbol, cancel_err, new_id,
                )

            return new_result

    def cancel_order(self, symbol: str, order_id: str) -> Dict:
        """Cancel an open order by orderId."""
        params = {
            "category": "linear",
            "symbol": symbol,
            "orderId": order_id,
        }
        result = self._post("/v5/order/cancel", params)
        logger.info("Cancelled order %s on %s", order_id, symbol)
        return result

    def cancel_algo_order(self, symbol: str, algo_id: str) -> Dict:
        """
        Cancel an open conditional (stop) order by orderId.
        Bybit uses the same cancel endpoint for all order types.
        Named cancel_algo_order for Binance interface compatibility.
        """
        return self.cancel_order(symbol, algo_id)

    def cancel_all_orders(self, symbol: str) -> Dict:
        """Cancel all open orders on a symbol (regular + conditional)."""
        params = {
            "category": "linear",
            "symbol": symbol,
        }
        result = self._post("/v5/order/cancel-all", params)
        logger.info("Cancelled all orders on %s", symbol)
        return result

    def get_open_algo_orders(self, symbol: Optional[str] = None) -> List[Dict]:
        """
        Get all open conditional (stop) orders, optionally filtered by symbol.
        Returns list of dicts with algoId key for Binance compatibility.
        """
        params = {
            "category": "linear",
            "orderFilter": "StopOrder",
        }
        if symbol:
            params["symbol"] = symbol

        data = self._get("/v5/order/realtime", params=params, signed=True)
        orders = data.get("list", [])

        # Add algoId key for Binance compatibility
        result = []
        for o in orders:
            o["algoId"] = o.get("orderId", "")
            result.append(o)
        return result

    def partial_close_position(self, symbol: str, qty: float) -> Dict:
        """
        Market-close a partial quantity of an open position.
        Uses reduceOnly to prevent accidentally opening a new position.
        """
        pos = self.get_position(symbol)
        if pos is None:
            logger.warning("No open position on %s to partially close", symbol)
            return {}
        pos_amt = float(pos["positionAmt"])
        if pos_amt == 0:
            return {}
        close_side = "SELL" if pos_amt > 0 else "BUY"
        close_qty = min(abs(qty), abs(pos_amt))
        return self.place_market_order(symbol, close_side, close_qty, reduce_only=True)

    def close_position(self, symbol: str, algo_id_to_cancel: Optional[str] = None) -> Dict:
        """
        Market-close an open position on *symbol*.
        Determines direction from current position and sends opposite market order.

        Order of operations: close FIRST, cancel stop orders AFTER.
        Position stays protected by its stop if the market close fails.

        Args:
            symbol:             e.g. "SOLUSDT"
            algo_id_to_cancel:  If provided, cancel only this specific stop order
                                instead of ALL orders on the symbol.
        """
        pos = self.get_position(symbol)
        if pos is None:
            logger.warning("No open position on %s to close", symbol)
            return {}
        pos_amt = float(pos["positionAmt"])
        if pos_amt == 0:
            logger.warning("Position qty is 0 for %s", symbol)
            return {}
        close_side = "SELL" if pos_amt > 0 else "BUY"
        close_qty = abs(pos_amt)
        # Close position FIRST — stop loss stays active as safety net
        result = self.place_market_order(symbol, close_side, close_qty, reduce_only=True)
        # Only cancel stop orders AFTER close succeeds
        if algo_id_to_cancel:
            try:
                self.cancel_algo_order(symbol, algo_id_to_cancel)
            except Exception as e:
                logger.warning("Failed to cancel stop %s on %s: %s", algo_id_to_cancel, symbol, e)
        else:
            try:
                self.cancel_all_orders(symbol)
            except Exception as e:
                logger.warning("Failed to cancel orders after close on %s: %s", symbol, e)
        return result

    def set_leverage(self, symbol: str, leverage: int) -> Dict:
        """
        Set leverage for a symbol (both buy and sell sides).
        """
        lev_str = str(int(leverage))
        params = {
            "category": "linear",
            "symbol": symbol,
            "buyLeverage": lev_str,
            "sellLeverage": lev_str,
        }
        try:
            result = self._post("/v5/position/set-leverage", params)
            logger.info("Set leverage %dx on %s", leverage, symbol)
            return result
        except RuntimeError as e:
            # 110043: leverage not modified (already set)
            if "110043" in str(e):
                logger.debug("Leverage already %dx for %s", leverage, symbol)
                return {"msg": "Leverage not modified."}
            raise

    def set_margin_type(self, symbol: str, margin_type: str = "CROSSED") -> Dict:
        """
        Set margin type for a symbol (CROSSED or ISOLATED).
        Silently succeeds if already set to the requested type.
        """
        # Bybit tradeMode: 0=cross, 1=isolated
        trade_mode = 0 if margin_type.upper() == "CROSSED" else 1
        params = {
            "category": "linear",
            "symbol": symbol,
            "tradeMode": trade_mode,
            "buyLeverage": "2",   # required param, will be overridden by set_leverage
            "sellLeverage": "2",
        }
        try:
            result = self._post("/v5/position/switch-isolated", params)
            logger.info("Set margin type %s on %s", margin_type, symbol)
            return result
        except RuntimeError as e:
            # 110026: margin mode not modified (already set)
            # 100028: unified account — margin is managed automatically
            if "110026" in str(e) or "100028" in str(e):
                logger.debug("Margin type skip for %s: %s", symbol, e)
                return {"msg": "No need to change margin type."}
            raise

    # ── PositionReader ────────────────────────────────────────────────

    def get_positions(self) -> List[Dict]:
        """
        Get all open positions on the account.
        Only returns positions with non-zero size.

        Returns:
            List of Binance-compatible position dicts with positionAmt key.
        """
        data = self._get("/v5/position/list", params={
            "category": "linear",
            "settleCoin": "USDT",
        }, signed=True)
        positions = data.get("list", [])
        result = []
        for p in positions:
            size = float(p.get("size", 0))
            if size > 0:
                result.append(self._normalize_position(p))
        return result

    def get_position(self, symbol: str) -> Optional[Dict]:
        """Get a single position for *symbol*, or None if flat."""
        data = self._get("/v5/position/list", params={
            "category": "linear",
            "symbol": symbol,
        }, signed=True)
        positions = data.get("list", [])
        for p in positions:
            size = float(p.get("size", 0))
            if size > 0:
                return self._normalize_position(p)
        return None

    def has_open_position(self, symbol: str, side: str) -> bool:
        """
        Check if there's an open position on *symbol* in *side* direction.

        Args:
            side: "BUY"/"LONG" for long, "SELL"/"SHORT" for short
        """
        pos = self.get_position(symbol)
        if pos is None:
            return False
        pos_amt = float(pos["positionAmt"])
        if side.upper() in ("BUY", "LONG"):
            return pos_amt > 0
        return pos_amt < 0

    def get_unrealized_pnl(self) -> float:
        """Sum of unrealised P&L across all open positions."""
        positions = self.get_positions()
        return sum(float(p.get("unRealizedProfit", 0)) for p in positions)

    def get_open_orders(self, symbol: Optional[str] = None) -> List[Dict]:
        """Get all open orders, optionally filtered by symbol."""
        params = {"category": "linear"}
        if symbol:
            params["symbol"] = symbol
        data = self._get("/v5/order/realtime", params=params, signed=True)
        return data.get("list", [])

    def get_closed_pnl(self, symbol: str, limit: int = 10) -> List[Dict]:
        """Get recent closed positions with realized P&L from Bybit.

        Returns list of closed-pnl records, newest first. Each contains:
            symbol, side, qty, avgEntryPrice, avgExitPrice, closedPnl, updatedTime
        Used by reconciliation to get the actual fill price + P&L of stops
        that triggered on the exchange between our ticks.
        """
        params = {
            "category": "linear",
            "symbol": symbol,
            "limit": limit,
        }
        data = self._get("/v5/position/closed-pnl", params=params, signed=True)
        return data.get("list", [])

    # ── AccountMonitor ────────────────────────────────────────────────

    def get_equity(self) -> float:
        """
        Get total account equity (wallet balance + unrealised PnL).

        Returns:
            Equity in USDT.
        """
        data = self._get("/v5/account/wallet-balance", params={
            "accountType": self.account_type,
        }, signed=True)

        accounts = data.get("list", [])
        if not accounts:
            raise RuntimeError("No account data in wallet balance response")

        account = accounts[0]

        if self.account_type == "UNIFIED":
            # Unified account: totalEquity is directly available
            equity = account.get("totalEquity")
            if equity:
                return float(equity)
            # Fallback: sum coin equities
            for coin in account.get("coin", []):
                if coin.get("coin") == "USDT":
                    return float(coin.get("equity", 0))

        # CONTRACT account type
        for coin in account.get("coin", []):
            if coin.get("coin") == "USDT":
                balance = float(coin.get("walletBalance", 0))
                upnl = float(coin.get("unrealisedPnl", 0))
                return balance + upnl

        raise RuntimeError("USDT not found in wallet balance response")

    def get_wallet_balance(self) -> Dict:
        """
        Get full wallet balance details.

        Returns:
            {"equity": float, "available": float, "total_margin": float,
             "unrealized_pnl": float}
        """
        data = self._get("/v5/account/wallet-balance", params={
            "accountType": self.account_type,
        }, signed=True)

        accounts = data.get("list", [])
        if not accounts:
            raise RuntimeError("No account data in wallet balance response")

        account = accounts[0]

        if self.account_type == "UNIFIED":
            return {
                "equity": float(account.get("totalEquity", 0)),
                "available": float(account.get("totalAvailableBalance", 0)),
                "total_margin": float(account.get("totalInitialMargin", 0)),
                "unrealized_pnl": float(account.get("totalPerpUPL", 0)),
            }

        # CONTRACT account: extract from USDT coin
        for coin in account.get("coin", []):
            if coin.get("coin") == "USDT":
                balance = float(coin.get("walletBalance", 0))
                upnl = float(coin.get("unrealisedPnl", 0))
                return {
                    "equity": balance + upnl,
                    "available": float(coin.get("availableToWithdraw", 0)),
                    "total_margin": float(coin.get("totalPositionIM", 0)),
                    "unrealized_pnl": upnl,
                }

        raise RuntimeError("USDT not found in wallet balance response")

    def get_margin_ratio(self) -> float:
        """Get current margin ratio (margin used / equity). Returns 0.0 if no margin used."""
        info = self.get_wallet_balance()
        equity = info["equity"]
        if equity <= 0:
            return 0.0
        return info["total_margin"] / equity

    def check_health(self) -> bool:
        """
        Basic connectivity / health check.
        Returns True if API is reachable and account is accessible.
        """
        try:
            self._get("/v5/market/time")
            self.get_equity()
            return True
        except Exception:
            return False

    # ── Symbol Info ───────────────────────────────────────────────────

    def get_symbol_filters(self, symbol: str) -> Dict:
        """
        Get cached symbol filters (stepSize, tickSize, minQty, etc.).
        Returns empty dict if symbol not found.
        """
        return self._symbol_filters.get(symbol, {})

    def get_all_symbols(self) -> List[str]:
        """Return list of all cached symbol names."""
        return list(self._symbol_filters.keys())
