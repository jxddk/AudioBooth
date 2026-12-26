import AppIntents
import Foundation

public struct PlayPodcastEpisodeIntent: AudioPlaybackIntent {
  public static let title: LocalizedStringResource = "Play podcast episode"
  public static let description = IntentDescription("Plays a specific podcast episode, optionally from a start time.")
  public static let openAppWhenRun = false

  @Dependency
  private var playerManager: PlayerManagerProtocol

  @Parameter(title: "Episode ID")
  public var episodeID: String

  @Parameter(title: "Podcast ID")
  public var podcastID: String

  @Parameter(title: "Start Time", description: "Seconds from the beginning")
  public var startTime: Double?

  public static var parameterSummary: some ParameterSummary {
    Summary("Play episode \(\.$episodeID) of podcast \(\.$podcastID) from \(\.$startTime) seconds")
  }

  public init() {}

  public func perform() async throws -> some IntentResult {
    await playerManager.play(episodeID: episodeID, podcastID: podcastID, at: startTime)
    return .result()
  }
}
