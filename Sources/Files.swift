import Foundation
import SwiftUI
import UniformTypeIdentifiers

final class Files {
    static let shared = Files()
    private let key = "folderBookmark"

    func root() -> URL? {
        guard let d = UserDefaults.standard.data(forKey: key) else { return nil }
        var stale = false
        return try? URL(resolvingBookmarkData: d, options: [.withoutUI], relativeTo: nil, bookmarkDataIsStale: &stale)
    }

    func save(_ u: URL) {
        let ok = u.startAccessingSecurityScopedResource()
        defer { if ok { u.stopAccessingSecurityScopedResource() } }
        if let b = try? u.bookmarkData(options: .minimalBookmark, includingResourceValuesForKeys: nil, relativeTo: nil) {
            UserDefaults.standard.set(b, forKey: key)
        }
    }
}

struct FolderPicker: UIViewControllerRepresentable {
    @Binding var showing: Bool
    func makeUIViewController(context: Context) -> UIDocumentPickerViewController {
        let p = UIDocumentPickerViewController(forOpeningContentTypes: [UTType.folder], asCopy: false)
        p.allowsMultipleSelection = false
        p.delegate = context.coordinator
        return p
    }
    func updateUIViewController(_ v: UIDocumentPickerViewController, context: Context) {}
    func makeCoordinator() -> Coord { Coord(showing: $showing) }

    final class Coord: NSObject, UIDocumentPickerDelegate {
        let showing: Binding<Bool>
        init(showing: Binding<Bool>) { self.showing = showing }
        func documentPicker(_ c: UIDocumentPickerViewController, didPickDocumentsAt urls: [URL]) {
            if let u = urls.first { Files.shared.save(u) }
            showing.wrappedValue = false
        }
        func documentPickerWasCancelled(_ c: UIDocumentPickerViewController) {
            showing.wrappedValue = false
        }
    }
}
