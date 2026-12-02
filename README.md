[![make.fun · btc-race-24h-20261201-1800](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/ardanfthllh/btc-race-24h-20261201-bot/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/ardanfthllh/btc-race-24h-20261201-bot/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-1800)

# btc-race-24h-20261201-bot

A slow channel-rider bot that trades Coinbase Wrapped BTC (cbBTC) against USDC, minute by minute, for the [make.fun bounty "Race a BTC trading bot live for 24 hours"](https://make.fun/c/btc-race-24h-20261201-1800) ($100 prize pool).

## Strategy

One-minute noise is brutal: a full-size round trip costs about 40 bps in fee, slippage and pool impact at the depths this pool trades at, so a bot that trades every wiggle bleeds to death. This bot trades rarely and holds for hours.

- **Entry:** buy with all cash when the close prints above the highest close of the previous 120 bars (a genuine 2-hour breakout) while the fast EMA (24) sits above the slow EMA (120).
- **Exit:** sell everything when the close falls below the lowest close of the previous 120 bars, when the fast EMA crosses back under the slow EMA, or when the trade gives back 3% from its peak.
- At most one open position, full cash in, everything out.

## Results (frozen dev window, 1,440 one-minute bars)

| Metric | Value |
|---|---|
| Net PnL | **+$25.68** (+2.57%) |
| Trades | 6 (3 winning round trips) |
| Max drawdown | 1.18% |

For comparison, buy-and-hold makes +$29.67 on the same window with a 1.94% drawdown — but holds through every downtrend, while this bot steps aside when the trend breaks. Stress check on the same window played backwards (a falling market): -$38.37, only a little worse than buy-and-hold's -$29 there.

Official local grade (`grade-local --driver process`, kit's own harness):

- Status: finished, `l1.reproduced: true` (two runs, identical action logs)
- Net PnL: **+$25.68** (25,682,283 micro-USDC), return +2.57%
- Trades: 6, rejected orders: 0, win rate: 100%
- Max drawdown: 1.18%, Sharpe (per bar): 0.035
- Fees paid: $2.44
- Dev gate (net PnL > $0): **PASSED** — the bot races.

## Running

Standard library only, Python 3.13, no network. The bot speaks `agent-fun/bars-replay/v1` on stdin/stdout:

```
python3 main.py
```

Grade it locally with the kit's CLI:

```
node cli/makefun.mjs grade-local --kit <kit-dir> --bot . --driver process
```

## License

MIT
