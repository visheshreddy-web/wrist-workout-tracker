"""Run the public-data model on the user's labelled gym sets (band data, 100 Hz -> 50 Hz)."""
import sys, os, csv, numpy as np, joblib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from features import windows
rec = sys.argv[1]
d = np.loadtxt(rec + ".csv", delimiter=",", skiprows=1, usecols=range(7))
d = d[np.argsort(d[:, 0], kind="stable")]
t = d[:, 0] / 1000
x = d[:, 1:7]
x = (x[0::2][: len(x) // 2] + x[1::2][: len(x) // 2]) / 2   # 100 Hz -> 50 Hz (average pairs)
t = t[0::2][: len(x)]
clf = joblib.load("combined/exercise_model.joblib")
names = {"Pullups": "pull_up*", "Latpull down": "lat_pulldown", "Rowing": "row (seated cable)",
         "Shoulder reardelt pull with rope": "rear_delt_fly", "Shoulder reardelt pull with rope by": "rear_delt_fly",
         "Cable rope pullover": "pullover*", "Back Extension": "back_extension*",
         "Biscep curls first set done post started": "bicep_curl", "Biscep curls regular": "bicep_curl",
         "Preacher curl machine": "bicep_curl (preacher)", "Zig zag rod reverse curls": "bicep_curl (reverse)"}
hits = known = 0
print(f"{'your label':26s} {'model top-3 guesses (probability)':60s}")
for r in csv.DictReader(open(rec + "_labeled_sets.csv")):
    if r["status"] != "ok":
        continue
    a, b = int(r["start_unix_ms"]) / 1000, int(r["end_unix_ms"]) / 1000
    seg = x[(t >= a) & (t <= b)]
    F = np.array(list(windows(seg)))
    if not len(F):
        continue
    p = clf.predict_proba(F).mean(0)
    top = np.argsort(p)[::-1][:3]
    lab = names.get(r["label"], r["label"])
    guesses = ", ".join(f"{clf.classes_[i]} {p[i]:.0%}" for i in top)
    truth = lab.split(" ")[0].rstrip("*")
    in_public = not lab.endswith("*") and truth in clf.classes_
    mark = ""
    if in_public or truth == "row":
        known += 1
        ok1 = clf.classes_[top[0]].startswith(truth) or (truth == "row" and "row" in clf.classes_[top[0]])
        ok3 = any(clf.classes_[i].startswith(truth) or (truth == "row" and "row" in clf.classes_[i]) for i in top)
        hits += ok1
        mark = "✅" if ok1 else ("~ (in top 3)" if ok3 else "❌")
    else:
        mark = "(not in public data)"
    print(f"{lab[:26]:26s} {guesses:60s} {mark}")
print(f"\nExercises the public data knows: top-1 correct {hits}/{known}")
