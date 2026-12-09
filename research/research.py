"""DEVELOPMENT period only: entries before 2025-01-01. Holdout is never touched here."""
import sys, itertools
from multiprocessing import Pool
sys.path.insert(0,"../work/backend")
import pandas as pd
from load import load, SYMS
from strategy import StrategyParams as P
from backtest import simulate, summarize
END=int(pd.Timestamp("2025-01-01",tz="UTC").value//10**6)
C={}
for tf,rule in [("1h","1h"),("4h","4h"),("1d","1D")]:
    for s in SYMS:
        d=load(s,rule); d=d[d.index<pd.Timestamp("2025-01-01",tz="UTC")]
        C[tf,s]=[dict(ts=int(i.value//10**6),open=a,high=b,low=c,close=e,volume=f) for i,a,b,c,e,f in zip(d.index,d.open,d.high,d.low,d.close,d.volume)]
def run(p):
    tr=[]; per={}
    for s in SYMS:
        t=simulate(C[p.timeframe,s],p); tr+=t; per[s]=sum(x["ret"] for x in t)
    st=summarize(tr, max_position=0.2); st.pop("equity_curve")
    years={}
    for t in tr: years.setdefault(pd.Timestamp(t["entry_ts"],unit="ms").year,[]).append(t["ret"])
    return dict(p.to_dict(), **st, years_pos=sum(sum(v)>0 for v in years.values()), n_years=len(years), syms_pos=sum(v>0 for v in per.values()))
grid=[]
for tf in ["1h","4h","1d"]:
    tl=[100,200] if tf!="1d" else [50,100,200]
    for t,e,x,st,tk in itertools.product(tl,[5,10,15],[5,10],[2.5,4,6],[0]):
        grid.append(P("pullback",tf,t,2,e,x,20,st,tk,30))
    for t,b,x,st in itertools.product(tl,[20,55],[10,20],[2,3]):
        grid.append(P("breakout",tf,t,2,10,x,b,st,0,200))
    for st,tk in [(2,2),(3,1.5),(2,3),(4,2)]:
        grid.append(P("momentum",tf,100,2,10,5,24,st,tk,48))
if __name__=="__main__":
    r=pd.DataFrame(Pool().map(run,grid)); r.to_csv("dev.csv",index=False)
    cols="kind timeframe trend_len rsi_entry exit_len breakout_len stop_atr take_atr trades win_rate avg_return profit_factor equity_return max_drawdown years_pos n_years syms_pos".split()
    pd.set_option("display.width",250)
    for k,g in r.groupby(["kind","timeframe"]):
        print("==",k,"| configs",len(g),"| profitable",(g.avg_return>0).sum(),"| median avg_ret %.3f%%"%(g.avg_return.median()*100),"| median win %.1f%%"%(g.win_rate.median()*100))
        print(g.sort_values("profit_factor",ascending=False)[cols[2:]].head(4).round(4).to_string(index=False))
