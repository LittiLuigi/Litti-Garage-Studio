# Litti Garage Studio

Editor multitraccia per Windows x64, versione 1.5.0. [Guida ai comandi per Codex, Claude e altri client](AI-CONTROL.md).

### Tracce e registrazione

1. **+ Traccia** o **Ctrl+Maiusc+N** crea una traccia audio mono o stereo, uno strumento MIDI o una batteria MIDI. Per il MIDI scegli durata in battute e, per lo strumento, programma General MIDI da 0 a 127. Puoi poi inserire note con **Note MIDI → Aggiungi nota**.
2. Nel menu **Traccia → Tipo e strumento** puoi passare da mono a stereo o viceversa e cambiare strumento o batteria sulle tracce MIDI. Il passaggio a mono fa la media dei due canali, quello a stereo duplica il canale singolo. Per ripristinare il contenuto stereo originale usa **Ctrl+Z**. Audio e MIDI restano due famiglie distinte.
3. Posiziona il cursore. **Registra** o **R** apre il pannello anche senza un progetto. Scegli tipo, periferica, canale e cartella. Per registrare sulla traccia selezionata scegli lo stesso tipo e indicane il nome in **Destinazione**. Altrimenti scegli **Nuova traccia**. Una traccia audio vuota accetta anche un singolo file tramite **Importa**.
4. Attiva **Ascolta il mix** per suonare sulla base e usa le cuffie. L'ascolto segue il mix esistente fino alla fine, senza ripetere il loop. Non c'è ritorno dal vivo del microfono o dello strumento MIDI. Premi **Avvia registrazione**. Controlla il livello e premi **Ferma e inserisci**. Anche la chiusura del pannello durante la registrazione termina la presa e prova a inserirla.
5. La prima presa riempie la traccia vuota. Quelle successive sulla stessa traccia aggiungono regioni, anche sovrapposte. Le parti sovrapposte suonano insieme. Per confrontare esecuzioni alternative scegli tracce separate e usa Solo. Puoi annullare l'inserimento con **Ctrl+Z**. **Traccia → Elimina traccia intera** o **Ctrl+Canc** rimuove tutte le regioni della traccia, previa conferma. Il pulsante **Elimina** agisce sulla singola regione.

Le registrazioni sono file distinti nella cartella indicata nel pannello, inizialmente **Musica / Litti Garage Studio / Registrazioni**. Restano sul disco anche se annulli l'inserimento. Gli originali audio sono WAV float a 44,1 kHz o alla frequenza accettata dalla periferica. Il progetto li usa a 44,1 kHz. La compensazione iniziale usa gli orari dei driver. Con schede o driver diversi, controlla il sincronismo e regola **Inizio** se necessario. La durata massima per presa è un'ora, entro le due ore del progetto.

Per una tastiera o un controller MIDI, seleziona la porta e il canale oppure **Tutti i canali**. La presa riunisce le note in una parte con un solo strumento. Conserva intensità, tempi e durata, includendo il pedale di sostegno nella durata. Gli altri controller e il pitch bend non vengono registrati. Il file originale è un MID. Se un dispositivo appena collegato non compare, riapri il pannello e, se necessario, riavvia l'applicazione.

Per salvare una sessione nuova in .band scegli un tuo modello compatibile quando richiesto. Per una traccia audio vuota viene scritto un campione di silenzio come segnaposto. Litti Garage Studio lo nasconde alla riapertura. La resa in GarageBand su Mac resta da verificare.

### Destinazione e icona sul desktop

1. Chiudi il programma e i client collegati. Apri il file MSI per installare l'editor per il tuo account Windows.
2. Puoi mantenere `%LOCALAPPDATA%\Programs\Litti Garage Studio`, scrivere un percorso completo o scegliere **Sfoglia**. Scegli un'unità e una cartella in cui puoi scrivere. Con **Nuova cartella** puoi crearne una dedicata al programma. Premi **Usa cartella** e controlla il percorso prima di proseguire.
3. Se desideri l'icona, seleziona **Crea un collegamento sul desktop**. Alla prima installazione la casella è vuota. Il collegamento nel menu Start viene creato in entrambi i casi.
4. Premi **Installa**. Gli aggiornamenti da questa versione in poi ripropongono le ultime scelte. Se cambi percorso, aggiorna anche il percorso dell'eseguibile nei client MCP configurati manualmente.

