# whoop-recorder (Phase 1: prove raw IMU streaming)

macOS command-line recorder that connects to the spare WHOOP 5.0 band through WhoopBLE,
calls `startImuStreaming()` and writes every sample to CSV.

## Setup (once)
1. Install the developer tools: `xcode-select --install` (gives `swift` and `python3`).
   Full Xcode is only needed later for the iPhone app.
2. Python plot dependencies:
   `python3 -m venv .venv && .venv/bin/pip install numpy matplotlib`

## Run
```
swift build -c release
.build/release/whoop-recorder --band 1234   # last digits of your band name; writes to ./recordings/
```
- The first run asks for Bluetooth permission for Terminal: allow it.
- WhoopBLE expects the band to be bonded with the OS. If it connects but nothing streams,
  pair the spare band in System Settings → Bluetooth, then retry.
- The official WHOOP app must NOT be connected to the band you record. Keep other WHOOP bands
  out of range (or turn off the phone's Bluetooth) so the recorder doesn't pick the wrong one.
- Prints the sample rate every 10 s. Ctrl+C stops it and saves the file.
- If no IMU data arrives within 20 s, it tries the normal realtime stream and prints what comes through.

## CSV columns
`timestamp_unix_ms, ax_g, ay_g, az_g, gx_rad_s, gy_rad_s, gz_rad_s` (spec), plus raw
`frame_ts_s, frame_subsec, sample_index, samples_in_frame, host_unix_ms` so timing can be redone later.

## Desk test (go/no-go)
Band on your wrist, start the recorder, stand still 3 s, do 10 slow curls, stand still 3 s, Ctrl+C. Then:
```
.venv/bin/python plot_desk_test.py
```
Pass = rate ≥ 20 Hz, 10 clear waves, and an estimated rep count of about 10.
