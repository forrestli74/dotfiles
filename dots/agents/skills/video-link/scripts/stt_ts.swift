// Apple SpeechTranscriber with per-phrase times. usage: stt_ts <audio> <out.tsv> <locale e.g. zh_CN>
// out.tsv lines: start_sec<TAB>end_sec<TAB>text
import Speech
import AVFoundation
@main struct M { static func main() async {
  let a = CommandLine.arguments
  guard a.count >= 4 else { print("usage: stt_ts in out.tsv locale"); exit(2) }
  do {
    let t = SpeechTranscriber(locale: Locale(identifier: a[3]), transcriptionOptions: [], reportingOptions: [], attributeOptions: [.audioTimeRange])
    let analyzer = SpeechAnalyzer(modules: [t])
    let file = try AVAudioFile(forReading: URL(fileURLWithPath: a[1]))
    let collector = Task { () -> String in
      var out = ""
      for try await r in t.results where r.isFinal {
        var s = Double.infinity, e = 0.0
        for run in r.text.runs { if let tr = run.audioTimeRange { s = min(s, tr.start.seconds); e = max(e, tr.end.seconds) } }
        if s == .infinity { s = r.range.start.seconds; e = r.range.end.seconds }
        out += String(format: "%.2f\t%.2f\t", s, e) + String(r.text.characters).replacingOccurrences(of: "\n", with: " ") + "\n"
      }
      return out
    }
    if let last = try await analyzer.analyzeSequence(from: file) { try await analyzer.finalizeAndFinish(through: last) }
    else { await analyzer.cancelAndFinishNow() }
    try (try await collector.value).write(toFile: a[2], atomically: true, encoding: .utf8)
  } catch { print("error:", error); exit(1) }
}}
