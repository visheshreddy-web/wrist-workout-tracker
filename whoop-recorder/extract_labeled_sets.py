#!/usr/bin/env python3
"""Cut a gym recording into LABELLED sets using the app's "Mark set start now" markers.

For each marker: the set starts at the first sustained movement within 25 s after the tap and
ends when the wrist rests (rotation low) for 4 s or more, or at the next marker, or after 120 s.
Labels tapped twice within 20 s count once. Reps are counted two ways:
  - cycles of the main movement axis (hysteresis), and
  - duration / dominant period (autocorrelation),
and both are shown so you can check them against what you remember.

Outputs next to the recording:
  <name>_labeled_sets.csv   one row per set (label, start/end unix ms, duration, reps)
  <name>_labeled_sets.png   one panel per set with rep markers, for checking by eye
"""
import csv, os, sys
import numpy as np
import matplotlib.pyplot as plt

HZ = 100.0


def smooth(x, n):
    n = max(1, int(n))
    return np.convolve(x, np.ones(n) / n, mode="same")


def peak_period(ac, lo, hi):
    """Highest LOCAL maximum of the autocorrelation between lags lo and hi (samples).
    Returns (period_samples, strength) or (0, 0) when there is no real peak."""
    hi = min(hi, len(ac) - 2)
    best_j, best_v = 0, 0.0
    for j in range(max(lo, 1), hi):
        if ac[j] > ac[j - 1] and ac[j] >= ac[j + 1] and ac[j] > best_v:
            best_j, best_v = j, float(ac[j])
    return best_j, best_v


