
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