Se riapri la stessa versione già installata, puoi scegliere **Rimuovi** e avviare nuovamente il pacchetto per cambiare le opzioni. Puoi anche disinstallare dalle app di Windows. Salva i progetti in una cartella separata. Il pacchetto è privo di firma digitale.

Per l'installazione da terminale, `INSTALLDIR` indica la destinazione completa. `DESKTOPICON=1` richiede il collegamento e `DESKTOPICON=0` lo esclude.

```powershell
msiexec.exe /i ".\Litti-Garage-Studio-1.5.0-x64.msi" INSTALLDIR="D:\Audio\Litti Garage Studio" DESKTOPICON=1 /qn /norestart
```

Per la versione portatile avvia `Litti Garage Studio.exe` e conserva accanto le due utilità da terminale e la cartella `_internal`. La cartella facoltativa `Sessioni` contiene progetti personali e resta esclusa dai sorgenti e dall'installer.

### Ripetere un passaggio durante le regolazioni

1. Trascina sul righello numerato sopra le tracce. La fascia gialla indica il loop attivo. Se il lettore era fermo, premi **Spazio**. Per regolare gli estremi trascina le maniglie gialle. Per allinearli ai sedicesimi attiva **Griglia 1/16** prima di trascinare. In alto a sinistra trovi la durata, in basso i tempi di inizio e fine.
2. Seleziona la traccia dal suo nome, premi **Ctrl+E** e alterna **Solo traccia**, **Mix** e **Bypass**. La barra del pannello scorre dentro il loop. **Inizio loop** riporta al primo campione. Anche **Home** e **Stop** nella finestra principale tornano lì.
3. Premi **L** o **Loop** per proseguire oltre la selezione. La fascia diventa grigia. Premi di nuovo per ripartire dall’inizio del passaggio. Anche un clic sul righello fuori dall’intervallo sospende il loop. **Maiusc+L** cancella la selezione. Se manca un intervallo, **L** ripete la regione selezionata. **Audio → Ripeti la regione selezionata** sostituisce un intervallo esistente.

Il loop riguarda solo l’ascolto. La selezione si azzera cambiando progetto. Le regolazioni confermate si applicano all’intera traccia. Il salvataggio e le esportazioni mantengono il montaggio originale senza aggiungere ripetizioni. Eco e riverbero proseguono tra i giri. Non viene inserita una dissolvenza automatica, quindi due estremi con ampiezze molto diverse possono produrre uno scatto. In tal caso ingrandisci la timeline e sposta una maniglia.

Un assistente può aprire il progetto con il passaggio già selezionato, senza avviare l’audio. I due tempi sono in secondi, con punto decimale e fine esclusa.

```powershell
& '.\Litti Garage Studio.exe' '.\Brano.band' --loop 33 41
```

### Ascolto continuo, riverbero ed eco

1. Seleziona una regione, avvia il brano e premi **Ctrl+E**. La riproduzione continua. Puoi usare Play o Pausa nel pannello, spostarti sulla barra del tempo o tornare all’inizio della regione con **Regione**.
2. Usa **Solo traccia** per regolare il suono della riga selezionata e **Mix** per ascoltarlo con il resto del progetto. Il mix rispetta i pulsanti M e S. Solo traccia ignora questi due pulsanti, ma conserva eventuali silenzi delle singole regioni. Il pulsante **Bypass** esclude temporaneamente gli effetti della sola traccia selezionata. Cambia modalità senza perdere la posizione. Lo spettro grigio rappresenta l'ingresso e il verde l'elaborazione anche durante il bypass.
3. Nella scheda **Riverbero ed eco** scegli un ambiente o regola le quantità separatamente. Stanza piccola, Sala da concerto e Cattedrale offrono tre durate e colori. Eco breve, Eco a nastro ed Eco lungo combinano ritardo e ripetizioni. I pulsanti 1/4, 1/8 e 1/16 calcolano i millisecondi in base ai BPM del progetto. Se il valore supera il massimo di un secondo il pulsante resta disattivato. Per azzerare questi effetti scegli Senza ambiente.
4. **Ripristina valori** recupera i parametri presenti all'apertura. **Applica** registra le modifiche in un solo passo annullabile. **Annulla** le scarta. In entrambi i casi il lettore continua e torna al mix del progetto.

