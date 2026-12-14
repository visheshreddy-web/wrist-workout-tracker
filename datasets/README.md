# Combined training set (Phase 3 input)

`combined/segments.h5` + `combined/segments.csv` + `combined/summary.txt`, built by `build_combined.py`.
Each segment is one set (or a rest / non-exercise stretch): float32 `(T, 6)` = ax ay az [g], gx gy gz [rad/s] at 50 Hz.

Rebuild (e.g. after adding a dataset, or at the measured Whoop rate):
```
.venv/bin/python -I build_combined.py            # all sources, 50 Hz
.venv/bin/python -I build_combined.py --hz 26    # match the Whoop rate once measured
```
Exercise names: `label_map.py` (unknown labels stop the build, so nothing is mislabelled silently).

## Sources
| source | status | license |
|---|---|---|
| recofit (Microsoft) | multionly.mat only (singleonly.mat = the same sets, duplicates) | CDLA-Permissive-2.0 (pass the license text along if you share the data) |
| mmfit | both wrists, rest = gaps of 10 s+ between sets | not stated |
| crossfit (ETH) | PARTIAL: 53 of 454 sets; Google Drive throttled the download | not stated (paper CC BY 4.0) |
| rpe_curls (Zenodo) | 65 sets to failure; per-rep RPE in raw/rpe_curls/.../rep_dataset.csv | CC BY 4.0 |
| metamotion | reps assumed by author (heavy 5 / medium 10); accel only 12.5 Hz | NONE: personal use only |
| recgym (UCI) | UCI zip is corrupt at the source; needs the Kaggle copy | CC BY 4.0 |
| Kaggle gym IMU, IEEE gym gesture | need your login | CC0 / CC BY 4.0 |
| WEAR, MEx | skipped: accelerometer only (no gyro) | |

## Training notes
- Apply random 3-D rotations as augmentation: devices were strapped differently, axis directions don't agree.
- Split by `subject`, never by segment, to measure "works on new people".
- `other` (2,298) and `rest` (1,195) are large; subsample them per batch.
