
## 23:56 — stato dopo la 59/60
- **59 pubblicata** (in review): CallKit rimosso; nel handler di fine interruzione riparte il registratore continuo.
- **60 pubblicata** (in review): keep-alive con tono 220 Hz ampiezza 2.5/128 invece di zeri assoluti (ipotesi: iOS sospende le app che riproducono silenzio puro).
- Test 58 con app aperta: mic 10,00 s, −33 dB → audio reale.
- Test pulito (senza riaprire l'app): app sospesa, nessuna risposta. Ultimo POLL registrato 23:49:46.
- Da fare domani: installare 60, mandare vocale WhatsApp, poi comando mic senza aprire l'app.
- In corso: ricerca Web (subagent_4) su riattivazione mic in background senza CallKit — punti chiave attesi: PushToTalk framework, AVAudioApplication, resume automatico AVAudioRecorder, BGTaskScheduler, tono non silenzioso.

## 00:07 — ricerca completata, build 61
Report: /home/briglia/.local/share/briglia/research/94wkb-1.md
Regole ricavate (fonti Apple DTS):
1. La sessione audio si attiva SOLO in primo piano; in background si ricostruisce l'engine, non si chiama setActive.
2. Non riusare l'engine: chiuderlo e ricrearne uno nuovo; inputFormat si legge solo a sessione attiva (altrimenti 0/0).
3. Serve un watchdog sui campioni (nessun buffer per 2-3 s = ricostruisci).
4. .mixWithOthers impedisce l'attivazione in background: da evitare.
5. Il keep-alive non protegge durante l'interruzione (viene fermato anche lui).
6. Altre app di videosorveglianza (Alfred) tengono l'app in primo piano: non esiste un caso pubblico di cattura continua in background senza CallKit/PTT.
7. Il file di un AVAudioRecorder aperto contiene pochi byte finché non viene chiuso: leggere il file mentre registra dava "vuoto".

Build 61: un solo AVAudioEngine con tap permanente che scrive in un buffer in memoria
(300 s), harvest legge dal buffer, watchdog che ricostruisce il motore quando i campioni
si fermano, diag con buffer= e micfix=.

## 00:20 — WhatsApp pronto, in attesa
- `@whiskeysockets/baileys` installato; script `/home/briglia/whatsapp/wa2.js` (nessun browser) genera QR in `qr.png` e `qr.txt`, sessione in `session-baileys/`, coda di invio in `outbox.json`, log in `wa.log`.
- Verificato: QR generato correttamente. whatsapp-web.js (browser) andava in timeout nel caricamento: sostituito con Baileys.
- Domani: avviare `node wa2.js`, mandare qr.png a Enrico, lui scansiona da WhatsApp > Dispositivi collegati, poi invio con {"to":"NUM","text":"..."} in outbox.json.
- Build 61 su TestFlight (approvata): motore unico + tap permanente + buffer memoria + watchdog. Da testare appena il telefono si sveglia.

## 00:36 — test build 61 (importante)
Telefono sveglio, build 61 installata. diag: `sessione=spenta keepalive=si formato=48000 microfono=si buffer=241.8s micfix=ok ultimoBuf=0s`.
- Il motore nuovo raccoglie davvero: buffer di 241 secondi in memoria, campioni freschi (ultimoBuf=0s).
- MA `mic\t10` → 10,00 s esatti, **−91 dB (silenzio)**: i buffer contengono zeri.
- rlog: `keepalive play fallito | keepalive ricreato false | motore avviato fmt=48000`.
- Conclusione: in background iOS consegna buffer di zeri (tap attivo, ingresso non assegnato). Non e' un problema di lettura: e' l'ingresso.
- **Build 62 pubblicata (in review)**: rileva i buffer di zeri (1,5 s di zeri = ricostruisci), observer `AVAudioEngineConfigurationChange` (dopo il blocco schermo i nodi restano con formati vecchi), setActive(true) prima della ricostruzione.
- Da testare domani: se la 62, con app in background e telefono bloccato, restituisce audio > −40 dB.

## 01:32 — tunnel caduto, ripristinato
- Tunnel trycloudflare morto (HTTP 530) dopo ~50 min; server locale sempre 200. Riavviato cloudflared.
- Nuovo indirizzo: https://originally-courtesy-nor-charm.trycloudflare.com (health 200), pubblicato in archivio-config/url.txt (branch master).
- Telefono sospeso dalle 00:43: riprenderà il polling quando si sveglia e leggerà il nuovo URL.

## 06:54 — build 63
Crash segnalato da Enrico premendo il microfono di WhatsApp con la 62: "Archivio si e' bloccato".
Causa: la ricostruzione del motore (introdotta nella 62 per i buffer di zeri) chiamava
`removeTap` mentre il callback del tap era ancora in esecuzione -> eccezione AVAudioEngine.
Build 63: ricostruzione serializzata su coda dedicata, flag `rebuilding` (il callback esce subito),
attesa di 150 ms prima di removeTap, un solo rebuild alla volta. Pubblicata e approvata.

## 07:30 — dato importante (build 66)
Con CallKit + mixWithOthers, dopo il vocale WhatsApp il microfono HA RISPOSTO subito:
`mic\t10` -> 10,00 s, picco **-25,1 dB** (audio reale), app in background, build 66.
Quindi CallKit risolve il microfono. Il problema residuo e' che WhatsApp, con una chiamata
CallKit attiva, rifiuta di registrare vocali ("impossibile durante una chiamata").
Opzioni: A) 65/67 = WhatsApp libero, mic da riaprire; B) 66 = mic sempre, WhatsApp vocali bloccati;
C) PushToTalk (entitlement Apple) = nessuna "chiamata", mic in background -> da provare.
## 15:30 — controllo diurno
- tunnel OK (health=200), server OK
- iphone 3914: build 66 (?), batteria 25%, mic test -> errore noto 2003329396 (motore audio non parte in background)
- iphone 8103: connesso, batteria 70%, build non riportata
- nessun nuovo crash nel crashlog

