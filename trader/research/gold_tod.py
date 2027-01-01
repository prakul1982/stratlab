"""D-17: do gold's turns cluster at 05:30 / 07:00 / 17:30 IST? COMEX gold hourly bars, last ~2 years. For each UTC hour
(IST = UTC+5:30): the move over the 3 hours before vs the 4 hours after. Reversal rate, the average return of
trading against the prior move (when it was >= 0.25%), and the size of the next 4-hour move."""
import json, datetime as dt, statistics as st, collections
d = json.load(open('px/GCF_1h.json'))['chart']['result'][0]; q = d['indicators']['quote'][0]
bars = {dt.datetime.utcfromtimestamp(t): c for t, c in zip(d['timestamp'], q['close']) if c}
ts = sorted(bars)
out = collections.defaultdict(list)
for t in ts:
    a, b = t - dt.timedelta(hours=3), t + dt.timedelta(hours=4)
    if a in bars and b in bars:
        pre = bars[t] / bars[a] - 1; post = bars[b] / bars[t] - 1
        out[t.hour].append((pre, post))
print("UTC  IST    n   rev%  |move-after|  against-prior (prior>=0.25%): n  avg")
for h in sorted(out):
    v = out[h]; ist = (dt.datetime(2000,1,1,h) + dt.timedelta(hours=5, minutes=30)).strftime('%H:%M')
    rev = sum((p > 0) != (x > 0) for p, x in v if p) / len(v)
    big = [(-1 if p > 0 else 1) * x for p, x in v if abs(p) >= .0025]
    print(f"{h:02d}  {ist}  {len(v):4d}  {rev:4.0%}   {st.mean(abs(x) for _, x in v):.2%}       {len(big):4d} {st.mean(big) if big else 0:+.3%}")
