#!/usr/bin/env bash
# Installe GeneaTree pour l'utilisateur courant (menu des applications + commande).
set -euo pipefail
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"

missing=()
python3 -c "import PySide6.QtWidgets" 2>/dev/null || missing+=(python3-pyside6.qtwidgets python3-pyside6.qtgui python3-pyside6.qtcore)
python3 -c "import numpy" 2>/dev/null || missing+=(python3-numpy)
if [ ${#missing[@]} -gt 0 ]; then
    echo "Dépendances manquantes. Installez-les avec :"
    echo "    sudo apt install ${missing[*]}"
    exit 1
fi

mkdir -p "$HOME/.local/bin" "$HOME/.local/share/applications" \
         "$HOME/.local/share/icons/hicolor/128x128/apps"
ln -sf "$DIR/geneatree.sh" "$HOME/.local/bin/geneatree"
cp "$DIR/assets/geneatree.png" "$HOME/.local/share/icons/hicolor/128x128/apps/geneatree.png"
cat > "$HOME/.local/share/applications/geneatree.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=GeneaTree
GenericName=Arbre généalogique
Comment=Créer, visualiser et imprimer des arbres généalogiques à partir de fichiers GEDCOM
Exec=$DIR/geneatree.sh %f
Icon=geneatree
Terminal=false
Categories=Office;Graphics;
MimeType=text/vnd.familysearch.gedcom;application/x-gedcom;
Keywords=généalogie;GEDCOM;Geneanet;arbre;famille;
DESKTOP
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
echo "GeneaTree installé : menu des applications, ou commande « geneatree »."
