// speech <in> : prints "start end" (seconds) for each stretch where someone is talking.
// Uses Apple's built-in sound classifier (SoundAnalysis), so wind, traffic and music aren't taken for speech.
import AVFoundation
import SoundAnalysis
let a = CommandLine.arguments
func die(_ s: String) -> Never { FileHandle.standardError.write((s + "\n").data(using: .utf8)!); exit(1) }
guard a.count == 2 else { die("usage: speech <in>") }
final class Obs: NSObject, SNResultsObserving {
  var hits: [(Double, Double)] = []
  func request(_ r: SNRequest, didProduce result: SNResult) {
    guard let c = result as? SNClassificationResult else { return }
    let speech = ["speech", "conversation", "narration_monologue", "whispering", "laughter"]
      .compactMap { c.classification(forIdentifier: $0)?.confidence }.max() ?? 0
    if speech >= 0.5 {
      hits.append((c.timeRange.start.seconds, (c.timeRange.start + c.timeRange.duration).seconds))
    }
  }
  func request(_ r: SNRequest, didFailWithError e: Error) { die(e.localizedDescription) }
}
let url = URL(fileURLWithPath: a[1])
let asset = AVURLAsset(url: url)
let sem = DispatchSemaphore(value: 0)
var hasAudio = false
Task { hasAudio = !((try? await asset.loadTracks(withMediaType: .audio)) ?? []).isEmpty; sem.signal() }
sem.wait()
if !hasAudio { exit(0) }
do {
  let req = try SNClassifySoundRequest(classifierIdentifier: .version1)
  req.windowDuration = CMTime(seconds: 1.0, preferredTimescale: 48000)
  req.overlapFactor = 0.5
  let an = try SNAudioFileAnalyzer(url: url)
  let o = Obs()
  try an.add(req, withObserver: o)
  an.analyze()
  for (s, e) in o.hits { print(String(format: "%.3f %.3f", s, e)) }
} catch { die("\(error.localizedDescription)") }
