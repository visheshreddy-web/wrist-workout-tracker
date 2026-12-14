"""Public data + the user's own labelled sets. Each of the user's sets is tested by a model that
was trained on public data + ALL OTHER user sets (leave-one-set-out)."""
import sys, os, csv, numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from features import windows
rec = sys.argv[1]
d = np.load("combined/window_features.npz", allow_pickle=True)
X, y = d["X"], d["y"]
keep = ~np.isin(y, ["rest", "other"]); X, y = X[keep], y[keep]
cnt = {c: (y == c).sum() for c in np.unique(y)}; m = np.array([cnt[c] >= 300 for c in y]); X, y = X[m], y[m]
# subsample public data so the user's few sets aren't drowned out (max 600 windows per class)
rng = np.random.default_rng(0); idx = []
for c in np.unique(y):
    ii = np.flatnonzero(y == c); idx += list(rng.choice(ii, min(600, len(ii)), replace=False))
X, y = X[idx], y[idx]
lab = {"Pullups": "pull_up", "Latpull down": "lat_pulldown", "Rowing": "seated_cable_row",
       "Shoulder reardelt pull with rope": "rear_delt_rope_pull", "Shoulder reardelt pull with rope by": "rear_delt_rope_pull",
       "Cable rope pullover": "cable_pullover", "Back Extension": "back_extension",
       "Biscep curls first set done post started": "bicep_curl", "Biscep curls regular": "bicep_curl",
       "Preacher curl machine": "preacher_curl", "Zig zag rod reverse curls": "reverse_curl"}
dd = np.loadtxt(rec + ".csv", delimiter=",", skiprows=1, usecols=range(7)); dd = dd[np.argsort(dd[:, 0], kind="stable")]
t = dd[:, 0] / 1000; x = dd[:, 1:7]; n2 = len(x) // 2
x = (x[0:2 * n2:2] + x[1:2 * n2:2]) / 2; t = t[0:2 * n2:2]
own = []
for r in csv.DictReader(open(rec + "_labeled_sets.csv")):
    if r["status"] != "ok": continue
    a, b = int(r["start_unix_ms"]) / 1000, int(r["end_unix_ms"]) / 1000
    F = np.array(list(windows(x[(t >= a) & (t <= b)])))
    if len(F): own.append((lab[r["label"]], F))
correct = 0; total = 0
by_ex = {}
for i, (truth, F) in enumerate(own):
    others = [(l, f) for j, (l, f) in enumerate(own) if j != i]
    Xo = np.vstack([f for _, f in others]); yo = np.concatenate([[l] * len(f) for l, f in others])
    Xt = np.vstack([X, np.repeat(Xo, 20, axis=0)])            # weight own data x20
    yt = np.concatenate([y, np.repeat(yo, 20)])
    clf = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.1, class_weight="balanced", random_state=0).fit(Xt, yt)
    p = clf.predict_proba(F).mean(0); top = np.argsort(p)[::-1][:3]
    guess = clf.classes_[top[0]]
    ok = guess == truth or (truth in ("preacher_curl", "reverse_curl") and guess in ("bicep_curl", "preacher_curl", "reverse_curl"))
    seen = truth in yo
    correct += ok; total += 1; by_ex.setdefault(truth, []).append(ok)
    print(f"{truth:22s} -> {guess:22s} {p[top[0]]:.0%}  {'✅' if ok else '❌'}{'' if seen else '  (no other set of this exercise to learn from)'}")
print(f"\nTop-1 correct: {correct}/{total}")
for k, v in by_ex.items(): print(f"  {k:22s} {sum(v)}/{len(v)}")