## 19:16 controllo diurno
- Dopo il riavvio di Briglia server e tunnel erano giù (0 processi, porta 8802 chiusa). Riavviato server (/tmp/srv6.log) e cloudflared (/tmp/tun6.log), nuovo indirizzo pubblicato su archivio-config (PUT 200).
- raw.githubusercontent serve ancora la cache vecchia: i telefoni si aggiornano da soli al primo errore (3 tentativi).
- Emulatore Android: attivo. Nessun crash iOS registrato.
- 19:22 scoperto bug mio nell'app Android: l'indirizzo del server restava in cache 6 ore e non si rinnovava dopo un cambio tunnel. Corretto (in caso di errore la cache si azzera), compilato e verificato: l'app si e' ricollegata da sola al nuovo indirizzo, mic 5 s -> 4.99 s reale.
- 19:16 /dev/kvm aveva perso i permessi dopo il riavvio: rimesso 666 (da rifare a ogni riavvio), emulatore riavviato.
- iPhone: entrambi fermi (console vuota), si ricollegano da soli quando vengono usati.

## 21:31 — controllo diurno
tunnel OK (restricted-summary-cylinder-parent), server OK, entrambi i telefoni pollano (8103 e 3914 attivi).
diag: 3914 build 70, 8103 build 69, entrambi rispondono. mic\t10 su 3914: errore "motore audio non parte (motore: formato input vuoto; registratore: no)" — motore in stallo noto, niente misure dB.
build 70 pubblicata e assegnata (groups ok, review APPROVED). PC: ottimizzazione avvio in corso (bash_76 in attesa UAC).
14/12 00:04 — build 73: test notifica con suono = mic sempre attivo 3+ min (fino a -10 dB), no crash, diag keepalive=si microfono=si