Il motore elabora blocchi da 512 campioni per canale a 44,1 kHz. La latenza percepita dipende anche dal driver e dal dispositivo di uscita. Le code proseguono negli spazi vuoti. Le esportazioni audio e le tracce separate includono il tempo di decadimento dopo l'ultima regione. Il video resta vincolato alla durata delle immagini. Quando si avvia la riproduzione da un punto intermedio o si salta a una posizione, la memoria dei filtri riparte da quel punto. I progetti della versione precedente mantengono le impostazioni. Il timbro, soprattutto della riduzione del rumore e della dinamica, può cambiare con il nuovo motore.

### Effetti di traccia, separazione e audio per video

Con **EQ ed effetti** regoli tutte le sezioni della stessa traccia. Puoi cominciare dai profili Voce parlata, Dialogo con rumore, Voce calda, Chitarra acustica e Musica sotto la voce. Neutro azzera i controlli della prima scheda. Il pallino sul pulsante indica che sulla traccia sono memorizzate regolazioni.

- Regola bassi, medi e alti tra −15 e +15 dB. Imposta le frequenze e la selettività Q dei medi. Un valore Q maggiore restringe l'intervallo interessato.
- Il passa-alto attenua il rombo a bassa frequenza. Riduzione rumore e riduzione sibilanti vanno dosate ascoltando il risultato. Il gate attenua le pause. Il compressore riduce la dinamica oltre la soglia e il guadagno di uscita compensa il livello. Il limite picchi è disattivato a 0 dB. Gli effetti ricevono la somma delle regioni dopo volume e dissolvenze di regione, prima del volume e del pan della traccia. Controlla i picchi anche sul mix finale.
- **Audio → Analizza traccia** oppure **Analizza mix** misura volume integrato LUFS, picco reale dBTP, picco campionato, RMS e campioni oltre 0 dBFS. Su materiale troppo breve o silenzioso alcune letture possono mancare. **Normalizza** agisce sul volume della traccia, entro −60 e +12 dB. In modalità LUFS il guadagno stimato viene limitato per lasciare 1 dB di margine sul picco reale misurato. Ricontrolla il valore finale con Analizza.

**Separazione locale.** Seleziona una regione audio di almeno un secondo e scegli **Audio → Separa la regione in quattro tracce**. Il programma usa il materiale grezzo entro i bordi della regione. Aggiunge voce, batteria, basso e altri strumenti allineati e silenzia la regione originale. Puoi annullare tutto con Ctrl+Z. Le parti sono stime e possono contenere residui. Disattiva Solo sulle altre tracce prima di ascoltare. Nel progetto Windows si conserva il silenzio della regione originale. Verificalo separatamente su Mac per evitare di sovrapporre due volte il brano.

