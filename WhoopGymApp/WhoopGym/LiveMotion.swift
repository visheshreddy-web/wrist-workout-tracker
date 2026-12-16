import Foundation
import WhoopBLE

/// Live view of wrist motion with a simple on-device rep counter.
///
/// Samples arrive at ~100 Hz. Every 5 samples are averaged into one 20 Hz point.
/// The counter follows the gyroscope axis that moves most, counts one rep per
/// positive swing (so the lift and the lowering count once together), and splits
/// sets automatically when the wrist has been still for a few seconds.
actor LiveMotion {
    struct Point: Identifiable, Sendable {
        let id: Int
        let t: Double      // seconds since start
        let value: Double  // rotation on the main axis, rad/s
    }

    struct Snapshot: Sendable {
        var points: [Point] = []
        var repTimes: [Double] = []
        var reps = 0
        var moving = false
        var lastSets: [Int] = []
        var now: Double = 0
    }

    private let hz = 20.0
    private let windowSeconds = 4.0
    private let chartSeconds = 10.0
    private let minRepGap = 1.2          // seconds between reps
    private let restToEndSet = 5.0       // seconds still before a set is closed
    private let minRepsForSet = 3

    private var acc = [Double](repeating: 0, count: 3)
    private var accCount = 0
    private var smooth = [Double](repeating: 0, count: 3)
    private var history: [[Double]] = []   // recent smoothed gyro x, y, z at 20 Hz
    private var tick = 0
    private var axis = 0
    private var armed = true
    private var lastRepAt = -10.0
    private var stillSince: Double?

    private var points: [Point] = []
    private var repTimes: [Double] = []
    private var reps = 0
    private var moving = false
    private var lastSets: [Int] = []

    func add(_ s: WhoopImuSample) {
        acc[0] += Double(s.gyroscopeX)
        acc[1] += Double(s.gyroscopeY)
        acc[2] += Double(s.gyroscopeZ)
        accCount += 1
        guard accCount == 5 else { return }
        let g = acc.map { $0 / 5 }
        acc = [0, 0, 0]
        accCount = 0
        step(g)
    }

    /// Clears the current count, e.g. right before a set.
    func resetCount() {
        reps = 0
        repTimes.removeAll()
    }

    /// Starts a new workout from a clean state. The rep clock restarts at zero,
    /// so the time of the last rep must be cleared too, or a new workout counts
    /// nothing until it runs longer than the previous one.
    func reset() {
        self.points.removeAll(); repTimes.removeAll(); history.removeAll()
        reps = 0; tick = 0; lastSets.removeAll(); stillSince = nil; moving = false
        lastRepAt = -10; armed = true; axis = 0
        acc = [0, 0, 0]; accCount = 0; smooth = [0, 0, 0]
    }

    func snapshot() -> Snapshot {
        let now = Double(tick) / hz
        return Snapshot(points: points, repTimes: repTimes.filter { $0 > now - chartSeconds },
                        reps: reps, moving: moving, lastSets: lastSets, now: now)
    }

    private func step(_ g: [Double]) {
        for i in 0..<3 { smooth[i] = smooth[i] * 0.7 + g[i] * 0.3 }
        history.append(smooth)
        let keep = Int(windowSeconds * hz)
        if history.count > keep { history.removeFirst(history.count - keep) }
        tick += 1
        let t = Double(tick) / hz

        // Spread of each axis over the window.
        let n = Double(history.count)
        var mean = [0.0, 0.0, 0.0], sd = [0.0, 0.0, 0.0]
        for i in 0..<3 {
            mean[i] = history.reduce(0) { $0 + $1[i] } / n
            sd[i] = (history.reduce(0) { $0 + pow($1[i] - mean[i], 2) } / n).squareRoot()
        }
        let best = sd.indices.max { sd[$0] < sd[$1] } ?? 0
        if sd[best] > sd[axis] * 1.5 { axis = best }

        let y = smooth[axis] - mean[axis]
        let spread = sd[axis]
        moving = spread > 0.25

        if moving {
            stillSince = nil
            if y < 0 { armed = true }
            if armed, y > 1.0 * spread, t - lastRepAt > minRepGap {
                reps += 1
                repTimes.append(t)
                lastRepAt = t
                armed = false
            }
        } else {
            if stillSince == nil { stillSince = t }
            if let s = stillSince, t - s > restToEndSet, reps > 0 {
                if reps >= minRepsForSet {
                    lastSets.insert(reps, at: 0)
                    if lastSets.count > 5 { lastSets.removeLast() }
                }
                reps = 0
                repTimes.removeAll()
            }
        }

        points.append(Point(id: tick, t: t, value: y))
        let chartKeep = Int(chartSeconds * hz)
        if points.count > chartKeep { points.removeFirst(points.count - chartKeep) }
    }
}
