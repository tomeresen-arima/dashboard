"""Train the LightGBM model and check, out of sample, whether it beats costs.

    python train_model.py BTCUSDT_15m.csv --cost 0.0025 --out model.txt

CSV columns: open, high, low, close, volume (oldest row first, one symbol,
closed candles only). In the live bot, call build_features() and use the
LAST CLOSED candle so live inputs match training.
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

HORIZON = 24      # max candles to wait for a barrier
ATR_MULT = 2.0    # barrier = ATR_MULT * ATR / close


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Scale-free features; each row uses only data up to that candle."""
    c, h, low, v = df["close"], df["high"], df["low"], df["volume"]
    prev = c.shift()
    tr = pd.concat([h - low, (h - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
    atr = tr.rolling(14).mean()
    ret = c.pct_change()
    delta = c.diff()
    up = delta.clip(lower=0).rolling(14).mean()
    down = (-delta.clip(upper=0)).rolling(14).mean()
    f = pd.DataFrame(index=df.index)
    for n in (1, 4, 12, 48):
        f[f"ret_{n}"] = c.pct_change(n)
    for n in (20, 50, 200):
        f[f"ema_dist_{n}"] = (c - c.ewm(span=n, adjust=False).mean()) / atr
    f["rsi"] = up / (up + down)
    f["atr_pct"] = atr / c
    f["vol_regime"] = ret.rolling(24).std() / ret.rolling(168).std()
    f["volume_z"] = (v - v.rolling(48).mean()) / v.rolling(48).std()
    f["range_pos"] = (c - low.rolling(48).min()) / (h.rolling(48).max() - low.rolling(48).min())
    return f.replace([np.inf, -np.inf], np.nan)


def barrier_pct(features: pd.DataFrame) -> pd.Series:
    """Pass this value for the current candle to Ensemble.predict()."""
    return ATR_MULT * features["atr_pct"]


def label(df: pd.DataFrame, barrier: pd.Series):
    """y = 1 if the upper barrier is hit first. ret = long return at exit."""
    c, h, low = df["close"].values, df["high"].values, df["low"].values
    n = len(df)
    y, ret = np.full(n, np.nan), np.full(n, np.nan)
    end = np.zeros(n, dtype=int)
    for i in range(n - HORIZON):
        b = barrier.iat[i]
        if not np.isfinite(b) or b <= 0:
            continue
        for j in range(i + 1, i + HORIZON + 1):
            hit_up = h[j] >= c[i] * (1 + b)
            hit_dn = low[j] <= c[i] * (1 - b)
            if hit_up or hit_dn:
                if hit_up and hit_dn:      # order unknown: no label, backtest as a loss
                    end[i] = j
                    break
                y[i], ret[i], end[i] = float(hit_up), b if hit_up else -b, j
                break
        else:
            r = c[i + HORIZON] / c[i] - 1
            y[i], ret[i], end[i] = float(r > 0), r, i + HORIZON
    return y, ret, end


def walk_forward(X, y, end, folds=5):
    """Train on the past only; drop training rows whose outcome overlaps the test."""
    import lightgbm as lgb
    pred = np.full(len(X), np.nan)
    start = int(len(X) * 0.4)
    edges = np.linspace(start, len(X), folds + 1).astype(int)
    valid = np.isfinite(y)
    for lo, hi in zip(edges[:-1], edges[1:]):
        tr = valid & (np.arange(len(X)) < lo) & (end < lo)
        model = lgb.train(PARAMS, lgb.Dataset(X[tr], y[tr]), ROUNDS)
        pred[lo:hi] = model.predict(X.iloc[lo:hi])
    return pred


PARAMS = {"objective": "binary", "learning_rate": 0.01, "num_leaves": 15,
          "min_data_in_leaf": 200, "feature_fraction": 0.7, "bagging_fraction": 0.7,
          "bagging_freq": 1, "lambda_l2": 5.0, "verbosity": -1, "seed": 7}
ROUNDS = 300


def backtest(pred, ret, end, barrier, cost, threshold):
    """One position at a time, net of costs."""
    trades, free = [], 0
    for i, p in enumerate(pred):
        if i < free or not np.isfinite(p) or end[i] == 0:
            continue
        conf = max(p, 1 - p)
        if conf < threshold or (2 * conf - 1) * barrier[i] - cost <= 0:
            continue
        gross = -barrier[i] if np.isnan(ret[i]) else (ret[i] if p > 0.5 else -ret[i])
        trades.append(gross - cost)
        free = end[i]
    return np.array(trades)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--cost", type=float, default=0.0025)
    ap.add_argument("--out", default="model.txt")
    args = ap.parse_args()

    import lightgbm as lgb
    df = pd.read_csv(args.csv).reset_index(drop=True)
    X = build_features(df)
    bar = barrier_pct(X)
    y, ret, end = label(df, bar)
    pred = walk_forward(X, y, end)

    m = np.isfinite(pred) & np.isfinite(y)
    order = pd.Series(pred[m]).rank().values
    pos = y[m] == 1
    auc = (order[pos].sum() - pos.sum() * (pos.sum() + 1) / 2) / (pos.sum() * (~pos).sum())
    print(f"rows={len(df)}  out-of-sample AUC={auc:.3f}  (0.500 = coin flip)")
    print(f"median barrier={np.nanmedian(bar):.3%}  round-trip cost={args.cost:.3%}")
    print(f"{'min prob':>8} {'trades':>7} {'win rate':>9} {'avg net':>9} {'sum net':>9} {'profit factor':>14}")
    for th in (0.52, 0.55, 0.58, 0.62):
        t = backtest(pred, ret, end, bar.values, args.cost, th)
        if len(t) == 0:
            print(f"{th:>8} {0:>7}")
            continue
        loss = -t[t < 0].sum()
        pf = t[t > 0].sum() / loss if loss > 0 else float("inf")
        print(f"{th:>8} {len(t):>7} {(t > 0).mean():>9.1%} {t.mean():>9.3%} {t.sum():>9.1%} {pf:>14.2f}")

    ok = np.isfinite(y)
    lgb.train(PARAMS, lgb.Dataset(X[ok], y[ok]), ROUNDS).save_model(args.out)
    print(f"saved {args.out}")
    print("Go live only if avg net > 0 with 200+ trades, then paper trade first.")


if __name__ == "__main__":
    main()
