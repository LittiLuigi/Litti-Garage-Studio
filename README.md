# Litti Garage Studio

**Apri su Windows i progetti GarageBand per Mac supportati ed estrai le tracce separate, mantenendo la sincronizzazione.**

**[Scarica Litti Garage Studio 1.5.0 per Windows x64 (MSI, 64,5 MiB)](https://github.com/LittiLuigi/Litti-Garage-Studio/releases/download/v1.5.0/Litti-Garage-Studio-1.5.0-x64.msi)** · [Licenze e sorgenti dei componenti](LICENZE.md) · [SHA-256](https://github.com/LittiLuigi/Litti-Garage-Studio/releases/download/v1.5.0/SHA256SUMS.txt)

L'installer include Python e FFmpeg. Per installare e usare l'editor non serve scaricare altro.

Hai ancora la cartella `.band` di un brano registrato sul Mac e vuoi continuare a lavorarci sul PC? Litti Garage Studio ricostruisce la posizione delle regioni sulla timeline, legge le registrazioni audio e recupera le note MIDI modificabili. Puoi ascoltare una traccia alla volta, intervenire sul mix oppure esportare le singole parti per usarle in un altro editor.

*Open supported GarageBand for Mac projects on Windows, export time-aligned audio tracks and recover editable MIDI notes.*

[Avvio su Windows](#avvio-su-windows) · [Compatibilità](#compatibilità-con-garageband) · [Manuale](MANUALE.md) · [CLI, Python e MCP](AI-CONTROL.md)

## Estrarre le tracce da un progetto .band

1. Copia sul PC **l'intero pacchetto** `.band`, comprese le cartelle `Alternatives` e `Media`. Se lo hai trasferito come ZIP, estrailo prima. Conserva l'originale.
2. Scegli **Apri .band** e seleziona la cartella del progetto. Controlla l'allineamento sul righello e usa **S** per ascoltare una traccia da sola.
3. In **Esporta** scegli **Tutte le tracce in file separati**. Per continuare a mixare in un altro programma scegli WAV a 24 bit. Per mantenere modificabili le note delle parti strumentali esporta anche in MID.
4. Importa tutti i WAV nella nuova sessione a partire dal tempo zero. Se una chitarra entra dopo otto secondi, il suo file contiene anche gli otto secondi di silenzio iniziale.

![Esportazione di tutte le tracce in WAV a 24 bit e 44.100 Hz](esporta.png)

L'estrazione usa le tracce già presenti nel progetto. Per provare a separare voce e strumenti da una singola registrazione già mixata è disponibile l'integrazione opzionale con Demucs, descritta nel [manuale](MANUALE.md).

## Compatibilità con GarageBand

| Funzione | Stato nella versione 1.5.0 |
| --- | --- |
| Apertura su Windows | Progetti binari con `Alternatives/000/ProjectData`, audio mono o stereo a 44,1 kHz, tempo costante e metro 4/4 |
| Recupero delle tracce | Posizione delle regioni, audio, tagli e note MIDI nei progetti supportati |
| Esportazione | Mix o tracce separate in WAV, AIFF, FLAC e MP3. Parti strumentali in MIDI |
| Strumenti ed effetti Apple | I suoni MIDI usano il banco General MIDI di Windows. Timbri, effetti e automazioni di GarageBand possono cambiare o mancare |
| Salvataggio in .band | Sperimentale. Crea una copia e ne verifica la struttura rileggendola su Windows. La riapertura su Mac resta da verificare |
| Formati esclusi | Vecchi progetti XML, cambi di tempo e altre varianti fuori dai parametri indicati |

Le prove hanno riguardato due progetti reali, uno con quattro tracce audio e uno con nove tracce audio e MIDI. Altri progetti possono usare strutture differenti. Per trasferire il suono del mix conserva i WAV, insieme ai MIDI per le note. I progetti di prova e le registrazioni personali restano esclusi dal repository.

## Avvio su Windows

### Installazione da MSI

1. Scarica [l'installer per Windows x64](https://github.com/LittiLuigi/Litti-Garage-Studio/releases/download/v1.5.0/Litti-Garage-Studio-1.5.0-x64.msi) e aprilo con un doppio clic.
2. Scegli la cartella di destinazione e se creare l'icona sul desktop. Premi **Installa**.
3. Apri **Litti Garage Studio** dal menu Start. L'editor, la riga di comando e il server MCP usano il runtime Python incluso. Solo la separazione facoltativa con Demucs richiede un ambiente esterno.

Il pacchetto è privo di firma digitale. Windows può indicare un autore sconosciuto. Puoi controllare l'impronta SHA-256 con [queste istruzioni](LICENZE.md). L'MSI include FFmpeg 9.0.2 sotto LGPL 2.1 o successiva e Qt 6.12.1 sotto LGPL 3. [Scarica i sorgenti dei componenti](https://github.com/LittiLuigi/Litti-Garage-Studio/releases/download/v1.5.0/LGS-1.5.0-ThirdParty-Sources.zip).

### Avvio dai sorgenti per sviluppatori

Per eseguire direttamente i sorgenti serve **Python 3.12 a 64 bit** con il launcher `py` oppure il comando `python` associato a quella versione.

1. Scarica il progetto da **Code → Download ZIP** ed estrailo in una cartella scrivibile.
2. Apri **Avvia.cmd**. Al primo avvio lo script crea un ambiente Python locale in `.venv`, scarica le dipendenze da PyPI e compila il motore audio C con Zig. Servono Internet e alcuni minuti.
3. Per riaprire l'editor usa lo stesso file. Per preparare l'ambiente senza aprire l'interfaccia, esegui `.\Avvia.cmd --verifica` da PowerShell.

Per compilare gli eseguibili e creare l'installer MSI sul tuo PC, segui [Sviluppo e verifica](MANUALE.md#sviluppo-e-verifica). Le librerie esterne mantengono le rispettive licenze.

## Montaggio, registrazione e automazione

- Taglia e sposta le regioni, modifica le note MIDI, applica dissolvenze oppure annulla le modifiche.
- Trascina sul righello per ripetere un passaggio. Premi **Ctrl+E** per regolare equalizzatore, dinamica, eco e riverbero mentre ascolti la singola traccia o il mix.
- Premi **R** per scegliere microfono, scheda audio o ingresso MIDI. La registrazione può andare su una traccia nuova o su quella selezionata.
- Usa il terminale, l'API Python o il server MCP per lavorare sulle copie salvate, anche da Codex o Claude.

Dopo l'installazione puoi estrarre le tracce anche da PowerShell, nella cartella del programma. Sostituisci i percorsi di esempio e scegli una cartella di destinazione nuova.

```powershell
.\litti-garage-cli.exe "D:\Musica\Brano.band" --stems "D:\Musica\Tracce" --format wav --bits 24
```

Per segnalare un problema di compatibilità indica versione di GarageBand, frequenza di campionamento, numero e tipo delle tracce e messaggio di errore. Ometti registrazioni private, progetti personali e percorsi con dati sensibili.

Progetto indipendente di Luigi Litti, distribuito con [licenza MIT](LICENSE). GarageBand è un marchio di Apple Inc. Il progetto non è affiliato ad Apple.
