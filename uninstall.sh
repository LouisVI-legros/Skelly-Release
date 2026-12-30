#!/usr/bin/env bash
set -euo pipefail
[[ $EUID != 0 ]] || { echo "Run without sudo."; exit 1; }
data="${XDG_DATA_HOME:-$HOME/.local/share}/skelly"
config="${XDG_CONFIG_HOME:-$HOME/.config}"
rm -f -- "$HOME/.local/bin/skelly" "$config/autostart/skelly.desktop" "${XDG_DATA_HOME:-$HOME/.local/share}/applications/skelly.desktop"
rm -rf -- "$data/app"
echo "Skelly application removed. Settings, conversations and account data intentionally retained; see SECURITY.md for manual removal."
