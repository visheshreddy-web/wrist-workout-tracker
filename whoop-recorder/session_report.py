#!/usr/bin/env python3
"""Gym session report: data quality, automatic set detection, rep counts, and matching to the
"Mark set start now" labels from the iPhone app.

Usage: python session_report.py recordings/iphone/whoop_imu_<time>.csv
Writes <name>_sets.csv and <name>_overview.png next to the recording.
"""
import csv, os, sys
import numpy as np
import matplotlib.pyplot as plt

HZ = 100.0


def load(path):
    d = np.loadtxt(path, delimiter=",", skiprows=1, usecols=range(7))
    d = d[np.argsort(d[:, 0], kind="stable")]
    return d[:, 0] / 1000.0, d[:, 1:4], d[:, 4:7]


def smooth(x, n):
    n = max(1, int(n))
    return np.convolve(x, np.ones(n) / n, mode="same")


def tilt_reps(acc):
    """Reps = cycles of the main movement axis of gravity/acceleration, counted with hysteresis."""
    x = acc - acc.mean(0)
    x = np.stack([smooth(x[:, i], 0.3 * HZ) for i in range(3)], 1)
    tilt = x @ np.linalg.svd(x, full_matrices=False)[2][0]
    th, state, reps = 0.4 * tilt.std(), 0, []
    for i, v in enumerate(tilt):
        if state <= 0 and v > th:
            state = 1; reps.append(i)
        elif state >= 0 and v < -th:
            state = -1
    return tilt, reps


def periodicity(acc, win_s=5.0, step_s=0.5):
    """For each 5 s window: strength (0-1) and period (s) of the strongest repetition between
    0.8 and 4 s, from the normalised autocorrelation of the window's main movement axis."""
    n, step = int(win_s * HZ), int(step_s * HZ)
    lo, hi = int(0.8 * HZ), int(4.0 * HZ)
    a = np.stack([smooth(acc[:, i], 0.2 * HZ) for i in range(3)], 1)
    starts = np.arange(0, len(a) - n, step)
    strength = np.zeros(len(starts)); period = np.zeros(len(starts)); energy = np.zeros(len(starts))
    for k, s in enumerate(starts):
        w = a[s:s + n] - a[s:s + n].mean(0)
        e = (w ** 2).sum()
        energy[k] = np.sqrt(e / n)
        if energy[k] < 0.05:  # practically still
            continue
        pc = w @ np.linalg.svd(w, full_matrices=False)[2][0]
        f = np.fft.rfft(pc, 2 * n)
        ac = np.fft.irfft(f * np.conj(f))[:n]
        ac /= ac[0] + 1e-9
        seg = ac[lo:min(hi, n - 1)]
        j = int(np.argmax(seg))
        strength[k], period[k] = seg[j], (lo + j) / HZ
    centers = starts + n // 2
    return centers, strength, period, energy


def find_sets(t, acc, gyr):
    """Set = run of windows whose motion repeats (autocorrelation peak > 0.45 at a 0.8-4 s period)
    lasting >= 6 s, with gaps < 2 s bridged. Reps = cycles of the main movement axis inside it."""
    centers, strength, period, energy = periodicity(acc)
    rep = (strength > 0.45) & (energy > 0.08)
    idx = np.flatnonzero(np.diff(np.r_[0, rep.astype(int), 0]))
    runs = []
    for a, b in zip(idx[::2], idx[1::2]):
        if runs and (a - runs[-1][1]) * 0.5 < 2.0:
            runs[-1][1] = b
        else:
            runs.append([a, b])
    out = []
    half = int(2.5 * HZ)
    for a, b in runs:
        sa = max(0, centers[a] - half); sb = min(len(t) - 1, centers[b - 1] + half)
        dur = (sb - sa) / HZ
        per = float(np.median(period[a:b][strength[a:b] > 0.45])) if b > a else 0
        tilt, reps = tilt_reps(acc[sa:sb])
        # drop extra crossings closer than 60% of the period (double-counting on jerky reps)
        kept = []
        for r in reps:
            if not kept or (r - kept[-1]) / HZ >= 0.6 * per:
                kept.append(r)
        ok = dur >= 6 and len(kept) >= 3
        out.append(dict(a=sa, b=sb, start=t[sa], end=t[sb], dur=dur, reps=len(kept), period=per, cv=0,
                        is_set=ok, reason="" if ok else "too short", tilt=tilt, rep_idx=kept))
    return out


