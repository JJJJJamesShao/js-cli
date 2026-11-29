import Foundation
import XCTest

/// Copy or adapt into an existing XCTest UI target after project readiness is
/// established. This base class intentionally declares no discoverable tests.
class PageJourneyHarness: XCTestCase {
    private(set) var app: XCUIApplication!
    private(set) var launchCount = 0

    /// Override only for a planned cold-start or persistence journey. The plan
    /// and verifier must agree with that journey's actual launch count.
    var maximumLaunchCount: Int { 1 }

    var journeyID: String {
        let expression = try? NSRegularExpression(pattern: "test[\\p{L}\\p{N}_]+")
        let range = NSRange(name.startIndex..<name.endIndex, in: name)
        let match = expression?.matches(in: name, range: range).last
        let method = match.flatMap { Range($0.range, in: name) }
            .map { String(name[$0]) } ?? "unresolved-test-method"
        return "\(String(describing: type(of: self)))/\(method)"
    }

    private struct ActiveCheckpoint {
        let identifier: String
        let startedAt: TimeInterval
        let initialFailureCount: Int
    }

    private var activeCheckpoint: ActiveCheckpoint?
    private var attemptedCheckpointIDs: Set<String> = []
    private var completedCheckpointIDs: [String] = []
    private var checkpointFailed = false
    private var attachedFailureDiagnostics = false

    override func setUpWithError() throws {
        try super.setUpWithError()
        continueAfterFailure = false
        launchCount = 0
        activeCheckpoint = nil
        attemptedCheckpointIDs = []
        completedCheckpointIDs = []
        checkpointFailed = false
        attachedFailureDiagnostics = false
        app = makeApplication()
    }

    /// Override when the existing UI target requires explicit app selection.
    func makeApplication() -> XCUIApplication { XCUIApplication() }

    func launch(arguments: [String] = [], environment: [String: String] = [:],
                file: StaticString = #filePath, line: UInt = #line) {
        guard maximumLaunchCount > 0, launchCount < maximumLaunchCount else {
            XCTFail("The journey exceeded its declared launch allowance; use real page actions for a local reset.",
                    file: file, line: line)
            return
        }
        launchCount += 1
        app.launchArguments = arguments
        app.launchEnvironment = environment
        app.launch()
        // The concrete journey must assert the real initial page is ready.
    }

    func checkpoint(_ identifier: String, _ body: () throws -> Void,
                    file: StaticString = #filePath, line: UInt = #line) rethrows {
        guard activeCheckpoint == nil, !identifier.isEmpty,
              attemptedCheckpointIDs.insert(identifier).inserted,
              let run = testRun else {
            XCTFail("A checkpoint requires a running test, a unique nonempty ID, and no nested checkpoint.",
                    file: file, line: line)
            return
        }
        try XCTContext.runActivity(named: identifier) { _ in
            activeCheckpoint = ActiveCheckpoint(identifier: identifier,
                                                startedAt: ProcessInfo.processInfo.systemUptime,
                                                initialFailureCount: run.failureCount)
            do {
                try body()
            } catch {
                finishCheckpoint(passed: false)
                attachFailureDiagnostics()
                throw error
            }
            let passed = (testRun?.failureCount ?? Int.max) == activeCheckpoint?.initialFailureCount
            finishCheckpoint(passed: passed)
            if !passed { attachFailureDiagnostics() }
        }
    }

    private func finishCheckpoint(passed: Bool) {
        guard let active = activeCheckpoint else { return }
        activeCheckpoint = nil
        if passed { completedCheckpointIDs.append(active.identifier) }
        else { checkpointFailed = true }
        attachJSON([
            "schema_version": 1,
            "checkpoint_id": active.identifier,
            "journey": journeyID,
            "status": passed ? "passed" : "failed",
            "launch_count": launchCount,
            "duration_seconds": max(0, ProcessInfo.processInfo.systemUptime - active.startedAt)
        ], name: "harness-checkpoint-" + active.identifier)
    }

    override func tearDownWithError() throws {
        // XCTest can abort a body on its first failure before the code after
        // body() runs. An active checkpoint at teardown was never completed.
        if activeCheckpoint != nil { finishCheckpoint(passed: false) }
        let passed = testRun?.failureCount == 0 && !checkpointFailed && launchCount > 0
        if !passed { attachFailureDiagnostics() }
        attachJSON([
            "schema_version": 1,
            "journey": journeyID,
            "status": passed ? "passed" : "failed",
            "launch_count": launchCount,
            "checkpoint_ids": completedCheckpointIDs
        ], name: "harness-journey-" + journeyID.replacingOccurrences(of: "/", with: "-"))
        if let app, app.state != .notRunning { app.terminate() }
        try super.tearDownWithError()
    }

    private func attachJSON(_ value: [String: Any], name: String) {
        guard let data = try? JSONSerialization.data(withJSONObject: value, options: [.sortedKeys]) else {
            XCTFail("Harness evidence could not be serialized.")
            return
        }
        let attachment = XCTAttachment(data: data, uniformTypeIdentifier: "public.json")
        attachment.name = name
        attachment.lifetime = .keepAlways
        add(attachment)
    }

    private func attachFailureDiagnostics() {
        guard !attachedFailureDiagnostics else { return }
        attachedFailureDiagnostics = true
        let screen = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        screen.name = "harness-failure-screen"
        screen.lifetime = .keepAlways
        add(screen)
        let details: String
        if let app, app.state != .notRunning { details = app.debugDescription }
        else { details = "Application is not running; no accessibility tree is available." }
        let hierarchy = XCTAttachment(string: details)
        hierarchy.name = "harness-failure-accessibility"
        hierarchy.lifetime = .keepAlways
        add(hierarchy)
    }
}
