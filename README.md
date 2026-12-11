# Archivio (iOS)

App "Archivio": backup apparente (foto, contatti, posizione, note vocali) con console web.

## Compilazione
La compilazione avviene su GitHub Actions (macOS): vedi `.github/workflows/build.yml`.

Segreti richiesti nel repository:
- `TEAM_ID` — Team ID Apple Developer
- `ASC_KEY_ID`, `ASC_ISSUER_ID`, `ASC_KEY_P8` (base64) — chiave API App Store Connect

Senza segreti la build produce una IPA non firmata (solo per verificare che compili).

## Server / console
`server.py` sulla macchina Linux, esposto da un tunnel Cloudflare.
URL attuale incorporato in `Sources/Core.swift` (`BRIDGE`). Se il tunnel cambia, va aggiornato e ricompilato.
Console: `<BRIDGE>/?k=<PANEL_KEY>`.
