#!/bin/bash
set -eu
cd "$(dirname "$0")"
if [ "$(id -u)" = 0 ]; then echo 'Запусти bash desktop/install.sh без sudo'; exit 1; fi
if ! /usr/bin/python3 -c 'import gi; gi.require_version("Gtk","3.0"); gi.require_version("WebKit2","4.1")' 2>/dev/null || ! command -v pkexec >/dev/null; then
  sudo apt-get update
  sudo apt-get install -y python3-gi gir1.2-gtk-3.0 gir1.2-webkit2-4.1 pkexec
fi
dir="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$dir"
cat > "$dir/cyberleninka-agent.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=КиберЛенинка Агент
Exec=/usr/bin/python3 "$PWD/launch.py"
Icon=$PWD/icon.png
Terminal=false
Categories=Education;Science;
EOF
echo 'Готово. Найди «КиберЛенинка Агент» в меню приложений.'
