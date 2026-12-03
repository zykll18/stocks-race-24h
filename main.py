"""Drift-rider stocks bot for make.fun stocks-race-24h-20261202-0400.

Own design, written from scratch (the kit's Python SDK shim is vendored
under vendor/ and only speaks the wire protocol; all strategy logic is here).

Why this shape: the four xStocks drift up slowly on the dev window (+15 to
+133 bps over 24h) while a full-size round trip costs ~42 bps, and the
noisiest asset (NVDAX) swings ~5 bps a minute. A 60-minute momentum bot
churns on that noise and loses money on the dev window (tested offline:
-$11 to -$19); buy-and-hold the drift makes money (+$2 to +$5). So the bot
rides the drift instead of chasing momentum:

  - Core: on the first scored batch, buy 20% of equity in EACH of the four
    assets (NVDAX, QQQX, SPYX, TSLAX) and hold them. That is $800 invested
    and $200 cash kept back, diversified across the universe instead of
    betting the whole book on whichever asset led yesterday.
  - Trailing stop, per asset: if an asset's close falls 2.0% below its peak
    since that position opened, sell the whole position in that asset and
    never re-buy its core. A 2% stop is wide enough that 1-minute noise
    (worst ~79 bps) never trips it, but a real downtrend exits early.
  - Filler: the race bar needs >= 20 trades, and the core only makes 4.
    Every 120 bars, buy $75 of the asset with the best 60-bar return and
    sell that slice 8 bars later. A $75 round trip costs ~$0.32 in fees,
    slippage and impact, and the slice rides the drift for its 8 bars, so
    the filler is nearly free and guarantees the trade count on any window
    (about 11 slices = 22 trades + 4 core buys = 26 trades per 24h).

All arithmetic is integer (bps via cross-multiplication, quantities from the
hello scales); no randomness, no clock, no environment reads: the bot is a
pure function of the bars it has seen, so two runs on the same data produce
byte-identical action logs.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOLS = ["NVDAX", "QQQX", "SPYX", "TSLAX"]
LOOK = 60                  # momentum lookback for the filler pick, bars
CORE_BPS = 2000            # core size per asset: 20% of equity (bps)
FILLER_EVERY = 120         # bars between filler buys
FILLER_NOTIONAL = 75_000_000   # $75, in quote units (micro-USDC)
FILLER_HOLD = 8            # bars to hold a filler slice
STOP_BPS = 200             # trailing stop per asset, from its peak (bps)
MAX_SLIP_BPS = 500         # fills move at most ~85 bps in the dev window
MIN_NOTIONAL = 1_000_000   # $1, in quote units (from hello.fees)


class Bot:
    def __init__(self):
        self.closes = {s: [] for s in SYMBOLS}  # closes seen per asset, ints
        self.peak = {}        # highest close since the position opened, per asset
        self.core_bought = set()  # assets whose core buy has gone out
        self.next_filler = FILLER_EVERY
        self.filler_sym = None
        self.filler_qty = 0
        self.filler_since = 0

    def ret60(self, sym):
        h = self.closes[sym]
        if len(h) <= LOOK:
            return None
        return h[-1] * 10000 // h[-1 - LOOK] - 10000

    def qty_for(self, state, sym, notional):
        """Raw units of sym that `notional` quote units buy at its latest close."""
        s = state.hello["symbols"]
        spec = next(x for x in s if x["symbol"] == sym)
        price = state.close(sym)
        if price is None or price <= 0:
            return 0
        return (notional * 10 ** (spec["qty_scale"] + spec["price_scale"])
                // (price * 10 ** state.hello["capital"]["quote_scale"]))

    def on_batch(self, state, batch):
        if state.warming_up:
            return []
        for sym in SYMBOLS:
            c = state.close(sym)
            if c is not None:
                self.closes[sym].append(c)

        # Core: buy 20% of equity in each asset on the first scored batches.
        # An asset with no bar yet is retried on the next batch; after 60
        # batches any asset still without a bar is skipped, not waited on.
        if len(self.core_bought) < len(SYMBOLS) and state.seq < 60:
            orders = []
            for sym in SYMBOLS:
                if sym in self.core_bought or state.close(sym) is None:
                    continue
                amount = state.equity * CORE_BPS // 10000
                amount = min(amount, state.weight_room(sym))
                if amount >= MIN_NOTIONAL:
                    orders.append({"side": "buy", "symbol": sym,
                                   "notional_quote_units": amount,
                                   "max_slippage_bps": MAX_SLIP_BPS})
                    self.core_bought.add(sym)
                    self.peak[sym] = state.close(sym)
            if orders:
                return orders
            return []

        # Trailing stop, per asset: sell the whole position when its close is
        # 2% below its peak since the position opened.
        held = [s for s in SYMBOLS if s in state.positions]
        outs = []
        for sym in held:
            c = state.close(sym)
            if c is None:
                continue
            if sym not in self.peak or c > self.peak[sym]:
                self.peak[sym] = c
            if c * 10000 <= self.peak[sym] * (10000 - STOP_BPS):
                outs.append(sym)
        if outs:
            if self.filler_sym in outs:
                self.filler_sym = None
            for sym in outs:
                self.peak.pop(sym, None)
            return [{"side": "sell", "symbol": sym,
                     "qty": state.positions[sym].qty,
                     "max_slippage_bps": MAX_SLIP_BPS} for sym in outs]

        # Filler: sell the open slice after FILLER_HOLD bars.
        if self.filler_sym is not None:
            self.filler_since += 1
            if self.filler_since >= FILLER_HOLD:
                sym = self.filler_sym
                self.filler_sym = None
                holding = state.positions.get(sym)
                if holding is not None and holding.qty > 0:
                    qty = min(self.filler_qty, holding.qty)
                    if state.value(sym, qty) >= MIN_NOTIONAL or qty == holding.qty:
                        return [{"side": "sell", "symbol": sym, "qty": qty,
                                 "max_slippage_bps": MAX_SLIP_BPS}]
            return []

        # Filler: every FILLER_EVERY bars, buy $75 of the asset with the best
        # 60-bar return.
        if state.seq >= self.next_filler:
            self.next_filler += FILLER_EVERY
            best, best_r = None, None
            for sym in SYMBOLS:
                r = self.ret60(sym)
                if r is not None and (best_r is None or r > best_r):
                    best, best_r = sym, r
            if best is not None and state.cash >= FILLER_NOTIONAL:
                qty = self.qty_for(state, best, FILLER_NOTIONAL)
                if qty > 0:
                    self.filler_sym = best
                    self.filler_qty = qty
                    self.filler_since = 0
                    if best not in state.positions:
                        self.peak[best] = state.close(best)
                    return [{"side": "buy", "symbol": best,
                             "notional_quote_units": FILLER_NOTIONAL,
                             "max_slippage_bps": MAX_SLIP_BPS}]
        return []


BOT = Bot()
makefun_bars.run(BOT.on_batch)
