import sys, os, numpy as np, pandas as pd, h5py
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from features import windows, FEATURE_NAMES
meta = pd.read_csv("combined/segments.csv")
h = h5py.File("combined/segments.h5", "r")
X, y, grp, src, seg = [], [], [], [], []
for r in meta.itertuples():
    for f in windows(h[r.id][:]):
        X.append(f); y.append(r.exercise); grp.append(r.subject); src.append(r.source); seg.append(r.id)
X = np.array(X)
assert X.shape[1] == len(FEATURE_NAMES)
np.savez_compressed("combined/window_features.npz", X=X, y=np.array(y), group=np.array(grp), source=np.array(src), seg=np.array(seg))
print(X.shape, pd.Series(y).value_counts().head(40).to_string())
