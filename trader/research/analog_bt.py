"""'History repeats in the chart': for each day, find the K past windows (only data before that day) whose last-W-day
shape (normalised daily returns) is most like today's, and predict the next H days from what followed them.
Out-of-sample: predictions start after 5 years of history. Compares the hit rate to always guessing 'up'."""
import json, datetime as dt, sys, numpy as np
name = sys.argv[1] if len(sys.argv) > 1 else 'NSEI'
d = json.load(open(f'px/{name}.json'))['chart']['result'][0]; q = d['indicators']['quote'][0]
c = np.array([x for x in q['close'] if x]); r = np.diff(np.log(c))
for W in (10, 20, 40):
    for H in (5, 10):
        X = np.array([r[i - W:i] for i in range(W, len(r) - H + 1)])
        Y = np.array([c[i + H] / c[i] - 1 for i in range(W, len(r) - H + 1)])
        Xn = (X - X.mean(1, keepdims=True)) / (X.std(1, keepdims=True) + 1e-9)
        hits = base = n = 0; strat = []
        for t in range(1250, len(X)):
            past = slice(0, t - H)                          # only windows whose outcome was known by day t
            sims = Xn[past] @ Xn[t] / W
            top = np.argsort(sims)[-20:]
            pred = np.sign(Y[past][top].mean())
            hits += pred == np.sign(Y[t]); base += Y[t] > 0; n += 1
            strat.append(pred * Y[t])
        print(f"{name} shape {W}d -> next {H}d: analog right {hits/n:.1%} | 'always up' right {base/n:.1%} | "
              f"avg return following the analog {np.mean(strat):+.3%} vs buy&hold {np.mean(Y[1250:]):+.3%} (n={n})")
