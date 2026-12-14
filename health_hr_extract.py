"""Stream Apple Health export.xml; keep heart-rate (and HRV/respiratory) records in a time window."""
import sys, csv, xml.etree.ElementTree as ET
from datetime import datetime
src, out, t0, t1 = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
want = {"HKQuantityTypeIdentifierHeartRate", "HKQuantityTypeIdentifierHeartRateVariabilitySDNN",
        "HKQuantityTypeIdentifierRespiratoryRate", "HKQuantityTypeIdentifierOxygenSaturation"}
fmt = "%Y-%m-%d %H:%M:%S %z"
rows, sources = [], {}
for ev, el in ET.iterparse(src, events=("end",)):
    if el.tag == "Record":
        ty = el.get("type")
        if ty in want:
            ts = datetime.strptime(el.get("startDate"), fmt).timestamp()
            if t0 <= ts <= t1:
                rows.append((ts, ty.replace("HKQuantityTypeIdentifier", ""), float(el.get("value")), el.get("sourceName")))
                sources[(ty, el.get("sourceName"))] = sources.get((ty, el.get("sourceName")), 0) + 1
        el.clear()
    elif el.tag in ("Workout", "ActivitySummary", "Correlation"):
        el.clear()
rows.sort()
with open(out, "w", newline="") as f:
    w = csv.writer(f); w.writerow(["timestamp_unix_ms", "type", "value", "source"])
    for ts, ty, v, s in rows: w.writerow([int(ts * 1000), ty, v, s])
for (ty, s), n in sorted(sources.items()): print(f"{ty.replace('HKQuantityTypeIdentifier','')}  from {s!r}: {n} readings")
print(f"total {len(rows)} -> {out}")
