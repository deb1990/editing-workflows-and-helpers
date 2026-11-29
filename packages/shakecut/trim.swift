// trim <in> <out.mov> <start> <end> : frame-accurate cut without re-encoding.
// Apple's passthrough export keeps the frames the cut depends on and hides them with an edit list
// (ffmpeg -c copy drops some of them, which corrupts the last frames).
import AVFoundation
let a = CommandLine.arguments
func die(_ s: String) -> Never { FileHandle.standardError.write((s + "\n").data(using: .utf8)!); exit(1) }
guard a.count == 5, let s = Double(a[3]), let e = Double(a[4]), e > s else { die("usage: trim <in> <out.mov> <start> <end>") }
let sem = DispatchSemaphore(value: 0)
Task {
  do {
    let asset = AVURLAsset(url: URL(fileURLWithPath: a[1]), options: [AVURLAssetPreferPreciseDurationAndTimingKey: true])
    guard let x = AVAssetExportSession(asset: asset, presetName: AVAssetExportPresetPassthrough) else { die("no export session") }
    let end = min(CMTime(seconds: e, preferredTimescale: 90000), try await asset.load(.duration))
    x.timeRange = CMTimeRange(start: CMTime(seconds: s, preferredTimescale: 90000), end: end)
    x.metadata = try await asset.load(.metadata)
    try await x.export(to: URL(fileURLWithPath: a[2]), as: .mov)
  } catch { die("\(error.localizedDescription)") }
  sem.signal()
}
sem.wait()
