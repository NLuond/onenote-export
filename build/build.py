"""
Baut OneNote-Export ohne Python-Abhaengigkeit:
  build/dist/OneNote-Export/         die App (Ordner mit OneNote-Export.exe)
  OneNote-Export-Setup.exe           Installer (im Projektordner)

Benutzung:  .build-venv\\Scripts\\python.exe build\\build.py
(.build-venv braucht PyInstaller: python -m venv .build-venv && .build-venv\\Scripts\\pip install pyinstaller)
"""
import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.join(ROOT, "build")
PY = sys.executable


def run(*args):
    print(">", " ".join(args))
    subprocess.run(args, check=True, cwd=ROOT)


def main():
    run(PY, os.path.join(B, "make_icon.py"), os.path.join(B, "icon.ico"), os.path.join(B, "icon.png"))
    common = ["--noconfirm", "--clean", "--windowed", "--icon", os.path.join(B, "icon.ico"),
              "--workpath", os.path.join(B, "work"), "--specpath", B]
    # 1) App als Ordner (schneller Start)
    run(PY, "-m", "PyInstaller", *common, "--name", "OneNote-Export", "--distpath", os.path.join(B, "dist"),
        "--hidden-import", "claude_view", "--hidden-import", "gui", "--hidden-import", "i18n", "onenote_export.py")
    # 2) App-Ordner zippen
    app_dir = os.path.join(B, "dist", "OneNote-Export")
    zpath = os.path.join(B, "app.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for dp, _, fs in os.walk(app_dir):
            for f in fs:
                full = os.path.join(dp, f)
                z.write(full, os.path.relpath(full, app_dir))
    # 3) Installer als einzelne .exe mit eingebettetem ZIP
    run(PY, "-m", "PyInstaller", *common, "--onefile", "--name", "OneNote-Export-Setup",
        "--distpath", os.path.join(B, "dist-setup"),
        "--add-data", zpath + os.pathsep + ".", "--add-data", os.path.join(B, "icon.png") + os.pathsep + ".",
        "--hidden-import", "gui", "--hidden-import", "i18n", "installer.py")
    shutil.copy2(os.path.join(B, "dist-setup", "OneNote-Export-Setup.exe"), os.path.join(ROOT, "OneNote-Export-Setup.exe"))
    print("Fertig:", os.path.join(ROOT, "OneNote-Export-Setup.exe"))


if __name__ == "__main__":
    main()
