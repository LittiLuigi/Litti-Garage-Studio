# Litti Garage Studio 1.5.0 per assistenti locali

### Scegliere l'interfaccia

Con accesso al terminale usa direttamente `litti-garage-cli.exe`. Con un client MCP locale come Claude Code, scegli nell'editor **AI → Collega Claude e altre AI**. Seleziona una cartella dedicata con copie dei progetti e materiali al primo livello. Il pulsante di copia fornisce il comando per Claude Code o la configurazione JSON per altri client. Il server è `litti-garage-mcp.exe` e riceve un unico argomento, il percorso assoluto della cartella. Per Python sono disponibili `studio.Session` e `recording.record_for` con le dipendenze descritte nel [manuale](MANUALE.md).

CLI e MCP operano sui file salvati. Se l'editor contiene modifiche ancora aperte, salva prima una nuova versione. I comandi non leggono lo stato in memoria della finestra. Per evitare sostituzioni usa nomi nuovi anche per le esportazioni. Le tracce si numerano da 1. Nella risposta JSON di ispezione, `track` è il numero della traccia, `number` quello della regione e `kind` il tipo. Rileggi gli indici dopo i tagli o le rimozioni.

## PowerShell

Esegui questi comandi dalla cartella del programma completo. Adatta i percorsi dei progetti.

```powershell
$cli = (Resolve-Path '.\litti-garage-cli.exe').Path
$brano = 'D:\Sessioni\Brano.band'
& $cli --help
& $cli --inputs
$stato = & $cli $brano | ConvertFrom-Json
$stato.tracks | Select-Object track,number,name,kind,empty,start_seconds
& $cli $brano --new-track mono Voce --save 'D:\Sessioni\Con voce.band'
& $cli $brano --track-type 2 stereo --save 'D:\Sessioni\Stereo.band'
& $cli $brano --remove-track 2 --save 'D:\Sessioni\Ridotto.band'
& $cli $brano --track 1 --export 'D:\Sessioni\Parte.wav' --bits 24
& '.\Litti Garage Studio.exe' $brano --loop 33 41
```

Per le tracce usa `mono`, `stereo`, `midi` o `drums`. I comandi sopra sono esempi indipendenti. Il cambio di tipo è possibile all'interno della stessa famiglia. `--remove` opera sulla regione, `--remove-track` sull'intera traccia. La CLI interpreta `--split` in frame a 44.100 Hz. I tempi di `--loop` e `--at` sono in secondi.

## Registrazione esplicita da terminale

Solo su richiesta di registrare, identifica l'ingresso con `--inputs`. L'indice della porta dipende dal sistema e può cambiare. Il comando seguente acquisisce subito 15 secondi dal dispositivo scelto e conserva un file separato. Sostituisci il valore di esempio di `$id` con l'identificativo verificato. `--input-channel` parte da 1. In stereo indica il primo dei due ingressi. Per MIDI omettilo per accettare tutti i canali.

```powershell
$id = 1
& $cli $brano --record mono $id 15 'D:\Prese' --input-channel 1 --at 12 --listen --save 'D:\Sessioni\Presa.band'
```

Per inserire sulla traccia esistente aggiungi `--track N` con un tipo corrispondente. Senza questa opzione si crea una nuova traccia. `--listen` riproduce il mix. Il risultato contiene `recording.file` e `recording.interruptions`. Senza `--save` rimane il file WAV o MID e il progetto originale resta invariato. MCP può montare le prese già salvate. L'avvio dei dispositivi è riservato alla GUI e alla registrazione esplicita da terminale o Python.

## Esempio MCP

Per un progetto di quattro tracce, con una registrazione già disponibile nella cartella autorizzata, invoca `lgs_edit` con questi argomenti.

```json
{
  "project": "Brano.band",
  "output": "Brano con voce.band",
  "actions": [
    {"op":"new_track","kind":"mono","name":"Voce"},
    {"op":"insert_audio","file":"Voce.wav","track":5,"seconds":12},
    {"op":"fx","track":5,"settings":{"bass":-2,"mid":1.5,"treble":2}}
  ]
}
```

Con `lgs_inspect` verifica il risultato sulla nuova copia. Per cambiare tipo usa `{"op":"track_type","track":5,"kind":"stereo"}`. Per rimuovere la traccia usa `{"op":"remove_track","track":5}`. Per aggiungere MIDI a un progetto solo audio, passa a `lgs_edit` anche `template` con il nome di un progetto misto compatibile. Le operazioni MCP vengono eseguite nell'ordine indicato. L'elenco completo degli strumenti è nel [manuale](MANUALE.md).
