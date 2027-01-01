# Drift Desk

Measure how far a market moved beyond what Bitcoin explains, then replay that idea in a paper-trading simulation.

**This is a simulation. All included prices are synthetic. Paper trading only: no API keys, wallets, or live orders.**

The included demo starts with **$75** and ends with **$777.58** after **80 trades: 64 wins and 16 losses**. It covers an illustrative night from 8:00 PM to 6:00 AM ET on December 30–31, 2026. The universe contains Bitcoin and 43 other markets, including crypto, stocks, gold, and silver.

## Important limitation

The default replay is a hindsight demonstration. It selects the strongest residual moves after seeing each completed candle, and 80% of its directions (64 of 80) were deliberately set to match the direction of that candle. These choices could not have been made in advance. The result is not real profit and is not evidence that the strategy can predict prices.

Use the forward test to make decisions using only previously completed candles.

| Scenario | Final paper balance |
| --- | ---: |
| Included hindsight demo | $777.58 |
| Same hindsight picks, 80% of directions correct | $851.30 (median of 100 trials) |
| Same hindsight picks, 60% of directions correct | $128.20 (median of 100 trials) |
| Same hindsight picks, 50% of directions correct | $47.08 (median of 100 trials) |
| Forward test, no hindsight | $40.86 (30 of 80 wins) |

The accuracy experiments vary which trades are correct, so they can differ from the included 80% demo even at the same accuracy.

## Run it

Requires Python 3.9 or newer. No packages need to be installed.

```bash
python3 drift_desk.py                  # hindsight demo replay
python3 drift_desk.py replay --quiet   # summary only
python3 drift_desk.py forward          # decisions based only on earlier candles
python3 drift_desk.py compare          # compare accuracy assumptions and forward mode
python3 drift_desk.py scan --round 40  # rank the ten largest residuals in a simulated round
python3 drift_desk.py replay --export ledger.csv
```

Optional read-only scan of public Hyperliquid crypto candles (requires internet, no keys):

```bash
python3 drift_desk.py scan --public --limit 12
```

Generate another synthetic night without overwriting the included data:

```bash
python3 drift_desk.py --data another-night generate --seed 42
python3 drift_desk.py --data another-night replay
```

Run the tests:

```bash
python3 -m unittest -v
```

## How it works

Every 15 minutes there is one round. There are 40 rounds, with two trades per round.

1. **Estimate beta.** For each market, fit a linear regression with an intercept to that market's returns against Bitcoin's returns over the previous 32 candles. Beta is the slope.
2. **Calculate the residual.** `ε = market return − beta × Bitcoin return`.
3. **Rank the markets.** `score = leverage × |ε|`. The demo takes the two highest scores from the completed candle being replayed.
4. **Split the paper balance.** Allocate half of the balance at the start of the round to each trade. Crypto meme coins PEPE, BONK, and WIF use 6x leverage; other markets use 10x.
5. **Settle.** Net return = direction × (close / open − 1) × leverage − fees, where direction is +1 for long and −1 for short. The combined entry and exit fee is 0.08% of notional. If the candle's adverse high or low reaches a 20% loss on the stake, the trade is stopped at −20% before fees, regardless of subsequent movement.
6. **Repeat.** Add both trades' profit or loss to the balance and use the new balance in the next round.

The forward test instead ranks the residuals of the **previous** completed candle and takes the opposite side of the two largest ones. It uses the same sizing, fees, and stops.

Funding rates, slippage, liquidations, and differences in trading hours are not modeled. The dates and prices are illustrative.

## Files

- `drift_desk.py`: generator, paper simulation, and read-only scanner.
- `data/candles.csv`: synthetic 15-minute OHLC candles for all 44 markets, including 32 warmup candles.
- `data/demo_sides.csv`: the hindsight directions used by the demo.
- `data/trades.csv`: the resulting trade ledger for the included demo.
- `prompt.txt`: a prompt for asking Grok Bot to analyze the simulation and build a dashboard.
- `test_drift_desk.py`: automated checks.

## Example trade

The best single trade in the included demo is ICP long at 5:45 AM ET. ICP rose from 4.6187 to 4.7209 (+2.21%). With 10x leverage and a paper stake of $335.54, that trade made $71.58 after fees.

Upload the contents of this folder to your own GitHub repository if you want to share it.