def main():
    path = sys.argv[1]
    base = os.path.splitext(path)[0]
    d = np.loadtxt(path, delimiter=",", skiprows=1, usecols=range(7))
    d = d[np.argsort(d[:, 0], kind="stable")]
    t, acc, gyr = d[:, 0] / 1000, d[:, 1:4], d[:, 4:7]
    gm = smooth(np.minimum(np.linalg.norm(gyr, axis=1), 20), 0.7 * HZ)

    marks = [(float(r["timestamp_unix_ms"]) / 1000, r["label"].strip())
             for r in csv.DictReader(open(base + ".markers.csv"))]
    real = []
    for mt, ml in marks:
        if real and mt - real[-1][0] < 20:
            continue
        real.append((mt, ml))

    rows, panels = [], []
    for k, (mt, ml) in enumerate(real):
        nxt = real[k + 1][0] if k + 1 < len(real) else t[-1]
        # Rhythm-anchored: 8 s windows every 0.5 s, autocorrelation of the main axis.
        # The set = the first run of rhythmic windows that begins within 30 s of the tap,
        # ending when the rhythm is gone for 3 s (or at the next label / 120 s).
        lim = min(mt + 150, nxt)
        i0, i1 = np.searchsorted(t, mt - 3), np.searchsorted(t, lim)
        win, stp = int(8 * HZ), int(0.5 * HZ)
        a = np.stack([smooth(acc[i0:i1, j], 0.25 * HZ) for j in range(3)], 1)
        cen, strg, per = [], [], []
        for s0 in range(0, max(0, len(a) - win), stp):
            w = a[s0:s0 + win] - a[s0:s0 + win].mean(0)
            e = np.sqrt((w ** 2).sum() / win)
            if e < 0.06:
                cen.append(s0 + win // 2); strg.append(0); per.append(0); continue
            pcw = w @ np.linalg.svd(w, full_matrices=False)[2][0]
            fw = np.fft.rfft(pcw, 2 * win); acw = np.fft.irfft(fw * np.conj(fw))[:win]; acw /= acw[0] + 1e-9
            j, v = peak_period(acw, int(1.0 * HZ), int(5.0 * HZ))
            cen.append(s0 + win // 2); strg.append(v); per.append(j / HZ)
        cen, strg = np.array(cen), np.array(strg)
        rhythmic = strg > 0.5
        first = next((q for q in range(len(cen)) if rhythmic[q] and t[i0 + cen[q]] <= mt + 30), None)
        if first is None:
            rows.append(dict(label=ml, status="no rhythmic movement after label")); continue
        q = first; off = 0; last_on = first
        while q < len(cen):
            if rhythmic[q]:
                last_on = q; off = 0
            else:
                off += 1
                if off * 0.5 >= 3:
                    break
            q += 1
        start = i0 + max(0, cen[first] - win // 2)
        end = min(i0 + cen[last_on] + win // 2, len(t))
        seg = acc[start:end]
        dur = (end - start) / HZ
        if dur < 4:
            rows.append(dict(label=ml, status=f"too short ({dur:.1f}s)")); continue
        x = seg - seg.mean(0)
        x = np.stack([smooth(x[:, i], 0.3 * HZ) for i in range(3)], 1)
        pc = x @ np.linalg.svd(x, full_matrices=False)[2][0]
        # dominant period from autocorrelation (0.8-6 s)
        n = len(pc); f = np.fft.rfft(pc, 2 * n); ac = np.fft.irfft(f * np.conj(f))[:n]; ac /= ac[0] + 1e-9
        lo, hi = int(1.0 * HZ), min(int(5 * HZ), n - 1)
        pj, strength = peak_period(ac, lo, hi)
        period = pj / HZ
        th, state, reps = 0.35 * pc.std(), 0, []
        for i, v in enumerate(pc):
            if state <= 0 and v > th:
                if not reps or (i - reps[-1]) / HZ >= 0.55 * period:
                    reps.append(i)
                state = 1
            elif state >= 0 and v < -th:
                state = -1
        rows.append(dict(label=ml, status="ok", start_unix_ms=int(t[start] * 1000), end_unix_ms=int(t[end - 1] * 1000),
                         starts_after_label_s=round(t[start] - mt, 1), duration_s=round(dur, 1),
                         reps_cycles=len(reps), reps_period=round(dur / period) if period else "",
                         sec_per_rep=round(period, 2), rhythm_strength=round(strength, 2)))
        panels.append((ml, t[start:end] - t[start], pc, reps, len(rows)))

    fields = ["label", "status", "start_unix_ms", "end_unix_ms", "starts_after_label_s", "duration_s",
              "reps_cycles", "reps_period", "sec_per_rep", "rhythm_strength"]
    with open(base + "_labeled_sets.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)

    print(f"{'#':>2} {'label':34s} {'after':>6} {'dur':>6} {'reps':>5} {'alt':>4} {'s/rep':>6} {'rhythm':>6}")
    for i, r in enumerate(rows, 1):
        if r["status"] != "ok":
            print(f"{i:>2} {r['label'][:34]:34s}  -- {r['status']}"); continue
        print(f"{i:>2} {r['label'][:34]:34s} {r['starts_after_label_s']:5.1f}s {r['duration_s']:5.1f}s "
              f"{r['reps_cycles']:5d} {r['reps_period']:>4} {r['sec_per_rep']:6.2f} {r['rhythm_strength']:6.2f}")

    cols = 4; nrow = int(np.ceil(len(panels) / cols))
    fig, axs = plt.subplots(nrow, cols, figsize=(18, 2.6 * nrow)); axs = np.atleast_1d(axs).ravel()
    for ax, (ml, tt, pc, reps, num) in zip(axs, panels):
        ax.plot(tt, pc, color="C3", lw=1)
        ax.plot(tt[reps], pc[reps], "kv", ms=5)
        ax.set_title(f"{num}. {ml[:28]}: {len(reps)} reps", fontsize=9)
    for ax in axs[len(panels):]:
        ax.axis("off")
    fig.tight_layout(); fig.savefig(base + "_labeled_sets.png", dpi=70)
    print(f"\nSaved {base}_labeled_sets.csv and .png")


if __name__ == "__main__":
    main()
