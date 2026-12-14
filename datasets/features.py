"""Orientation-proof motion features for 5 s windows at 50 Hz.

Every device in the public datasets was strapped differently (different axis directions), and the
WHOOP band is different again. So no feature uses a raw axis. Instead everything is measured
relative to GRAVITY (which every accelerometer sees) or as magnitudes:
  - how hard and how fast the wrist moves (acc / gyro magnitude stats, jerk, spectrum)
  - how far the FOREARM TILTS during a rep (range of the gravity direction)
  - whether the motion is along or across gravity (angle between motion axis and gravity)
  - how the wrist rotates relative to gravity (gyro main axis vs gravity)
  - rep rhythm (autocorrelation period and strength), and how 1-, 2- or 3-D the motion is
"""
import numpy as np

HZ = 50
WIN = 5 * HZ      # 5 s
HOP = int(2.5 * HZ)


def _smooth(x, n):
    k = np.ones(n) / n
    return np.stack([np.convolve(x[:, i], k, mode="same") for i in range(x.shape[1])], 1)


def _unit(v):
    return v / (np.linalg.norm(v) + 1e-9)


def window_features(w):
    """w: (WIN, 6) = acc g (3), gyro rad/s (3). Returns 1-D feature vector."""
    acc, gyr = w[:, :3], w[:, 3:]
    acc_s = _smooth(acc, 5)
    g_low = _smooth(acc, 25)                       # ~0.5 s low-pass = gravity + slow tilt
    g = _unit(g_low.mean(0))                       # mean gravity direction
    dyn = acc_s - g_low                            # fast (dynamic) acceleration
    am = np.linalg.norm(acc_s, axis=1)
    gm = np.linalg.norm(gyr, axis=1)

    # forearm tilt: angle of the slow acc vector from its mean direction
    dirs = g_low / (np.linalg.norm(g_low, axis=1, keepdims=True) + 1e-9)
    tilt = np.degrees(np.arccos(np.clip(dirs @ g, -1, 1)))

    # main axis of slow movement (tilt plane) and of rotation, relative to gravity
    sl = g_low - g_low.mean(0)
    try:
        u, s, vt = np.linalg.svd(sl, full_matrices=False)
        ev = s ** 2 / (s ** 2).sum() + 1e-12
        ax1 = vt[0]
    except np.linalg.LinAlgError:
        ev, ax1 = np.array([1, 0, 0.]), np.array([1, 0, 0.])
    try:
        _, sg, vg = np.linalg.svd(gyr - gyr.mean(0), full_matrices=False)
        evg = sg ** 2 / (sg ** 2).sum() + 1e-12
        gax = vg[0]
    except np.linalg.LinAlgError:
        evg, gax = np.array([1, 0, 0.]), np.array([1, 0, 0.])

    # rhythm on the main slow-motion axis
    pc = sl @ ax1
    n = len(pc)
    f = np.fft.rfft(pc - pc.mean(), 2 * n)
    ac = np.fft.irfft(f * np.conj(f))[:n]
    ac = ac / (ac[0] + 1e-9)
    best_j, best_v = 0, 0.0
    for j in range(int(0.6 * HZ), min(int(5 * HZ), n - 2)):
        if ac[j] > ac[j - 1] and ac[j] >= ac[j + 1] and ac[j] > best_v:
            best_j, best_v = j, ac[j]

    # spectrum of acc magnitude
    spec = np.abs(np.fft.rfft(am - am.mean())) ** 2
    fr = np.fft.rfftfreq(len(am), 1 / HZ)
    tot = spec.sum() + 1e-9
    bands = [spec[(fr >= a) & (fr < b)].sum() / tot for a, b in ((0, 0.7), (0.7, 1.5), (1.5, 3), (3, 6), (6, 25))]

    vert = dyn @ g                                  # dynamic acc along gravity
    horiz = np.linalg.norm(dyn - np.outer(vert, g), axis=1)
    feats = [
        am.mean(), am.std(), *np.percentile(am, [5, 50, 95]),
        gm.mean(), gm.std(), *np.percentile(gm, [50, 90, 99]),
        np.abs(np.diff(am)).mean() * HZ,               # jerk
        tilt.mean(), tilt.std(), np.percentile(tilt, 95), tilt.max() - tilt.min(),
        *ev, *evg,
        abs(ax1 @ g), abs(gax @ g),                     # motion / rotation axis vs gravity
        vert.std(), horiz.std(), vert.std() / (horiz.std() + 1e-6),
        best_j / HZ, best_v,
        *bands,
        np.corrcoef(gm, am)[0, 1] if am.std() > 1e-6 and gm.std() > 1e-6 else 0,
    ]
    return np.nan_to_num(np.array(feats, dtype=np.float32))


FEATURE_NAMES = (["acc_mean", "acc_std", "acc_p5", "acc_p50", "acc_p95",
                  "gyr_mean", "gyr_std", "gyr_p50", "gyr_p90", "gyr_p99", "jerk",
                  "tilt_mean", "tilt_std", "tilt_p95", "tilt_range",
                  "slow_ev1", "slow_ev2", "slow_ev3", "gyr_ev1", "gyr_ev2", "gyr_ev3",
                  "motion_axis_vs_gravity", "rot_axis_vs_gravity",
                  "vert_std", "horiz_std", "vert_horiz_ratio",
                  "rep_period_s", "rep_rhythm_strength",
                  "band_0_0.7", "band_0.7_1.5", "band_1.5_3", "band_3_6", "band_6_25", "gyr_acc_corr"])


def windows(seg):
    """Yield feature vectors for each 5 s window (2.5 s hop) of a (T, 6) 50 Hz segment."""
    for s in range(0, len(seg) - WIN + 1, HOP):
        yield window_features(seg[s:s + WIN])
