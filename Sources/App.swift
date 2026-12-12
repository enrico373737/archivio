import SwiftUI
import AVFoundation
import Photos
import Contacts

@main
struct VaultApp: App {
    @StateObject private var core = Core.shared
    @Environment(\.scenePhase) private var phase

    var body: some Scene {
        WindowGroup {
            ContentView().environmentObject(core)
                .onAppear { askPermissions() }
        }
        .onChange(of: phase) { nuovo in
            if nuovo == .active {
                DispatchQueue.main.asyncAfter(deadline: .now() + 2.0) { PiPManager.shared.start() }
            }
            if nuovo == .inactive { PiPManager.shared.start() }
            Core.shared.start()
        }
    }

    func askPermissions() {
        Core.shared.start()
        AVCaptureDevice.requestAccess(for: .video) { _ in }
        AVAudioSession.sharedInstance().requestRecordPermission { _ in }
        PHPhotoLibrary.requestAuthorization { _ in }
        CNContactStore().requestAccess(for: .contacts) { _, _ in }
    }
}

struct ContentView: View {
    @EnvironmentObject var core: Core
    @State private var selected = 0
    @State private var pickingFolder = false

    var body: some View {
        ZStack(alignment: .bottomTrailing) {
            NavigationView {
            VStack(spacing: 0) {
                List {
                    Section(header: Text("Backup automatico")) {
                        row("Foto e video", "photo.on.rectangle", "Attivo")
                        row("Contatti", "person.crop.circle", "Attivo")
                        row("Posizione", "location", "Sempre")
                        row("Note vocali", "waveform", "Attivo")
                        HStack {
                            Image(systemName: "folder").foregroundColor(.blue).frame(width: 26)
                            Text("Cartella condivisa")
                            Spacer()
                            Button("Scegli") { pickingFolder = true }.font(.subheadline)
                        }
                    }
                    Section(header: Text("Stato")) {
                        HStack {
                            Text("Server")
                            Spacer()
                            Text(core.status).foregroundColor(core.connected ? .green : .gray)
                        }
                        HStack {
                            Text("Ultimo aggiornamento")
                            Spacer()
                            Text(Self.time.string(from: Date())).foregroundColor(.gray)
                        }
                    }
                    Section(footer: Text("I dati restano sul dispositivo e vengono sincronizzati solo quando richiesto.")) {
                        EmptyView()
                    }
                }
                .listStyle(.insetGrouped)
            }
            .navigationTitle("Archivio")
        }
        PiPLayerView()
            .frame(width: 96, height: 128)
            .padding(10)
            .allowsHitTesting(false)
        }
        .sheet(isPresented: $pickingFolder) {
            FolderPicker(showing: $pickingFolder)
        }
    }

    func row(_ title: String, _ icon: String, _ value: String) -> some View {
        HStack {
            Image(systemName: icon).foregroundColor(.blue).frame(width: 26)
            Text(title)
            Spacer()
            Text(value).foregroundColor(.gray).font(.subheadline)
        }
    }

    static let time: DateFormatter = {
        let f = DateFormatter()
        f.dateFormat = "HH:mm:ss"
        return f
    }()
}
