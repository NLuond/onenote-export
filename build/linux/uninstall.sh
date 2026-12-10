#!/bin/sh
# OneNote-Export entfernen / uninstall. Erstellte Exporte bleiben erhalten / your exports are kept.
DEST="${XDG_DATA_HOME:-$HOME/.local/share}/onenote-export"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
rm -f "$HOME/.local/bin/onenote-export" "$APPS/onenote-export.desktop"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPS" >/dev/null 2>&1 || true
rm -rf "$DEST"
echo "OneNote-Export entfernt / removed."
