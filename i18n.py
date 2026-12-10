"""
i18n.py - Deutsch / English.

Sprache = Windows-Anzeigesprache (Deutsch -> de, sonst en).
Ueberschreiben mit der Umgebungsvariable ONENOTE_EXPORT_LANG=de|en.
"""
import os

_LANG = None


def lang():
    global _LANG
    if _LANG is None:
        v = os.environ.get("ONENOTE_EXPORT_LANG", "").lower()[:2]
        if v in ("de", "en"):
            _LANG = v
        else:
            _LANG = "de" if _system_is_german() else "en"
    return _LANG


def _system_is_german():
    import sys
    try:
        if sys.platform == "win32":
            import ctypes
            return ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x07
        if sys.platform == "darwin":
            import subprocess
            out = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True,
                                 timeout=5).stdout
            first = out.replace("(", "").replace('"', "").split(",")[0].strip().lower()
            return first.startswith("de")
    except Exception:
        pass
    for var in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        v = os.environ.get(var, "")
        if v:
            return v.lower().startswith("de")
    try:
        import locale
        return (locale.getlocale()[0] or "").lower().startswith(("de", "german"))
    except Exception:
        return False


def set_lang(v):
    global _LANG
    _LANG = v


T = {
    # ---------- App-Fenster
    "app_sub": ("Abschnitt (.one) → HTML, scharfe Bilder und Leseversion für Claude",
                "Section (.one) → HTML, sharp images and a reading version for Claude"),
    "cap_src": ("QUELLE · ONENOTE-ABSCHNITT", "SOURCE · ONENOTE SECTION"),
    "cap_dst": ("ZIELORDNER", "DESTINATION FOLDER"),
    "ph_src": ("Keine Datei gewählt – klicken zum Auswählen", "No file selected – click to choose"),
    "ph_dst": ("Neben der .one-Datei", "Next to the .one file"),
    "choose": ("Auswählen…", "Choose…"),
    "dlg_src": ("OneNote-Abschnitt (.one) wählen", "Choose a OneNote section (.one)"),
    "dlg_dst": ("Zielordner wählen", "Choose destination folder"),
    "ft_one": ("OneNote-Abschnitt", "OneNote section"),
    "ft_all": ("Alle Dateien", "All files"),
    "result": ("Ergebnis: ", "Output: "),
    "open_after": ("Danach im Browser öffnen", "Open in browser when done"),
    "export": ("Exportieren", "Export"),
    "exporting": ("Exportiere …", "Exporting …"),
    "again": ("Erneut exportieren", "Export again"),
    "st_read": ("Datei wird gelesen …", "Reading file …"),
    "st_work": ("Seiten, Bilder und Handschrift werden exportiert …", "Exporting pages, images and handwriting …"),
    "st_sharp": ("Ausdrucke wurden scharf gerendert", "Printouts rendered in high resolution"),
    "st_claude": ("Leseversion für Claude erstellt", "Reading version for Claude created"),
    "done": ("✓  Export abgeschlossen", "✓  Export complete"),
    "failed": ("Export nicht möglich", "Export failed"),
    "in_s": ("in %s s · %s", "in %s s · %s"),
    "n_pages": ("Seiten", "Pages"),
    "n_images": ("Bilder", "Images"),
    "n_att": ("Anhänge", "Attachments"),
    "n_strokes": ("Handschrift-Striche", "Ink strokes"),
    "btn_open": ("Im Browser öffnen", "Open in browser"),
    "btn_folder": ("Ordner anzeigen", "Show folder"),
    "dest_bad": ("Zielordner nicht nutzbar: %s", "Destination folder not usable: %s"),
    "encrypted": ("Dieser Abschnitt ist kennwortgeschützt (verschlüsselt). Bitte in OneNote entsperren, den Kennwortschutz "
                  "entfernen (Abschnitt > Kennwortschutz > Kennwort entfernen) und neu exportieren.",
                  "This section is password-protected (encrypted). Unlock it in OneNote, remove the password "
                  "(Section > Password Protection > Remove Password) and try again."),
    "not_one": ("Das ist keine Abschnittsdatei (.one), sondern ein Notizbuch-Inhaltsverzeichnis (.onetoc2).",
                "This is not a section file (.one) but a notebook table of contents (.onetoc2)."),
    # ---------- Setup
    "inst_title": ("%s installieren", "Install %s"),
    "inst_sub": ("Version %s · für deinen Benutzer, ohne Administratorrechte",
                 "Version %s · for your user account, no admin rights needed"),
    "inst_desc": ("OneNote-Abschnitte (.one) in HTML, scharfe Bilder und eine Leseversion für Claude umwandeln.",
                  "Convert OneNote sections (.one) to HTML, sharp images and a reading version for Claude."),
    "inst_loc": ("Speicherort:  ", "Location:  "),
    "inst_desk": ("Verknüpfung auf dem Desktop", "Desktop shortcut"),
    "inst_btn": ("Installieren", "Install"),
    "inst_busy": ("Wird installiert …", "Installing …"),
    "inst_start": ("OneNote-Export starten", "Start OneNote-Export"),
    "inst_retry": ("Erneut versuchen", "Try again"),
    "inst_old": ("Alte Version wird entfernt …", "Removing old version …"),
    "inst_copy": ("Dateien werden kopiert …", "Copying files …"),
    "inst_lnk": ("Verknüpfungen werden erstellt …", "Creating shortcuts …"),
    "inst_reg": ("Wird bei den installierten Apps eingetragen …", "Registering in installed apps …"),
    "inst_running": ("Die alte Version ist noch geöffnet. Bitte OneNote-Export schliessen und erneut versuchen.",
                     "The old version is still running. Please close OneNote-Export and try again."),
    "inst_ok": ("✓  Installation abgeschlossen. Du findest OneNote-Export im Startmenü%s.",
                "✓  Installation complete. You'll find OneNote-Export in the Start menu%s."),
    "inst_ok_desk": (" und auf dem Desktop", " and on the desktop"),
    "inst_fail": ("Installation fehlgeschlagen: ", "Installation failed: "),
    "lnk_desc": ("OneNote-Abschnitte (.one) exportieren", "Export OneNote sections (.one)"),
    "un_ask": ("OneNote-Export wirklich deinstallieren?' + [Environment]::NewLine + 'Bereits erstellte Exporte bleiben erhalten.",
               "Uninstall OneNote-Export?' + [Environment]::NewLine + 'Exports you already created are kept."),
    "un_done": ("OneNote-Export wurde entfernt.", "OneNote-Export has been removed."),
    # ---------- HTML-Ansicht
    "h_layout": ("Layout", "Layout"),
    "h_read": ("Leseansicht", "Reading view"),
    "h_ink": ("Handschrift", "Handwriting"),
    "h_page": ("Seite", "Page"),
    "h_created": ("erstellt", "created"),
    "h_modified": ("geändert", "modified"),
    "h_strokes": ("Handschrift-Striche", "ink strokes"),
    "h_single": ("einzeln", "single page"),
    "h_overview": ("← Übersicht", "← Overview"),
    "h_prev": ("‹ vorherige", "‹ previous"),
    "h_next": ("nächste ›", "next ›"),
    "h_notitle": ("(ohne Titel)", "(untitled)"),
    "h_stats": ("%d Seiten · %d Bilder · %d Anhänge · %d Handschrift-Striche",
                "%d pages · %d images · %d attachments · %d ink strokes"),
    "h_ocr": ("Text im Bild (OCR)", "Text in image (OCR)"),
    "h_inkrec": ("Handschrift als Text (automatische Erkennung, unzuverlässig)",
                 "Handwriting as text (automatic recognition, unreliable)"),
    "h_printout": ("Ausdruck aus", "Printout from"),
    "h_printpage": (", Seite %d", ", page %d"),
    "h_missing": ("Bilddaten fehlen in der .one-Datei", "image data missing in the .one file"),
    "h_img_textin": ("Text im Bild: ", "Text in image: "),
    "h_nobrowser": ("im Browser nicht darstellbar", "cannot be shown in a browser"),
    "h_filemissing": ("nicht in der Datei enthalten", "not contained in the file"),
    "h_orphans": ("Weitere Dateien (auf keiner aktuellen Seite verwendet)", "Other files (not used on any current page)"),
    "h_orphans_sub": ("z. B. ältere/gelöschte Versionen, die noch in der .one-Datei gespeichert sind",
                      "e.g. older/deleted versions still stored in the .one file"),
}


