<div align="center">

# Wrist Workout Tracker

**Automatic sets, reps and exercise names from the motion sensors of a wrist band.**

Wear the band, train normally, and get your workout logged: no buttons, no phone in hand, any gym.

[![Build unsigned IPA](https://github.com/visheshreddy-web/wrist-workout-tracker/actions/workflows/build-ipa.yml/badge.svg)](https://github.com/visheshreddy-web/wrist-workout-tracker/actions/workflows/build-ipa.yml)
![iOS 17+](https://img.shields.io/badge/iOS-17%2B-black?logo=apple)
![Swift](https://img.shields.io/badge/Swift-SwiftUI%20%C2%B7%20CoreBluetooth-F05138?logo=swift&logoColor=white)
![Python](https://img.shields.io/badge/Python-NumPy%20%C2%B7%20SciPy%20%C2%B7%20scikit--learn-3776AB?logo=python&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

<img src="docs/demo.gif" width="300" alt="The phone app counting a 10-rep set live while heart rate rises from 73 to 103 bpm">

*A real set, recorded live: the app counts 10 of 10 reps while heart rate from the band climbs from 73 to 103 bpm.*

</div>

---

## Why

Fitness bands are good at strain, sleep and heart rate, but they can't tell a lat pulldown from a bicep curl, or how many reps you did. Logging that by hand breaks the flow of a workout.

This project streams the raw **accelerometer and gyroscope** of a WHOOP 5.0 band over Bluetooth at **100 samples per second**, and turns that signal into **sets, reps and exercise names**, for anyone, in any gym, with no per-gym setup.

> **Status:** active hobby project. Live rep counting works on the phone. Set detection and exercise recognition work offline on recordings and are being moved into the app.

## Highlights

| | Result | How it was measured |
|---|---|---|
| **Live rep counting** | **10 of 10** reps on a live set | phone app, [video and raw data](samples/2026-12-14-live-set/) |
| **Rep counting (offline)** | within ±1 rep on **89.8%** of sets | 1,039 sets from 93 people (public data), mean error 0.98 reps |
| **Set detection** | **22 of 24** sets found without labels | 83-minute gym session; 21 of 24 from motion alone |
| **Exercise recognition** | **84%** accuracy on unseen people | public data, 34 exercises, 172 people |
| **Personal model** | **21 of 22** sets named correctly | same-day test, each set held out in turn |

<p align="center">
  <img src="docs/live-set.png" width="760" alt="Wrist rotation during the demo set with 10 counted reps marked, and heart rate rising underneath">
</p>

## How it works

```mermaid
flowchart LR
    A[Wrist band<br/>accelerometer + gyroscope<br/>100 Hz] -->|Bluetooth LE| B[iPhone app<br/>live chart, rep counter,<br/>CSV recording]
    B --> C[Set detection<br/>rhythm score + heart rate]
    C --> D[Rep counting<br/>peaks on the main axis]
    C --> E[Exercise recognition<br/>Extra Trees classifier]
    D --> F[Workout log<br/>sets · reps · exercises]
    E --> F
```

1. **Streaming.** The band sends 6-axis motion frames (acceleration in g, rotation in rad/s) plus heart rate while connected. It stores no motion while disconnected, so the phone records live.
2. **Live rep counter.** On the phone, the gyroscope is averaged to 20 Hz, the axis that moves most is followed, and each full swing counts as one rep. A set closes after a few seconds of stillness.
3. **Set detection.** 10-second windows are scored for repetitive motion with autocorrelation. A walking classifier suppresses false sets, and a rise in heart rate helps confirm borderline ones.
4. **Rep counting.** Inside a set, motion is projected onto its main axis and peaks are counted at the set's own rhythm.
5. **Exercise recognition.** Spectral, orientation and rhythm features feed an Extra Trees classifier trained on public research data, refined with a small personal model from your own labelled sets.

## Quick start

### 1. Get the iPhone app

| You have | Do this |
|---|---|
| **A Mac** | Open `WhoopGymApp/WhoopGym.xcodeproj`, pick your own signing team, run it on your phone. |
| **No Mac** | Download `WhoopGym-unsigned.ipa` from the latest [Actions run](https://github.com/visheshreddy-web/wrist-workout-tracker/actions/workflows/build-ipa.yml) and install it with a sideloading tool such as Sideloadly, using your own Apple ID. |

### 2. Record a workout

1. Make sure the official band app is **not** connected to the band you want to record (the band talks to one device at a time).
2. In the app, enter the last digits of the band's Bluetooth name (it advertises as `W 5C00…`).
3. Tap **Start workout**, train, then **Stop workout**. Recordings are exported as CSV from the app.

### 3. Analyse it

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install numpy scipy pandas scikit-learn joblib matplotlib
```

1. Download the public datasets into `analysis/reference/` (see [`datasets/README.md`](datasets/README.md)).
2. Train: `python analysis/reco.py`, then `python analysis/train.py`.
3. Run: `python analysis/analyze.py session.csv results/` to detect sets, count reps and name exercises. Set `WORKOUT_TZ` (for example `America/New_York`) for local times in the output.

## Data format

Every recording is three CSV files. A real example lives in [`samples/2026-12-14-live-set/`](samples/2026-12-14-live-set/).

| File | Columns |
|---|---|
| `whoop_imu_<time>.csv` | `timestamp_unix_ms`, `ax_g`, `ay_g`, `az_g`, `gx_rad_s`, `gy_rad_s`, `gz_rad_s`, band frame time, sample index |
| `whoop_imu_<time>.heart.csv` | `timestamp_unix_ms`, `heart_rate_bpm`, `rr_interval_ms`, `band_ts_s` |
| `whoop_imu_<time>.markers.csv` | `timestamp_unix_ms`, `label` (optional set labels) |

## Repository layout

```
├── WhoopGymApp/        iPhone app (SwiftUI): live chart, rep counter, heart rate, CSV export
├── whoop-recorder/     macOS command-line recorder; Vendor/ holds a patched copy of WhoopBLE
├── analysis/           set detection, rep counting, exercise recognition (Python)
├── datasets/           download and merge public wrist-motion exercise datasets
├── samples/            a short live session: motion, heart rate and the demo video
├── docs/               images used in this README
└── .github/workflows/  builds the unsigned iPhone app on every change
```

Apart from the sample session, no recordings, health data or dataset files are included. The scripts download public data from its original source.

## Roadmap

- [x] Stream raw motion and heart rate from the band at 100 Hz
- [x] Live rep counter and motion chart in the phone app
- [x] Offline set detection, rep counting and exercise recognition
- [ ] Exercise recognition live in the app
- [ ] More sessions with verified rep counts
- [ ] Test on a full workout the model has never seen
- [ ] Separate look-alike exercises (pull-up vs lat pulldown, back extensions)

## Built with

**Python** (NumPy, SciPy, pandas, scikit-learn) · **Swift** (SwiftUI, Swift Charts, CoreBluetooth) · signal processing · GitHub Actions

## Credits

- [WhoopBLE](https://github.com/Asherlc/whoop-ble-swift) by Asher Cohen (MIT): the Swift Bluetooth client this project builds on, vendored with small patches.
- [Noop](https://github.com/7781291/noop): documentation of the band's Bluetooth protocol.
- Public datasets: [Microsoft RecoFit](https://github.com/microsoft/Exercise-Recognition-from-Wearable-Sensors) (CDLA-Permissive-2.0), [MM-Fit](https://mmfit.github.io), [RecGym](https://zhaxidele.github.io/RecGym/) (CC BY 4.0), [PAMAP2](https://archive.ics.uci.edu/dataset/231/pamap2+physical+activity+monitoring) (CC BY 4.0), ETH CrossFit (Soro et al., Sensors 2019), and others listed in [`datasets/README.md`](datasets/README.md).

## Disclaimer

Independent hobby project. Not affiliated with, endorsed by or connected to WHOOP, Inc. "WHOOP" is a trademark of its owner and is used here only to describe compatible hardware. The project uses an unofficial Bluetooth interface, so a firmware update can break it. Use a spare band you are comfortable experimenting with.

## License

[MIT](LICENSE). The vendored WhoopBLE library keeps its own MIT license.
