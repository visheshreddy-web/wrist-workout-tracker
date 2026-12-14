#!/usr/bin/env python3
"""Merge every downloaded public dataset into ONE training set in Whoop format.

Output (datasets/combined/):
  segments.h5   one float32 array per segment, shape (T, 6): ax ay az [g], gx gy gz [rad/s], uniform rate
  segments.csv  one row per segment: id, source, subject, exercise, original_label, reps, seconds, ...
  summary.txt   counts per exercise and source

Design choices:
  * Wrist (or forearm) sensors only; units converted to g and rad/s.
  * Resampled to one rate (--hz). Downsampling uses an anti-alias low-pass first.
  * Raw axes are kept as-is. Devices are strapped differently, so training should apply random
    3-D rotations (augmentation) instead of trusting axis directions.
  * subject is "<source>:<person>", so models can be tested on people they never saw.
"""
import argparse, csv, glob, os, re, sys
from collections import Counter, defaultdict

import h5py
import numpy as np
import pandas as pd
import scipy.io as sio
from scipy.signal import butter, sosfiltfilt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from label_map import RECOFIT, MMFIT, CROSSFIT, METAMOTION, canonical  # noqa: E402

G = 9.80665
DEG = np.pi / 180
MIN_SECONDS = 2.0


def resample(t, x, hz):
    """t: seconds (N,), x: (N, C). Returns uniform (M, C) at hz, low-passed if downsampling."""
    order = np.argsort(t, kind="stable")
    t, x = t[order], x[order]
    keep = np.concatenate([[True], np.diff(t) > 0])
    t, x = t[keep], x[keep]
    if len(t) < 4:
        return None
    native = (len(t) - 1) / (t[-1] - t[0])
    if native > hz * 1.1:
        sos = butter(4, 0.45 * hz, fs=native, output="sos")
        if len(x) > 30:
            x = sosfiltfilt(sos, x, axis=0)
    grid = np.arange(t[0], t[-1], 1.0 / hz)
    return np.stack([np.interp(grid, t, x[:, c]) for c in range(x.shape[1])], axis=1).astype(np.float32)


class Writer:
    def __init__(self, out_dir, hz):
        os.makedirs(out_dir, exist_ok=True)
        self.h5 = h5py.File(os.path.join(out_dir, "segments.h5"), "w")
        self.h5.attrs["hz"] = hz
        self.h5.attrs["channels"] = "ax_g,ay_g,az_g,gx_rad_s,gy_rad_s,gz_rad_s"
        self.rows, self.hz, self.n = [], hz, 0
        self.dropped = Counter()

    def add(self, source, subject, original_label, exercise, t, acc_g, gyr_rad, reps=None,
            placement="wrist", side="", native_hz=None, note=""):
        if exercise is None:
            self.dropped[f"{source}: dropped label"] += 1
            return
        data = resample(np.asarray(t, float), np.hstack([acc_g, gyr_rad]), self.hz)
        if data is None or len(data) < MIN_SECONDS * self.hz:
            self.dropped[f"{source}: too short"] += 1
            return
        if not np.isfinite(data).all():
            self.dropped[f"{source}: non-finite"] += 1
            return
        sid = f"{source}_{self.n:06d}"
        self.n += 1
        self.h5.create_dataset(sid, data=data, compression="gzip", compression_opts=4)
        self.rows.append(dict(
            id=sid, source=source, subject=f"{source}:{subject}", exercise=exercise,
            original_label=original_label,
            reps="" if reps is None or (isinstance(reps, (int, float)) and reps < 0) else int(reps),
            seconds=round(len(data) / self.hz, 2), placement=placement, side=side,
            native_hz="" if native_hz is None else round(float(native_hz), 1), note=note))

    def close(self, out_dir):
        self.h5.close()
        df = pd.DataFrame(self.rows)
        df.to_csv(os.path.join(out_dir, "segments.csv"), index=False)
        return df


# ---------------------------------------------------------------- sources

def items(cell):
    if isinstance(cell, np.ndarray):
        return list(cell.flat)
    return [cell]


