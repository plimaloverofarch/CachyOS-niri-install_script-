# GhostCtl

TUI-панель для управления окружением разработчика (Arch / Mint / WSL).
Замена старому bash-скрипту: живые статусы, реальный прогресс, безопасный ввод sudo.

## Установка

```bash
pip install -r requirements.txt --break-system-packages
python3 -m ghostctl.app
```

Запускать из папки, где лежат (или появятся) `configs/`, `custom_scripts/`,
`arch_packages.txt`, `mint_packages.txt` — как и со старым setup.sh.

## Что нового

- **Первый запуск (DE)** — только на Arch. Проверяет, стоит ли Xorg и DE
  (KDE/GNOME/XFCE/Cinnamon), ставит выбранное окружение + display manager
  + NetworkManager, определяет видеокарту (`lspci`) и ставит нужные драйверы
  (nvidia/amd/intel). Ровно то, чего не хватает после `archinstall` без
  окружения.
- Sudo-пароль спрашивается один раз за сессию через модалку и подаётся в
  `sudo -S` напрямую в stdin — нигде не сохраняется на диск.
- Все долгие команды идут через `asyncio.create_subprocess_shell` с живым
  логом, а не через фейковый спиннер поверх `eval`.
- Списки пакетов, симлинки конфигов и custom_scripts полностью совместимы
  с форматом старого `setup.sh` — можно использовать оба инструмента на
  одной и той же папке.

## Структура

- `ghostctl/core.py` — вся системная логика (без Textual), можно тестировать отдельно.
- `ghostctl/app.py` — UI на Textual.
- `ghostctl/ghostctl.tcss` — тема Catppuccin Mocha.
