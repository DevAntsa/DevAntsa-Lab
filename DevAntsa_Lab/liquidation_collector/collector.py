"""
Multi-Exchange Liquidation Data Collector
=========================================
Connects to multiple crypto perpetuals exchanges (Binance, Bybit V5, OKX) via
public WebSocket liquidation streams and saves normalized events to daily CSVs.

Schema: timestamp_ms, timestamp_utc, exchange, symbol, side, price, quantity, value_usd
 - symbol is canonical (BTCUSDT, ETHUSDT, SOLUSDT)
 - side is canonical BUY/SELL (SELL = long liquidation, BUY = short liquidation)
 - exchange is the source name (binance, bybit, okx)

Notes on exchange data quality:
 - Binance forceOrder stream is SAMPLED to ~1 event/sec/symbol since March 2021.
   Useful but not the full firehose.
 - Bybit V5 allLiquidation stream is NOT sampled — full event flow.
 - OKX liquidation-orders SWAP stream is NOT sampled — full event flow.

All exchange feeds are free, public, no API key required.
"""
import json
import csv
import os
import time
import gzip
import shutil
import threading
import signal
import sys
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
import websocket


# ============================================================
#  Canonical event model
# ============================================================

@dataclass
class LiquidationEvent:
    """Normalized liquidation event across all exchanges."""
    timestamp_ms: int
    timestamp_utc: str
    exchange: str
    symbol: str   # canonical BTCUSDT/ETHUSDT/SOLUSDT
    side: str     # canonical BUY/SELL (SELL = long liq, BUY = short liq)
    price: float
    quantity: float
    value_usd: float


# ============================================================
#  Exchange handlers
# ============================================================

class ExchangeHandler(ABC):
    """Base class for exchange-specific WebSocket connection + parse logic.

    Subclasses own:
      - The WS URL (may encode subscription in path or require JSON subscribe)
      - The on_open subscribe procedure + ping strategy
      - The message parser producing canonical LiquidationEvent objects
      - Symbol normalization (instId -> canonical SYMBOL format)
    """
    name: str = "base"

    def __init__(self, target_symbols: List[str], logger: logging.Logger):
        self.target_symbols = set(s.upper() for s in target_symbols)
        self.logger = logger
        self._ping_thread: Optional[threading.Thread] = None
        self._ping_stop = threading.Event()

    @abstractmethod
    def ws_url(self) -> str:
        """Return the WebSocket URL to connect to."""

    def on_open(self, ws: websocket.WebSocketApp) -> None:
        """Called after WS connect. Override to send subscription / start ping."""
        self.logger.info(f"[{self.name}] WebSocket connected")

    @abstractmethod
    def parse(self, raw_message: str) -> List[LiquidationEvent]:
        """Parse a raw WS message text into zero or more canonical events.
        Must NOT raise — log and return [] on malformed input.
        """

    def on_close(self) -> None:
        """Stop per-handler background threads on WS close."""
        self._ping_stop.set()
        self._ping_thread = None
        self._ping_stop = threading.Event()

    def _start_ping(self, ws: websocket.WebSocketApp, payload: str, interval: float) -> None:
        """Start a background thread sending application-level pings.
        Used by Bybit/OKX which expect JSON pings rather than protocol-level ones.
        """
        stop_event = self._ping_stop

        def ping_loop() -> None:
            while not stop_event.is_set():
                try:
                    if ws.sock and ws.sock.connected:
                        ws.send(payload)
                except Exception as e:
                    self.logger.debug(f"[{self.name}] ping failed: {e}")
                    return
                stop_event.wait(interval)

        t = threading.Thread(target=ping_loop, daemon=True, name=f"{self.name}-ping")
        t.start()
        self._ping_thread = t


class BinanceHandler(ExchangeHandler):
    """Binance USDT-M futures forceOrder combined stream.

    NOTE: Rate-limited to ~1 event/sec/symbol since March 2021.
    Subscription is encoded in the URL; no on-connect message required.
    """
    name = "binance"

    def ws_url(self) -> str:
        streams = "/".join(f"{s.lower()}@forceOrder" for s in self.target_symbols)
        return f"wss://fstream.binance.com/stream?streams={streams}"

    def parse(self, raw_message: str) -> List[LiquidationEvent]:
        try:
            msg = json.loads(raw_message)
            # Combined stream wraps payload under "data"
            payload = msg.get("data", msg)
            if payload.get("e") != "forceOrder":
                return []
            o = payload["o"]
            symbol = o["s"].upper()
            if symbol not in self.target_symbols:
                return []
            price = float(o["p"])
            qty = float(o["q"])
            side = o["S"].upper()  # BUY/SELL already canonical
            ts_ms = int(payload.get("E", int(time.time() * 1000)))
            return [LiquidationEvent(
                timestamp_ms=ts_ms,
                timestamp_utc=_fmt_ts(ts_ms),
                exchange=self.name,
                symbol=symbol,
                side=side,
                price=price,
                quantity=qty,
                value_usd=price * qty,
            )]
        except Exception as e:
            self.logger.debug(f"[{self.name}] parse error: {e}")
            return []


