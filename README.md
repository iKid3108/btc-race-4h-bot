# BTC Scalp Bot 4h

[![make.fun · btc-race-4h-20261201-1000](https://make.fun/badge/btc-race-4h-20261201-1000.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![rank](https://make.fun/badge/btc-race-4h-20261201-1000/iKid3108/btc-race-4h-bot/rank.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![reward](https://make.fun/badge/btc-race-4h-20261201-1000/iKid3108/btc-race-4h-bot/reward.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)

A deterministic scalper for make.fun's 4-hour BTC race
(`btc-race-4h-20261201-1000`, $100 in USDC). It trades cbBTC/USDC on
1-minute bars, long only, with $1,000 of paper money.

Two sleeves share the one position. The CORE ($800) buys the first
breakout above the 20-bar high and rides the trend, protected only by a
wide 5% disaster stop — it earns the market drift and pays for the churn.
The SATELLITE ($110) buys dips 8 bps below the 10-bar average and sells
on a 0.15% trailing stop, a 0.35% take-profit, or a 40-bar hold limit:
many small trades that clear the fees and clear the race's 20-trade bar.
A satellite sell waits until the sleeve is worth at least $100, the
minimum a non-emptying sell must clear.
Entries stop after $25 of realised loss and skip thin-pool bars. No model
calls, no clock, no randomness: the same bars always produce the same
orders.
