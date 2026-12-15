# Whoop Gym Tracker

Automatic set detection, rep counting and exercise recognition from the raw motion sensors of a WHOOP 5.0 band.

A WHOOP tracks strain and sleep, but it can't tell a lat pulldown from a bicep curl, or how many reps you did. This project streams the band's accelerometer and gyroscope over Bluetooth at 100 Hz and turns that signal into sets, reps and exercise names.

> Independent hobby project. Not affiliated with or endorsed by WHOOP. It uses an unofficial Bluetooth interface, so a firmware update can break it. Use a spare band you're comfortable experimenting with.

## Results so far

From one 83-minute back-and-biceps session (24 sets, 9 exercises) plus public research data:

| What | Result | Notes |
|---|---|---|
| Set detection | 22 of 24 sets found without using labels | motion + heart rate; 21 of 24 with motion alone |
| Rep counting | within ±1 rep on 89.8% of 1,039 public sets (93 people) | mean absolute error 0.98 reps; personal counts not yet verified |
| Exercise recognition | 84% on people the model never saw (public data) | a personal model named 21 of 22 sets with each set held out (same-day test) |
| Live counter in the app | within ±1 of the offline counter on 18 of 22 sets | replayed on the recorded session |
| Live test on the phone | 10 of 10 reps counted live, heart rate streamed from the band | [demo video and data](samples/2026-12-14-live-set/) |

Still hard: pull-ups vs lat pulldowns (the hands barely move in a pull-up), back extensions, and grouping sets of the same exercise straight from a continuous recording.

## What's in the repo

| Folder | What |
|---|---|
| `WhoopGymApp/` | iPhone app (SwiftUI). Records the band at 100 Hz, shows a live motion chart and rep count, labels sets, exports CSV. |
| `whoop-recorder/` | macOS command-line recorder and plotting scripts. `Vendor/whoop-ble-swift` is a patched copy of WhoopBLE. |
| `analysis/` | Set detection, rep counting and exercise classification on recorded sessions (Python). |
| `datasets/` | Scripts that download and merge public wrist-IMU exercise datasets into one training set. |
| `samples/` | A short live session (motion, heart rate and a screen recording of the app counting reps). |
| `health_hr_extract.py` | Pulls heart-rate readings for a time window out of an Apple Health export. |

Apart from the short sample session in `samples/`, no recordings, health data or dataset files are included. The scripts download public data from its original source.

## How it works

1. **Streaming.** The band streams 6-axis IMU frames (accelerometer in g, gyroscope in rad/s) over BLE while connected. It stores no motion data while disconnected, so the phone records live.
2. **Set detection.** 10-second windows (20 Hz) are scored for repetitive motion with autocorrelation. Walking-like windows are suppressed by a classifier, and a rise in heart rate lowers the bar for borderline sets.
3. **Rep counting.** Within a set, the signal is projected onto its main axis of motion and peaks are counted at the set's estimated period.
4. **Exercise recognition.** Spectral, orientation and rhythm features feed an Extra Trees classifier trained on public data, then a small personal model trained on your own labelled sets.

## Build the iPhone app

The GitHub Actions workflow **Build unsigned IPA** compiles the app on a macOS runner and uploads `WhoopGym-unsigned.ipa` as an artifact.

- **With a Mac:** open `WhoopGymApp/WhoopGym.xcodeproj`, choose your own signing team, and run it on your phone.
- **Without a Mac:** download the artifact and install it with a sideloading tool such as Sideloadly, using your own Apple ID.

In the app, enter the last digits of your band's Bluetooth name (it advertises as `W 5C00…`), then tap **Start workout**. The official WHOOP app must not be connected to that band.

## Run the analysis

```
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install numpy scipy pandas scikit-learn joblib matplotlib
```

1. Put the RecoFit `.mat` file, `PAMAP2-wrist-HR.zip` and `RecGym-wrist.zip` in `analysis/reference/` (see `datasets/README.md`).
2. `python analysis/reco.py` caches RecoFit, then `python analysis/train.py` trains the models.
3. `python analysis/analyze.py session.csv results/` detects sets and counts reps on a recording whose columns match the app's CSV with heart rate joined (`aligned_unix_ms`, six motion channels, `nearest_hr_unix_ms`, `nearest_hr_bpm`). Set `WORKOUT_TZ` (e.g. `America/New_York`) for local times in the output.

## Built with

Python (NumPy, SciPy, pandas, scikit-learn), Swift, SwiftUI, Swift Charts, CoreBluetooth.

## Credits

- [WhoopBLE](https://github.com/Asherlc/whoop-ble-swift) by Asher Cohen (MIT): Swift BLE client, vendored with small patches.
- [Noop](https://github.com/7781291/noop): documentation of the WHOOP Bluetooth protocol.
- Public datasets: [Microsoft RecoFit](https://github.com/microsoft/Exercise-Recognition-from-Wearable-Sensors) (CDLA-Permissive-2.0), [MM-Fit](https://mmfit.github.io), [RecGym](https://zhaxidele.github.io/RecGym/) (CC BY 4.0), [PAMAP2](https://archive.ics.uci.edu/dataset/231/pamap2+physical+activity+monitoring) (CC BY 4.0), ETH CrossFit (Soro et al., Sensors 2019), and others listed in `datasets/README.md`.

## License

MIT, see `LICENSE`. The vendored WhoopBLE library keeps its own MIT license.