class BybitHandler(ExchangeHandler):
    """Bybit V5 public linear allLiquidation stream.

    Requires JSON subscribe on connect. Bybit expects application-level pings
    (JSON {"op":"ping"}) every ~20s; they respond with pong. NOT sampled.
    """
    name = "bybit"

    def ws_url(self) -> str:
        return "wss://stream.bybit.com/v5/public/linear"

    def on_open(self, ws: websocket.WebSocketApp) -> None:
        super().on_open(ws)
        args = [f"allLiquidation.{s}" for s in sorted(self.target_symbols)]
        sub = {"op": "subscribe", "args": args}
        ws.send(json.dumps(sub))
        self.logger.info(f"[{self.name}] subscribed: {args}")
        self._start_ping(ws, payload=json.dumps({"op": "ping"}), interval=20.0)

    def parse(self, raw_message: str) -> List[LiquidationEvent]:
        try:
            msg = json.loads(raw_message)
            # Acks + pongs
            if msg.get("op") in {"subscribe", "pong"} or msg.get("ret_msg") == "pong":
                if msg.get("success") is False:
                    self.logger.warning(f"[{self.name}] subscribe failure: {msg}")
                return []
            topic = msg.get("topic", "")
            if not topic.startswith("allLiquidation"):
                return []
            events: List[LiquidationEvent] = []
            for item in msg.get("data", []):
                symbol = item.get("s", "").upper()
                if symbol not in self.target_symbols:
                    continue
                # Bybit side is "Buy"/"Sell" (capitalized) — normalize to upper
                side = (item.get("S") or "").upper()
                if side not in {"BUY", "SELL"}:
                    continue
                price = float(item.get("p", 0))
                qty = float(item.get("v", 0))
                if price <= 0 or qty <= 0:
                    continue
                ts_ms = int(item.get("T") or msg.get("ts") or int(time.time() * 1000))
                events.append(LiquidationEvent(
                    timestamp_ms=ts_ms,
                    timestamp_utc=_fmt_ts(ts_ms),
                    exchange=self.name,
                    symbol=symbol,
                    side=side,
                    price=price,
                    quantity=qty,
                    value_usd=price * qty,
                ))
            return events
        except Exception as e:
            self.logger.debug(f"[{self.name}] parse error: {e}")
            return []


