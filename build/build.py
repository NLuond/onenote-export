"""
Baut OneNote-Export fuer das aktuelle Betriebssystem (ohne Python-Abhaengigkeit fuer Nutzer).

  Windows:  release/OneNote-Export-Setup.exe        (Installer, ohne Adminrechte)
  macOS:    release/OneNote-Export-macOS.dmg        (App zum Ziehen in "Programme")
  Linux:    release/OneNote-Export-Linux.tar.gz     (App + install.sh)

Benutzung:
  python -m venv .build-venv
  .build-venv/bin/pip install -r build/requirements.txt      (Windows: .build-venv\\Scripts\\pip)
  .build-venv/bin/python build/build.py
  .build-venv/bin/python build/build.py --smoke               (prueft die gebaute App)

Gebaut wird automatisch von GitHub Actions (.github/workflows/release.yml) bei jedem Tag v*.
"""
import os
import shutil
import subprocess
import sys
import tarfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.join(ROOT, "build")
OUT = os.path.join(ROOT, "release")
PY = sys.executable
APP = "OneNote-Export"
WIN, MAC = sys.platform == "win32", sys.platform == "darwin"


def run(*args, cwd=ROOT):
    print(">", " ".join(str(a) for a in args), flush=True)
    subprocess.run([str(a) for a in args], check=True, cwd=cwd)


def pyinstaller(*extra):
    common = ["--noconfirm", "--clean", "--workpath", os.path.join(B, "work"), "--specpath", B,
              "--hidden-import", "claude_view", "--hidden-import", "gui", "--hidden-import", "i18n",
              "--hidden-import", "osutil", "--collect-all", "pypdfium2", "--collect-all", "pypdfium2_raw"]
    run(PY, "-m", "PyInstaller", *common, *extra)


def app_binary():
    if WIN:
        return os.path.join(B, "dist", APP, APP + ".exe")
    if MAC:
        return os.path.join(B, "dist", APP + ".app", "Contents", "MacOS", APP)
    return os.path.join(B, "dist", APP, APP)


def build_windows():
    pyinstaller("--windowed", "--icon", os.path.join(B, "icon.ico"), "--name", APP,
                "--distpath", os.path.join(B, "dist"), "onenote_export.py")
    app_dir = os.path.join(B, "dist", APP)
    zpath = os.path.join(B, "app.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for dp, _, fs in os.walk(app_dir):
            for f in fs:
                full = os.path.join(dp, f)
                z.write(full, os.path.relpath(full, app_dir))
    run(PY, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--onefile",
        "--icon", os.path.join(B, "icon.ico"), "--workpath", os.path.join(B, "work"), "--specpath", B,
        "--name", APP + "-Setup", "--distpath", os.path.join(B, "dist-setup"),
        "--add-data", zpath + os.pathsep + ".", "--add-data", os.path.join(B, "icon.png") + os.pathsep + ".",
        "--hidden-import", "gui", "--hidden-import", "i18n", "installer.py")
    shutil.copy2(os.path.join(B, "dist-setup", APP + "-Setup.exe"), os.path.join(OUT, APP + "-Setup.exe"))


def build_macos():
    pyinstaller("--windowed", "--icon", os.path.join(B, "icon-512.png"), "--name", APP,
                "--osx-bundle-identifier", "io.github.nluond.onenote-export",
                "--distpath", os.path.join(B, "dist"), "onenote_export.py")
    stage = os.path.join(B, "dmg")
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    run("ditto", os.path.join(B, "dist", APP + ".app"), os.path.join(stage, APP + ".app"))
    os.symlink("/Applications", os.path.join(stage, "Applications"))
    dmg = os.path.join(OUT, APP + "-macOS.dmg")
    if os.path.exists(dmg):
        os.remove(dmg)
    run("hdiutil", "create", "-volname", APP, "-srcfolder", stage, "-ov", "-format", "UDZO", dmg)


def build_linux():
    pyinstaller("--name", APP, "--distpath", os.path.join(B, "dist"), "onenote_export.py")
    stage = os.path.join(B, "linux-stage", APP)
    shutil.rmtree(os.path.dirname(stage), ignore_errors=True)
    shutil.copytree(os.path.join(B, "dist", APP), os.path.join(stage, "app"))
    for f in ("install.sh", "uninstall.sh"):
        shutil.copy2(os.path.join(B, "linux", f), os.path.join(stage, f))
        os.chmod(os.path.join(stage, f), 0o755)
    shutil.copy2(os.path.join(B, "icon-512.png"), os.path.join(stage, "onenote-export.png"))
    tgz = os.path.join(OUT, APP + "-Linux.tar.gz")
    with tarfile.open(tgz, "w:gz") as t:
        t.add(stage, arcname=APP)


def smoke():
    """Startet die gebaute App mit --version (prueft, dass alle Module im Paket sind)."""
    exe = app_binary()
    r = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=120)
    print("exit", r.returncode, r.stdout.strip(), r.stderr.strip()[-500:])
    if r.returncode != 0:
        sys.exit(1)
    for f in os.listdir(OUT):
        print("release:", f, os.path.getsize(os.path.join(OUT, f)) // 1024, "KB")


def main():
    if "--smoke" in sys.argv:
        return smoke()
    os.makedirs(OUT, exist_ok=True)
    run(PY, os.path.join(B, "make_icon.py"), os.path.join(B, "icon.ico"), os.path.join(B, "icon.png"),
        os.path.join(B, "icon-512.png"))
    if WIN:
        build_windows()
    elif MAC:
        build_macos()
    else:
        build_linux()
    print("Fertig:", OUT, os.listdir(OUT))


if __name__ == "__main__":
    main()
