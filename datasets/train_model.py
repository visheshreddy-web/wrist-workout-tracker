"""Train an exercise classifier on public data; measure accuracy on PEOPLE THE MODEL NEVER SAW."""
import numpy as np, pandas as pd, joblib
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.model_selection import GroupKFold
d = np.load("combined/window_features.npz", allow_pickle=True)
X, y, g = d["X"], d["y"], d["group"]
keep = ~np.isin(y, ["rest", "other"])            # classify exercises; sets are found separately
X, y, g = X[keep], y[keep], g[keep]
counts = pd.Series(y).value_counts()
classes = counts[counts >= 300].index            # need enough examples per exercise
m = np.isin(y, classes); X, y, g = X[m], y[m], g[m]
print(f"{len(y):,} windows, {len(classes)} exercises, {len(np.unique(g))} people")
accs = []
for k, (tr, te) in enumerate(GroupKFold(n_splits=5).split(X, y, g)):
    clf = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.08, class_weight="balanced", random_state=0)
    clf.fit(X[tr], y[tr])
    p = clf.predict(X[te]); accs.append((p == y[te]).mean())
    print(f"fold {k+1}: window accuracy on unseen people {accs[-1]:.1%}")
print(f"mean {np.mean(accs):.1%}  (chance with {len(classes)} classes ≈ {1/len(classes):.1%})")
clf = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.08, class_weight="balanced", random_state=0).fit(X, y)
joblib.dump(clf, "combined/exercise_model.joblib"); print("saved model")