La separazione richiede [Demucs](https://github.com/facebookresearch/demucs) 4.0.1 e il modello HTDemucs già installati localmente. Sono componenti opzionali esterni all'MSI. Sul PC di sviluppo il programma individua automaticamente il Python di Voice Studio e la cartella Demucs. Su altre macchine indica in `LGS_DEMUCS_PYTHON` il percorso assoluto di un Python con PyTorch, torchaudio, NumPy e SciPy compatibili e in `LGS_DEMUCS_HOME` la cartella con `lib/demucs` e `models/hub/checkpoints/955717e8-8726e21a.th`. Il programma controlla l'impronta del modello e lavora in locale. Le prove sono state eseguite con PyTorch 2.7.1 e CUDA. Per brani lunghi considera l'uso di memoria e il limite di 30 minuti di elaborazione.

**Video.** Apri Nuovo e importa un MP4, MOV, M4V, MKV, WebM o AVI. Viene letta la prima traccia audio. Per mantenere il sincronismo lasciala al tempo zero. Dopo il montaggio scegli **File → Esporta video con il mix**, indica di nuovo il video originale e scegli una nuova destinazione MP4, MOV o MKV. Il programma copia il primo flusso video e lo abbina al mix stereo AAC a 48 kHz e 256 kb/s. Il mix viene adattato alla durata video con taglio o silenzio. Altre lingue, sottotitoli e capitoli restano nel file di origine. Se il codec video non è compatibile con il contenitore scelto, prova MKV. L'editor mostra la forma d'onda senza anteprima video.

### Strumenti di montaggio e cronologia

- **Forbici** o Ctrl+T attiva il taglio diretto. La linea indica il punto di divisione, anche con la griglia. Fai clic sulla regione e premi Esc per tornare al puntatore. La doppia freccia indica un bordo rifilabile. Al centro la mano aperta si chiude mentre trascini.
- Il tasto destro sulla regione apre le azioni locali. Il menu **Modifica → Cronologia** permette di annullare o ripristinare più operazioni fino a quella scelta inclusa. Ctrl+Z annulla. Ctrl+Y o Ctrl+Maiusc+Z ripristina. La cronologia conserva fino a 80 azioni della sessione corrente. Si svuota con Nuovo, con l'apertura di un altro progetto e quando chiudi l'app.
- Nel menu **Windows** puoi aprire la cartella del progetto, copiarne il percorso e raggiungere le impostazioni audio del sistema.

## Collegare Claude e altre AI

1. Prepara una cartella dedicata con copie di progetti affidabili e gli eventuali file da importare. I file e le cartelle .band vanno al primo livello. Il server lavora sulle versioni salvate. Salva prima di passare il lavoro all'AI e apri il risultato come nuovo progetto nell'editor.
2. Scegli **AI → Collega Claude e altre AI…** e seleziona la cartella. Per Claude Code usa **Copia comando Claude Code** ed eseguilo in PowerShell dalla cartella del lavoro. Il comando usa l'ambito locale. Riapri Claude Code in quella cartella e controlla con `/mcp`. Per rimuovere la voce usa `claude mcp remove litti-garage -s local` con lo stesso eseguibile.
3. Per Claude Desktop usa **Copia JSON MCP**. Nelle impostazioni per sviluppatori apri la configurazione e aggiungi la sola voce `litti-garage` a `mcpServers` se la sezione esiste già. Mantieni intatte le altre connessioni e riavvia il client. Gli altri client MCP locali possono usare gli stessi campi `command` e `args` nel formato previsto dal client.
4. Prova a chiedere «Elenca i progetti, leggi le tracce del primo e indicami le regioni audio e MIDI senza cambiare niente». Poi indica il nome della copia da creare e i tagli desiderati.

Il server usa MCP su standard input/output e viene avviato dal client. Non richiede una porta di rete. Il client può condividere con il proprio servizio i dati che legge, inclusi nomi di file, titoli e note MIDI. Il collegamento richiede un client con accesso locale e permessi adeguati. I client con accesso al terminale possono usare anche CLI e Python.

| Strumento | Funzione |
| --- | --- |
| `lgs_list` | Elenco paginato di progetti e materiali |
| `lgs_inspect` | Tracce, regioni, tempo e posizioni |
| `lgs_notes` | Note MIDI della regione indicata |
| `lgs_effects` | Parametri audio disponibili, valori iniziali, intervalli, profili e ambienti (`spaces`) |
| `lgs_analyze` | Misure di una traccia o del mix, anche da un file audio o video |
| `lgs_separate` | Quattro WAV float in una cartella nuova, con posizione di inizio nel risultato |
| `lgs_edit` | Montaggio, importazione, note, effetti, normalizzazione e separazione in una nuova copia .band |
| `lgs_export` | Mix, traccia o video in un nuovo file, anche con effetti in memoria |

Con MCP l'azione `{"op":"fx","track":2,"settings":{"bass":-2,"mid":1.5,"treble":3}}` modifica solo tre parametri. Per ripartire da zero aggiungi `"reset":true`. Per separare nella timeline usa `{"op":"separate","region":1}`. Per normalizzare usa `{"op":"normalize","track":2,"unit":"lufs","target":-16}`. Per i video indica in `lgs_export` sia la sorgente del mix in `project` sia il file con le immagini in `video`. Possono essere lo stesso file. I client collegati a vecchie versioni portatili vanno puntati al nuovo eseguibile MCP.

Il parametro `seconds` dei tagli MCP è assoluto. Con MCP anche inizio, durata, ritaglio e dissolvenze sono in secondi. La CLI e Python usano invece i frame. Per gli indici parti da 1 e dopo ogni taglio conta anche la nuova sezione. Il server rifiuta destinazioni esistenti. La CLI e l'editor possono sostituire esportazioni audio.

Riferimenti per la configurazione [Claude Code](https://code.claude.com/docs/en/mcp), [Claude Desktop](https://modelcontextprotocol.io/docs/develop/connect-local-servers) e [trasporto MCP](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports).

## Montaggio

1. Usa **Apri .band** e seleziona la cartella intera, oppure trascinala nella finestra. Per leggere le vecchie sessioni `.litti` usa Ctrl+L con il disco sorgente collegato.
2. Con **Nuovo** e **Importa** (Ctrl+I) puoi partire da file audio o MIDI. Ogni file audio entra su una traccia al cursore. I MIDI tipo 0 e 1 si separano per traccia, canale e programma. Il tempo dei nuovi progetti è 120 BPM.
3. Fai clic dentro una regione audio o MIDI nel punto da tagliare e premi **Dividi** (Ctrl+D). Le due parti restano sulla stessa riga. Ripeti per isolare un passaggio. Per rifinire la posizione usa lo zoom e il righello.
4. Trascina il centro per spostare una parte o i bordi per accorciarla. **Griglia 1/16** aggancia gli spostamenti ai sedicesimi. In basso puoi impostare inizio, taglio dalla sorgente e durata in secondi. **Duplica** (Ctrl+R) inserisce una copia subito dopo la regione. **Elimina** lascia libero lo spazio. I tagli non modificano le registrazioni.
5. **Regione dB**, **Silenzia regione** e le dissolvenze agiscono sulla sola sezione selezionata. Nome, volume traccia, pan, M e S valgono per tutta la riga. Riduci la dissolvenza se attraversa il punto di taglio.
6. **Note MIDI** permette di correggere inizio, durata, altezza e intensità delle note esistenti o eliminarle. Un quarto equivale a 960 tick. Una nota a cavallo di un taglio può essere riattaccata dopo la riapertura.
7. Spazio avvia o sospende, Home torna all'inizio. Ctrl+Z annulla e Ctrl+Y ripristina. **Salva** (Ctrl+S) crea sempre una nuova cartella `.band`. Usa un nome libero, fuori dalle cartelle di progetto. Conserva gli originali.

## Importazione ed esportazione

Importa WAV, MP3, AIFF, FLAC, M4A, AAC, OGG, Opus, CAF e WMA secondo i codec disponibili, oltre a MID e MIDI. L'audio viene elaborato a 44,1 kHz. I materiali importati vengono inclusi come PCM a 24 bit nel nuovo pacchetto. Limiti di un'ora per regione e due ore per sessione, con caricamento dei campioni in RAM.

In **Esporta** scegli il mix, una traccia o tutte le tracce in file separati. Per le tracce separate usa una nuova cartella. I file audio hanno origine e durata comuni, silenzi compresi. Il mix rispetta M e S. Le tracce isolate ignorano M e S e rispettano il silenzio della singola regione. Controlla il livello del mix prima della conversione per evitare distorsioni.

| Formato | Qualità | Frequenza |
| --- | --- | --- |
| MP3 | 96, 128, 160, 192, 256 o 320 kb/s | 44,1 o 48 kHz |
| WAV e AIFF | PCM 16 o 24 bit, float 32 bit | 44,1, 48, 88,2 o 96 kHz |
| FLAC | 16 o 24 bit | 44,1, 48, 88,2 o 96 kHz |
| MID | Tipo 1, sole note delle parti MIDI, anche silenziate | 960 tick per quarto |

## Scambio con GarageBand su Mac

**Scrittura sperimentale.** Il programma legge la variante binaria `Alternatives/000/ProjectData` con 4/4, tempo costante, audio mono o stereo a 44,1 kHz. I pacchetti XML storici sono esclusi. Le strutture sono state ricavate dai progetti di prova. Il salvataggio aggiorna il montaggio binario e controlla per rilettura posizioni, ritagli e note prima di completare la copia. Questa verifica su Windows non garantisce l'apertura su Mac.

Una regione MIDI modificata viene riscritta con le note entro i suoi limiti. Eventi nascosti oltre quei limiti e controller della sequenza possono andare persi nella nuova copia. Riaprendo un ritaglio potrai accorciarlo ulteriormente, ma per recuperare le parti escluse conserva anche la versione precedente.

Per un nuovo brano o per aggiungere MIDI a un progetto solo audio, quando richiesto scegli un tuo modello .band compatibile contenente audio e MIDI. Il programma riutilizza configurazioni e canali del modello. Più righe possono condividere lo stesso strumento. I pacchetti possono conservare risorse, anteprime e dati del progetto di origine. Trattali come privati.

Livelli, equalizzatore, pulizia, dinamica, nomi personalizzati, pan, silenzi e dissolvenze Windows si recuperano tramite `Resources/LGS.json`. GarageBand potrebbe usare il mix e gli strumenti precedenti. L'anteprima MIDI usa i campioni General MIDI disponibili su Windows. Timbri Apple, effetti, automazioni, controller e variazioni di tempo non sono riprodotti fedelmente. Per trasferire il suono elaborato esporta tracce WAV sincronizzate. Conserva anche le parti MID per poter modificare le note. Su Mac verifica una copia controllando numero di tracce, posizioni dei tagli, note, allineamento e possibilità di salvare e riaprire.

## Terminale e automazione

Esempi da PowerShell 7.3 o successivo nella cartella degli eseguibili. Sostituisci i percorsi e verifica gli indici con il primo comando. L'output è JSON. In `tracks` ogni elemento indica una regione, `number` è il suo indice da 1 e `lane` identifica la riga. I tempi sono frame a 44.100 Hz. Gli indici delle regioni cambiano dopo ciascun taglio. La CLI esegue nell'ordine importazioni, divisioni, duplicazione, eliminazione, modifiche, salvataggio, esportazioni.

```powershell
.\litti-garage-cli.exe .\Brano.band
.\litti-garage-cli.exe .\Brano.band --fx 2 '{"bass":-2,"mid":1.5,"treble":3}' --track 2 --analyze --save .\Regolato.band
.\litti-garage-cli.exe .\Brano.band --fx 2 '{"reverb":20,"decay":1.8,"damping":45,"echo":15,"delay_ms":320,"feedback":28}' --save .\Ambiente.band
.\litti-garage-cli.exe .\Brano.band --normalize 2 peak -1 --export .\Mix.wav
.\litti-garage-cli.exe .\Brano.band --separate 1 --save .\Separato.band
.\litti-garage-cli.exe --add .\Video.mp4 --fx 1 '{"highpass":80,"ratio":2.5,"limiter":-1}' --video .\Video.mp4 .\Pronto.mp4
.\litti-garage-cli.exe .\Brano.band --split 1 441000 --split 2 882000 --edit '{"number":2,"clip_gain":-3}' --save .\Tagli.band
.\litti-garage-cli.exe .\Tagli.band --export .\Mix.mp3 --bitrate 320
.\litti-garage-cli.exe .\Tagli.band --export .\Voce.wav --track 2 --rate 48000 --bits 24
.\litti-garage-cli.exe .\Tagli.band --stems .\Tracce --format mp3 --bitrate 256
.\litti-garage-cli.exe --add .\Voce.wav --add .\Parte.mid --template .\Modello.band --save .\Nuovo.band
.\litti-garage-cli.exe .\Nuovo.band --notes 2
.\litti-garage-cli.exe .\Nuovo.band --edit-notes 2 '{"1":{"velocity":80}}' --save .\Dinamica.band
```

Per Python importa `Session` dai sorgenti. Il metodo `lanes()` raggruppa le regioni per traccia. Le modifiche avvengono in memoria fino al salvataggio.

```python
from studio import Session, RATE

s = Session("Brano.band")
first = s.tracks[0]
s.set_fx(1, {"bass": -2, "mid": 1.5, "highpass": 75})
print(s.analyze(1))
s.split(1, first.start + first.length // 2)
s.edit(2, clip_gain=-3, fade_in=min(RATE // 10, s.tracks[1].length))
s.save("Versione 2.band")
s.stems("Parti", fmt="wav", bits=24, rate=44100)
```

## Sviluppo e verifica

Con Python 3.12 x64 su Windows, dalla cartella dei sorgenti, scegli una destinazione di compilazione nuova e separata dalle sessioni.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install ziglang==0.14.1
.\.venv\Scripts\python.exe -m ziglang cc -std=c11 -O3 -s -Wall -Wextra -Werror -shared live.c -o lgs_audio.dll
.\.venv\Scripts\python.exe editor.py
.\.venv\Scripts\python.exe verify.py .\Brano.band
.\.venv\Scripts\python.exe verify_audio.py .\Misto.band
.\.venv\Scripts\python.exe verify_live.py .\Misto.band --device
.\.venv\Scripts\python.exe verify_loop.py .\Audio.band .\Misto.band --device
.\.venv\Scripts\python.exe verify_recording.py .\Audio.band .\Misto.band
.\.venv\Scripts\python.exe -m PyInstaller --distpath .\build\release Studio.spec
.\.venv\Scripts\python.exe verify_ui.py .\Audio.band .\Misto.band
.\.venv\Scripts\python.exe verify_mcp.py '.\build\release\Litti Garage Studio\litti-garage-mcp.exe' .\Audio.band .\Misto.band
# Aggiungi --demucs al test MCP per controllare anche la separazione facoltativa.
.\.venv\Scripts\python.exe build_msi.py '.\build\release\Litti Garage Studio' .\build\Setup.msi
.\.venv\Scripts\python.exe verify_msi.py .\build\Setup.msi
```

Il codice sorgente richiede la compilazione di `lgs_audio.dll` prima di avviare Python o PyInstaller. La DLL è inclusa nell'app portatile e nell'MSI. Il test live con `--device` usa il dispositivo predefinito e azzera il segnale prima dell'uscita. Senza questa opzione controlla solo il rendering. Gli altri test usano copie temporanee per i tagli, la rilettura e le conversioni. I due progetti di riferimento sono esclusi dai sorgenti. Il primo ha quattro tracce audio. Il secondo ha nove tracce, con le prime due rispettivamente MIDI e audio estese oltre 96 secondi. Per costruire l'MSI si usa il modulo msilib di Python 3.12, deprecato e rimosso dalla 3.13. Tieni progetti, registrazioni, esportazioni e compilati fuori dal repository. Il pacchetto eseguibile include FFmpeg e librerie di terzi. Controlla le relative licenze prima della distribuzione.
