#!/usr/bin/env python3
"""Desk test: plot accel/gyro magnitude from a recorder CSV and estimate the rep count.

Usage:  python3 plot_desk_test.py recordings/whoop_imu_XXXX.csv
        (no argument = newest CSV in ./recordings)
10 slow curls should show 10 clear waves and a count close to 10.
"""
import csv, glob, os, sys

import numpy as np
import matplotlib.pyplot as plt


def load(path):
    with open(path) as f:
        rows = list(csv.DictReader(f))
    if not rows:
        sys.exit(f"{path} has no samples.")
    t = np.array([float(r["timestamp_unix_ms"]) for r in rows])
    # Rebuild timing from the band's own frame clock (exact even when its wall-clock time is wrong):
    # frame time + sample_index * period, where period = gap between frames / samples per frame.
    if "frame_ts_s" in rows[0]:
        fr = np.array([float(r["frame_ts_s"]) + float(r["frame_subsec"]) / 32768 for r in rows])
        idx = np.array([float(r["sample_index"]) for r in rows])
        n_in = np.array([float(r["samples_in_frame"]) for r in rows])
        starts = np.unique(fr)
        if len(starts) > 1:
            period = np.median(np.diff(starts)) / np.median(n_in)
            t = (fr + idx * period) * 1000.0
    acc = np.array([[float(r[k]) for k in ("ax_g", "ay_g", "az_g")] for r in rows])
    gyr = np.array([[float(r[k]) for k in ("gx_rad_s", "gy_rad_s", "gz_rad_s")] for r in rows])
    order = np.argsort(t, kind="stable")
    return (t[order] - t[order][0]) / 1000.0, acc[order], gyr[order]


def count_reps(t, signal, rate):
    """Very simple counter: smooth, then count peaks above the mean, at least 1.2 s apart."""
    win = max(1, int(rate * 0.5))
    smooth = np.convolve(signal - signal.mean(), np.ones(win) / win, mode="same")
    thresh = 0.5 * smooth.std()
    min_gap = 1.2
    peaks, last = [], -1e9
    for i in range(1, len(smooth) - 1):
        if smooth[i] > thresh and smooth[i] >= smooth[i - 1] and smooth[i] > smooth[i + 1]:
            if t[i] - last >= min_gap:
                peaks.append(i); last = t[i]
            elif smooth[i] > smooth[peaks[-1]]:
                peaks[-1] = i; last = t[i]
    return smooth, peaks


def smooth_(x, n):
    return np.convolve(x, np.ones(max(1, n)) / max(1, n), mode="same")


def find_sets(t, acc, gmag, rate, min_len=3.0):
    """Set = stretch of steady movement (smoothed rotation > 0.5 rad/s) lasting min_len s or more;
    short bursts such as taps or strapping on are ignored. Reps = cycles of the forearm tilt:
    the gravity direction along the main movement axis, counted with hysteresis so each curl counts once."""
    active = smooth_(gmag, int(rate)) > 0.5
    edges = np.flatnonzero(np.diff(np.r_[0, active.astype(int), 0]))
    sets = []
    for a, b in zip(edges[::2], edges[1::2]):
        if (b - a) / rate < min_len:
            continue
        x = acc[a:b] - acc[a:b].mean(0)
        x = np.stack([smooth_(x[:, i], int(0.3 * rate)) for i in range(3)], 1)
        tilt = x @ np.linalg.svd(x, full_matrices=False)[2][0]
        th, state, reps = 0.4 * tilt.std(), 0, []
        for i, v in enumerate(tilt):
            if state <= 0 and v > th:
                state = 1; reps.append(i)
            elif state >= 0 and v < -th:
                state = -1
        sets.append(dict(a=a, b=b - 1, tilt=tilt, reps=reps))
    return sets


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else max(glob.glob("recordings/*.csv"), key=os.path.getmtime)
    t, acc, gyr = load(path)
    dur = t[-1] - t[0]
    rate = (len(t) - 1) / dur if dur > 0 else float("nan")
    gaps = np.diff(t)
    print(f"File: {path}")
    print(f"Samples: {len(t)}   Duration: {dur:.1f} s   Average rate: {rate:.1f} Hz")
    if len(gaps):
        print(f"Largest gap between samples: {gaps.max()*1000:.0f} ms")

    amag = np.linalg.norm(acc, axis=1)
    gmag = np.linalg.norm(gyr, axis=1)
    sets = find_sets(t, acc, gmag, rate)
    total = sum(len(s["reps"]) for s in sets)
    for i, s in enumerate(sets, 1):
        print(f"Set {i}: {t[s['a']]:.1f}-{t[s['b']]:.1f} s, {len(s['reps'])} reps")
    print(f"Estimated reps (forearm tilt): {total} in {len(sets)} set(s)")

    fig, ax = plt.subplots(3, 1, figsize=(12, 8), sharex=True)
    ax[0].plot(t, acc); ax[0].set_ylabel("accel (g)"); ax[0].legend(["x", "y", "z"], loc="upper right")
    ax[1].plot(t, gmag, color="0.7"); ax[1].set_ylabel("|gyro| (rad/s)")
    for s in sets:
        for k in (0, 1, 2):
            ax[k].axvspan(t[s["a"]], t[s["b"]], color="C2", alpha=0.12)
        ax[2].plot(t[s["a"]:s["a"] + len(s["tilt"])], s["tilt"], color="C3")
        ax[2].plot(t[s["a"] + np.array(s["reps"], int)], s["tilt"][s["reps"]], "kv")
    ax[2].set_ylabel("forearm tilt (g)"); ax[2].set_xlabel("seconds  (green = detected set)")
    fig.suptitle(f"{os.path.basename(path)}  ·  {rate:.1f} Hz  ·  {total} reps in {len(sets)} set(s)")
    fig.tight_layout()
    out = os.path.splitext(path)[0] + ".png"
    fig.savefig(out, dpi=110)
    print(f"Plot saved: {out}")
    plt.show()


if __name__ == "__main__":
    main()