def recofit(w, raw):
    """Microsoft RecoFit: forearm armband, 50 Hz, accel g, gyro deg/s. Column 0 = time (s).
    Only multionly.mat is used: singleonly.mat holds the exact same sets, cut out of these sessions."""
    multi = sio.loadmat(os.path.join(raw, "recofit/multionly.mat"), squeeze_me=True, struct_as_record=False)
    for cell in multi["subject_data"].flat:
        for it in items(cell):
            if not hasattr(it, "data"):
                continue
            a, g = it.data.accelDataMatrix, it.data.gyroDataMatrix
            n = min(len(a), len(g)); a, g = a[:n], g[:n]
            asm = it.activityStartMatrix
            if asm.ndim == 1:
                asm = asm[None, :]
            for row in asm:
                name, start, end, reps = str(row[0]), float(row[1]), float(row[2]), row[4]
                m = (a[:, 0] >= start) & (a[:, 0] <= end)
                if m.sum() < 10:
                    continue
                w.add("recofit", it.subjectID, name, canonical(RECOFIT, name), a[m, 0], a[m, 1:4],
                      g[m, 1:4] * DEG, reps=int(reps) if np.isscalar(reps) else None,
                      placement="forearm", side="right", native_hz=50)
    del multi


def mmfit(w, raw):
    """MM-Fit: two smartwatches (left+right wrist), ~100 Hz, m/s^2 and rad/s.
    Arrays: [frame, timestamp_ms, x, y, z]. labels.csv: start_frame, end_frame, reps, exercise."""
    for wdir in sorted(glob.glob(os.path.join(raw, "mmfit/mm-fit/w*"))):
        wid = os.path.basename(wdir)
        lab_path = os.path.join(wdir, f"{wid}_labels.csv")
        if not os.path.exists(lab_path):
            continue
        labels = pd.read_csv(lab_path, header=None, names=["start", "end", "reps", "ex"])
        for side in ("l", "r"):
            pa, pg = (os.path.join(wdir, f"{wid}_sw_{side}_{k}.npy") for k in ("acc", "gyr"))
            if not (os.path.exists(pa) and os.path.exists(pg)):
                continue
            acc, gyr = np.load(pa), np.load(pg)
            n = min(len(acc), len(gyr)); acc, gyr = acc[:n], gyr[:n]
            frame, ts = acc[:, 0], acc[:, 1] / 1000.0
            native = (n - 1) / (ts[-1] - ts[0])
            sets = []
            for r in labels.itertuples():
                m = (frame >= r.start) & (frame <= r.end)
                if m.sum() < 10:
                    continue
                sets.append((ts[m][0], ts[m][-1]))
                w.add("mmfit", wid, r.ex, canonical(MMFIT, r.ex), ts[m], acc[m, 2:5] / G, gyr[m, 2:5],
                      reps=int(r.reps), side="left" if side == "l" else "right", native_hz=native)
            # Gaps of 10 s+ between labelled sets = rest (people stand/walk between sets).
            sets.sort()
            for (s0, e0), (s1, _) in zip(sets, sets[1:]):
                if s1 - e0 >= 10:
                    m = (ts > e0 + 1) & (ts < s1 - 1)
                    w.add("mmfit", wid, "(gap between sets)", "rest", ts[m], acc[m, 2:5] / G, gyr[m, 2:5],
                          side="left" if side == "l" else "right", native_hz=native,
                          note="unlabelled gap between sets")


def crossfit(w, raw):
    """ETH CrossFit: right wrist, interpolated to 100 Hz. Each set is an (18, T) array;
    rows 0-2 wrist accel (m/s^2), rows 3-5 wrist gyro (rad/s)."""
    base = os.path.join(raw, "crossfit/Sensors_CrossFit_HAR_RepCounting")
    exmap_path = os.path.join(base, "HAR_Crossfit_Sensors_Code/participant_ex_code_map.txt")
    import json
    ex_to_p = {ex: p for p, exs in json.load(open(exmap_path)).items() for ex in exs}
    files = glob.glob(os.path.join(base, "HAR_Crossfit_Sensors_Data/data/constrained_workout/"
                                         "preprocessed_numpy_data/np_exercise_data/*/*.npy"))
    for f in sorted(files):
        name = os.path.basename(os.path.dirname(f))
        ex_id = int(re.search(r"_(\d+)\.npy$", f).group(1))
        try:
            arr = np.load(f)
        except Exception:
            w.dropped["crossfit: unreadable"] += 1
            continue
        t = np.arange(arr.shape[1]) / 100.0
        w.add("crossfit", ex_to_p.get(ex_id, f"ex{ex_id}"), name, canonical(CROSSFIT, name), t,
              arr[0:3].T / G, arr[3:6].T, side="right", native_hz=100)


