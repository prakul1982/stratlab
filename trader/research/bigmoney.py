"""D-10 'Big Money' accumulation-zone buy, approximated on daily NSE option bars.
Zone: lowest daily low Lz of the contract in the 1-5 sessions before expiry day, after which (on a later pre-expiry day)
the option traded >= MULT x Lz. Expiry day: open above the band [Lz, Lz*(1+BAND)] and the day's low comes into it ->
buy at the band top E. Stop E*(1-STOP), target E + RR*(E - stop). Daily bars cannot order the high and the low, so
each trade is classed: sure win (low stayed above the stop and the close >= target), sure loss (stop hit and the high
never reached the target), close exit (neither hit), or unknown (both levels touched). Results in R, before costs."""
import json, sys, collections, statistics as st
rows = collections.defaultdict(list)
for l in open(sys.argv[1]):
    r = json.loads(l); rows[(r['sym'], r['k'], r['t'], r['exp'])].append(r)
def run(MULT=3.0, BAND=0.10, STOP=0.30, RR=2.0, syms=None, minpx=5):
    res = []
    for key, rs in rows.items():
        if syms and key[0] not in syms: continue
        rs.sort(key=lambda r: r['d']); exp = key[3]
        pre = [r for r in rs if r['d'] < exp]; ex = [r for r in rs if r['d'] == exp]
        if not pre or not ex: continue
        best = None
        for i, r in enumerate(pre):
            later = pre[i + 1:]
            if r['l'] >= minpx and later and max(x['h'] for x in later) >= MULT * r['l']:
                if best is None or r['l'] < best: best = r['l']
        if best is None: continue
        e = ex[0]; top = best * (1 + BAND)
        if e['o'] <= top or e['l'] > top: continue
        E = top; S = E * (1 - STOP); T = E + RR * (E - S); R = E - S
        hitS, hitT = e['l'] <= S, e['h'] >= T
        if not hitS and e['c'] >= T: cls, r_ = 'win', RR
        elif hitS and not hitT: cls, r_ = 'loss', -1.0
        elif not hitS and not hitT: cls, r_ = 'close', (e['c'] - E) / R
        else: cls, r_ = 'unknown', None
        res.append((key, e['d'], cls, r_))
    return res
def report(res, label):
    c = collections.Counter(x[2] for x in res); n = len(res)
    if not n: print(label, 'no trades'); return
    known = [x[3] for x in res if x[3] is not None]; unk = c['unknown']
    worst = (sum(known) - unk) / n; best = (sum(known) + 2 * unk) / n
    print(f"{label}: n={n} win {c['win']} loss {c['loss']} close-exit {c['close']} unknown {unk} | "
          f"avg R if unknowns lose {worst:+.2f}, if unknowns win {best:+.2f}")
if __name__ == '__main__':
    for syms in (None, {'NIFTY'}, {'BANKNIFTY'}, {'FINNIFTY'}, {'MIDCPNIFTY'}):
        report(run(syms=syms), f"base {','.join(syms) if syms else 'ALL'}")
    for kw in ({'MULT': 2.0}, {'MULT': 5.0}, {'BAND': 0.05}, {'STOP': 0.2}, {'STOP': 0.4}, {'RR': 1.0}, {'RR': 4.0}):
        report(run(**kw), f"ALL {kw}")
