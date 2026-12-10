#!/bin/sh
# OneNote-Export installieren (nur fuer den aktuellen Benutzer, kein sudo noetig)
# Install OneNote-Export for the current user (no sudo needed)
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
DEST="${XDG_DATA_HOME:-$HOME/.local/share}/onenote-export"
BIN="$HOME/.local/bin"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"

rm -rf "$DEST"
mkdir -p "$DEST" "$BIN" "$APPS"
cp -R "$HERE/app/." "$DEST/"
cp "$HERE/onenote-export.png" "$DEST/onenote-export.png"
cp "$HERE/uninstall.sh" "$DEST/uninstall.sh"
chmod +x "$DEST/OneNote-Export" "$DEST/uninstall.sh"
ln -sf "$DEST/OneNote-Export" "$BIN/onenote-export"

cat > "$APPS/onenote-export.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=OneNote-Export
Comment=Convert OneNote sections (.one) to HTML / OneNote-Abschnitte (.one) exportieren
Exec="$DEST/OneNote-Export" --gui %f
Icon=$DEST/onenote-export.png
Terminal=false
Categories=Office;Utility;
MimeType=application/onenote;application/msonenote;
EOF
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPS" >/dev/null 2>&1 || true

echo "OneNote-Export installiert / installed:"
echo "  App-Menue / app menu: OneNote-Export"
echo "  Terminal:             onenote-export   (falls ~/.local/bin im PATH ist / if ~/.local/bin is on PATH)"
echo "  Deinstallieren / uninstall: $DEST/uninstall.sh"