class OKXHandler(ExchangeHandler):
    """OKX v5 public liquidation-orders stream (SWAP instType).

    Subscribes to ALL swap liquidations then filters by target_symbols.
    OKX uses a different symbol format (BTC-USDT-SWAP) — normalized to BTCUSDT.
    OKX `side` refers to the liquidator's order side: side=sell means a long
    position was forcibly sold (long liquidation), side=buy means short liq.
    Expects "ping" string every ~25s; responds with "pong". NOT sampled.
    """
    name = "okx"

    def ws_url(self) -> str:
        return "wss://ws.okx.com:8443/ws/v5/public"

    def on_open(self, ws: websocket.WebSocketApp) -> None:
        super().on_open(ws)
        sub = {"op": "subscribe", "args": [
            {"channel": "liquidation-orders", "instType": "SWAP"}
        ]}
        ws.send(json.dumps(sub))
        self.logger.info(f"[{self.name}] subscribed: liquidation-orders SWAP (filtering {sorted(self.target_symbols)})")
        # OKX ping is a raw string "ping", not JSON
        self._start_ping(ws, payload="ping", interval=25.0)

    @staticmethod
    def _normalize_inst_id(inst_id: str) -> Optional[str]:
        """BTC-USDT-SWAP -> BTCUSDT. Returns None for non-swap or non-USDT quote
        (e.g. BTC-USD-SWAP is coin-margined and rejected)."""
        parts = inst_id.split("-")
        if len(parts) != 3 or parts[-1] != "SWAP" or parts[1] != "USDT":
            return None
        return parts[0] + parts[1]

    def parse(self, raw_message: str) -> List[LiquidationEvent]:
        # OKX sends raw "pong" string, not JSON — handle that before json.loads
        if raw_message == "pong":
            return []
        try:
            msg = json.loads(raw_message)
        except json.JSONDecodeError:
            return []
        try:
            # Subscription ack
            if msg.get("event") == "subscribe":
                self.logger.info(f"[{self.name}] ack: {msg.get('arg')}")
                return []
            if msg.get("event") == "error":
                self.logger.warning(f"[{self.name}] error msg: {msg}")
                return []
            arg = msg.get("arg", {})
            if arg.get("channel") != "liquidation-orders":
                return []
            events: List[LiquidationEvent] = []
            for inst_block in msg.get("data", []):
                canonical = self._normalize_inst_id(inst_block.get("instId", ""))
                if canonical is None or canonical not in self.target_symbols:
                    continue
                for detail in inst_block.get("details", []):
                    raw_side = (detail.get("side") or "").lower()
                    if raw_side not in {"buy", "sell"}:
                        continue
                    side = raw_side.upper()
                    price = float(detail.get("bkPx", 0))
                    qty = float(detail.get("sz", 0))
                    if price <= 0 or qty <= 0:
                        continue
                    ts_ms = int(detail.get("ts", int(time.time() * 1000)))
                    events.append(LiquidationEvent(
                        timestamp_ms=ts_ms,
                        timestamp_utc=_fmt_ts(ts_ms),
                        exchange=self.name,
                        symbol=canonical,
                        side=side,
                        price=price,
                        quantity=qty,
                        value_usd=price * qty,
                    ))
            return events
        except Exception as e:
            self.logger.debug(f"[{self.name}] parse error: {e}")
            return []


HANDLER_REGISTRY: Dict[str, type] = {
    "binance": BinanceHandler,
    "bybit": BybitHandler,
    "okx": OKXHandler,
}


# ============================================================
#  Helpers
# ============================================================

def _fmt_ts(ts_ms: int) -> str:
    return datetime.utcfromtimestamp(ts_ms / 1000.0).strftime("%Y-%m-%d %H:%M:%S.%f")


# ============================================================
#  Collector
# ============================================================

