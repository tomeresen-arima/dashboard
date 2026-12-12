import sys, random, json
sys.path.insert(0,"../work/backend")
import pandas as pd
from load import load, SYMS
from presets import PRESETS
from strategy import StrategyParams as P
from backtest import simulate, summarize
ms=lambda x:int(pd.Timestamp(x,tz="UTC").value//10**6)
def candles(s,tf):
    d=load(s,{"1d":"1D"}.get(tf,tf))
    return [dict(ts=int(i.value//10**6),open=a,high=b,low=c,close=e,volume=f) for i,a,b,c,e,f in zip(d.index,d.open,d.high,d.low,d.close,d.volume)]
sets=dict(PRESETS, old_style_1h=P("momentum","1h",100,2,10,5,24,2.0,2.0,48))
out={}
for name,p in sets.items():
    C={s:candles(s,p.timeframe) for s in SYMS}
    for label,a,b,cost in [("dev","2020-09-01","2025-01-01",.0025),("holdout","2025-01-01","2027-01-01",.0025),("holdout_cost0.5","2025-01-01","2027-01-01",.005)]:
        tr=[]; per={}
        for s in SYMS:
            t=simulate(C[s],p,cost,ms(a),ms(b)); tr+=t; per[s]=(len(t), round(sum(x["ret"]>0 for x in t)/len(t),2) if t else 0, round(100*sum(x["ret"] for x in t)/len(t),2) if t else 0)
        st=summarize(tr,max_position=0.15); st.pop("equity_curve")
        months={}
        for t in tr: months.setdefault(str(pd.Timestamp(t["entry_ts"],unit="ms"))[:7],[]).append(t["ret"])
        keys=list(months); random.seed(1); boot=[]
        for _ in range(4000):
            x=[r for k in random.choices(keys,k=len(keys)) for r in months[k]]
            boot.append((sum(v>0 for v in x)/len(x), sum(x)/len(x)))
        w=sorted(b0 for b0,_ in boot); e=sorted(b1 for _,b1 in boot)
        st["win_ci"]=[w[100],w[3899]]; st["avg_ci"]=[e[100],e[3899]]; st["p_losing"]=sum(v<=0 for v in e)/len(e); st["per_symbol"]=per
        out[f"{name}|{label}"]=st
        print(f"{name:13}{label:17} n={st['trades']:5} win={st['win_rate']:.1%} [{w[100]:.0%}-{w[3899]:.0%}] avg={st['avg_return']:+.2%} [{e[100]:+.2%},{e[3899]:+.2%}] pf={st['profit_factor']:.2f} acct={st['equity_return']:+.1%} dd={st['max_drawdown']:.1%} avgW={st['avg_win']:+.1%} avgL={st['avg_loss']:+.1%}")
        if label=="holdout": print("      per symbol (n, win, avg%):",per)
for s in SYMS:
    d=load(s,"1D"); h=d[d.index>=pd.Timestamp("2025-01-01",tz="UTC")]
    print(f"buy&hold {s} holdout: {h.close.iloc[-1]/h.open.iloc[0]-1:+.0%}", end="; ")
json.dump(out,open("holdout.json","w"))
