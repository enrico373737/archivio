import Foundation
import CallKit

// Chiamata "silenziosa" uscente: iOS tratta l'app come un'app di chiamata e non la
// sospende in background. E' l'unica categoria (con PTT) a cui Apple permette di
// riattivare il microfono da background. Avvio in primo piano, nessuno squillo.
final class CallMgr: NSObject, CXProviderDelegate {
    static let shared = CallMgr()

    private let provider = CXProvider(configuration: CallMgr.config())
    private let controller = CXCallController()
    private var uuid = UUID()
    private(set) var active = false

    private static func config() -> CXProviderConfiguration {
        let c = CXProviderConfiguration()
        c.supportsVideo = false
        c.maximumCallGroups = 1
        c.maximumCallsPerCallGroup = 1
        c.supportedHandleTypes = [.generic]
        return c
    }

    func start() {
        guard !active else { return }
        active = true
        uuid = UUID()
        provider.setDelegate(self, queue: .main)
        let handle = CXHandle(type: .generic, value: "Archivio")
        let action = CXStartCallAction(call: uuid, handle: handle)
        controller.request(CXTransaction(action: action)) { _ in }
        provider.reportOutgoingCall(with: uuid, connectedAt: nil)
    }

    func stop() {
        guard active else { return }
        active = false
        let action = CXEndCallAction(call: uuid)
        controller.request(CXTransaction(action: action)) { _ in }
    }

    func providerDidReset(_ provider: CXProvider) {
        active = false
    }

    func provider(_ provider: CXProvider, perform action: CXStartCallAction) {
        action.fulfill()
    }

    func provider(_ provider: CXProvider, perform action: CXEndCallAction) {
        active = false
        action.fulfill()
    }

    func provider(_ provider: CXProvider, perform action: CXSetMutedCallAction) {
        action.fulfill()
    }
}