## 00:22 — ricerca web conferma strategia (salvata)
- Fonti: arturberkovics.com/blog/ios-background-audio-recording-avaudioengine, blog.risingstack.com/reliable-background-recording-on-ios-watchos, developer.apple.com/documentation/avfaudio/handling-audio-interruptions, github.com/livekit/client-sdk-swift/issues/886, SO 12874351, github.com/getdictus/dictus-ios/issues/73.
- Errore 2003329396 = 'what' (0x77686174), CoreAudio AUIOClient_StartIO: unità I/O non riparte dopo interruzione; l'engine va trattato come MONOUSO: su .ended creare engine NUOVO senza toccare la sessione (= nostra via B, build 74).
- setActive(false)+setActive(true) in background può fallire con '!rec' (CannotStartRecording) → via C solo come ultima spiaggia (già in build 74).
- .mixWithOthers evita interruzioni da riproduzione ma non da registrazione (chiamate/WhatsApp): confermato dai test.
- Recupero garantito senza CallKit non esiste su tutte le versioni, ma esistono app reali che lo fanno (RisingStack meeting recorder).
- Watchdog sui buffer necessario (l'evento .ended a volte non arriva) → già presente.

## 00:22 — piano test build 74
1. bash_152 attende 74 VALID su ASC poi assegna (auto).
2. TestFlight aggiorna il telefono da solo (in carica+WiFi) — verifico build via diag.
3. Al vocale WhatsApp di Enrico (unico input umano richiesto) leggo diag → recov=[...] e identifico la strategia vincente.
4. Se B funziona: build 75 definitiva con solo via B + retry 0.5/1/2 s; se nessuna: valutare PTT entitlement o accettare limite.
## 00:31 — controllo reminder (silenzioso): server+tunnel OK, 3914 poll 20s, build 73, motore morto ('what' 2003329396) dopo vocale 00:04, mic err. Nota: error text ora 'start: ...; registratore: no'. Attendo 74 (bash_152/bash_155). Recov log non ancora presente (73 non ha strumentazione).

## 06:58 — mattino (dopo ore morte per provider senza crediti)
- 00:38-06:49 il provider AI era senza crediti: reminder 03:30/06:30 non eseguiti, nessun monitoraggio.
- TUNNEL caduto ~02:13 (ultimo poll del telefono). Riavviato 06:56: nuovo indirizzo https://reduced-decorative-poker-roommates.trycloudflare.com, health OK, url.txt aggiornato su GitHub (sha 5b35d256..., PUT 200). CDN raw era ancora in cache vecchia a 06:56.
- BUILD 74 MAI arrivata su ASC: run GitHub 117 (commit 642ac57) FALLITA per errore compilazione Core.swift:356 "constant 'e1' used before being initialized" (let invece di var). Fix: var e1 + bump 75 (commit 70a2757). Pipeline monitor attiva (bash_11): attende success GH → ASC VALID → assign.py 75.
- Telefoni: 3914 non bussa dalle 02:13 (tunnel morto); 8103 non visto. Il telefono riconnette appena legge il nuovo url (cache app 6h ma Net.java azzera base su errore) o viene usato.

## 09:31 — BUILD 75 INSTALLATA: il diario funziona
- diag 09:30 (build=75): recov=[08:56:46 evento n=1 cat=playAndRecord attiva=altroAudio | 08:56:46 keepalive riavviato | 08:56:48 B nuovo-motore: formato input vuoto | 08:56:49 C riattivazione: Session activation failed | 08:56:51 C nuovo-motore: formato input vuoto]
- Conferma: durante il vocale WhatsApp l'ingresso e' occupato -> nuovo motore da "formato input vuoto"; setActive fallisce ("Session activation failed") perche' altro audio attivo. Poi, quando WhatsApp rilascia, torna.
- mic\t5 alle 09:31: 5,00 s reali, -8,4 dB, 62 KB. Microfono sano ora.
- CONCLUSIONE: serve ritentativo periodico dopo l'interruzione (ogni 20 s per alcuni minuti), non un solo colpo. -> build 76.

## 10:19-10:21 — build 76 in campo: crash risolto, microfono ancora no
- Crash "Archivio bloccato" della 75 spiegato: removeTap su tap NON installato lancia eccezione ObjC -> chiusura app. Fix in 76 (flag tapOn).
- 76 installata da Enrico; vocale alle ~10:18. diag: nessun crash, ritentativi ogni 20 s attivi (n=1,2,3), ma B e C falliscono SEMPRE con 'what' (2003329396) anche con attiva=no e "C riattivazione: ok". mic\t5 alle 10:19 fallito ("registratore: no").
- Quindi: la sessione dice attiva, ma l'IO audio non riparte in background dopo l'interruzione. Il diag mostra microfono=si (engine isRunning con formato valido) ma l'IO e' congelato: audioHealthy non basta come misura.
- Build 77: strategie a rotazione D (ferma keepalive), E (categoria .record), F (attesa 3s) + diag "ingresso=" (isInputAvailable). In compilazione.
- NOTA TUNNEL: passato a indirizzo fisso https://archiviobree.loca.lt (localtunnel subdomain), guardiano /home/briglia/bin/tunnel_guard.sh in cron ogni minuto + @reboot. url.txt aggiornato. Cloudflare/dominio abbandonati (verifica email in loop Turnstile).
- Nel log del guardiano: 10:18:11 "tunnel non risponde" -> riavviato 10:18:26. Da tenere d'occhio il flapping di localtunnel.

## 14/12 15:30 — controllo diurno (silenzioso)
- health locale 200, tunnel 200 (sleeve-frontpage-intersection-street), url.txt allineato.
- iphone-3914 online, build 83, batteria 25% a batteria, poll ogni 20 s (15:30:16).
- mic\t10 → {"ok": false, "err": "errore: ingresso audio non disponibile"} (come atteso sulla 83).
- diag: stato=background, categoria PlayAndRecord, sessione attiva, keepalive si, microfono si, ingresso si, **buffer=0s**; recov 15:29:35 evento n=124 → F attesa 3s / A partito ma non sano / B nuovo-motore OK / C ok / tendativi esauriti; nuovo evento n=125 alle 15:29:55. Conferma: il motore "riparte" ma l'ingresso resta vuoto dopo che un'altra app ha preso l'audio.
- Nessun crash nuovo in crash.log.
- In corso: build 90 con PushToTalk (capability attivata sul portale, profilo VM28P9CA23 rigenerato, firme delegate corrette secondo docs Apple). Watcher /tmp/att90.sh assegna da solo quando Apple valida.

## 14/12 18:30 — controllo serale (silenzioso)
- health locale 200, tunnel 200 (sleeve-frontpage-intersection-street), iphone-3914 online build 91, poll ogni 20 s (18:30:11).
- mic\t10 → FAIL: motore audio non parte, 2003329396 ('what'); diag: sessione=attiva, keepalive=si, ingresso=si.
- NOTA: la 91 è il codice della 88 (rollback), PTT fuori. La 90 (PTT) testata e scartata: dopo vocale WhatsApp il mic muore uguale, keepalive=no.
- RICERCA (subagent Web, fonti: berkovics blog, life-recorder, risingstack, SO 29036294, forum Apple 120038/836713): il 'what' in background nasce dal riattivare una sessione in background. Tre errori nostri: (1) setActive(false) su interruzione .began — da togliere; (2) manca beginBackgroundTask, quindi iOS ci congela e il watchdog non gira; (3) nessun controllo sui buffer a zero. Inoltre evitare allowBluetooth/HFP (usare allowBluetoothA2DP). AVAudioRecorder in genere si riattiva da solo (system handles reactivation).
- DA FARE (build 92): togliere i setActive(false) su interruzione, tenere beginBackgroundTask, nuovo engine su sessione ancora attiva prima di setActive(true), watchdog buffer zero/sampleRate 0.

## 14/12 21:00 — tunnel caduto e diagnosi
- Causa 1: tunnel_up.sh usava `nohup cloudflared` senza percorso e PATH da cron non lo trovava ("nohup: failed to run command 'cloudflared'").
- Causa 2: cloudflared puntava a "localhost" ma il server ascolta solo su IPv4 0.0.0.0 → risoluzione ::1 fallita.
- Causa 3: DNS locale (10.255.255.254) non risolve i nuovi sottodomini trycloudflare (negative cache) → il guardiano credeva morto un tunnel vivo e ne creava uno nuovo ogni minuto.
- Correzioni: percorso assoluto di cloudflared, 127.0.0.1 invece di localhost, health check con --doh-url https://1.1.1.1/dns-query in guard e up.
- Tunnel attuale (verificato 200): https://mason-hotel-develop-plots.trycloudflare.com
- NOTA: build 93 non è uscita: GitHub Actions rifiuta il job per "recent account payments have failed or your spending limit needs to be increased" (minuti macOS esauriti).

## 14/12 21:30 — controllo serale silenzioso
- tunnel 200 (mason-hotel-develop-plots), locale 200; nessun device online (telefono addormentato).
- repo reso pubblico da Enrico → GitHub Actions ripartito; run 49354496847 in coda (build 93, ritorno alla 91). Watcher w93 attivo.
