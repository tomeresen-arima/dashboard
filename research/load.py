import pandas as pd, os
R=os.path.dirname(os.path.abspath(__file__)); SYMS=["BTC","ETH","SOL","BNB","XRP","DOGE"]
def load(s, rule="1h"):
    d=pd.read_parquet(f"{R}/{s}.parquet",columns=["open_time_ms","open","high","low","close","volume_base"])
    d.index=pd.to_datetime(d.open_time_ms,unit="ms",utc=True)
    d=d.sort_index(); d=d[~d.index.duplicated()]
    g=d.resample(rule).agg({"open":"first","high":"max","low":"min","close":"last","volume_base":"sum"}).dropna()
    return g.rename(columns={"volume_base":"volume"})
