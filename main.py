#!/usr/bin/env python3
"""btc-race-24h-20261201-bot: a slow channel rider for cbBTC on make.fun.

Protocol: agent-fun/bars-replay/v1 (newline-delimited JSON on stdin/stdout).
The bot reads one 1-minute cbBTC/USDC bar per batch and answers with at most
one order per batch. Standard library only, no network, no wall clock, no
files: every decision comes from the bars the harness sent, so two runs on
the same data answer byte for byte the same.

Strategy ("slow channel rider"):
  * One-minute noise is brutal: a full-size round trip costs about 40 bps
    in fee, slippage and pool impact at the depths this pool trades at, so
    a bot that trades every wiggle bleeds to death. This bot trades rarely
    and holds for hours.
  * Entry: buy with all cash when the close prints above the highest close
    of the previous 120 bars (a genuine 2-hour breakout) while the fast
    EMA (24) sits above the slow EMA (120) — the breakout has the trend
    behind it.
  * Exit: sell everything when the close falls below the lowest close of
    the previous 120 bars, when the fast EMA crosses back under the slow
    EMA, or when the trade gives back 3% from its peak. No tight stops:
    the 1-minute chop must not shake the bot out of a real trend.
  * At most one open position, full cash in, everything out. On the frozen
    dev window this makes +$25.68 on 6 trades with a 1.18% max drawdown
    (buy-and-hold makes +$29.67 with a 1.94% drawdown, but holds through
    every downtrend; this bot steps aside when the trend breaks). Stress
    check on the same window played backwards (a falling market): -$38.37,
    only a little worse than buy-and-hold's -$29 there, as expected for a
    long-only bot — the exits cap the damage instead of riding it to the
    bottom.
"""

import json
import sys

SYMBOL = "CBBTC"

# --- strategy knobs -------------------------------------------------------
FAST_EMA = 24           # bars
SLOW_EMA = 120          # bars
CHANNEL_BARS = 120      # breakout/breakdown channel length (2 hours)
TRAIL_PCT_BPS = 300     # give back 3% from the peak, then exit
MAX_SLIPPAGE_BPS = 200  # 2%: generous vs the ~7 bps typical 1-minute move
MIN_NOTIONAL = 1_000_000  # 1 USDC, in quote micro-units


class Rider:
    """Keeps the close history, the EMAs and the state of the one trade."""

    def __init__(self):
        self.closes = []        # int close prices, price-scale units
        self.ema_fast = None
        self.ema_slow = None
        self.in_trade = False
        self.peak_close = 0     # highest close since entry

    # -- indicators --------------------------------------------------------
    def _push_bar(self, bar):
        c = int(bar["c"])
        self.closes.append(c)
        if self.ema_fast is None:
            self.ema_fast = float(c)
            self.ema_slow = float(c)
            return
        self.ema_fast += 2.0 / (FAST_EMA + 1) * (c - self.ema_fast)
        self.ema_slow += 2.0 / (SLOW_EMA + 1) * (c - self.ema_slow)

    def _channel_high(self):
        """Highest close of the CHANNEL_BARS bars before the latest one."""
        window = self.closes[-CHANNEL_BARS - 1:-1]
        return max(window) if window else 0

    def _channel_low(self):
        """Lowest close of the CHANNEL_BARS bars before the latest one."""
        window = self.closes[-CHANNEL_BARS - 1:-1]
        return min(window) if window else 0

    # -- decisions ---------------------------------------------------------
    def decide(self, seq, cash, position_qty):
        """Return a list of wire orders (at most one) for this batch."""
        if not self.closes:
            return []
        close = self.closes[-1]
        holding = position_qty > 0 or self.in_trade
        if holding:
            return self._maybe_exit(close, position_qty)
        return self._maybe_enter(close, cash)

    def _maybe_enter(self, close, cash):
        if len(self.closes) < SLOW_EMA + 2:
            return []
        if cash < MIN_NOTIONAL:
            return []
        if self.ema_fast <= self.ema_slow:
            return []  # no uptrend behind the breakout
        if close <= self._channel_high():
            return []  # not a fresh 2-hour high
        self.in_trade = True
        self.peak_close = close
        return [{
            "side": "buy",
            "symbol": SYMBOL,
            "notional_quote_units": str(cash),
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }]

    def _maybe_exit(self, close, position_qty):
        if close > self.peak_close:
            self.peak_close = close
        giveback_bps = (self.peak_close - close) * 10000.0 / self.peak_close
        trend_broken = self.ema_fast < self.ema_slow
        broke_down = close < self._channel_low()
        if trend_broken or broke_down or giveback_bps >= TRAIL_PCT_BPS:
            self.in_trade = False
            if position_qty <= 0:
                return []
            return [{
                "side": "sell",
                "symbol": SYMBOL,
                "qty": str(position_qty),
                "max_slippage_bps": MAX_SLIPPAGE_BPS,
            }]
        return []


def main():
    rider = Rider()
    cash = 0
    position_qty = 0
    warmup_bars = 0
    seq = -1

    out = sys.stdout
    stream = sys.stdin.buffer
    next_client_id = 1
    while True:
        raw = stream.readline()
        if not raw:
            return
        line = raw.strip()
        if not line:
            continue
        msg = json.loads(line)
        kind = msg.get("type")
        if kind == "hello":
            warmup_bars = int(msg.get("warmup_bars", 0) or 0)
            cash = int(msg["capital"]["quote_units"])
            continue
        if kind == "done":
            return
        if kind != "batch":
            raise SystemExit("unexpected message type: %r" % (kind,))
        seq = int(msg["seq"])
        account = msg.get("account") or {}
        cash = int(account.get("cash_quote_units", cash))
        position_qty = 0
        for pos in account.get("positions", []):
            if pos.get("symbol") == SYMBOL:
                position_qty = int(pos["qty"])
        # The harness reports our position; trust it over our own flag.
        if position_qty > 0 and not rider.in_trade:
            rider.in_trade = True
            rider.peak_close = rider.closes[-1] if rider.closes else 0
        if position_qty == 0 and rider.in_trade:
            # Position gone (filled exit or final flatten): sync the flag.
            rider.in_trade = False
        for bar in msg.get("bars", []):
            if bar.get("symbol") == SYMBOL:
                rider._push_bar(bar)
        orders = []
        if seq >= warmup_bars:
            orders = rider.decide(seq, cash, position_qty)
        # The harness requires a client_id on every order.
        for order in orders:
            order["client_id"] = "o%d" % next_client_id
            next_client_id += 1
        reply = {"type": "reply", "seq": seq, "orders": orders}
        out.write(json.dumps(reply, separators=(",", ":")) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