T.update({
    # ---------- Claude-Leseversion (for_claude/)
    "c_attach": ("Anhang", "Attachment"),
    "c_attach_missing": ("[Anhang %s fehlt in der .one-Datei]", "[Attachment %s missing from the .one file]"),
    "c_printout": ("Ausdruck %s S.%s", "Printout %s p.%s"),
    "c_image": ("Bild", "Image"),
    "c_missing": ("[%s – Bilddaten fehlen in der .one-Datei]", "[%s – image data missing from the .one file]"),
    "c_ocr": ("OCR (OneNote, Formeln oft fehlerhaft): ", "OCR (OneNote, formulas often wrong): "),
    "c_top": ("oben", "top"), "c_mid": ("Mitte", "middle"), "c_bottom": ("unten", "bottom"),
    "c_on": (" · auf %s, %s", " · on %s, %s"),
    "c_hl": ("Markierung (Textmarker)", "Highlight"),
    "c_ink": ("Handschrift", "Handwriting"),
    "c_strokes": ("Striche", "strokes"),
    "c_rec": ("OneNote-Erkennung (unsicher): ", "OneNote recognition (unreliable): "),
    "c_hls": ("✍ Textmarker-Markierungen: ", "✍ Highlights: "),
    "c_level": ("Ebene %d", "Level %d"),
    "c_crops": ("%d Handschrift-Ausschnitte", "%d handwriting crops"),
    "c_all": ("# %s – alle Seiten\n", "# %s – all pages\n"),
    "c_overview": ("# %s – Übersicht", "# %s – Overview"),
    "c_table": ("| Nr | Seite | Datei | Bilder | Handschrift-Ausschnitte |", "| No | Page | File | Images | Handwriting crops |"),
    "c_guide": ("""Leseversion für Claude (token-sparsam). So lesen:
1. Diese Übersicht, dann nur die benötigten Seiten-Dateien.
2. Formeln stehen als LaTeX ($...$) im Text.
3. Ausdrucke: der Text daneben ist OneNotes OCR (Formeln oft fehlerhaft). Bei Bedarf das Bild öffnen (→ ../%s/…).
4. Handschrift (✍): nur als Bild-Ausschnitt zuverlässig lesbar (→ %s/…png; zeigt den Ausdruck darunter mit).
   Die OneNote-Erkennung ist nur ein Hinweis. Markierungen = Textmarker auf dem Ausdruck.
""", """Reading version for Claude (token-efficient). How to read:
1. This overview first, then only the page files you need.
2. Formulas are written as LaTeX ($...$) in the text.
3. Printouts: the text next to them is OneNote's OCR (formulas often wrong). Open the image if needed (→ ../%s/…).
4. Handwriting (✍): only reliably readable as an image crop (→ %s/…png; shows the printout underneath too).
   OneNote's recognition is only a hint. Highlights = highlighter marks on the printout.
"""),
    # ---------- GUI-Option
    "opt_claude": ("Leseversion für Claude erstellen", "Create reading version for Claude"),
})

# Ordner- und Dateinamen im Export (in der Sprache des Nutzers)
DIRS = {
    "pages": ("seiten", "pages"),
    "images": ("bilder", "images"),
    "unused": ("bilder/nicht_verwendet", "images/unused"),
    "handwriting": ("handschrift", "handwriting"),
    "attachments": ("anhänge", "attachments"),
    "claude": ("for_claude", "for_claude"),
    "data": ("daten.json", "data.json"),
    "overview": ("00_UEBERSICHT.md", "00_OVERVIEW.md"),
    "all": ("alle_seiten.md", "all_pages.md"),
}
# Alle Namen, die ein frueherer Export hinterlassen haben kann (werden beim Neu-Export ersetzt)
OLD_DIRS = ("seiten", "pages", "bilder", "images", "handschrift", "handwriting", "anhänge", "anhaenge",
            "attachments", "for_claude", "fuer_claude")


def d(key):
    de, en = DIRS[key]
    return de if lang() == "de" else en


def t(key, *args):
    de, en = T[key]
    s = de if lang() == "de" else en
    return s % args if args else s
