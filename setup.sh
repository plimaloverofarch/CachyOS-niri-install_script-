#!/bin/bash

# Цветовая палитра
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m' # Сброс цвета

# Файлы списков пакетов
ARCH_PKG="arch_packages.txt"
MINT_PKG="mint_packages.txt"
touch "$ARCH_PKG" "$MINT_PKG"

# ОС по умолчанию
CURRENT_OS="Arch"

# Главный цикл интерфейса
while true; do
    clear
    echo -e "${CYAN}==========================================${NC}"
    echo -e "${CYAN}          ⚡ DOTFILES MANAGER ⚡          ${NC}"
    echo -e "${CYAN}==========================================${NC}"
    echo -e "${YELLOW} Текущая ОС: ${GREEN}$CURRENT_OS${NC}"
    echo ""
    echo -e " 1) 🐧 Выбрать ОС (Arch / Mint)"
    echo -e " 2) 📦 Установить базу и пакеты из списка"
    echo -e " 3) ⚙️  Установить конфиги (dotfiles)"
    echo -e " 4) ➕ Добавить пакет в список"
    echo -e " 5) ➖ Удалить пакет из списка"
    echo -e " 6) 🚀 Пуш новых данных в Git"
    echo -e " 0) ❌ Выход"
    echo -e "${CYAN}------------------------------------------${NC}"
    
    read -p " Выбери действие (0-6): " CHOICE

    case $CHOICE in
        1)
            echo -e "\n${YELLOW}Выбери систему:${NC}"
            echo "1) Arch Linux"
            echo "2) Linux Mint / Ubuntu"
            read -p "> " OS_CHOICE
            if [ "$OS_CHOICE" == "1" ]; then CURRENT_OS="Arch"; fi
            if [ "$OS_CHOICE" == "2" ]; then CURRENT_OS="Mint"; fi
            ;;
            
        2)
            echo -e "\n${BLUE}Начинаем установку для $CURRENT_OS...${NC}"
            if [ "$CURRENT_OS" == "Arch" ]; then
                sudo pacman -Syu --needed --noconfirm base-devel git
                if ! command -v paru &> /dev/null; then
                    git clone https://aur.archlinux.org/paru.git /tmp/paru-install
                    cd /tmp/paru-install && makepkg -si --noconfirm && cd - && rm -rf /tmp/paru-install
                fi
                if [ -s "$ARCH_PKG" ]; then
                    paru -S --needed $(cat "$ARCH_PKG")
                else
                    echo -e "${RED}Список $ARCH_PKG пуст!${NC}"
                fi
            elif [ "$CURRENT_OS" == "Mint" ]; then
                sudo apt update
                sudo apt upgrade -y
                sudo apt install -y build-essential git curl wget
                if [ -s "$MINT_PKG" ]; then
                    sudo apt install -y $(cat "$MINT_PKG")
                else
                    echo -e "${RED}Список $MINT_PKG пуст!${NC}"
                fi
            fi
            echo -e "\n${GREEN}Готово! Нажми Enter для продолжения...${NC}"
            read
            ;;
            
        3)
            echo -e "\n${BLUE}Копирование конфигурационных файлов...${NC}"
            mkdir -p ~/.config
            
            # Пример копирования (замени на нужные пути)
            if [ -d "./configs/ghostty" ]; then
                cp -r ./configs/ghostty ~/.config/
                echo -e "${GREEN}Конфиги Ghostty установлены.${NC}"
            else
                echo -e "${YELLOW}Папка ./configs/ghostty не найдена в репозитории.${NC}"
            fi
            
            echo -e "\n${GREEN}Готово! Нажми Enter для продолжения...${NC}"
            read
            ;;
            
        4)
            PKG_FILE=$([ "$CURRENT_OS" == "Arch" ] && echo "$ARCH_PKG" || echo "$MINT_PKG")
            echo -e "\n${YELLOW}Добавление пакета для $CURRENT_OS в $PKG_FILE${NC}"
            read -p "Введите точное название пакета: " PKG
            
            if [ -n "$PKG" ]; then
                if grep -Fxq "$PKG" "$PKG_FILE"; then
                    echo -e "${YELLOW}Пакет $PKG уже есть в списке.${NC}"
                else
                    echo "$PKG" >> "$PKG_FILE"
                    echo -e "${GREEN}Пакет $PKG успешно добавлен!${NC}"
                fi
            fi
            sleep 1.5
            ;;
            
        5)
            PKG_FILE=$([ "$CURRENT_OS" == "Arch" ] && echo "$ARCH_PKG" || echo "$MINT_PKG")
            echo -e "\n${YELLOW}Удаление пакета из $PKG_FILE${NC}"
            read -p "Введите название пакета: " PKG
            
            if [ -n "$PKG" ]; then
                if grep -Fxq "$PKG" "$PKG_FILE"; then
                    sed -i "/^$PKG$/d" "$PKG_FILE"
                    echo -e "${GREEN}Пакет $PKG удален.${NC}"
                else
                    echo -e "${RED}Пакет $PKG не найден в списке.${NC}"
                fi
            fi
            sleep 1.5
            ;;
            
        6)
            echo -e "\n${BLUE}Отправка изменений в репозиторий...${NC}"
            git add .
            read -p "Введите комментарий для коммита (Enter для дефолтного): " MSG
            git commit -m "${MSG:-Обновление конфигов и списков}"
            
            BRANCH=$(git rev-parse --abbrev-ref HEAD)
            git push origin "$BRANCH"
            
            echo -e "\n${GREEN}Успешно отправлено в ветку $BRANCH! Нажми Enter...${NC}"
            read
            ;;
            
        0)
            clear
            echo -e "${GREEN}До встречи!${NC}"
            exit 0
            ;;
            
        *)
            echo -e "${RED}Неверный ввод. Пожалуйста, выбери цифру от 0 до 6.${NC}"
            sleep 1
            ;;
    esac
done