def rpe_curls(w, raw):
    """Zenodo RPE curls: outer wrist, 370 Hz, g and deg/s. 7 header lines, then data.
    Rep counts from rep_dataset.csv (one row per rep, ID = user_weight_set)."""
    root = glob.glob(os.path.join(raw, "rpe_curls/*/Data"))[0]
    reps = pd.read_csv(os.path.join(root, "rep_dataset.csv"), usecols=["ID"])["ID"].value_counts().to_dict()
    for f in sorted(glob.glob(os.path.join(root, "Raw Data/*.csv"))):
        if os.path.getsize(f) < 1000:
            continue
        sid = os.path.splitext(os.path.basename(f))[0]
        d = pd.read_csv(f, skiprows=7, header=None, usecols=range(6)).apply(pd.to_numeric, errors="coerce").dropna()
        if len(d) < 100:
            continue
        x = d.to_numpy()
        t = np.arange(len(x)) / 370.3704
        user, weight, _ = sid.split("_")
        w.add("rpe_curls", user, f"dumbbell curl {weight}kg", "bicep_curl", t, x[:, 0:3], x[:, 3:6] * DEG,
              reps=reps.get(sid), side="", native_hz=370.4, note="sets to failure; per-rep RPE available")


def metamotion(w, raw):
    """MetaMotion barbell: accel 12.5 Hz (g), gyro 25 Hz (deg/s), separate files, labels in filename.
    Reps are the author's assumption (heavy=5, medium=10). No license: personal use only."""
    d = glob.glob(os.path.join(raw, "metamotion/*/data/raw/MetaMotion"))[0]
    acc_files = sorted(glob.glob(os.path.join(d, "*Accelerometer*.csv")))
    for fa in acc_files:
        key = os.path.basename(fa).split("_Accelerometer")[0]
        gyro = glob.glob(os.path.join(d, key + "_Gyroscope*.csv"))
        if not gyro:
            continue
        a, g = pd.read_csv(fa), pd.read_csv(gyro[0])
        parts = os.path.basename(fa).split("_")[0].split("-")
        person, label = parts[0], parts[1]
        category = "-".join(parts[2:])
        ta, tg = a["epoch (ms)"].to_numpy() / 1000, g["epoch (ms)"].to_numpy() / 1000
        t0, t1 = max(ta[0], tg[0]), min(ta[-1], tg[-1])
        tg_m = (tg >= t0) & (tg <= t1)
        if tg_m.sum() < 10:
            continue
        t = tg[tg_m]
        acc = np.stack([np.interp(t, ta, a[c].to_numpy()) for c in ("x-axis (g)", "y-axis (g)", "z-axis (g)")], 1)
        gyr = g.loc[tg_m, ["x-axis (deg/s)", "y-axis (deg/s)", "z-axis (deg/s)"]].to_numpy() * DEG
        reps = 5 if "heavy" in category else 10 if "medium" in category else None
        w.add("metamotion", person, f"{label}-{category}", canonical(METAMOTION, label), t, acc, gyr,
              reps=None if label == "rest" else reps, placement="wrist?", native_hz=25,
              note="accel only 12.5 Hz; reps assumed; NO LICENSE (personal use)")


SOURCES = {"recofit": recofit, "mmfit": mmfit, "crossfit": crossfit, "rpe_curls": rpe_curls,
           "metamotion": metamotion}


def main():
    ap = argparse.ArgumentParser()
    here = os.path.dirname(os.path.abspath(__file__))
    ap.add_argument("--raw", default=os.path.join(here, "raw"))
    ap.add_argument("--out", default=os.path.join(here, "combined"))
    ap.add_argument("--hz", type=float, default=50.0,
                    help="output rate; 50 keeps detail, re-sample to the measured Whoop rate at training time")
    ap.add_argument("--only", nargs="*", default=list(SOURCES))
    args = ap.parse_args()

    w = Writer(args.out, args.hz)
    status = {}
    for name in args.only:
        before = w.n
        try:
            SOURCES[name](w, args.raw)
            status[name] = f"ok, {w.n - before} segments"
        except Exception as e:  # keep going; report at the end
            status[name] = f"FAILED: {type(e).__name__}: {e}"
        print(f"{name}: {status[name]}", flush=True)
    df = w.close(args.out)

    lines = [f"Combined dataset @ {args.hz:g} Hz: {len(df)} segments, "
             f"{df.seconds.sum() / 3600:.1f} hours, {df.subject.nunique()} people", ""]
    lines += [f"  {k}: {v}" for k, v in status.items()] + [""]
    ex = df[~df.exercise.isin(["rest", "other"])]
    lines.append(f"Exercise sets: {len(ex)}  ({ex.exercise.nunique()} exercises), "
                 f"with rep count: {(ex.reps != '').sum()}")
    lines.append("")
    tab = pd.crosstab(df.exercise, df.source, margins=True, margins_name="TOTAL")
    lines.append(tab.sort_values("TOTAL", ascending=False).to_string())
    lines += ["", "Dropped:"] + [f"  {k}: {v}" for k, v in sorted(w.dropped.items())]
    text = "\n".join(lines)
    open(os.path.join(args.out, "summary.txt"), "w").write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
