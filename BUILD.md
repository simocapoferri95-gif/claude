# Come rigenerare l'`.exe` (e ridurre i falsi positivi SentinelOne)

## 1. Prerequisiti (una volta sola)

Serve Python su Windows (3.9+ consigliato) con Tkinter incluso (lo e' di default
nell'installer ufficiale da python.org) e PyInstaller:

```bat
python -m pip install --upgrade pip
python -m pip install --upgrade pyinstaller
```

## 2. Generare l'eseguibile

Dalla cartella che contiene `mainframe_claude_gui.py` e `mainframe_claude_gui.spec`:

```bat
pyinstaller mainframe_claude_gui.spec
```

L'eseguibile finito sara' in:

```
dist\MainframeClaudeBridge\MainframeClaudeBridge.exe
```

> NOTA: con questo `.spec` la build e' **onedir** (una cartella con l'exe + le
> librerie). Per distribuirla, copia/zippa l'intera cartella
> `dist\MainframeClaudeBridge\`, non solo l'exe.

### Vuoi comunque un singolo file `.exe`?

```bat
pyinstaller --onefile --noconsole --name MainframeClaudeBridge mainframe_claude_gui.py
```

Sconsigliato: un onefile si estrae in `%TEMP%` a ogni avvio, ed e' proprio uno
dei comportamenti che fa scattare i falsi positivi degli EDR.

## 3. Perche' SentinelOne segnala l'exe e come risolverlo DAVVERO

Il rilevamento **non e' un bug del codice**: gli eseguibili PyInstaller non
firmati assomigliano, a livello statico ed euristico, a tanti malware reali, e
gli EDR li mettono in quarantena per prudenza. Le soluzioni legittime, in ordine
di efficacia:

1. **Firma digitale (code signing)** — la soluzione vera.
   Con un certificato Authenticode (OV o EV) dell'azienda:
   ```bat
   signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 ^
     /a dist\MainframeClaudeBridge\MainframeClaudeBridge.exe
   ```
   Un EV cert costruisce reputazione quasi subito; un OV richiede un po' di
   diffusione prima che la reputazione "salga".

2. **Whitelist / esclusione gestita dall'IT.**
   Chiedi al reparto Sicurezza/IT di aggiungere l'**hash SHA-256** dell'exe (o
   il certificato di firma) alle esclusioni della console SentinelOne. E' la via
   ufficiale in un contesto aziendale. Per calcolare l'hash:
   ```bat
   certutil -hashfile dist\MainframeClaudeBridge\MainframeClaudeBridge.exe SHA256
   ```

3. **Build "pulita"** (gia' impostata nel `.spec`):
   - `onedir` invece di `onefile`
   - **niente UPX**
   - PyInstaller aggiornato all'ultima versione (bootloader recente)

4. **Modifica gia' applicata nel codice**: l'app non apre piu' una **porta TCP in
   ascolto** per il controllo "istanza singola" (ora usa un *named mutex* su
   Windows). Una GUI che si mette in LISTEN su un socket e' un classico trigger
   comportamentale degli EDR: rimuoverlo abbassa la probabilita' di rilevamento.

> Quello che NON si deve fare e' offuscare/camuffare l'exe per "sfuggire"
> all'antivirus: sono tecniche da malware, contro le policy aziendali, e
> comunque inefficaci nel tempo. La strada corretta e' firmare + whitelistare.

## 4. (Opzionale) Metadati di versione

Se vuoi che l'exe mostri nome azienda/versione nelle proprieta' del file (aiuta
anche la reputazione), crea un `version_info.txt` con PyInstaller
(`pyi-grab_version`) accanto allo script: il `.spec` lo usa automaticamente se
presente.
