import Charts
import SwiftUI

@main
struct WhoopGymApp: App {
    @StateObject private var model = RecorderModel()
    var body: some Scene {
        WindowGroup { ContentView().environmentObject(model) }
    }
}

struct ContentView: View {
    @EnvironmentObject var model: RecorderModel
    @State private var markerText = ""

    var body: some View {
        NavigationStack {
            List {
                Section {
                    VStack(spacing: 14) {
                        Text(model.status)
                            .font(.subheadline).foregroundStyle(.secondary)
                            .multilineTextAlignment(.center)
                        if model.phase == .recording, let start = model.startedAt {
                            TimelineView(.periodic(from: start, by: 1)) { ctx in
                                Text(elapsed(from: start, to: ctx.date))
                                    .font(.system(size: 48, weight: .semibold, design: .rounded).monospacedDigit())
                            }
                            HStack(spacing: 24) {
                                stat("\(Int(model.rate.rounded()))", "samples/s")
                                stat("\(model.samples)", "samples")
                                stat(model.heartRate > 0 ? "\(model.heartRate)" : "–", "bpm")
                                stat("\(model.markers)", "markers")
                            }
                            if !model.heartStatus.isEmpty {
                                Label(model.heartStatus, systemImage: "heart.slash")
                                    .foregroundStyle(.orange).font(.footnote)
                                    .multilineTextAlignment(.center)
                            }
                            if model.dataGapWarning {
                                Label("No data from the band right now", systemImage: "exclamationmark.triangle.fill")
                                    .foregroundStyle(.orange).font(.footnote)
                            }
                        }
                        bigButton
                    }
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 8)
                }

                if model.phase == .recording {
                    Section("Live") { LiveMotionView(live: model.live, reset: model.resetReps) }

                    Section("Mark a set (optional)") {
                        TextField("Exercise, e.g. curls 25 lb", text: $markerText)
                        Button("Mark set start now") {
                            model.addMarker(markerText.isEmpty ? "set" : markerText)
                        }
                    }
                }

                Section("Band") {
                    HStack {
                        Text("Name contains")
                        TextField("last digits, e.g. 1234", text: $model.bandFilter)
                            .multilineTextAlignment(.trailing)
                            .textInputAutocapitalization(.never)
                            .disabled(model.phase != .idle)
                    }
                    if let name = model.bandName {
                        LabeledContent("Using", value: name)
                    }
                }

                Section("Recordings") {
                    if model.recordings.isEmpty {
                        Text("None yet").foregroundStyle(.secondary)
                    }
                    ForEach(model.recordings, id: \.self) { url in
                        HStack {
                            VStack(alignment: .leading) {
                                Text(url.deletingPathExtension().lastPathComponent).font(.footnote)
                                Text(size(url)).font(.caption).foregroundStyle(.secondary)
                            }
                            Spacer()
                            ShareLink(items: [url] + model.companionFiles(for: url)) {
                                Image(systemName: "square.and.arrow.up")
                            }
                        }
                    }
                    .onDelete { idx in idx.map { model.recordings[$0] }.forEach(model.delete) }
                }
            }
            .navigationTitle("Whoop Gym")
        }
    }

    private var bigButton: some View {
        Button {
            Task { model.phase == .recording ? await model.stop() : await model.start() }
        } label: {
            Text(label)
                .font(.title2.bold())
                .frame(maxWidth: .infinity, minHeight: 64)
        }
        .buttonStyle(.borderedProminent)
        .tint(model.phase == .recording ? .red : .green)
        .disabled(model.phase == .connecting || model.phase == .stopping)
    }

    private var label: String {
        switch model.phase {
        case .idle: "Start workout"
        case .connecting: "Connecting…"
        case .recording: "Stop workout"
        case .stopping: "Saving…"
        }
    }

    private func stat(_ value: String, _ name: String) -> some View {
        VStack {
            Text(value).font(.title3.monospacedDigit().bold())
            Text(name).font(.caption).foregroundStyle(.secondary)
        }
    }

    private func elapsed(from: Date, to: Date) -> String {
        let s = max(0, Int(to.timeIntervalSince(from)))
        return String(format: "%d:%02d:%02d", s / 3600, s / 60 % 60, s % 60)
    }

    private func size(_ url: URL) -> String {
        let bytes = (try? url.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0
        return ByteCountFormatter.string(fromByteCount: Int64(bytes), countStyle: .file)
    }
}

/// Scrolling chart of wrist rotation with a live rep count for the current set.
struct LiveMotionView: View {
    let live: LiveMotion.Snapshot
    let reset: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .firstTextBaseline) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("\(live.reps)")
                        .font(.system(size: 64, weight: .bold, design: .rounded).monospacedDigit())
                        .contentTransition(.numericText())
                        .animation(.snappy, value: live.reps)
                    Text(live.moving ? "reps this set" : "resting")
                        .font(.caption).foregroundStyle(.secondary)
                }
                Spacer()
                Button("Reset", action: reset).buttonStyle(.bordered)
            }

            Chart {
                ForEach(live.points) { p in
                    LineMark(x: .value("Time", p.t), y: .value("Rotation", p.value))
                        .interpolationMethod(.catmullRom)
                        .foregroundStyle(.blue)
                }
                ForEach(live.repTimes, id: \.self) { t in
                    RuleMark(x: .value("Rep", t))
                        .foregroundStyle(.green.opacity(0.6))
                        .lineStyle(StrokeStyle(lineWidth: 2))
                }
            }
            .chartXScale(domain: (live.now - 10)...max(live.now, 0.1))
            .chartYScale(domain: -4...4)
            .chartXAxis(.hidden)
            .chartYAxis {
                AxisMarks(values: [-2, 0, 2]) { _ in AxisGridLine(); AxisValueLabel() }
            }
            .frame(height: 160)

            Text("Wrist rotation, last 10 s. Green lines mark counted reps.")
                .font(.caption2).foregroundStyle(.secondary)

            if !live.lastSets.isEmpty {
                Text("Previous sets: " + live.lastSets.map(String.init).joined(separator: ", ") + " reps")
                    .font(.footnote).foregroundStyle(.secondary)
            }
        }
        .padding(.vertical, 4)
    }
}
