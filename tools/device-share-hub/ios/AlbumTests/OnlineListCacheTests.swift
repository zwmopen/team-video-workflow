import XCTest
@testable import Album

final class OnlineListCacheTests: XCTestCase {
    private func cacheDirectory() throws -> URL {
        let documents = try XCTUnwrap(FileManager.default.urls(for: .documentDirectory,
                                                               in: .userDomainMask).first)
        let directory = documents.appendingPathComponent("online_cache", isDirectory: true)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        return directory
    }

    func testInvalidAuthorizationErrorIsDiscardedWithoutRemovingWorksSnapshot() throws {
        let directory = try cacheDirectory()
        let categories = directory.appendingPathComponent("last_categories.json")
        let works = directory.appendingPathComponent("last_works.json")
        let oldCategories = try? Data(contentsOf: categories)
        let oldWorks = try? Data(contentsOf: works)
        defer {
            if let oldCategories = oldCategories { try? oldCategories.write(to: categories) }
            else { try? FileManager.default.removeItem(at: categories) }
            if let oldWorks = oldWorks { try? oldWorks.write(to: works) }
            else { try? FileManager.default.removeItem(at: works) }
        }
        let errorPayload = Data(#"{"ok":false,"code":"device_approval_required"}"#.utf8)
        let worksPayload = Data(#"{"works":[{"id":"cached-work"}]}"#.utf8)
        try errorPayload.write(to: categories)
        try worksPayload.write(to: works)

        XCTAssertNil(OnlineListCache.loadCategories())
        XCTAssertFalse(FileManager.default.fileExists(atPath: categories.path))
        XCTAssertEqual(OnlineListCache.loadWorks(), worksPayload)
    }

    func testValidEmptyCategorySnapshotIsAccepted() throws {
        let directory = try cacheDirectory()
        let categories = directory.appendingPathComponent("last_categories.json")
        let oldCategories = try? Data(contentsOf: categories)
        defer {
            if let oldCategories = oldCategories { try? oldCategories.write(to: categories) }
            else { try? FileManager.default.removeItem(at: categories) }
        }
        let payload = Data(#"{"categories":[],"stages":[],"total":0}"#.utf8)

        OnlineListCache.saveCategories(payload)

        XCTAssertEqual(OnlineListCache.loadCategories(), payload)
    }
}
