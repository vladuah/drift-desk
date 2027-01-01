#!/usr/bin/env python3
"""Drift Desk: paper trading on the part of each market's return that Bitcoin does not explain.

Standard library only. There is no wallet, API-key, or order functionality.
"""
import argparse
import csv
import json
import math
import random
import statistics
import sys
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
CAPITAL = 75.0
ROUNDS = 40
WARMUP = 32
INTERVAL = 15
FEE = 0.0008          # combined entry and exit fee, per unit of notional
STOP = 0.20           # loss before fees, as a fraction of the stake
SEED = 2701
BEGIN = datetime(2026, 12, 30, 20, 0)  # illustrative timestamp, US Eastern

# ticker, starting price, typical beta, leverage, idiosyncratic volatility
MARKETS = [
    ("BTC", 92400, 1.00, 5, 0.0),
    ("ETH", 3260, 1.15, 5, .0020), ("SOL", 142.5, 1.35, 5, .0026),
    ("XRP", 2.18, 1.10, 5, .0024), ("DOGE", .164, 1.30, 5, .0030),
    ("LINK", 16.8, 1.20, 5, .0025), ("AVAX", 24.6, 1.25, 5, .0027),
    ("SUI", 1.86, 1.40, 5, .0031), ("ADA", .452, 1.05, 5, .0025),
    ("LTC", 91.2, .85, 5, .0018), ("DOT", 3.24, 1.12, 5, .0026),
    ("NEAR", 2.74, 1.30, 5, .0030), ("APT", 3.91, 1.28, 5, .0029),
    ("ARB", .386, 1.35, 5, .0030), ("OP", .684, 1.32, 5, .0029),
    ("INJ", 10.7, 1.38, 5, .0032), ("TIA", 1.42, 1.45, 5, .0034),
    ("SEI", .192, 1.30, 5, .0031), ("ATOM", 3.75, 1.02, 5, .0023),
    ("UNI", 6.82, 1.18, 5, .0027), ("AAVE", 218, 1.20, 5, .0028),
    ("HBAR", .126, .98, 5, .0025), ("FIL", 1.94, 1.08, 5, .0027),
    ("ICP", 4.62, 1.10, 5, .0026), ("ONDO", .518, 1.22, 5, .0030),
    ("JUP", .347, 1.36, 5, .0032), ("RENDER", 2.36, 1.30, 5, .0030),
    ("PEPE", .0000084, 1.45, 3, .0035), ("BONK", .0000142, 1.40, 3, .0034),
    ("WIF", .486, 1.42, 3, .0036), ("ENA", .284, 1.38, 5, .0033),
    ("AAPL", 268.4, .30, 5, .0016), ("NVDA", 184.7, .65, 5, .0022),
    ("TSLA", 438.2, .70, 5, .0025), ("AMZN", 232.8, .40, 5, .0017),
    ("MSFT", 486.3, .32, 5, .0015), ("META", 642.5, .45, 5, .0019),
    ("GOOGL", 304.6, .35, 5, .0017), ("AMD", 216.8, .72, 5, .0023),
    ("COIN", 286.4, 1.05, 5, .0026), ("PLTR", 176.3, .60, 5, .0022),
    ("NFLX", 96.8, .28, 5, .0018), ("GOLD", 4380, .05, 5, .0012),
    ("SILVER", 64.5, .15, 5, .0018),
]
MARKETS = [(t, p, b, lev * 2, v) for t, p, b, lev, v in MARKETS]
TICKERS = [m[0] for m in MARKETS]
META = {m[0]: m for m in MARKETS}
ALTS = TICKERS[1:]


def stamp(k):
    return BEGIN + timedelta(minutes=INTERVAL * (k - WARMUP))


def time_label(k):
    t = stamp(k)
    return t.strftime("%I:%M %p").lstrip("0")


def fit_beta(coin, btc):
    """Slope of an ordinary least-squares fit with an intercept."""
    if len(coin) != len(btc) or len(coin) < 2:
        raise ValueError("Beta needs two equally sized series with at least two observations")
    mc, mb = statistics.fmean(coin), statistics.fmean(btc)
    variance = sum((b - mb) ** 2 for b in btc)
    if variance == 0:
        return 0.0
    return sum((c - mc) * (b - mb) for c, b in zip(coin, btc)) / variance


