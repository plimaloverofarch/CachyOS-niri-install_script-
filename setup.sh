#!/bin/bash

# Цветовая палитра
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m'

# Инициализация файлов и папок
ARCH_PKG="arch_packages.txt"
MINT_PKG="mint_packages.txt"
touch "$ARCH_PKG" "$MINT_PKG"
mkdir -p ./configs

# Умное автоопределение системы
if grep -qi microsoft /proc/version &> /dev/null; then
    CURRENT_OS="WSL (Ubuntu)"
elif [ -f /etc/arch-release ]; then
    CURRENT_OS="Arch"
elif [ -f /etc/debian_version ] || [ -f /etc/lsb-release ]; then
    CURRENT_OS="Mint"
else
    CURRENT_OS="Неизвестная ОС"
fi

while true; do
    clear
    echo -e "${CYAN}==========================================${NC}"
    echo -e "${CYAN}          ⚡ DOTFILES MANAGER ⚡          ${NC}"
    echo -e "${CYAN}==========================================${NC}"
    echo -e "${YELLOW} Текущая ОС: ${GREEN}$CURRENT_OS${NC}"
    echo ""
    echo -e " 1) 🐧 Сменить ОС вручную (Arch / Mint / WSL)"
    echo -e " 2) 📦 Установить базу и пакеты из списка"
    echo -e " 3) 💻 Развернуть среду разработки (Java, JetBrains)"
    echo -e " 4) 📥 ПРИМЕНИТЬ конфиги (Симлинки + Бэкап)"
    echo -e " 5) 📤 ВЗЯТЬ конфиг под контроль (в репозиторий)"
    echo -e " 6) ➕ Добавить пакет в список"
    echo -e " 7) ➖ Удалить пакет из списка"
    echo -e " 8) 🚀 Пуш новых данных в Git"
    echo -e " 0) ❌ Выход"
    echo -e "${CYAN}------------------------------------------${NC}"
    
    read -p " Выбери действие (0-8): " CHOICE

    case $CHOICE in
        1)
            echo -e "\n${YELLOW}Выбери систему:${NC}"
            echo "1) Arch Linux"
            echo "2) Linux Mint / Ubuntu"
            echo "3) WSL (Ubuntu)"
            read -p "> " OS_CHOICE
            if [ "$OS_CHOICE" == "1" ]; then CURRENT_OS="Arch"; fi
            if [ "$OS_CHOICE" == "2" ]; then CURRENT_OS="Mint"; fi
            if [ "$OS_CHOICE" == "3" ]; then CURRENT_OS="WSL (Ubuntu)"; fi
            ;;
            
        2)
            echo -e "\n${BLUE}Начинаем установку для $CURRENT_OS...${NC}"
            
            if [ "$CURRENT_OS" == "Arch" ]; then
                echo -e "${YELLOW}Тип установки Arch:${NC}"
                echo "1) 📦 Минимальная (только пакеты)"
                echo "2) 🖥️  Максимальная (KDE Plasma, Звук, Сеть, Docker + пакеты)"
                read -p "> " ARCH_INSTALL_TYPE
                
                sudo pacman -Syu --needed --noconfirm base-devel git
                
                if [ "$ARCH_INSTALL_TYPE" == "2" ]; then
                    echo -e "\n${BLUE}Установка KDE Plasma и демонов...${NC}"
                    sudo pacman -S --needed --noconfirm plasma-meta sddm networkmanager pipewire pipewire-pulse wireplumber docker docker-compose
                    sudo systemctl enable sddm.service NetworkManager.service docker.service
                    sudo usermod -aG docker $USER
                fi
                
                if ! command -v paru &> /dev/null; then
                    git clone https://aur.archlinux.org/paru.git /tmp/paru-install
                    cd /tmp/paru-install && makepkg -si --noconfirm && cd - && rm -rf /tmp/paru-install
                fi
                [ -s "$ARCH_PKG" ] && paru -S --needed $(cat "$ARCH_PKG")

            elif [ "$CURRENT_OS" == "Mint" ] || [ "$CURRENT_OS" == "WSL (Ubuntu)" ]; then
                echo -e "${YELLOW}Проверка ключей и обновление системы...${NC}"
                wget -qO - https://gitlab.com/paulcarroty/vscodium-deb-rpm-repo/raw/master/pub.gpg | gpg --dearmor | sudo dd of=/usr/share/keyrings/vscodium-archive-keyring.gpg > /dev/null 2>&1
                echo 'deb [ signed-by=/usr/share/keyrings/vscodium-archive-keyring.gpg ] https://download.vscodium.com/debs vscodium main' | sudo tee /etc/apt/sources.list.d/vscodium.list > /dev/null
                
                sudo apt update && sudo apt upgrade -y
                sudo apt install -y build-essential git curl wget unzip zip
                
                [ -s "$MINT_PKG" ] && sudo apt install -y $(cat "$MINT_PKG")
            fi
            echo -e "\n${GREEN}Готово! Нажми Enter для продолжения...${NC}"
            read
            ;;
            
        3)
            echo -e "\n${BLUE}Настройка среды разработчика...${NC}"
            
            if [ ! -d "$HOME/.sdkman" ]; then
                echo -e "${YELLOW}Установка SDKMAN (Java Version Manager)...${NC}"
                curl -s "https://get.sdkman.io?rcupdate=false" | bash
                echo -e "${GREEN}SDKMAN установлен. Перезапусти терминал для использования.${NC}"
            else
                echo -e "${GREEN}SDKMAN уже установлен.${NC}"
            fi

            if [ "$CURRENT_OS" != "WSL (Ubuntu)" ]; then
                echo -e "\n${YELLOW}Скачивание JetBrains Toolbox...${NC}"
                mkdir -p ~/.local/bin
                curl -fsSL "https://data.services.jetbrains.com/products/download?code=TBA&platform=linux" -o /tmp/toolbox.tar.gz
                tar -xzf /tmp/toolbox.tar.gz -C ~/.local/bin --strip-components=1
                rm /tmp/toolbox.tar.gz
                
                echo -e "${GREEN}JetBrains Toolbox установлен! Открываю папку...${NC}"
                xdg-open ~/.local/bin & 
            else
                echo -e "${YELLOW}В среде WSL установка GUI Toolbox пропущена.${NC}"
            fi
            
            echo -e "\n${GREEN}Готово! Нажми Enter...${NC}"
            read
            ;;
            
        4)
            echo -e "\n${BLUE}Применение конфигов (Создание симлинков)...${NC}"
            mkdir -p ~/.config
            BACKUP_DIR="$HOME/.config_backup_$(date +%F_%H-%M-%S)"
            mkdir -p "$BACKUP_DIR"
            
            for conf_path in ./configs/*; do
                if [ -d "$conf_path" ] || [ -f "$conf_path" ]; then
                    APP_NAME=$(basename "$conf_path")
                    if [ -e "$HOME/.config/$APP_NAME" ] && [ ! -L "$HOME/.config/$APP_NAME" ]; then
                        mv "$HOME/.config/$APP_NAME" "$BACKUP_DIR/"
                    fi
                    ln -sfn "$(pwd)/configs/$APP_NAME" "$HOME/.config/$APP_NAME"
                    echo -e "${GREEN}Симлинк: ~/.config/$APP_NAME -> $(pwd)/configs/$APP_NAME${NC}"
                fi
            done
            rmdir "$BACKUP_DIR" 2>/dev/null || echo -e "${CYAN}Старые конфиги сохранены в $BACKUP_DIR${NC}"
            read -p "Готово! Нажми Enter..."
            ;;
            
        5)
            echo -e "\n${BLUE}Взять конфиг под контроль Git...${NC}"
            mkdir -p ./configs
            echo -e "${YELLOW}Введите имя папки из ~/.config/ (например: niri, fish, ghostty)${NC}"
            read -p "> " CONF_NAME
            
            if [ -n "$CONF_NAME" ]; then
                if [ -e "$HOME/.config/$CONF_NAME" ] && [ ! -L "$HOME/.config/$CONF_NAME" ]; then
                    mv "$HOME/.config/$CONF_NAME" "./configs/"
                    ln -sfn "$(pwd)/configs/$CONF_NAME" "$HOME/.config/$CONF_NAME"
                    echo -e "${GREEN}Конфиг '$CONF_NAME' перенесен в репозиторий!${NC}"
                elif [ -L "$HOME/.config/$CONF_NAME" ]; then
                    echo -e "${CYAN}Конфиг '$CONF_NAME' уже под контролем!${NC}"
                else
                    echo -e "${RED}Ошибка: ~/.config/$CONF_NAME не найдена!${NC}"
                fi
            fi
            sleep 2
            ;;
            
        6)
            PKG_FILE=$([ "$CURRENT_OS" == "Arch" ] && echo "$ARCH_PKG" || echo "$MINT_PKG")
            [ "$CURRENT_OS" == "WSL (Ubuntu)" ] && PKG_FILE="$MINT_PKG"
            read -p "Название пакета: " PKG
            if [ -n "$PKG" ]; then
                grep -Fxq "$PKG" "$PKG_FILE" || echo "$PKG" >> "$PKG_FILE"
                echo -e "${GREEN}Пакет обработан.${NC}"
            fi
            sleep 1
            ;;
            
        7)
            PKG_FILE=$([ "$CURRENT_OS" == "Arch" ] && echo "$ARCH_PKG" || echo "$MINT_PKG")
            [ "$CURRENT_OS" == "WSL (Ubuntu)" ] && PKG_FILE="$MINT_PKG"
            read -p "Название пакета для удаления: " PKG
            [ -n "$PKG" ] && sed -i "/^$PKG$/d" "$PKG_FILE" && echo -e "${GREEN}Пакет удален.${NC}"
            sleep 1
            ;;
            
        8)
            echo -e "\n${BLUE}Пуш изменений в Git...${NC}"
            git add .
            read -p "Комментарий для коммита: " MSG
            git commit -m "${MSG:-Обновление рабочего окружения}"
            BRANCH=$(git rev-parse --abbrev-ref HEAD)
            git push origin "$BRANCH"
            read -p "Успешно! Нажми Enter..."
            ;;
            
        0) clear; exit 0 ;;
        *) echo -e "${RED}Ошибка ввода.${NC}"; sleep 1 ;;
    esac
done