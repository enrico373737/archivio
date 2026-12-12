
## 23:56 — stato dopo la 59/60
- **59 pubblicata** (in review): CallKit rimosso; nel handler di fine interruzione riparte il registratore continuo.
- **60 pubblicata** (in review): keep-alive con tono 220 Hz ampiezza 2.5/128 invece di zeri assoluti (ipotesi: iOS sospende le app che riproducono silenzio puro).
- Test 58 con app aperta: mic 10,00 s, −33 dB → audio reale.
- Test pulito (senza riaprire l'app): app sospesa, nessuna risposta. Ultimo POLL registrato 23:49:46.
- Da fare domani: installare 60, mandare vocale WhatsApp, poi comando mic senza aprire l'app.
- In corso: ricerca Web (subagent_4) su riattivazione mic in background senza CallKit — punti chiave attesi: PushToTalk framework, AVAudioApplication, resume automatico AVAudioRecorder, BGTaskScheduler, tono non silenzioso.
