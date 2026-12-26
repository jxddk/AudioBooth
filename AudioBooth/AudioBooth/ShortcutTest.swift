import API
import AppIntents
import Foundation
import Models
import PlayerIntents

enum ShortcutTest {
  private static let environment = ProcessInfo.processInfo.environment
  private static var ids: [String: [String]] = [:]
  private static var player: BookPlayerModel? { PlayerManager.shared.current as? BookPlayerModel }

  static func runIfRequested() {
    guard let phase = environment["TEST_PHASE"] else { return }
    Task {
      do {
        ids = try JSONDecoder().decode([String: [String]].self, from: Data(environment["TEST_IDS"]!.utf8))
        switch phase {
        case "main": try await main()
        case "relaunch": try await check("app just launched, another item restored", "Faked", start: 2000, expect: 2000)
        default: try await check("server unreachable, downloaded episode", "Downloaded", start: 2500, expect: 2500)
        }
        log("DONE")
      } catch {
        log("ERROR \(error)")
      }
    }
  }

  private static func main() async throws {
    let server = URL(string: environment["TEST_SERVER"]!)!
    let id = try await Audiobookshelf.shared.authentication.loginWithJWT(
      serverURL: server,
      token: environment["TEST_KEY"]!
    )
    try await Audiobookshelf.shared.switchToServer(id)
    Audiobookshelf.shared.libraries.current = try await Audiobookshelf.shared.libraries.fetch()
      .first { $0.mediaType == .podcast }

    try await check("never played, start time", "Fresh", start: 1200, expect: 1200)
    try await check("already playing, new start time", "Fresh", start: 2400.5, expect: 2400)
    try await check("already playing, no start time", "Fresh", start: nil, expect: 2400, slack: 60)
    try await check("no start time, position only on server", "Faked", start: nil, expect: 900, rewind: 90)
    try await check("start time before saved position", "Further along", start: 600, expect: 600)
    try await check("finished, start time", "Finished", start: 300, expect: 300)
    try await check("finished, no start time", "Finished too", start: nil, expect: 0)
    try await check("negative start time", "Fresh", start: -50, expect: 0)

    let before = player?.id
    try await perform(episode: "nope", podcast: ids["Fresh"]![0], start: 100)
    try await Task.sleep(for: .seconds(4))
    log("\(player?.id == before ? "PASS" : "FAIL") unknown episode: player left alone")

    try await perform("Further along", start: 5000)
    try await Task.sleep(for: .seconds(6))
    log("INFO start time past the end: playing \(player?.isPlaying ?? false) at \(player?.getCurrentTime() ?? -1)")

    await PlayerManager.shared.play(ids["Book"]![0], at: 600)
    try await verify("existing book action still works", ids["Book"]![0], expect: 600)
    try await check("switch from book to episode", "Finished", start: 1000, expect: 1000)

    await PlayerManager.shared.open(episodeID: ids["Opened"]![1], podcastID: ids["Opened"]![0])
    try await Task.sleep(for: .seconds(6))
    let opened = player?.id == ids["Opened"]![1] && player?.isPlaying == false
    log("\(opened ? "PASS" : "FAIL") opening an episode still doesn't play it")
    try await check("opened but paused, start time", "Opened", start: 1500, expect: 1500)

    try await download("Downloaded")
    try await check("downloaded, start time", "Downloaded", start: 1800, expect: 1800)

    try await perform("Timer", start: 100)
    for wait in [0, 1, 2, 3, 5] {
      try await Task.sleep(for: .seconds(wait))
      let intent = SetSleepTimerWithDurationIntent()
      intent.duration = Measurement(value: 30, unit: .minutes)
      try await run(intent)
      let kept = player?.timer.current != TimerPickerSheet.Model.Selection.none
      try await Task.sleep(for: .milliseconds(300))
      log("INFO sleep timer set after waiting \(wait) more seconds: running \(kept), player ready \(player?.isPlaying ?? false)")
    }
  }

  private static func check(
    _ name: String,
    _ title: String,
    start: Double?,
    expect: Int,
    rewind: Int = 0,
    slack: Int = 0
  ) async throws {
    let began = Date()
    try await perform(title, start: start)
    try await verify(name, ids[title]![1], expect: expect, rewind: rewind, slack: slack, began: began)
  }

  private static func perform(_ title: String, start: Double?) async throws {
    try await perform(episode: ids[title]![1], podcast: ids[title]![0], start: start)
  }

  private static func perform(episode: String, podcast: String, start: Double?) async throws {
    let intent = PlayPodcastEpisodeIntent()
    intent.episodeID = episode
    intent.podcastID = podcast
    intent.startTime = start
    try await run(intent)
  }

  private static func run(_ intent: some AppIntent) async throws {
    guard let runner = IntentRunner(intent: intent) as Any as? any RunnableIntent else {
      throw CocoaError(.featureUnsupported)
    }
    try await runner.run()
  }

  private static func verify(
    _ name: String,
    _ id: String,
    expect: Int,
    rewind: Int = 0,
    slack: Int = 0,
    began: Date = Date()
  ) async throws {
    while Date().timeIntervalSince(began) < 30 {
      if player?.id == id, player?.isPlaying == true, (player?.getCurrentTime() ?? 0) > 0 { break }
      try await Task.sleep(for: .milliseconds(200))
    }
    try await Task.sleep(for: .seconds(3))
    let one = player?.getCurrentTime() ?? -1
    let elapsed = Int(Date().timeIntervalSince(began))
    try await Task.sleep(for: .seconds(3))
    let two = player?.getCurrentTime() ?? -1
    let passed =
      player?.id == id && player?.isPlaying == true && two > one
      && one >= expect - rewind && one <= expect + elapsed + slack + 2
    log("\(passed ? "PASS" : "FAIL") \(name): wanted \(expect), at \(one) after \(elapsed)s, then \(two)")
  }

  private static func download(_ title: String) async throws {
    let podcast = try await Audiobookshelf.shared.podcasts.fetch(id: ids[title]![0])
    let episode = podcast.media.episodes!.first { $0.id == ids[title]![1] }!
    DownloadManager.shared.startDownload(episode, podcastID: podcast.id, coverURL: podcast.coverURL())
    for _ in 0..<120 {
      if (try? LocalEpisode.fetch(episodeID: episode.id))?.isDownloaded == true { return }
      try await Task.sleep(for: .milliseconds(500))
    }
    log("FAIL download didn't finish")
  }

  private static func log(_ line: String) {
    print("SHORTCUT-TEST \(line)")
    fflush(stdout)
  }
}

nonisolated private protocol RunnableIntent {
  func run() async throws
}

nonisolated private struct IntentRunner<Intent: AppIntent> {
  let intent: Intent
}

nonisolated extension IntentRunner: RunnableIntent where Intent.PerformResult.Value == Never {
  func run() async throws { try await intent.callAsFunction(donate: false) }
}
