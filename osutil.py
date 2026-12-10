"""osutil.py - Betriebssystem-Helfer (Windows / macOS / Linux)."""
import os
import subprocess
import sys


def open_path(path):
    """Datei oder Ordner mit dem Standardprogramm oeffnen."""
    try:
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:
        pass


def show_folder(path):
    """Ordner im Dateimanager anzeigen."""
    try:
        if sys.platform == "win32":
            subprocess.Popen(["explorer", os.path.normpath(path)])
        else:
            open_path(path)
    except Exception:
        pass
