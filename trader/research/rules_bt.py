"""Backtest the D-7 rules on daily data. 3-Day Rule: close beyond the last 3 days' high/low -> enter at that close,
stop = the other side of those 3 days, exit on stop or on the opposite signal. Weekly Rule: Friday close in the top/
bottom 10% of the week's range -> next week's return. Costs 0.05% per round trip."""
import json, statistics as st, sys, datetime as dt
def load(n):
    d = json.load(open(f'px/{n}.json'))['chart']['result'][0]; q = d['indicators']['quote'][0]
    rows = [(dt.datetime.utcfromtimestamp(t).date(), o, h, l, c) for t, o, h, l, c in
            zip(d['timestamp'], q['open'], q['high'], q['low'], q['close']) if None not in (o, h, l, c) and h > l]
    return rows
def three_day(rows, n=3):
    trades = []; pos = None
    for i in range(n, len(rows)):
        d, o, h, l, c = rows[i]
        if pos:
            side, e, stop, d0 = pos
            if (side > 0 and l <= stop) or (side < 0 and h >= stop):
                x = stop if (side > 0 and o > stop) or (side < 0 and o < stop) else o
                trades.append((d0, side * (x - e) / e - .0005, side * (x - e) / abs(e - stop0)) ); pos = None
        hh = max(r[2] for r in rows[i-n:i]); ll = min(r[3] for r in rows[i-n:i])
        sig = 1 if c > hh else -1 if c < ll else 0
        if sig and pos and pos[0] != sig:
            side, e, stop, d0 = pos
            trades.append((d0, side * (c - e) / e - .0005, side * (c - e) / abs(e - stop0))); pos = None
        if sig and not pos:
            stop = min(r[3] for r in rows[i-n+1:i+1]) if sig > 0 else max(r[2] for r in rows[i-n+1:i+1])
            if stop != c: pos = (sig, c, stop, d); stop0 = stop
    return trades
def weekly(rows):
    weeks = {}
    for r in rows: weeks.setdefault(r[0].isocalendar()[:2], []).append(r)
    ks = sorted(weeks); out = {'high': [], 'low': [], 'all': []}
    for a, b in zip(ks, ks[1:]):
        w = weeks[a]; nxt = weeks[b]
        if w[-1][0].weekday() != 4: continue
        H = max(r[2] for r in w); L = min(r[3] for r in w); c = w[-1][4]; ret = (nxt[-1][4] - c) / c
        out['all'].append(ret)
        if c >= H - .1 * (H - L): out['high'].append(ret)
        if c <= L + .1 * (H - L): out['low'].append(ret)
    return out
def fmt(xs): return f"n={len(xs):4d} mean {st.mean(xs):+.2%} win {sum(x>0 for x in xs)/len(xs):.0%}" if xs else "n=0"
for n in ['NSEI', 'NSEBANK', 'BSESN', 'GCF', 'CLF', 'INRX']:
    rows = load(n); print(f"\n== {n} {rows[0][0]}..{rows[-1][0]}")
    t = three_day(rows)
    for lab, lo, hi in [('all', '1900', '2100'), ('<2016', '1900', '2016'), ('2016-20', '2016', '2021'), ('2021+', '2021', '2100')]:
        s = [x for x in t if lo <= str(x[0]) < hi]
        if s: print(f"  3-day {lab:8} trades {len(s):4d} | avg {st.mean(x[1] for x in s):+.2%} | win {sum(x[1]>0 for x in s)/len(s):.0%} | avg R {st.mean(x[2] for x in s):+.2f} | total {sum(x[1] for x in s):+.0%}")
    w = weekly(rows)
    print(f"  weekly: after close at week high {fmt(w['high'])} | at week low {fmt(w['low'])} | any week {fmt(w['all'])}")
    w2 = weekly([r for r in rows if r[0].year >= 2021])
    print(f"  weekly 2021+: high {fmt(w2['high'])} | low {fmt(w2['low'])} | any {fmt(w2['all'])}")
