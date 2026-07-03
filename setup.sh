#!/bin/bash

# ==========================================
# 🎨 ЦВЕТА И СТИЛИ
# ==========================================
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
MAGENTA='\033[0;35m'
BOLD='\033[1m'
NC='\033[0m'

LOG_FILE="$HOME/.dotfiles_install.log"

# ==========================================
# 🛠️ СИСТЕМНЫЕ ФУНКЦИИ (Магия интерфейса)
# ==========================================

# Красивый вывод сообщений
info()    { echo -e "${CYAN}[ℹ] ${1}${NC}"; }
success() { echo -e "${GREEN}[✔] ${1}${NC}"; }
error()   { echo -e "${RED}[✖] ${1}${NC}"; }
warn()    { echo -e "${YELLOW}[!] ${1}${NC}"; }

# Перехват Ctrl+C
trap 'echo -e "\n${RED}Выполнение прервано пользователем. Выходим...${NC}"; exit 1' SIGINT

# Анимированный спиннер для фоновых задач
run_with_spinner() {
    local message="$1"
    shift
    local command="$@"
    
    # Запускаем команду в фоне, весь вывод в лог
    eval "$command" >> "$LOG_FILE" 2>&1 &
    local pid=$!
    
    local delay=0.1
    local spinstr='⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'
    
    echo -n -e "${BLUE}${message} ${NC}"
    
    while kill -0 $pid 2>/dev/null; do
        local temp=${spinstr#?}
        printf " [%c]  " "$spinstr"
        local spinstr=$temp${spinstr%"$temp"}
        sleep $delay
        printf "\b\b\b\b\b\b"
    done
    wait $pid
    local status=$?
    
    printf "    \b\b\b\b" # Очистка спиннера
    if [ $status -eq 0 ]; then
        echo -e "${GREEN}Готово!${NC}"
    else
        echo -e "${RED}Ошибка! Смотри лог: $LOG_FILE${NC}"
    fi
    return $status
}

# ==========================================
# 📂 ИНИЦИАЛИЗАЦИЯ
# ==========================================
ARCH_PKG="arch_packages.txt"
MINT_PKG="mint_packages.txt"
touch "$ARCH_PKG" "$MINT_PKG"
mkdir -p ./configs
mkdir -p ./custom_scripts

# Умное автоопределение ОС
if grep -qi microsoft /proc/version &> /dev/null; then
    CURRENT_OS="WSL (Ubuntu)"
elif [ -f /etc/arch-release ]; then
    CURRENT_OS="Arch"
elif [ -f /etc/debian_version ] || [ -f /etc/lsb-release ]; then
    CURRENT_OS="Mint"
else
    CURRENT_OS="Неизвестная ОС"
fi

# ==========================================
# 🚀 ГЛАВНЫЙ ЦИКЛ
# ==========================================
while true; do
    clear
    echo -e "${MAGENTA}${BOLD}╔══════════════════════════════════════════╗${NC}"
    echo -e "${CYAN}${BOLD}     🌌 ULTIMATE DOTFILES MANAGER 4.0 🌌    ${NC}"
    echo -e "${MAGENTA}${BOLD}╚══════════════════════════════════════════╝${NC}"
    echo -e " ${BOLD}ОС:${NC} ${GREEN}$CURRENT_OS${NC}  |  ${BOLD}Лог:${NC} ${YELLOW}$LOG_FILE${NC}"
    echo ""
    echo -e "${BLUE}  [ РАЗВЕРТЫВАНИЕ СИСТЕМЫ ]${NC}"
    echo -e "  1) 📦 Установить софт (Скрытый режим + Спиннеры)"
    echo -e "  2) 💻 Настроить среду (Java, JetBrains, Shell)"
    echo ""
    echo -e "${BLUE}  [ КОНТРОЛЬ ОКРУЖЕНИЯ ]${NC}"
    echo -e "  3) 🔑 Сгенерировать SSH для GitHub"
    echo -e "  4) 📥 ПРИМЕНИТЬ конфиги (Симлинки -> Система)"
    echo -e "  5) 📤 ЗАХВАТИТЬ конфиг (Умный сканер папок)"
    echo ""
    echo -e "${BLUE}  [ ДАННЫЕ И МОДУЛИ ]${NC}"
    echo -e "  6) 📝 Управление списками пакетов"
    echo -e "  7) 🛠️  Костыли (Кастомные bash-скрипты)"
    echo -e "  8) 🚀 Пуш всей магии в Git"
    echo -e "  0) ❌ Выход"
    echo -e "${MAGENTA}────────────────────────────────────────────${NC}"
    
    read -p "  Выберите опцию (0-8): " CHOICE

    case $CHOICE in
        1)
            echo ""
            info "Подготовка к установке. Запрашиваю права..."
            sudo -v # Кэшируем sudo, чтобы спиннер не завис на пароле
            
            echo -e "--- Начало установки: $(date) ---" >> "$LOG_FILE"
            
            if [ "$CURRENT_OS" == "Arch" ]; then
                run_with_spinner "Тюнинг pacman.conf" "sudo sed -i 's/^#ParallelDownloads/ParallelDownloads/' /etc/pacman.conf && grep -q 'ILoveCandy' /etc/pacman.conf || sudo sed -i '/^\[options\]/a ILoveCandy' /etc/pacman.conf"
                run_with_spinner "Обновление базовых пакетов" "sudo pacman -Syu --needed --noconfirm base-devel git"
                
                if ! command -v paru &> /dev/null; then
                    run_with_spinner "Установка Paru (AUR Helper)" "git clone https://aur.archlinux.org/paru.git /tmp/paru-install && cd /tmp/paru-install && makepkg -si --noconfirm && rm -rf /tmp/paru-install"
                fi
                
                if [ -s "$ARCH_PKG" ]; then
                    run_with_spinner "Установка пользовательских пакетов" "paru -S --needed --noconfirm \$(cat '$ARCH_PKG')"
                fi

            elif [[ "$CURRENT_OS" == "Mint" || "$CURRENT_OS" == "WSL (Ubuntu)" ]]; then
                run_with_spinner "Обновление GPG ключей VSCodium" "wget -qO - https://gitlab.com/paulcarroty/vscodium-deb-rpm-repo/raw/master/pub.gpg | gpg --dearmor | sudo dd of=/usr/share/keyrings/vscodium-archive-keyring.gpg && echo 'deb [ signed-by=/usr/share/keyrings/vscodium-archive-keyring.gpg ] https://download.vscodium.com/debs vscodium main' | sudo tee /etc/apt/sources.list.d/vscodium.list"
                
                run_with_spinner "Обновление списков репозиториев" "sudo apt update"
                run_with_spinner "Установка базовых утилит" "sudo DEBIAN_FRONTEND=noninteractive apt install -y build-essential git curl wget unzip zip nano"
                
                if [ "$CURRENT_OS" == "Mint" ]; then
                    run_with_spinner "Настройка Flatpak" "sudo apt install -y flatpak && flatpak remote-add --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo"
                fi
                
                if [ -s "$MINT_PKG" ]; then
                    run_with_spinner "Установка пакетов из списка" "sudo DEBIAN_FRONTEND=noninteractive apt install -y \$(cat '$MINT_PKG')"
                fi
            fi
            
            # Запуск костылей
            if [ "$(ls -A ./custom_scripts 2>/dev/null)" ]; then
                echo ""
                info "Запуск модулей-костылей..."
                for script in ./custom_scripts/*.sh; do
                    if [ -f "$script" ]; then
                        SCRIPT_NAME=$(basename "$script" .sh)
                        run_with_spinner "Модуль: $SCRIPT_NAME" "bash '$script'"
                    fi
                done
            fi
            
            echo ""
            success "Система развернута!"
            read -p "Нажми Enter..."
            ;;
            
        2)
            echo ""
            info "Развертывание среды..."
            
            if [ ! -d "$HOME/.sdkman" ]; then
                run_with_spinner "Установка SDKMAN" "curl -s 'https://get.sdkman.io?rcupdate=false' | bash"
            else
                success "SDKMAN уже установлен."
            fi

            if [ "$CURRENT_OS" != "WSL (Ubuntu)" ]; then
                if [ ! -d "$HOME/.local/bin/jetbrains-toolbox" ]; then
                    run_with_spinner "Скачивание JetBrains Toolbox" "mkdir -p ~/.local/bin && curl -fsSL 'https://data.services.jetbrains.com/products/download?code=TBA&platform=linux' -o /tmp/toolbox.tar.gz && tar -xzf /tmp/toolbox.tar.gz -C ~/.local/bin --strip-components=1 && rm /tmp/toolbox.tar.gz"
                    xdg-open ~/.local/bin &
                else
                    success "JetBrains Toolbox уже распакован."
                fi
            fi

            if command -v fish &> /dev/null; then
                FISH_PATH=$(which fish)
                if [ "$SHELL" != "$FISH_PATH" ]; then
                    chsh -s "$FISH_PATH"
                    success "Fish установлен как Shell по умолчанию."
                else
                    success "Fish уже активен."
                fi
            else
                warn "Fish не найден. Сначала выполни установку пакетов."
            fi
            
            read -p "Нажми Enter..."
            ;;

        3)
            echo ""
            if [ -f "$HOME/.ssh/id_ed25519" ]; then
                success "Ключ уже существует!"
            else
                read -p " Введите ваш email для GitHub: " GIT_EMAIL
                run_with_spinner "Генерация ключа" "ssh-keygen -t ed25519 -C '$GIT_EMAIL' -f '$HOME/.ssh/id_ed25519' -N '' && eval '\$(ssh-agent -s)' && ssh-add ~/.ssh/id_ed25519"
            fi
            echo -e "\n${MAGENTA}═════════════ ВАШ ПУБЛИЧНЫЙ КЛЮЧ ═════════════${NC}"
            cat ~/.ssh/id_ed25519.pub
            echo -e "${MAGENTA}══════════════════════════════════════════════${NC}"
            read -p " Скопируй ключ и нажми Enter..."
            ;;
            
        4)
            echo ""
            info "Создание симлинков..."
            BACKUP_DIR="$HOME/.config_backup_$(date +%F_%H-%M-%S)"
            mkdir -p "$BACKUP_DIR"
            
            for conf_path in ./configs/*; do
                if [ -d "$conf_path" ] || [ -f "$conf_path" ]; then
                    APP_NAME=$(basename "$conf_path")
                    if [ -e "$HOME/.config/$APP_NAME" ] && [ ! -L "$HOME/.config/$APP_NAME" ]; then
                        mv "$HOME/.config/$APP_NAME" "$BACKUP_DIR/"
                    fi
                    ln -sfn "$(pwd)/configs/$APP_NAME" "$HOME/.config/$APP_NAME"
                    success "Симлинк: $APP_NAME"
                fi
            done
            rmdir "$BACKUP_DIR" 2>/dev/null || warn "Бэкапы старых конфигов лежат в $BACKUP_DIR"
            read -p "Нажми Enter..."
            ;;
            
        5)
            echo ""
            info "Умный сканер ~/.config/"
            
            # Собираем папки в массив
            folders=()
            for d in "$HOME/.config"/*/; do
                [ -d "$d" ] && folders+=("$(basename "$d")")
            done

            if [ ${#folders[@]} -eq 0 ]; then
                error "Папка ~/.config пуста."
                sleep 2
                continue
            fi

            # Вывод списка через select
            PS3=$(echo -e "${YELLOW}Введите номер папки для захвата (или q для отмены): ${NC}")
            select CONF_NAME in "${folders[@]}"; do
                if [ "$REPLY" == "q" ]; then
                    break
                elif [ -n "$CONF_NAME" ]; then
                    if [ -e "$HOME/.config/$CONF_NAME" ] && [ ! -L "$HOME/.config/$CONF_NAME" ]; then
                        mv "$HOME/.config/$CONF_NAME" "./configs/"
                        ln -sfn "$(pwd)/configs/$CONF_NAME" "$HOME/.config/$CONF_NAME"
                        success "Папка '$CONF_NAME' перенесена в репозиторий и заменена симлинком!"
                    elif [ -L "$HOME/.config/$CONF_NAME" ]; then
                        info "Папка '$CONF_NAME' уже под контролем (это симлинк)."
                    fi
                    break
                else
                    error "Неверный выбор."
                fi
            done
            read -p "Нажми Enter..."
            ;;
            
        6)
            PKG_FILE=$([ "$CURRENT_OS" == "Arch" ] && echo "$ARCH_PKG" || echo "$MINT_PKG")
            [ "$CURRENT_OS" == "WSL (Ubuntu)" ] && PKG_FILE="$MINT_PKG"
            
            while true; do
                clear
                echo -e "${CYAN}--- Управление: $PKG_FILE ---${NC}"
                echo " 1) Добавить пакет(ы)"
                echo " 2) Удалить пакет(ы)"
                echo " 3) Показать список"
                echo " 0) Назад"
                read -p " Выбор: " SUB
                
                case $SUB in
                    1) read -p " Имена через пробел: " PKGS
                       for PKG in $PKGS; do grep -Fxq "$PKG" "$PKG_FILE" || echo "$PKG" >> "$PKG_FILE"; done
                       success "Обработано." ;;
                    2) read -p " Имена через пробел: " PKGS
                       for PKG in $PKGS; do sed -i "/^$PKG$/d" "$PKG_FILE"; done
                       success "Обработано." ;;
                    3) echo ""; cat "$PKG_FILE"; echo ""; read -p "Enter..." ;;
                    0) break ;;
                esac
            done
            ;;
            
        7)
            while true; do
                clear
                echo -e "${CYAN}--- Костыли (Скрипты) ---${NC}"
                echo " 1) Создать/Изменить костыль"
                echo " 2) Удалить костыль"
                echo " 3) Список костылей"
                echo " 0) Назад"
                read -p " Выбор: " SUB
                
                case $SUB in
                    1) read -p " Название (например rust_install): " SNAME
                       if [ -n "$SNAME" ]; then
                           FILE="./custom_scripts/${SNAME// /_}.sh"
                           [ ! -f "$FILE" ] && echo -e "#!/bin/bash\n\n# Команды:\n" > "$FILE"
                           ${EDITOR:-nano} "$FILE" && chmod +x "$FILE"
                       fi ;;
                    2) ls -1 ./custom_scripts/ 2>/dev/null | sed 's/\.sh$//'
                       read -p " Имя для удаления: " SNAME
                       [ -f "./custom_scripts/${SNAME}.sh" ] && rm "./custom_scripts/${SNAME}.sh" && success "Удалено." ;;
                    3) echo ""; ls -1 ./custom_scripts/ | sed 's/\.sh$//'; echo ""; read -p "Enter..." ;;
                    0) break ;;
                esac
            done
            ;;
            
        8)
            echo ""
            run_with_spinner "Индексация Git" "git add ."
            read -p " Комментарий: " MSG
            run_with_spinner "Коммит" "git commit -m '${MSG:-Авто-сохранение окружения}'"
            run_with_spinner "Отправка в облако" "git push origin \$(git rev-parse --abbrev-ref HEAD)"
            read -p "Нажми Enter..."
            ;;
            
        0) clear; success "До встречи!"; exit 0 ;;
        *) error "Неизвестная команда"; sleep 1 ;;
    esac
done