def find_sets_old(t, acc, gyr):
    """Candidate = steady movement (smoothed rotation > 0.4 rad/s) of 5-150 s, bridging pauses < 1.5 s.
    Accepted as a SET when it has >= 3 reps at a regular rhythm (rep-time variation < 40%,
    0.8-8 s per rep). Everything else (walking, drinking, adjusting machines) is rejected."""
    gmag = np.linalg.norm(gyr, axis=1)
    gmag = np.minimum(gmag, 20)  # ignore single-sample glitches
    active = smooth(gmag, HZ) > 0.4
    # bridge short pauses (top/bottom of a slow rep)
    idx = np.flatnonzero(np.diff(np.r_[0, active.astype(int), 0]))
    runs = [[a, b] for a, b in zip(idx[::2], idx[1::2])]
    merged = []
    for a, b in runs:
        if merged and (a - merged[-1][1]) / HZ < 1.5:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    out = []
    for a, b in merged:
        dur = (b - a) / HZ
        if dur < 5 or dur > 150:
            continue
        tilt, reps = tilt_reps(acc[a:b])
        periods = np.diff(np.array(reps)) / HZ
        n = len(reps)
        cv = periods.std() / periods.mean() if len(periods) >= 2 else 9
        med = np.median(periods) if len(periods) else 0
        ok = n >= 3 and cv < 0.4 and 0.8 <= med <= 8
        reason = "" if ok else ("too few reps" if n < 3 else "irregular rhythm" if cv >= 0.4 else "rep speed")
        out.append(dict(a=a, b=b, start=t[a], end=t[b - 1], dur=dur, reps=n, period=med, cv=cv,
                        is_set=ok, reason=reason, tilt=tilt, rep_idx=reps))
    return out


def main():
    path = sys.argv[1]
    base = os.path.splitext(path)[0]
    t, acc, gyr = load(path)
    dur = t[-1] - t[0]
    gaps = np.diff(t)
    big = np.flatnonzero(gaps > 1.0)
    print(f"Recording: {dur/60:.1f} min, {len(t):,} samples, {(len(t)-1)/dur:.1f} Hz average")
    print(f"Gaps > 1 s: {len(big)} (total {gaps[big].sum():.0f} s)" +
          ("" if not len(big) else "  -> " + ", ".join(f"{(t[i]-t[0])/60:.1f} min ({gaps[i]:.0f}s)" for i in big[:10])))

    markers = []
    mpath = base + ".markers.csv"
    if os.path.exists(mpath):
        with open(mpath) as f:
            markers = [(float(r["timestamp_unix_ms"]) / 1000, r["label"].strip()) for r in csv.DictReader(f)]

    cands = find_sets(t, acc, gyr)
    sets = [c for c in cands if c["is_set"]]
    t0 = t[0]

    def label_for(start):
        lab = None
        for mt, ml in markers:
            if mt <= start + 3:  # marker tapped up to 3 s after the set began still counts
                lab = ml
        return lab or "(before first label)"

    print(f"\nMovement bouts: {len(cands)}, accepted as sets: {len(sets)}, rejected: {len(cands)-len(sets)}\n")
    print(f"{'#':>3} {'start':>7} {'dur s':>6} {'reps':>5} {'s/rep':>6}  label")
    rows = []
    for i, s in enumerate(sets, 1):
        lab = label_for(s["start"])
        rows.append(dict(set=i, start_min=round((s["start"] - t0) / 60, 2), duration_s=round(s["dur"], 1),
                         reps=s["reps"], sec_per_rep=round(s["period"], 2), label=lab,
                         start_unix_ms=int(s["start"] * 1000), end_unix_ms=int(s["end"] * 1000)))
        print(f"{i:>3} {(s['start']-t0)/60:6.1f}m {s['dur']:6.1f} {s['reps']:5d} {s['period']:6.2f}  {lab}")

    # sets per label
    print("\nPer exercise (label: sets detected -> reps):")
    by = {}
    for r in rows:
        by.setdefault(r["label"], []).append(r["reps"])
    for lab, reps in by.items():
        print(f"  {lab}: {len(reps)} sets -> {reps}")

    with open(base + "_sets.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["set"])
        w.writeheader(); w.writerows(rows)

    # overview figure
    fig, ax = plt.subplots(2, 1, figsize=(16, 7), sharex=True, gridspec_kw=dict(height_ratios=[2, 1]))
    m = (t - t0) / 60
    step = 20
    ax[0].plot(m[::step], np.minimum(np.linalg.norm(gyr, axis=1), 15)[::step], color="0.6", lw=0.5)
    for c in cands:
        col = "C2" if c["is_set"] else "C3"
        ax[0].axvspan((c["start"] - t0) / 60, (c["end"] - t0) / 60, color=col, alpha=0.25 if c["is_set"] else 0.12)
        if c["is_set"]:
            ax[0].text((c["start"] - t0) / 60, 14, str(c["reps"]), fontsize=8, color="C2")
    for mt, ml in markers:
        for a in ax:
            a.axvline((mt - t0) / 60, color="C0", lw=0.8, ls="--")
        ax[1].text((mt - t0) / 60, 0.5, ml, rotation=90, fontsize=7, va="center", color="C0")
    ax[0].set_ylabel("|rotation| rad/s")
    ax[0].set_title(f"{os.path.basename(path)}: green = detected set (rep count on top), red = rejected movement, blue = your labels")
    ax[1].set_yticks([]); ax[1].set_xlabel("minutes")
    fig.tight_layout()
    fig.savefig(base + "_overview.png", dpi=100)
    print(f"\nSaved {base}_sets.csv and {base}_overview.png")


if __name__ == "__main__":
    main()
