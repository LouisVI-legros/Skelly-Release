#!/usr/bin/env bash
# Install only application files; preserve existing Skelly data. No network or sudo.
set -euo pipefail
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ $EUID -eq 0 ]]; then echo "Run without sudo."; exit 1; fi
if ! /usr/bin/python3 -c 'import PyQt6, PIL, cryptography' >/dev/null 2>&1; then
  echo "Install Fedora dependencies yourself: sudo dnf install python3-pyqt6 python3-pillow python3-cryptography"
  exit 1
fi
sha256sum -c assets.sha256 --quiet
data="${XDG_DATA_HOME:-$HOME/.local/share}/skelly"
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$data/app/assets" "$data/app/tools" "$HOME/.local/bin" "$apps"
for file in *.py; do [[ "$file" == test_* ]] && continue; install -m 644 "$file" "$data/app/"; done
install -m 644 assets/*.png assets/smart-motion.json "$data/app/assets/"
install -m 644 tools/generate_sprites.py "$data/app/tools/"
install -m 644 README.md SECURITY.md LICENSE assets.sha256 "$data/app/"
install -m 755 uninstall.sh "$data/app/"
cat > "$HOME/.local/bin/skelly" <<'LAUNCH'
#!/usr/bin/env bash
export PATH="$HOME/.local/bin:$HOME/.codex/bin:$HOME/bin:$PATH"
exec /usr/bin/python3 "${XDG_DATA_HOME:-$HOME/.local/share}/skelly/app/skelly.py" "$@"
LAUNCH
chmod 755 "$HOME/.local/bin/skelly"
/usr/bin/python3 - "$data" "$apps/skelly.desktop" <<'PY2'
from pathlib import Path
import sys
def quote(s): return '"' + s.replace('\\','\\\\').replace('"','\\"').replace('%','%%').replace('$','\\$').replace('`','\\`') + '"'
Path(sys.argv[2]).write_text('[Desktop Entry]\nType=Application\nName=Skelly\nComment=Pixel-art desktop companion\nExec='+quote(str(Path.home()/'.local/bin/skelly'))+'\nIcon='+sys.argv[1]+'/app/assets/icon.png\nTerminal=false\nCategories=Utility;\n',encoding='utf-8')
PY2
echo 'Installed. Run ~/.local/bin/skelly or open Skelly in KDE. No login, network request, or autostart was initiated.'
