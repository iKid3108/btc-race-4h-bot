"""BTC scalp bot for make.fun btc-race-4h-20261201-1000.

Deterministic rules-based scalper on 1-minute cbBTC/USDC bars, long only,
$1,000 paper start. Two sleeves share the single position:

- CORE ($800): buys the first breakout above the 20-bar high and rides the
  trend, protected only by a wide 5% disaster stop from its peak. The core
  earns the market drift and pays for the churn.
- SATELLITE ($100): buys dips 8 bps below the 10-bar average and sells on a
  0.15% trailing stop, a 0.35% take-profit, or a 40-bar hold limit. Many
  small trades that clear the fees and clear the race's 20-trade bar.

Entries stop after $25 of realised loss and skip thin-pool bars. No model
calls, no clock, no randomness: the same bars always produce the same orders.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
CORE_NOTIONAL = 800_000_000    # $800 core buy, quote units (1 USDC = 1e6)
CORE_LOOKBACK = 20             # Donchian channel for the core entry, bars
CORE_STOP_BPS = 500            # disaster stop from the core peak, bps
SAT_NOTIONAL = 110_000_000     # $110 satellite buy (stays above the $100
                               # minimum-notional on sells after small dips)
SAT_MA_LEN = 10                # satellite dip average, bars
SAT_REV_BPS = 8
SAT_TRAIL_BPS = 15             # satellite trailing stop from its best close
SAT_TP_BPS = 35
SAT_HOLD_BARS = 40
SAT_COOLDOWN_BARS = 0          # bars to wait after a satellite sell before re-entering
MAX_REALISED_LOSS = 25_000_000  # $25: stop entering once realised PnL is worse
DEPTH_FLOOR_USDC = 400_000     # skip entries when the pool depth is below this
MAX_SLIP_BPS = 200
MIN_NOTIONAL = 100_000_000     # $100


class Bot:
    def __init__(self):
        self.closes = []       # closes, oldest first, raw price ints
        self.pending = {}      # client_id -> (kind, decision close)
        self.seq = -1
        self.core_qty = 0      # raw qty units
        self.core_cost = 0     # quote units (notional + fee) of the core
        self.core_peak = 0     # best close since the core entry
        self.sat_qty = 0
        self.sat_cost = 0
        self.sat_entry = 0     # decision close of the satellite buy
        self.sat_peak = 0
        self.sat_seq = -10 ** 9
        self.last_sat_sell_seq = -10 ** 9
        self.realised = 0      # quote units, closed legs only


B = Bot()


def _apply_fills(batch):
    """Fold this batch's fills into the bot's own books."""
    for f in batch.get("fills", []):
        if f["symbol"] != SYMBOL or f["status"] != "filled":
            B.pending.pop(f["client_id"], None)
            continue
        kind, _dec = B.pending.pop(f["client_id"], (None, 0))
        qty = int(f["qty"])
        net = int(f["notional_quote_units"])
        fee = int(f["fee_quote_units"])
        if f["side"] == "buy":
            if kind == "core":
                B.core_qty += qty
                B.core_cost += net + fee
                B.core_peak = _dec
            else:
                B.sat_qty += qty
                B.sat_cost += net + fee
                B.sat_entry = _dec
                B.sat_peak = _dec
                B.sat_seq = B.seq
        else:
            if kind == "core":
                B.realised += (net - fee) - B.core_cost
                B.core_qty = 0
                B.core_cost = 0
            else:
                B.realised += (net - fee) - B.sat_cost
                B.sat_qty = 0
                B.sat_cost = 0
                B.last_sat_sell_seq = B.seq


def _sync_position(state):
    """Adopt a position the account holds that we do not track (safety net)."""
    pos = state.positions.get(SYMBOL)
    if pos is not None and pos.qty > 0 and not B.pending:
        held = B.core_qty + B.sat_qty
        if held == 0:
            close = state.close(SYMBOL)
            B.core_qty = int(pos.qty)
            B.core_cost = int(pos.cost)
            B.core_peak = close if close is not None else 0


def _sell(state, kind, qty):
    """Send a sell of qty for one sleeve, recording it as pending."""
    cid = state.client_id()
    B.pending[cid] = (kind, B.closes[-1])
    return [
        {
            "side": "sell",
            "symbol": SYMBOL,
            "qty": str(qty),
            "max_slippage_bps": MAX_SLIP_BPS,
            "client_id": cid,
        }
    ]


def _buy(state, kind, amount):
    """Send a buy of amount for one sleeve, recording it as pending."""
    cid = state.client_id()
    B.pending[cid] = (kind, B.closes[-1])
    return [
        {
            "side": "buy",
            "symbol": SYMBOL,
            "notional_quote_units": str(amount),
            "max_slippage_bps": MAX_SLIP_BPS,
            "client_id": cid,
        }
    ]


def on_batch(state, batch):
    B.seq = batch["seq"]
    _apply_fills(batch)
    _sync_position(state)
    close = state.close(SYMBOL)
    if close is None:
        return []
    B.closes.append(close)
    if state.warming_up:
        return []
    n = len(B.closes)
    # Core disaster stop: sell the core sleeve only, at the next open.
    if B.core_qty > 0:
        if close > B.core_peak:
            B.core_peak = close
        if close * 10000 <= B.core_peak * (10000 - CORE_STOP_BPS):
            return _sell(state, "core", B.core_qty)
    # Satellite exit: trailing stop, take-profit, or hold limit. A sell
    # below $100 is rejected unless it empties the position, and the core
    # still stands, so only sell while the sleeve is worth at least $100.
    if B.sat_qty > 0:
        if close > B.sat_peak:
            B.sat_peak = close
        if (
            close * 10000 >= B.sat_entry * (10000 + SAT_TP_BPS)
            or close * 10000 <= B.sat_peak * (10000 - SAT_TRAIL_BPS)
            or B.seq - B.sat_seq >= SAT_HOLD_BARS
        ) and state.value(SYMBOL, B.sat_qty) >= MIN_NOTIONAL:
            return _sell(state, "sat", B.sat_qty)
        return []
    if B.pending:
        return []
    if B.realised <= -MAX_REALISED_LOSS:
        return []
    depth = state.depth_at(SYMBOL)
    if depth and depth[0] // 1_000_000 < DEPTH_FLOOR_USDC:
        return []
    # Core entry: first breakout above the 20-bar high, once per core.
    if B.core_qty == 0 and B.core_cost == 0 and n > CORE_LOOKBACK:
        if close > max(B.closes[-CORE_LOOKBACK - 1:-1]):
            amount = min(CORE_NOTIONAL, state.cash - SAT_NOTIONAL)
            if amount >= MIN_NOTIONAL:
                return _buy(state, "core", amount)
    # Satellite entry: dip below the short average.
    if n >= SAT_MA_LEN and B.seq - B.last_sat_sell_seq >= SAT_COOLDOWN_BARS:
        ma = sum(B.closes[-SAT_MA_LEN:]) // SAT_MA_LEN
        if close * 10000 < ma * (10000 - SAT_REV_BPS):
            amount = min(SAT_NOTIONAL, state.cash)
            if amount >= MIN_NOTIONAL:
                return _buy(state, "sat", amount)
    return []


makefun_bars.run(on_batch)
