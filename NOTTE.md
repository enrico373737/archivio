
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