def residual(move, beta, btc_move):
    return move - beta * btc_move


def generate(seed=SEED):
    """Create a reproducible synthetic night, including a deliberately biased demo scenario."""
    rng = random.Random(seed)
    def normal():
        u = max(rng.random(), 1e-12)
        v = rng.random()
        return math.sqrt(-2 * math.log(u)) * math.cos(2 * math.pi * v)

    total = WARMUP + ROUNDS
    prices = {m[0]: float(m[1]) for m in MARKETS}
    rows = []
    last_pair = []
    for k in range(total):
        b = normal() * .0025
        shocks = {}
        chosen = []
        if k >= WARMUP:
            pool = [t for t in ALTS if t not in last_pair]
            for _ in range(2):
                pick = pool.pop(int(rng.random() * len(pool)))
                direction = 1 if rng.random() < .5 else -1
                chosen.append((pick, direction))
            last_pair = [p[0] for p in chosen]
            for pick, direction in chosen:
                size = .006 + .012 * rng.random()
                shocks[pick] = direction * size

        for ticker, _, beta, lev, vol in MARKETS:
            o = prices[ticker]
            move = b if ticker == "BTC" else beta * b + normal() * vol + shocks.get(ticker, 0.0)
            path = [o]
            for step in range(1, 9):
                u = step / 8
                noise = 0 if step == 8 else normal() * (.0007 if ticker == "BTC" else .0018)
                path.append(o * (1 + move * u + noise))
            c = path[-1]
            hi = max(path) * (1 + rng.random() * .0006)
            lo = min(path) * (1 - rng.random() * .0006)
            c = float(f"{c:.10g}")
            prices[ticker] = c
            rows.append({
                "bar": k,
                "time_et": stamp(k).strftime("%Y-%m-%d %H:%M"),
                "market": ticker,
                "open": f"{o:.10g}",
                "high": f"{hi:.10g}",
                "low": f"{lo:.10g}",
                "close": f"{c:.10g}",
            })
    return rows


