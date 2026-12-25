# Litti Garage Studio 1.5.0 per Windows x64

## Download e verifica

Per installare il programma scarica **[Litti-Garage-Studio-1.5.0-x64.msi](https://github.com/LittiLuigi/Litti-Garage-Studio/releases/download/v1.5.0/Litti-Garage-Studio-1.5.0-x64.msi)**. Python è incluso. Gli altri allegati sono destinati a chi vuole verificare il download, consultare le licenze o ricompilare i componenti.

L'MSI è privo di firma digitale. Da PowerShell nella cartella del download esegui

```powershell
Get-FileHash .\Litti-Garage-Studio-1.5.0-x64.msi -Algorithm SHA256
```

Il valore atteso è `11b8ebf17c910aada59d5216e9096221041a98e1b15a8f0e942f0e6de55352ec`. Confrontalo anche con [SHA256SUMS.txt](https://github.com/LittiLuigi/Litti-Garage-Studio/releases/download/v1.5.0/SHA256SUMS.txt). Se il valore differisce, evita di eseguire il file. L'impronta serve a controllare l'integrità del download.

## Componenti e sorgenti

Il [codice di Litti Garage Studio](https://github.com/LittiLuigi/Litti-Garage-Studio/tree/v1.5.0) è pubblicato sotto [licenza MIT](LICENSE). Ogni dipendenza mantiene la sua licenza.

- [Licenze e istruzioni di sostituzione](https://github.com/LittiLuigi/Litti-Garage-Studio/releases/download/v1.5.0/Licenze-1.5.0.txt) si trovano anche nella cartella `_internal\Licenze` insieme ai testi integrali.
- [Sorgenti dei componenti, licenze e script di compilazione](https://github.com/LittiLuigi/Litti-Garage-Studio/releases/download/v1.5.0/LGS-1.5.0-ThirdParty-Sources.zip) comprende `BUILD.txt`, le versioni delle dipendenze, le patch e le istruzioni per ricostruire il pacchetto.

| Componente | Distribuzione nell'MSI |
| --- | --- |
| [Qt, PySide6 e Shiboken6](https://www.qt.io/development/open-source-lgpl-obligations) 6.12.1 | Librerie dinamiche sotto LGPL 3. È possibile sostituirle con versioni compatibili e fare debug delle modifiche. |
| [FFmpeg](https://ffmpeg.org/legal.html) 9.0.2 | Processo separato, LGPL 2.1 o successiva, compilato senza rete e con [LAME](https://lame.sourceforge.io/) 3.100 per gli MP3. |
| [libsndfile](https://libsndfile.github.io/libsndfile/) 1.2.2 | DLL sotto LGPL 2.1 o successiva con codec e avvisi riportati in `Audio.txt`. |
| PortAudio | Versione x64 standard, senza ASIO. Se hai configurato la variabile `SD_ENABLE_ASIO`, avvia l'editor in un processo in cui sia assente. |
| Python 3.12.10 e pacchetti | Runtime integrato, licenze in `Python.txt` e `Python-packages.txt`. Il bootloader di PyInstaller prevede un'eccezione per la distribuzione. |

Il software usa il banco General MIDI di Windows. Le registrazioni di prova, gli strumenti Apple e i modelli opzionali Demucs sono esclusi dal pacchetto.
