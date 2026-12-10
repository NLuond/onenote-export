# OneNote-Export

**[English](#english) · [Deutsch](#deutsch)**

<p align="center"><img src="docs/app.png" width="560" alt="OneNote-Export"></p>

---

## English

Convert a **OneNote section file (`.one`)** into a clean, complete folder you can open in any browser and read with AI tools. Nothing is uploaded anywhere: everything runs locally on your computer.

### ⬇️ Download

| System | Installer |
|---|---|
| **Windows 10/11** | **[OneNote-Export-Setup.exe](https://github.com/NLuond/onenote-export/releases/latest/download/OneNote-Export-Setup.exe)** |
| **macOS** (Apple Silicon) | **[OneNote-Export-macOS.dmg](https://github.com/NLuond/onenote-export/releases/latest/download/OneNote-Export-macOS.dmg)** |
| **Linux** (x86-64) | **[OneNote-Export-Linux.tar.gz](https://github.com/NLuond/onenote-export/releases/latest/download/OneNote-Export-Linux.tar.gz)** |

No Python and no admin rights needed.

- **Windows:** run the setup and click **Install**. If SmartScreen warns (the installer is not code-signed), click *More info → Run anyway*.
- **macOS:** open the `.dmg` and drag *OneNote-Export* into *Applications*. macOS blocks unsigned apps on first launch: go to *System Settings → Privacy & Security* and click *Open Anyway*.
- **Linux:** run `tar xzf OneNote-Export-Linux.tar.gz && ./OneNote-Export/install.sh`, then start *OneNote-Export* from the app menu (or run `onenote-export`).

Start the app, choose a `.one` file and a destination folder, then click **Export**.

> **Where do I get a `.one` file?** In OneNote for Windows: *File → Export → Section → OneNote Section (\*.one)*. Local backups also work, e.g. `%LOCALAPPDATA%\Microsoft\OneNote\16.0\Backup`.

### What you get

```
MySection_export/
├── index.html      ← open this: all pages (layout view + reading view)
├── pages/          each page as its own HTML file
├── images/         all images (printouts re-rendered sharply), no duplicates
├── handwriting/    handwriting (ink) per page as vector SVG
├── attachments/    embedded files and the original PDFs of printouts
├── for_claude/     reading version for Claude / AI tools (optional, see below)
└── data.json       structured raw data
```

Folder names follow your system language (German: `seiten`, `bilder`, `handschrift`, `anhänge`).

- **Layout view** shows each page like in OneNote, with printouts, typed text and **handwriting overlaid**. **Reading view** shows text and images in reading order.
- **Printouts are re-rendered sharply** (~240 dpi) from the original PDF embedded in the `.one` file. OneNote itself only stores them at 96 dpi.
- Extracted: page titles, hierarchy (subpages), dates, typed text with formatting, **math equations (converted to LaTeX)**, tables, lists, links (including links between pages), images, printouts, embedded files, videos, **handwriting**, and OneNote's OCR text of images.

### `for_claude/`: why it exists

Images and HTML are expensive for AI models. If you want to ask Claude (or another LLM) about your notes, this folder is the efficient way:

- One **compact text file per page** (formulas as LaTeX, tables, OCR of printouts): about **4× fewer tokens** than the HTML.
- **Handwriting as small cropped images**, each with the printout underneath, linked at the right spot in the text. The AI only opens the crops it needs instead of whole pages.
- `00_OVERVIEW.md` explains to the AI how to read the folder.

If you don't use AI tools, untick *Create reading version for Claude* in the app.

### How it works

The `.one` format (MS-ONESTORE) is parsed directly, with a parser written from scratch in Python. The exporter does not need OneNote or an internet connection. Handwriting strokes are decoded and drawn as vectors. Printouts are re-rendered from their embedded PDFs with PDFium.

Tested on 249 real OneNote sections: no crashes, no duplicates, every paragraph verified against the source (`tests/verify_export.py`).

### Limitations

- **Password-protected sections** are encrypted. Remove the password in OneNote first.
- Images whose data was never downloaded into the `.one` file (cloud placeholders) are shown as placeholders with their OCR text.
- The layout view is very close to OneNote, but browsers wrap text slightly differently, so handwriting next to *typed* text can shift a little. On printouts and images it sits exactly.
- Formulas are typeset with MathJax (loaded from the internet). Offline you see the LaTeX source.
- Very large printouts (e.g. whole books) are re-rendered within a 60 s time limit. The rest keeps OneNote quality.

### Run from source

```bash
python onenote_export.py                                    # opens the window
python onenote_export.py "Section.one" [output-folder]      # command line (--no-claude to skip for_claude/)
```

Requires Python 3.10+. The standard library is enough; with `pip install pillow pypdfium2` you also get sharp printouts and handwriting crops on macOS and Linux. To build the installers, run `pip install -r build/requirements.txt`, then `python build/build.py`. GitHub Actions builds all three installers on every `v*` tag.

The interface language follows your system (German or English). Override it with `ONENOTE_EXPORT_LANG=en|de`.

---

## Deutsch

Wandelt eine **OneNote-Abschnittsdatei (`.one`)** in einen sauberen, vollständigen Ordner um, den du in jedem Browser öffnen und mit KI-Tools lesen kannst. Es wird nichts hochgeladen, alles läuft lokal auf deinem Computer.

### ⬇️ Download

| System | Installer |
|---|---|
| **Windows 10/11** | **[OneNote-Export-Setup.exe](https://github.com/NLuond/onenote-export/releases/latest/download/OneNote-Export-Setup.exe)** |
| **macOS** (Apple Silicon) | **[OneNote-Export-macOS.dmg](https://github.com/NLuond/onenote-export/releases/latest/download/OneNote-Export-macOS.dmg)** |
| **Linux** (x86-64) | **[OneNote-Export-Linux.tar.gz](https://github.com/NLuond/onenote-export/releases/latest/download/OneNote-Export-Linux.tar.gz)** |

Ohne Python und ohne Administratorrechte.

- **Windows:** Setup ausführen und auf **Installieren** klicken. Falls SmartScreen warnt (der Installer ist nicht signiert): *Weitere Informationen → Trotzdem ausführen*.
- **macOS:** `.dmg` öffnen und *OneNote-Export* in *Programme* ziehen. Beim ersten Start blockiert macOS nicht signierte Apps: *Systemeinstellungen → Datenschutz & Sicherheit → Trotzdem öffnen*.
- **Linux:** `tar xzf OneNote-Export-Linux.tar.gz && ./OneNote-Export/install.sh` ausführen, danach *OneNote-Export* im App-Menü starten (oder `onenote-export` im Terminal).

App starten, `.one`-Datei und Zielordner wählen, dann auf **Exportieren** klicken.

> **Woher bekomme ich eine `.one`-Datei?** In OneNote für Windows: *Datei → Exportieren → Abschnitt → OneNote-Abschnitt (\*.one)*. Lokale Sicherungen funktionieren auch, z. B. `%LOCALAPPDATA%\Microsoft\OneNote\16.0\Backup`.

### Was du bekommst

```
MeinAbschnitt_export/
├── index.html      ← das öffnen: alle Seiten (Layout- und Leseansicht)
├── seiten/         jede Seite als eigene HTML-Datei
├── bilder/         alle Bilder (Ausdrucke scharf neu gerendert), ohne Duplikate
├── handschrift/    Handschrift je Seite als Vektor-SVG
├── anhänge/        eingebettete Dateien und die Original-PDFs der Ausdrucke
├── for_claude/     Leseversion für Claude / KI-Tools (optional, siehe unten)
└── daten.json      strukturierte Rohdaten
```

Die Ordnernamen richten sich nach deiner Systemsprache (Englisch: `pages`, `images`, `handwriting`, `attachments`).

- Die **Layout-Ansicht** zeigt jede Seite wie in OneNote: Ausdrucke, Text und **Handschrift liegen übereinander**. Die **Leseansicht** zeigt Text und Bilder in Lesereihenfolge.
- **Ausdrucke werden scharf neu gerendert** (~240 dpi) aus dem Original-PDF, das in der `.one`-Datei steckt. OneNote selbst speichert sie nur mit 96 dpi.
- Ausgelesen werden: Seitentitel, Hierarchie (Unterseiten), Datum, Text mit Formatierung, **Formeln (umgewandelt in LaTeX)**, Tabellen, Listen, Links (auch zwischen Seiten), Bilder, Ausdrucke, eingebettete Dateien, Videos, **Handschrift** und OneNotes OCR-Text von Bildern.

### `for_claude/`: wozu?

Bilder und HTML sind für KI-Modelle teuer. Wenn du Claude (oder eine andere KI) zu deinen Notizen befragen willst, ist dieser Ordner der sparsame Weg:

- Eine **kompakte Textdatei pro Seite** (Formeln als LaTeX, Tabellen, OCR der Ausdrucke): etwa **4× weniger Tokens** als das HTML.
- **Handschrift als kleine Bild-Ausschnitte**, jeweils mit dem Ausdruck darunter und an der passenden Stelle im Text verlinkt. Die KI öffnet nur die Ausschnitte, die sie braucht, statt ganzer Seiten.
- `00_UEBERSICHT.md` erklärt der KI, wie sie den Ordner liest.

Wenn du keine KI-Tools nutzt, entferne in der App das Häkchen bei *Leseversion für Claude erstellen*.

### Wie es funktioniert

Das `.one`-Format (MS-ONESTORE) wird direkt gelesen, mit einem eigenen Parser in Python. Der Export braucht weder OneNote noch Internet. Handschrift-Striche werden dekodiert und als Vektoren gezeichnet. Ausdrucke werden mit PDFium aus den eingebetteten PDFs neu gerendert.

Getestet mit 249 echten OneNote-Abschnitten: keine Abstürze, keine Duplikate, jeder Absatz gegen die Quelldaten geprüft (`tests/verify_export.py`).

### Einschränkungen

- **Kennwortgeschützte Abschnitte** sind verschlüsselt. Entferne zuerst in OneNote den Kennwortschutz.
- Bilder, deren Daten nie in die `.one`-Datei heruntergeladen wurden (Cloud-Platzhalter), erscheinen als Platzhalter mit OCR-Text.
- Die Layout-Ansicht kommt sehr nahe an OneNote heran. Weil Browser Text etwas anders umbrechen, kann Handschrift neben *getipptem* Text leicht verrutschen. Auf Ausdrucken und Bildern sitzt sie genau.
- Formeln werden mit MathJax gesetzt (aus dem Internet geladen). Offline siehst du den LaTeX-Quelltext.
- Sehr große Ausdrucke (z. B. ganze Bücher) werden innerhalb eines Zeitlimits von 60 s neu gerendert. Der Rest behält die OneNote-Qualität.

### Aus dem Quellcode starten

```bash
python onenote_export.py                                    # öffnet das Fenster
python onenote_export.py "Abschnitt.one" [Exportordner]     # Kommandozeile (--no-claude ohne for_claude/)
```

Benötigt Python 3.10+. Die Standardbibliothek reicht. Mit `pip install pillow pypdfium2` bekommst du auch unter macOS und Linux scharfe Ausdrucke und Handschrift-Ausschnitte. Für die Installer: `pip install -r build/requirements.txt`, dann `python build/build.py`. GitHub Actions baut bei jedem `v*`-Tag alle drei Installer.

Die Sprache der Oberfläche richtet sich nach deinem System (Deutsch oder Englisch). Mit `ONENOTE_EXPORT_LANG=de|en` legst du sie selbst fest.

---

License: [MIT](LICENSE) · Not affiliated with Microsoft. OneNote is a trademark of Microsoft Corporation.