def write_csv(path, rows, fields=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or list(rows[0])
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def load(directory=DATA):
    directory = Path(directory)
    candles = {t: [None] * (WARMUP + ROUNDS) for t in TICKERS}
    with (directory / "candles.csv").open(newline="") as f:
        for r in csv.DictReader(f):
            k = int(r["bar"])
            c = {key: float(r[key]) for key in ("open", "high", "low", "close")}
            if not (0 <= k < WARMUP + ROUNDS and r["market"] in candles):
                raise ValueError("Unexpected candle in data")
            if candles[r["market"]][k] is not None:
                raise ValueError(f"Duplicate candle: {r['market']} bar {k}")
            if not (0 < c["low"] <= min(c["open"], c["close"]) <= max(c["open"], c["close"]) <= c["high"] + 1e-12):
                # CSV rounding can put a bound a fraction below/above the body.
                tol = max(c.values()) * 1e-8
                if not (c["low"] > 0 and c["low"] <= min(c["open"], c["close"]) + tol
                        and c["high"] + tol >= max(c["open"], c["close"])):
                    raise ValueError(f"Invalid OHLC candle: {r['market']} bar {k}")
            candles[r["market"]][k] = c
    if any(c is None for series in candles.values() for c in series):
        raise ValueError("Candle data is incomplete")
    with (directory / "demo_sides.csv").open(newline="") as f:
        sides = list(csv.DictReader(f))
    return candles, sides


def change(c):
    return c["close"] / c["open"] - 1


def analyze(candles):
    """Score every bar against Bitcoin using only the 32 bars before it to estimate beta."""
    returns = {t: [change(c) for c in series] for t, series in candles.items()}
    result = {}
    for k in range(WARMUP, WARMUP + ROUNDS):
        scored = {}
        bm = returns["BTC"][k]
        for t in ALTS:
            beta = fit_beta(returns[t][k - WARMUP:k], returns["BTC"][k - WARMUP:k])
            move = returns[t][k]
            delta = residual(move, beta, bm)
            lev = META[t][3]
            scored[t] = {
                "market": t, "beta": beta, "move": move, "btc": bm,
                "expected": beta * bm, "delta": delta, "leverage": lev,
                "score": abs(delta) * lev,
            }
        result[k] = scored
    return result


def ranked(scores):
    return sorted(scores.values(), key=lambda s: (-s["score"], s["market"]))


def settle(side, lev, candle):
    sign = 1 if side == "LONG" else -1
    o = candle["open"]
    adverse = (o - candle["low"]) / o if sign == 1 else (candle["high"] - o) / o
    stopped = adverse * lev >= STOP
    gross = -STOP if stopped else sign * change(candle) * lev
    return gross - FEE * lev, stopped


def simulate(candles, sides, mode="demo", accuracy=1.0, seed=7, scores=None):
    scores = scores if scores is not None else analyze(candles)
    rng = random.Random(seed)
    side_map = {(int(r["bar"]), r["market"]): r["side"] for r in sides}
    balance = CAPITAL
    rounds = []
    peak = CAPITAL
    max_dd = 0.0
    for i in range(ROUNDS):
        k = WARMUP + i
        if mode == "demo":
            picks = ranked(scores[k])[:2]
        elif mode == "forward":
            # Only the previous completed bar is used. Fade an unusually large residual.
            if k - 1 in scores:
                signal = scores[k - 1]
            else:
                signal = {}
                p = k - 1
                br = [change(c) for c in candles["BTC"]]
                for t in ALTS:
                    cr = [change(c) for c in candles[t][p - 16:p]]
                    beta = fit_beta(cr, br[p - 16:p])
                    delta = residual(change(candles[t][p]), beta, br[p])
                    lev = META[t][3]
                    signal[t] = dict(market=t, beta=beta, move=change(candles[t][p]),
                                     btc=br[p], expected=beta * br[p], delta=delta,
                                     leverage=lev, score=abs(delta) * lev)
            picks = ranked(signal)[:2]
        else:
            raise ValueError(f"Unknown mode: {mode}")

        before = balance
        stake = before / 2
        trades = []
        for s in picks:
            t = s["market"]
            if mode == "demo":
                side = side_map[(k, t)]
                if side not in ("LONG", "SHORT"):
                    raise ValueError(f"Invalid side for {t}")
                actual = 1 if change(candles[t][k]) >= 0 else -1
                correct = 1 if actual > 0 else -1
                if accuracy < 1:
                    direction = correct if rng.random() < accuracy else -correct
                    side = "LONG" if direction > 0 else "SHORT"
            else:
                side = "SHORT" if s["delta"] > 0 else "LONG"
            candle = candles[t][k]
            net, stopped = settle(side, s["leverage"], candle)
            trades.append(dict(s, bar=k, round=i + 1, side=side, stake=stake,
                               net=net, pnl=stake * net, stopped=stopped,
                               entry=candle["open"], exit=candle["close"]))
        balance = before + sum(t["pnl"] for t in trades)
        peak = max(peak, balance)
        max_dd = max(max_dd, 1 - balance / peak)
        rounds.append(dict(index=i, bar=k, time=time_label(k), before=before,
                           balance=balance, trades=trades))
    trades = [t for r in rounds for t in r["trades"]]
    wins = sum(t["pnl"] > 0 for t in trades)
    return dict(rounds=rounds, trades=trades, balance=balance, wins=wins,
                losses=len(trades) - wins, max_drawdown=max_dd)


def create(directory=DATA, seed=SEED, force=False):
    directory = Path(directory)
    targets = [directory / "candles.csv", directory / "demo_sides.csv", directory / "trades.csv"]
    if not force and any(p.exists() for p in targets):
        raise FileExistsError("Data already exists. Use --force to overwrite it, or --data with another directory.")
    rows = generate(seed)
    write_csv(directory / "candles.csv", rows)
    # Load temporarily with an empty sides file.
    write_csv(directory / "demo_sides.csv", [], ["bar", "market", "side"])
    candles, _ = load(directory)
    scores = analyze(candles)
    sides = []
    rng = random.Random(seed + 1)
    winners = [True] * 64 + [False] * 16
    for i in range(len(winners) - 1, 0, -1):
        j = int(rng.random() * (i + 1))
        winners[i], winners[j] = winners[j], winners[i]
    for k in range(WARMUP, WARMUP + ROUNDS):
        for slot, s in enumerate(ranked(scores[k])[:2]):
            t = s["market"]
            direction = 1 if s["move"] >= 0 else -1
            if not winners[(k - WARMUP) * 2 + slot]:
                direction *= -1
            sides.append(dict(bar=k, market=t, side="LONG" if direction > 0 else "SHORT"))
    write_csv(directory / "demo_sides.csv", sides)
    run = simulate(candles, sides, scores=scores)
    export(run, directory / "trades.csv")


def export(run, path):
    rows = []
    for r in run["rounds"]:
        for t in r["trades"]:
            rows.append({
                "round": t["round"], "time_et": stamp(t["bar"]).strftime("%Y-%m-%d %H:%M"),
                "market": t["market"], "side": t["side"], "leverage": t["leverage"],
                "entry": f'{t["entry"]:.10g}', "exit": f'{t["exit"]:.10g}',
                "beta": f'{t["beta"]:.6f}', "bitcoin_pct": f'{t["btc"] * 100:.6f}',
                "residual_pct": f'{t["delta"] * 100:.6f}', "stake": f'{t["stake"]:.6f}',
                "pnl": f'{t["pnl"]:.6f}', "balance_after_round": f'{r["balance"]:.6f}',
            })
    write_csv(path, rows)


def money(v):
    return ("-$" if v < 0 else "$") + f"{abs(v):,.2f}"


def price(v):
    if v >= 1000:
        return f"{v:,.0f}" if v >= 10000 else f"{v:,.1f}"
    if v >= 1:
        return f"{v:,.2f}"
    if v >= .01:
        return f"{v:.4f}"
    return f"{v:.8f}".rstrip("0")


def print_run(run, mode, quiet=False):
    if mode == "demo":
        print("SIMULATION — synthetic prices. Hindsight demo: picks and directions were chosen after seeing the full candle.")
    else:
        print("SIMULATION — forward paper test: each decision uses only the previous completed candle.")
    if not quiet:
        for r in run["rounds"]:
            parts = [f'{t["market"]:<6} {t["side"]:<5} {t["leverage"]}x  {t["delta"]:+7.2%}  {money(t["pnl"]):>10}'
                     for t in r["trades"]]
            print(f'{r["time"]:>8} ET | ' + " | ".join(parts) + f' | {money(r["balance"])}')
    print(f'\n{money(CAPITAL)} -> {money(run["balance"])} | {len(run["trades"])} trades | '
          f'{run["wins"]} wins | {run["losses"]} losses | max drawdown {run["max_drawdown"]:.1%}')
    print("Paper only. This is not evidence of future performance.")


def compare(candles, sides, scores):
    print("SIMULATION — comparison runs")
    base = simulate(candles, sides, scores=scores)
    print(f'Hindsight demo                 {money(base["balance"]):>12}   {base["wins"]}/{len(base["trades"])} wins')
    for accuracy in (.8, .6, .5):
        finals = []
        for seed in range(100):
            r = simulate(candles, sides, accuracy=accuracy, seed=seed, scores=scores)
            finals.append(r["balance"])
        print(f'Hindsight picks, {accuracy:.0%} correct   {money(statistics.median(finals)):>12}   median of 100 trials')
    forward = simulate(candles, sides, mode="forward", scores=scores)
    print(f'Forward paper test             {money(forward["balance"]):>12}   {forward["wins"]}/{len(forward["trades"])} wins')


def public_scan(limit=12):
    """Read public Hyperliquid candles. No authentication and no orders."""
    def request(body):
        req = urllib.request.Request("https://api.hyperliquid.xyz/info",
                                     data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as response:
            return json.load(response)

    step = INTERVAL * 60 * 1000
    end = int(time.time() * 1000) // step * step

    def fetch(coin):
        bars = request({"type": "candleSnapshot", "req": {
            "coin": coin, "interval": "15m",
            "startTime": end - (WARMUP + 1) * step, "endTime": end - 1}})
        return {int(b["t"]): float(b["c"]) / float(b["o"]) - 1
                for b in bars if end - (WARMUP + 1) * step <= int(b["t"]) < end}

    btc = fetch("BTC")
    last = end - step
    found = []
    if last not in btc:
        raise RuntimeError("The latest closed Bitcoin candle is unavailable")
    for t in [m for m in ALTS if m not in
              {"AAPL", "NVDA", "TSLA", "AMZN", "MSFT", "META", "GOOGL", "AMD", "COIN", "PLTR", "NFLX", "GOLD", "SILVER"}][:limit]:
        try:
            c = fetch(t)
        except Exception as exc:
            print(f"Skipping {t}: {exc}", file=sys.stderr)
            continue
        common = sorted(ts for ts in c if ts in btc and ts != last)
        if last in c and len(common) >= 16:
            beta = fit_beta([c[ts] for ts in common], [btc[ts] for ts in common])
            lev = META[t][3]
            delta = residual(c[last], beta, btc[last])
            found.append(dict(market=t, move=c[last], beta=beta, delta=delta,
                              leverage=lev, score=abs(delta) * lev))
        time.sleep(.15)
    print("READ-ONLY SCAN — latest closed 15-minute candle from Hyperliquid")
    print(f"Bitcoin: {btc[last]:+.2%}")
    show_scores(found)


def show_scores(items):
    print(f'{"MARKET":<8} {"MOVE":>9} {"BETA":>7} {"RESIDUAL":>10} {"LEVERAGE":>9}')
    for s in sorted(items, key=lambda x: -x["score"]):
        print(f'{s["market"]:<8} {s["move"]:>+9.2%} {s["beta"]:>7.2f} {s["delta"]:>+10.2%} {str(s["leverage"])+"x":>9}')
    print("Past price changes do not determine the next move.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=DATA, help="directory containing the generated data")
    sub = p.add_subparsers(dest="command")
    replay = sub.add_parser("replay", help="replay the hindsight demo (default)")
    replay.add_argument("--quiet", action="store_true")
    replay.add_argument("--export", type=Path, help="write the trade ledger to a CSV file")
    forward = sub.add_parser("forward", help="run a paper test without hindsight")
    forward.add_argument("--quiet", action="store_true")
    forward.add_argument("--export", type=Path)
    sub.add_parser("compare", help="compare accuracy assumptions and the forward test")
    gen = sub.add_parser("generate", help="generate a synthetic night")
    gen.add_argument("--seed", type=int, default=SEED)
    gen.add_argument("--force", action="store_true")
    scan = sub.add_parser("scan", help="rank residuals in one simulated round, or read public market data")
    scan.add_argument("--round", type=int, default=ROUNDS, choices=range(1, ROUNDS + 1), metavar="1-40")
    scan.add_argument("--public", action="store_true", help="read public Hyperliquid candles over the network")
    scan.add_argument("--limit", type=int, default=12, help="maximum number of public crypto markets")
    a = p.parse_args()
    try:
        if a.command == "generate":
            create(a.data, a.seed, a.force)
            print(f"Generated synthetic data in {a.data}")
            return
        if a.command == "scan" and a.public:
            if not 1 <= a.limit <= 30:
                p.error("--limit must be between 1 and 30")
            public_scan(a.limit)
            return
        candles, sides = load(a.data)
        scores = analyze(candles)
        if a.command == "compare":
            compare(candles, sides, scores)
        elif a.command == "scan":
            k = WARMUP + a.round - 1
            print(f"SIMULATION — synthetic prices, {time_label(k)} ET; Bitcoin {change(candles['BTC'][k]):+.2%}")
            show_scores(ranked(scores[k])[:10])
        else:
            mode = "forward" if a.command == "forward" else "demo"
            run = simulate(candles, sides, mode=mode, scores=scores)
            print_run(run, mode, getattr(a, "quiet", False))
            if getattr(a, "export", None):
                export(run, a.export)
                print(f"Wrote {a.export}")
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        p.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
