#!/bin/bash
# ==========================================================================
# GhostCtl launcher.
#   Нет KDE  -> ставим xorg+KDE+sddm+сеть, прописываем автозапуск себя же
#               после логина, ребутимся.
#   Есть KDE -> открываем GhostCtl в терминале графической сессии.
# ==========================================================================
set -e

SELF="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/$(basename "${BASH_SOURCE[0]}")"
AUTOSTART_FILE="$HOME/.config/autostart/ghostctl-continue.desktop"

has_kde() {
    pacman -Qi plasma-desktop &>/dev/null || pacman -Qi plasma-meta &>/dev/null
}

install_kde_and_reboot() {
    echo "==> KDE не найден. Ставлю базовую систему + KDE + сеть..."
    sudo pacman -Syu --needed --noconfirm \
        xorg-server xorg-xinit networkmanager \
        plasma-meta konsole dolphin sddm \
        python python-pip git

    sudo systemctl enable --now NetworkManager.service
    sudo systemctl enable sddm.service

    echo "==> Прописываю автозапуск GhostCtl после первого входа в KDE..."
    mkdir -p "$HOME/.config/autostart"
    cat > "$AUTOSTART_FILE" << EOF
[Desktop Entry]
Type=Application
Name=GhostCtl Continue
Exec=konsole --noclose -e bash -c '$SELF'
X-GNOME-Autostart-enabled=true
EOF

    echo "==> Готово. Перезагрузка через 10 секунд (Ctrl+C — отменить)."
    for i in $(seq 10 -1 1); do
        printf "\r%2d..." "$i"
        sleep 1
    done
    echo ""
    sudo reboot
}

launch_ghostctl() {
    echo "==> KDE обнаружен, запускаю GhostCtl."
    rm -f "$AUTOSTART_FILE"

    cd "$(dirname "$SELF")"
    command -v pip &>/dev/null || sudo pacman -S --needed --noconfirm python-pip
    pip install -r requirements.txt --break-system-packages -q

    if [ -n "$DISPLAY" ] || [ -n "$WAYLAND_DISPLAY" ]; then
        if command -v konsole &>/dev/null; then
            exec konsole -e python3 -m ghostctl.app
        elif command -v xterm &>/dev/null; then
            exec xterm -e python3 -m ghostctl.app
        fi
    fi
    exec python3 -m ghostctl.app
}

if has_kde; then
    launch_ghostctl
else
    install_kde_and_reboot
fi
