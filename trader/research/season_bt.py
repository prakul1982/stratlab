"""D-14 calendar seasonality on Nifty daily (2008-2026). (1) Projected reversal dates: swing points (k bars each side)
on the same calendar days (+/-2) in at least 2 of the previous 5 years -> does this year turn within +/-2 trading days
of the projected date more often than on a random date? (2) First 5 trading days of each month: return by month,
and with an up trend into the month (close > SMA50)."""
import json, random, statistics as st, datetime as dt, collections
d = json.load(open('px/NSEI.json'))['chart']['result'][0]; q = d['indicators']['quote'][0]
rows = [(dt.datetime.utcfromtimestamp(t).date(), h, l, c) for t, h, l, c in zip(d['timestamp'], q['high'], q['low'], q['close']) if None not in (h, l, c)]
rows = [r for r in rows if r[0].year >= 2008]
K = 3
swing = set()
for i in range(K, len(rows) - K):
    if rows[i][1] == max(r[1] for r in rows[i-K:i+K+1]) or rows[i][2] == min(r[2] for r in rows[i-K:i+K+1]):
        swing.add(i)
idx = {r[0]: i for i, r in enumerate(rows)}
days = [r[0] for r in rows]
def turn_near(i, w=2): return any(j in swing for j in range(i - w, i + w + 1))
hits = tot = 0; base_hits = base_tot = 0
random.seed(1)
for y in range(2013, 2027):
    for m in range(1, 13):
        cand = collections.Counter()
        for py in range(y - 5, y):
            for i in swing:
                if days[i].year == py and days[i].month == m: cand[days[i].day] += 1
        proj = set()
        for dd in range(1, 32):
            if sum(cand[x] for x in range(dd - 2, dd + 3)) >= 3 and sum(1 for py in range(y-5, y) if any(days[i].year == py and days[i].month == m and abs(days[i].day - dd) <= 2 for i in swing)) >= 2:
                proj.add(dd)
        mdays = [i for i, x in enumerate(days) if x.year == y and x.month == m and K <= i < len(rows) - K]
        if not mdays: continue
        for i in mdays:
            if days[i].day in proj:
                tot += 1; hits += turn_near(i)
            base_tot += 1; base_hits += turn_near(i)
print(f"(1) projected reversal days: {tot}, a swing within +/-2 days {hits/tot:.0%} | any day: {base_hits/base_tot:.0%} (n={base_tot})")
by = collections.defaultdict(list); byup = collections.defaultdict(list)
for y in range(2008, 2027):
    for m in range(1, 13):
        ii = [i for i, x in enumerate(days) if x.year == y and x.month == m]
        if len(ii) < 6 or ii[0] < 50: continue
        i0 = ii[0] - 1; r = rows[ii[4]][3] / rows[i0][3] - 1
        by[m].append(r)
        if rows[i0][3] > sum(x[3] for x in rows[i0-49:i0+1]) / 50: byup[m].append(r)
print("(2) first 5 trading days of the month, Nifty:")
for m in range(1, 13):
    a, u = by[m], byup[m]
    print(f"  {dt.date(2000, m, 1):%b}: all n={len(a):2d} mean {st.mean(a):+.2%} down {sum(x<0 for x in a)/len(a):.0%} | after up trend n={len(u):2d} mean {st.mean(u) if u else 0:+.2%} down {sum(x<0 for x in u)/len(u) if u else 0:.0%}")
