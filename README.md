# OneNote-Export

**[English](#english) · [Deutsch](#deutsch)**

<p align="center"><img src="docs/app.png" width="560" alt="OneNote-Export"></p>

---

## English

Convert a **OneNote section file (`.one`)** into a clean, complete folder you can open in any browser and read with AI tools. Nothing is uploaded anywhere: everything runs locally on your PC.

### ⬇️ Download

**[Download the installer (OneNote-Export-Setup.exe)](https://github.com/NLuond/onenote-export/releases/latest/download/OneNote-Export-Setup.exe)**. Windows 10/11, no Python needed and no admin rights.

Run it, click **Install**, then start **OneNote-Export** from the Start menu. Choose a `.one` file and a destination folder, then click **Export**.

### What you get

| | |
|---|---|
| `index.html` | All pages with a table of contents. **Layout view** shows each page like in OneNote, with printouts, typed text and **handwriting overlaid**. **Reading view** shows text and images in reading order. |
| `bilder/` | All images in original resolution, **without duplicates** (SHA-256). **Printouts are re-rendered sharply** (~240 dpi) from the original PDF embedded in the `.one` file. OneNote itself only stores them at 96 dpi. |
| `handschrift/` | Handwriting (ink) per page as vector SVG |
| `anhaenge/` | Embedded files and the original PDFs of printouts |
| `fuer_claude/` | A **token-efficient reading version for Claude and other LLMs**: one compact text file per page (formulas as LaTeX, tables, OCR of printouts), plus **handwriting as cropped images** with the printout underneath, linked at the right spot in the text. About 4× fewer tokens than the HTML. |
| `daten.json` | Structured raw data |

What it extracts: page titles, hierarchy (subpages), dates, typed text with formatting, **math equations (converted to LaTeX)**, tables, lists, links (including links between pages), images, printouts, embedded files, videos, **handwriting/ink** (with OneNote's own handwriting recognition as a hint) and OneNote's OCR text of images.

### How it works

The `.one` format (MS-ONESTORE) is parsed directly, with a parser written from scratch in pure Python. The exporter does not need OneNote, an internet connection or extra libraries. Handwriting strokes are decoded and drawn as vectors. Printouts are re-rendered with Windows' built-in PDF engine.

Tested on 238 real OneNote sections: no crashes, no duplicates, every paragraph verified against the source.

### Limitations

- **Password-protected sections** are encrypted. Remove the password in OneNote first.
- Images whose data was never downloaded into the `.one` file (cloud placeholders) are shown as placeholders with their OCR text.
- The layout view is very close to OneNote, but browsers wrap text slightly differently, so handwriting next to *typed* text can shift a little. On printouts and images it sits exactly.
- Formulas are typeset with MathJax (loaded from the internet). Offline you see the LaTeX source.
- Very large printouts (e.g. whole books) are re-rendered within a 60 s time limit. The rest keeps OneNote quality.

### Run from source

```bash
python onenote_export.py "Section.one" [output-folder]   # without arguments: opens the window
```

Requires Python 3.10+ (standard library only). Build the installer with `python -m venv .build-venv`, `.build-venv\Scripts\pip install pyinstaller` and `.build-venv\Scripts\python build\build.py`.

The interface language follows Windows (German or English). Override it with the environment variable `ONENOTE_EXPORT_LANG=en|de`.

---

## Deutsch

Wandelt eine **OneNote-Abschnittsdatei (`.one`)** in einen sauberen, vollständigen Ordner um, den du in jedem Browser öffnen und mit KI-Tools lesen kannst. Es wird nichts hochgeladen, alles läuft lokal auf deinem PC.

### ⬇️ Download

**[Installer herunterladen (OneNote-Export-Setup.exe)](https://github.com/NLuond/onenote-export/releases/latest/download/OneNote-Export-Setup.exe)**. Windows 10/11, ohne Python und ohne Administratorrechte.

Ausführen, auf **Installieren** klicken, dann **OneNote-Export** im Startmenü starten. `.one`-Datei und Zielordner wählen, dann auf **Exportieren** klicken.

### Was du bekommst

| | |
|---|---|
| `index.html` | Alle Seiten mit Inhaltsverzeichnis. Die **Layout-Ansicht** zeigt jede Seite wie in OneNote: Ausdrucke, Text und **Handschrift liegen übereinander**. Die **Leseansicht** zeigt Text und Bilder in Lesereihenfolge. |
| `bilder/` | Alle Bilder in Originalauflösung, **ohne Duplikate** (SHA-256). **Ausdrucke werden scharf neu gerendert** (~240 dpi) aus dem Original-PDF, das in der `.one`-Datei steckt. OneNote selbst speichert sie nur mit 96 dpi. |
| `handschrift/` | Handschrift je Seite als Vektor-SVG |
| `anhaenge/` | Eingebettete Dateien und die Original-PDFs der Ausdrucke |
| `fuer_claude/` | **Token-sparsame Leseversion für Claude und andere KI-Modelle**: eine kompakte Textdatei pro Seite (Formeln als LaTeX, Tabellen, OCR der Ausdrucke) und die **Handschrift als zugeschnittene Bilder** mit dem Ausdruck darunter, an der passenden Stelle im Text verlinkt. Etwa 4× weniger Tokens als das HTML. |
| `daten.json` | Strukturierte Rohdaten |

Was ausgelesen wird: Seitentitel, Hierarchie (Unterseiten), Datum, Text mit Formatierung, **Formeln (umgewandelt in LaTeX)**, Tabellen, Listen, Links (auch zwischen Seiten), Bilder, Ausdrucke, eingebettete Dateien, Videos, **Handschrift** (mit OneNotes Handschrift-Erkennung als Hinweis) und OneNotes OCR-Text von Bildern.

### Wie es funktioniert

Das `.one`-Format (MS-ONESTORE) wird direkt gelesen, mit einem eigenen Parser in reinem Python. Der Export braucht weder OneNote noch Internet noch Zusatzbibliotheken. Handschrift-Striche werden dekodiert und als Vektoren gezeichnet. Ausdrucke werden mit der in Windows eingebauten PDF-Engine neu gerendert.

Getestet mit 238 echten OneNote-Abschnitten: keine Abstürze, keine Duplikate, jeder Absatz gegen die Quelldaten geprüft.

### Einschränkungen

- **Kennwortgeschützte Abschnitte** sind verschlüsselt. Entferne zuerst in OneNote den Kennwortschutz.
- Bilder, deren Daten nie in die `.one`-Datei heruntergeladen wurden (Cloud-Platzhalter), erscheinen als Platzhalter mit OCR-Text.
- Die Layout-Ansicht kommt sehr nahe an OneNote heran. Weil Browser Text etwas anders umbrechen, kann Handschrift neben *getipptem* Text leicht verrutschen. Auf Ausdrucken und Bildern sitzt sie genau.
- Formeln werden mit MathJax gesetzt (aus dem Internet geladen). Offline siehst du den LaTeX-Quelltext.
- Sehr große Ausdrucke (z. B. ganze Bücher) werden innerhalb eines Zeitlimits von 60 s neu gerendert. Der Rest behält die OneNote-Qualität.

### Aus dem Quellcode starten

```bash
python onenote_export.py "Abschnitt.one" [Exportordner]   # ohne Argumente: öffnet das Fenster
```

Benötigt Python 3.10+ (nur Standardbibliothek). Den Installer baust du mit `python -m venv .build-venv`, `.build-venv\Scripts\pip install pyinstaller` und `.build-venv\Scripts\python build\build.py`.

Die Sprache der Oberfläche richtet sich nach Windows (Deutsch oder Englisch). Mit der Umgebungsvariable `ONENOTE_EXPORT_LANG=de|en` legst du sie selbst fest.

---

License: [MIT](LICENSE) · Not affiliated with Microsoft. OneNote is a trademark of Microsoft Corporation.
