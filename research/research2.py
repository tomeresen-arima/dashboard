from research import *
grid=[]
for tf in ["4h","1d"]:
    for t,b,st,tk,mb in itertools.product([50,100,200],[6,12,24,48] if tf=="4h" else [5,10,20,40],[3,4,5],[1.5,2,3],[24,48]):
        grid.append(P("momentum",tf,t,2,10,5,b,st,tk,mb))
    for t,e,x,st,rl in itertools.product([50,100,200],[10,20,30],[5,10],[3,5],[2,3]):
        grid.append(P("pullback",tf,t,rl,e,x,20,st,0,30))
if __name__=="__main__":
    r=pd.DataFrame(Pool().map(run,grid)); r.to_csv("dev2.csv",index=False)
    pd.set_option("display.width",250)
    cols="kind timeframe trend_len rsi_len rsi_entry exit_len breakout_len stop_atr take_atr max_bars trades win_rate avg_return profit_factor equity_return max_drawdown years_pos syms_pos".split()
    for k,g in r.groupby(["kind","timeframe"]):
        q=g[(g.win_rate>=.6)&(g.trades>=250)]
        print("==",k,"| n",len(g),"| profitable %.0f%%"%((g.avg_return>0).mean()*100),"| win>=60 & trades>=250:",len(q), "| of those profitable",(q.avg_return>0).sum())
        q=q.assign(score=q.equity_return/q.max_drawdown)
        print(q.sort_values("score",ascending=False)[cols[2:]].head(8).round(4).to_string(index=False))