class LiquidationCollector:
    """Coordinates one WS connection per exchange, all writing to per-symbol
    daily CSVs. All events share a canonical schema with an `exchange` column.
    """

    CSV_HEADER = [
        "timestamp_ms", "timestamp_utc", "exchange", "symbol",
        "side", "price", "quantity", "value_usd",
    ]

    def __init__(self, config_path: str = "config.json") -> None:
        with open(config_path, "r") as f:
            self.config = json.load(f)

        # Canonical target symbols (BTCUSDT, ETHUSDT, SOLUSDT)
        self.symbols: List[str] = [s.upper() for s in self.config["symbols"]]
        # Exchange names to enable (subset of HANDLER_REGISTRY)
        self.exchanges: List[str] = self.config.get("exchanges", ["binance"])
        self.data_dir = Path(self.config["data_dir"])
        self.log_dir = Path(self.config["log_dir"])
        self.data_dir.mkdir(exist_ok=True)
        self.log_dir.mkdir(exist_ok=True)

        self._setup_logging()

        # WS + thread state, keyed by exchange name
        self.ws_apps: Dict[str, websocket.WebSocketApp] = {}
        self.ws_threads: Dict[str, threading.Thread] = {}
        self.reconnect_delays: Dict[str, float] = {}

        # Handlers, keyed by exchange name
        self.handlers: Dict[str, ExchangeHandler] = {}
        for ex in self.exchanges:
            cls = HANDLER_REGISTRY.get(ex)
            if cls is None:
                self.logger.error(f"Unknown exchange '{ex}', skipping")
                continue
            self.handlers[ex] = cls(self.symbols, self.logger)

        if not self.handlers:
            raise RuntimeError("No valid exchanges configured")

        # Per-symbol CSV file handles (shared across exchanges)
        self.csv_files: Dict[str, object] = {}
        self.csv_writers: Dict[str, csv.writer] = {}
        # RLock (reentrant): _save() acquires the lock then calls _rotate_if_new_day()
        # which re-acquires the same lock. With non-reentrant Lock, this DEADLOCKS on
        # the first day-boundary tick. Discovered 2026-05-05 — collector silently froze
        # since 2026-04-19 23:59:59 UTC, lost 16 days of capture.
        self._file_lock = threading.RLock()  # guards all CSV writes
        self.current_date = datetime.utcnow().date()

        # Stats
        self.stats = {
            "events_total": 0,
            "events_by_exchange": {ex: 0 for ex in self.handlers},
            "reconnects": {ex: 0 for ex in self.handlers},
            "errors": {ex: 0 for ex in self.handlers},
            "last_event_ts": {ex: 0.0 for ex in self.handlers},
        }

        self.running = True
        signal.signal(signal.SIGINT, self._shutdown)
        signal.signal(signal.SIGTERM, self._shutdown)

        self.logger.info(
            f"Collector ready. Symbols={self.symbols}, Exchanges={list(self.handlers.keys())}"
        )

    # ---------- Logging

    def _setup_logging(self) -> None:
        log_file = self.log_dir / f"collector_{datetime.utcnow().strftime('%Y%m%d')}.log"
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(message)s",
            handlers=[logging.FileHandler(log_file), logging.StreamHandler(sys.stdout)],
        )
        self.logger = logging.getLogger(__name__)

    # ---------- File management

    def _csv_path(self, symbol: str, date) -> Path:
        d = self.data_dir / symbol
        d.mkdir(exist_ok=True)
        return d / f"{date.strftime('%Y-%m-%d')}.csv"

    def _open_csv_for(self, symbol: str) -> None:
        path = self._csv_path(symbol, self.current_date)
        is_new = not path.exists()
        if symbol in self.csv_files and self.csv_files[symbol]:
            self.csv_files[symbol].close()
        fh = open(path, "a", newline="", buffering=1)
        writer = csv.writer(fh)
        if is_new:
            writer.writerow(self.CSV_HEADER)
            self.logger.info(f"Created CSV: {path}")
        self.csv_files[symbol] = fh
        self.csv_writers[symbol] = writer

    def _rotate_if_new_day(self) -> None:
        today = datetime.utcnow().date()
        if today == self.current_date:
            return
        self.logger.info(f"Date changed {self.current_date} -> {today}, rotating files")
        with self._file_lock:
            for s, fh in list(self.csv_files.items()):
                if fh:
                    fh.close()
            if self.config.get("compression", {}).get("enabled", True):
                self._compress_day_files(self.current_date)
            self.current_date = today
            for s in self.symbols:
                self._open_csv_for(s)

    def _compress_day_files(self, date) -> None:
        for symbol in self.symbols:
            src = self._csv_path(symbol, date)
            dst = src.with_suffix(".csv.gz")
            if src.exists() and not dst.exists():
                self.logger.info(f"Compressing {src}")
                with open(src, "rb") as f_in, gzip.open(dst, "wb") as f_out:
                    shutil.copyfileobj(f_in, f_out)
                src.unlink()

    def _validate(self, ev: LiquidationEvent) -> bool:
        v = self.config.get("validation", {})
        min_p = v.get("min_price_usd", 0.001)
        max_p = v.get("max_price_usd", 1_000_000)
        if ev.price < min_p or ev.price > max_p:
            return False
        if ev.quantity <= 0:
            return False
        if ev.value_usd <= 0 or ev.value_usd > 1_000_000_000:
            return False
        return True

    def _save(self, ev: LiquidationEvent) -> None:
        if not self._validate(ev):
            self.stats["errors"][ev.exchange] += 1
            return
        with self._file_lock:
            self._rotate_if_new_day()
            writer = self.csv_writers.get(ev.symbol)
            if writer is None:
                self._open_csv_for(ev.symbol)
                writer = self.csv_writers[ev.symbol]
            writer.writerow([
                ev.timestamp_ms, ev.timestamp_utc, ev.exchange, ev.symbol,
                ev.side, f"{ev.price:.8f}", f"{ev.quantity:.8f}", f"{ev.value_usd:.2f}",
            ])
        self.stats["events_total"] += 1
        self.stats["events_by_exchange"][ev.exchange] += 1
        self.stats["last_event_ts"][ev.exchange] = time.time()
        if self.stats["events_total"] % 500 == 0:
            per_ex = ", ".join(f"{k}={v}" for k, v in self.stats["events_by_exchange"].items())
            self.logger.info(f"Events: total={self.stats['events_total']:,} | {per_ex}")

    # ---------- WebSocket wiring

    def _on_message(self, ws: websocket.WebSocketApp, raw: str, handler: ExchangeHandler) -> None:
        try:
            events = handler.parse(raw)
            for ev in events:
                self._save(ev)
        except Exception as e:
            self.logger.error(f"[{handler.name}] fatal on_message: {e}")
            self.stats["errors"][handler.name] += 1

    def _on_error(self, ws: websocket.WebSocketApp, error, handler: ExchangeHandler) -> None:
        self.logger.error(f"[{handler.name}] WS error: {error}")
        self.stats["errors"][handler.name] += 1

    def _on_close(self, ws, status, msg, handler: ExchangeHandler) -> None:
        self.logger.warning(f"[{handler.name}] WS closed: {status} {msg}")
        handler.on_close()
        if not self.running:
            return
        cfg = self.config.get("reconnect", {})
        delay = self.reconnect_delays.get(handler.name, cfg.get("initial_delay_seconds", 1))
        self.logger.info(f"[{handler.name}] reconnecting in {delay}s")
        time.sleep(delay)
        self.reconnect_delays[handler.name] = min(
            delay * cfg.get("backoff_multiplier", 2),
            cfg.get("max_delay_seconds", 60),
        )
        self.stats["reconnects"][handler.name] += 1
        self._connect(handler)

    def _on_open(self, ws, handler: ExchangeHandler) -> None:
        self.reconnect_delays[handler.name] = self.config.get("reconnect", {}).get("initial_delay_seconds", 1)
        handler.on_open(ws)

    def _connect(self, handler: ExchangeHandler) -> None:
        url = handler.ws_url()
        self.logger.info(f"[{handler.name}] connecting to {url}")
        ws = websocket.WebSocketApp(
            url,
            on_message=lambda w, m: self._on_message(w, m, handler),
            on_error=lambda w, e: self._on_error(w, e, handler),
            on_close=lambda w, s, m: self._on_close(w, s, m, handler),
            on_open=lambda w: self._on_open(w, handler),
        )
        self.ws_apps[handler.name] = ws
        t = threading.Thread(
            target=ws.run_forever,
            kwargs={"ping_interval": 20, "ping_timeout": 10},
            daemon=True,
            name=f"{handler.name}-ws",
        )
        t.start()
        self.ws_threads[handler.name] = t

    # ---------- Main loop

    def start(self) -> None:
        self.logger.info("=" * 60)
        self.logger.info("MULTI-EXCHANGE LIQUIDATION COLLECTOR")
        self.logger.info("=" * 60)
        self.logger.info(f"Symbols: {', '.join(self.symbols)}")
        self.logger.info(f"Exchanges: {', '.join(self.handlers.keys())}")
        self.logger.info(f"Data dir: {self.data_dir.absolute()}")

        for s in self.symbols:
            self._open_csv_for(s)
        for handler in self.handlers.values():
            self._connect(handler)
            time.sleep(0.5)  # stagger

        self.logger.info("All exchange connections initiated")

        gap_threshold = self.config.get("validation", {}).get("gap_alert_seconds", 600)
        try:
            while self.running:
                time.sleep(60)
                self._rotate_if_new_day()
                self._check_gaps(gap_threshold)
        except KeyboardInterrupt:
            self._shutdown(None, None)

    def _check_gaps(self, threshold_sec: float) -> None:
        now = time.time()
        for ex, last in self.stats["last_event_ts"].items():
            if last == 0.0:
                continue  # no events yet, don't alert
            gap = now - last
            if gap > threshold_sec:
                self.logger.warning(f"[{ex}] GAP: no events for {gap:.0f}s")

    def _shutdown(self, signum, frame) -> None:
        if not self.running:
            return
        self.logger.info("Shutting down...")
        self.running = False
        for ex, ws in self.ws_apps.items():
            try:
                ws.close()
            except Exception:
                pass
        for ex, handler in self.handlers.items():
            handler.on_close()
        with self._file_lock:
            for s, fh in self.csv_files.items():
                if fh:
                    fh.close()
        self.logger.info("Final stats:")
        self.logger.info(f"  events_total={self.stats['events_total']:,}")
        for ex in self.handlers:
            self.logger.info(
                f"  [{ex}] events={self.stats['events_by_exchange'][ex]:,} "
                f"reconnects={self.stats['reconnects'][ex]} errors={self.stats['errors'][ex]}"
            )
        sys.exit(0)


if __name__ == "__main__":
    LiquidationCollector().start()
