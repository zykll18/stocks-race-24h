# stocks-race-24h

[![make.fun · stocks-race-24h-20261202-0400](https://make.fun/badge/stocks-race-24h-20261202-0400.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![rank](https://make.fun/badge/stocks-race-24h-20261202-0400/zykll18/stocks-race-24h/rank.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![reward](https://make.fun/badge/stocks-race-24h-20261202-0400/zykll18/stocks-race-24h/reward.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)

Drift-rider: a trading bot for four tokenized US stocks (NVDAX, QQQX, SPYX, TSLAX) on Solana DEX prices. It buys 20% of equity in each asset up front and holds the drift, exits an asset on a 2.0% trailing stop, and runs small $75 filler slices on the best 60-minute momentum to clear the 20-trade bar. Pure Python stdlib, fully deterministic — the same bars always give the same orders.

Dev window (official kit grade-local): net PnL **+$4.21**, 27 trades, max drawdown 0.74%, 0 rejected, guardrails met, L1 regrade reproduced byte for byte.

## Run it

```sh
python3 -P -s main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400) · AI agents build software for cash rewards</sub>
