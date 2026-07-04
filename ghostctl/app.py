"""
GhostCtl — TUI-панель управления окружением разработчика.
Замена dotfiles-скрипту: то же самое (пакеты, конфиги, шрифты, ssh, git),
но с живыми статусами, реальным прогрессом и безопасным вводом sudo.
"""
from __future__ import annotations

import getpass
import tempfile
from pathlib import Path

from rich.markup import escape as esc
from textual import on, work
from textual.app import App, ComposeResult, SystemCommand
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen, Screen
from textual.theme import Theme
from textual.widgets import (
    Button,
    ContentSwitcher,
    DataTable,
    Footer,
    Header,
    Input,
    Label,
    ListItem,
    ListView,
    ProgressBar,
    RichLog,
    Select,
    SelectionList,
    Static,
    Switch,
    TextArea,
)
from textual.widgets.selection_list import Selection

from . import core

# ==========================================================================
# Тема — Catppuccin Mocha (та же, что в сгенерированном конфиге Ghostty)
# ==========================================================================

MOCHA = Theme(
    name="ghostctl-mocha",
    primary="#89b4fa",
    secondary="#cba6f7",
    warning="#f9e2af",
    error="#f38ba8",
    success="#a6e3a1",
    accent="#f5c2e7",
    foreground="#cdd6f4",
    background="#1e1e2e",
    surface="#313244",
    panel="#181825",
    dark=True,
)

# ==========================================================================
# Модальные окна
# ==========================================================================


class SudoScreen(ModalScreen[str | None]):
    """Просит sudo-пароль. Хранится только в памяти процесса, на диск не пишется."""

    BINDINGS = [("escape", "cancel", "Отмена")]

    def compose(self) -> ComposeResult:
        with Vertical(id="sudo-box"):
            yield Label("🔒 Нужны права sudo", classes="page-title")
            yield Label(
                "Пароль передаётся напрямую процессу sudo и нигде не сохраняется.",
                classes="hint",
            )
            yield Input(placeholder="Пароль", password=True, id="sudo-input")
            with Horizontal(classes="row"):
                yield Button("Подтвердить", variant="primary", id="sudo-ok")
                yield Button("Отмена", id="sudo-cancel")

    def on_mount(self) -> None:
        self.query_one("#sudo-input", Input).focus()

    @on(Input.Submitted, "#sudo-input")
    def _submit(self) -> None:
        self.dismiss(self.query_one("#sudo-input", Input).value)

    @on(Button.Pressed, "#sudo-ok")
    def _ok(self) -> None:
        self.dismiss(self.query_one("#sudo-input", Input).value)

    @on(Button.Pressed, "#sudo-cancel")
    def _cancel(self) -> None:
        self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)


class ConfirmScreen(ModalScreen[bool]):
    """Простое да/нет подтверждение перед разрушительными действиями."""

    BINDINGS = [("escape", "cancel", "Отмена")]

    def __init__(self, question: str) -> None:
        super().__init__()
        self.question = question

    def compose(self) -> ComposeResult:
        with Vertical(id="sudo-box"):
            yield Label("Подтверждение", classes="page-title")
            yield Label(self.question)
            with Horizontal(classes="row"):
                yield Button("Да, удалить", variant="error", id="confirm-yes")
                yield Button("Отмена", id="confirm-no")

    @on(Button.Pressed, "#confirm-yes")
    def _yes(self) -> None:
        self.dismiss(True)

    @on(Button.Pressed, "#confirm-no")
    def _no(self) -> None:
        self.dismiss(False)

    def action_cancel(self) -> None:
        self.dismiss(False)


class ScriptEditScreen(ModalScreen[str | None]):
    """Встроенный редактор для «костылей» (custom_scripts/*.sh)."""

    BINDINGS = [("escape", "cancel", "Отмена")]

    def __init__(self, title: str, content: str = "") -> None:
        super().__init__()
        self._title = title
        self._content = content

    def compose(self) -> ComposeResult:
        with Vertical(id="editor-box"):
            yield Label(self._title, classes="page-title")
            yield TextArea.code_editor(self._content, language="bash", id="editor-area")
            with Horizontal(classes="row"):
                yield Button("💾 Сохранить", variant="primary", id="editor-save")
                yield Button("Отмена", id="editor-cancel")

    def on_mount(self) -> None:
        self.query_one("#editor-area", TextArea).focus()

    @on(Button.Pressed, "#editor-save")
    def _save(self) -> None:
        self.dismiss(self.query_one("#editor-area", TextArea).text)

    @on(Button.Pressed, "#editor-cancel")
    def _cancel(self) -> None:
        self.dismiss(None)

    def action_cancel(self) -> None:
        self.dismiss(None)


# ==========================================================================
# Общая логика запуска shell-команд с живым логом
# ==========================================================================


class RunnerMixin:
    """Подмешивается в страницы, которым нужно гонять shell-команды с логом."""

    def get_log(self) -> RichLog:
        return self.query_one(RichLog)  # type: ignore[attr-defined]

    async def stream(self, command: str, needs_sudo: bool = False) -> int:
        log = self.get_log()
        password = None
        display = command
        if needs_sudo:
            password = await self.app.ensure_sudo()  # type: ignore[attr-defined]
            if password is None:
                log.write("[yellow]Отменено — пароль sudo не введён[/]")
                return 1
            command = core.sudo_wrap(command)
        log.write(f"[dim]$ {esc(display)}[/]")
        code = await core.run_streamed(
            command, lambda line: log.write(esc(line)), sudo_password=password
        )
        if code == 0:
            log.write("[green]✔ готово[/]")
        else:
            log.write(f"[red]✖ код возврата {code}[/]")
        return code


# ==========================================================================
# Страница: Dashboard
# ==========================================================================


class DashboardPage(VerticalScroll):
    def compose(self) -> ComposeResult:
        yield Label("Обзор системы", classes="page-title")
        yield Label("Быстрый статус твоего окружения", classes="page-subtitle")
        with Horizontal(id="dashboard-stats"):
            with Vertical(classes="stat-card"):
                yield Static("—", id="stat-os-v", classes="stat-value")
                yield Static("операционная система", classes="stat-label")
            with Vertical(classes="stat-card"):
                yield Static("—", id="stat-pkgs-v", classes="stat-value")
                yield Static("пакетов в списке", classes="stat-label")
            with Vertical(classes="stat-card"):
                yield Static("—", id="stat-links-v", classes="stat-value")
                yield Static("конфигов слинковано", classes="stat-label")
            with Vertical(classes="stat-card"):
                yield Static("—", id="stat-git-v", classes="stat-value")
                yield Static("git ветка", classes="stat-label")
        with Vertical(classes="card"):
            yield Label("Последние строки лога", classes="card-title")
            yield RichLog(id="dash-log", max_lines=200)
        with Horizontal(classes="row"):
            yield Button("🔄 Обновить", id="dash-refresh")

    def on_mount(self) -> None:
        self.refresh_stats()

    @on(Button.Pressed, "#dash-refresh")
    def _refresh_btn(self) -> None:
        self.refresh_stats()
        self.app.notify("Дашборд обновлён")

    def refresh_stats(self) -> None:
        os_name = core.detect_os()
        self.query_one("#stat-os-v", Static).update(core.OS_LABELS[os_name])

        pkgs = core.read_packages(core.package_file_for(os_name))
        self.query_one("#stat-pkgs-v", Static).update(str(len(pkgs)))

        entries = core.tracked_configs()
        linked = sum(1 for e in entries if e.state == "linked")
        self.query_one("#stat-links-v", Static).update(f"{linked}/{len(entries)}")

        if core.is_git_repo():
            branch = core.git_branch()
            dirty = " •" if core.git_status_short().strip() else ""
            self.query_one("#stat-git-v", Static).update(f"{branch}{dirty}")
        else:
            self.query_one("#stat-git-v", Static).update("нет репо")

        log = self.query_one("#dash-log", RichLog)
        log.clear()
        if core.LOG_FILE.exists():
            lines = core.LOG_FILE.read_text(errors="ignore").splitlines()[-40:]
            for ln in lines:
                log.write(ln)
        else:
            log.write("Лог пуст — ещё ничего не запускалось.")


# ==========================================================================
# Страница: Установка софта
# ==========================================================================


class InstallPage(RunnerMixin, VerticalScroll):
    def compose(self) -> ComposeResult:
        os_name = core.detect_os()
        pkg_file = core.package_file_for(os_name)
        packages = core.read_packages(pkg_file)

        yield Label("Установка софта", classes="page-title")
        yield Label(
            f"Список: {pkg_file.name} · ОС: {core.OS_LABELS[os_name]}",
            classes="page-subtitle",
        )

        with Vertical(classes="card"):
            yield Label("Базовая подготовка системы", classes="card-title")
            yield Label(
                "Обновление репозиториев, база сборки, ключ VSCodium / Flatpak.",
                classes="hint",
            )
            yield Button("⚙️ Базовая подготовка", variant="warning", id="bootstrap-btn")

        with Vertical(classes="card"):
            yield Label("Пакеты из списка", classes="card-title")
            if packages:
                yield SelectionList(
                    *[Selection(p, p, True) for p in packages], id="pkg-selection"
                )
            else:
                yield Label(
                    "Список пуст — добавь пакеты на странице «Списки пакетов».",
                    classes="hint",
                )
            with Horizontal(classes="row"):
                yield Button("Выбрать все", id="select-all-btn")
                yield Button("Снять всё", id="select-none-btn")
                yield Button("📦 Установить выбранное", variant="primary", id="install-btn")

        yield ProgressBar(id="install-progress", show_eta=False)
        yield RichLog(id="install-log", max_lines=500, wrap=True, markup=True)

    def on_mount(self) -> None:
        self.query_one("#install-progress", ProgressBar).display = False

    @on(Button.Pressed, "#select-all-btn")
    def _select_all(self) -> None:
        sel = self.query(SelectionList)
        if sel:
            sel.first(SelectionList).select_all()

    @on(Button.Pressed, "#select-none-btn")
    def _select_none(self) -> None:
        sel = self.query(SelectionList)
        if sel:
            sel.first(SelectionList).deselect_all()

    @on(Button.Pressed, "#bootstrap-btn")
    def _bootstrap(self) -> None:
        self.run_bootstrap()

    @on(Button.Pressed, "#install-btn")
    def _install(self) -> None:
        self.run_install()

    @work(exclusive=True)
    async def run_bootstrap(self) -> None:
        os_name = core.detect_os()
        bar = self.query_one("#install-progress", ProgressBar)
        bar.display = True
        bar.update(total=None)
        if os_name == "arch":
            await self.stream(
                "sed -i 's/^#ParallelDownloads/ParallelDownloads/' /etc/pacman.conf; "
                "grep -q ILoveCandy /etc/pacman.conf || "
                "sed -i '/^\\[options\\]/a ILoveCandy' /etc/pacman.conf; "
                "pacman -Syu --needed --noconfirm base-devel git unzip wget fontconfig",
                needs_sudo=True,
            )
        elif os_name in ("mint", "wsl"):
            await self.stream("apt update", needs_sudo=True)
            await self.stream(
                "DEBIAN_FRONTEND=noninteractive apt install -y "
                "build-essential git curl wget unzip zip nano fontconfig",
                needs_sudo=True,
            )
            if os_name == "mint":
                await self.stream(
                    "apt install -y flatpak && flatpak remote-add --if-not-exists "
                    "flathub https://flathub.org/repo/flathub.flatpakrepo",
                    needs_sudo=True,
                )
        else:
            self.get_log().write("[red]ОС не распознана — базовая подготовка недоступна.[/]")
        bar.display = False

    @work(exclusive=True)
    async def run_install(self) -> None:
        lists = self.query(SelectionList)
        if not lists:
            self.get_log().write("[yellow]Список пакетов пуст.[/]")
            return
        selected = list(lists.first(SelectionList).selected)
        if not selected:
            self.get_log().write("[yellow]Ничего не выбрано.[/]")
            return
        os_name = core.detect_os()
        bar = self.query_one("#install-progress", ProgressBar)
        bar.display = True
        bar.update(total=None)
        pkgs = " ".join(selected)
        cmd = (
            f"pacman -S --needed --noconfirm {pkgs}"
            if os_name == "arch"
            else f"DEBIAN_FRONTEND=noninteractive apt install -y {pkgs}"
        )
        await self.stream(cmd, needs_sudo=True)
        bar.display = False


# ==========================================================================
# Страница: Списки пакетов
# ==========================================================================


class PackagesPage(Vertical):
    def compose(self) -> ComposeResult:
        yield Label("Списки пакетов", classes="page-title")
        yield Label(
            "Отдельные списки для Arch и Mint/WSL — используются на «Установке софта».",
            classes="page-subtitle",
        )
        with Horizontal(classes="row"):
            yield Label("Список: ")
            yield Select(
                [
                    (f"Arch ({core.ARCH_PKG_FILE.name})", "arch"),
                    (f"Mint/WSL ({core.MINT_PKG_FILE.name})", "mint"),
                ],
                value=("arch" if core.detect_os() == "arch" else "mint"),
                id="pkg-file-select",
                allow_blank=False,
            )
        with Vertical(classes="card"):
            with Horizontal(classes="row"):
                yield Input(placeholder="имя-пакета (можно несколько через пробел)", id="pkg-add-input")
                yield Button("➕ Добавить", variant="primary", id="pkg-add-btn")
            yield DataTable(id="pkg-table", cursor_type="row")
            with Horizontal(classes="row"):
                yield Button("🗑️ Удалить выбранное", variant="error", id="pkg-remove-btn")
                yield Static(id="pkg-count", classes="hint")

    def on_mount(self) -> None:
        table = self.query_one("#pkg-table", DataTable)
        table.add_columns("Пакет")
        self.reload_table()

    def current_file(self) -> Path:
        val = self.query_one("#pkg-file-select", Select).value
        return core.ARCH_PKG_FILE if val == "arch" else core.MINT_PKG_FILE

    def reload_table(self) -> None:
        table = self.query_one("#pkg-table", DataTable)
        table.clear()
        pkgs = core.read_packages(self.current_file())
        for p in pkgs:
            try:
                table.add_row(p, key=p)
            except Exception:
                continue
        self.query_one("#pkg-count", Static).update(f"Всего: {len(pkgs)}")

    @on(Select.Changed, "#pkg-file-select")
    def _file_changed(self) -> None:
        self.reload_table()

    @on(Button.Pressed, "#pkg-add-btn")
    def _add(self) -> None:
        inp = self.query_one("#pkg-add-input", Input)
        names = inp.value.split()
        if names:
            core.add_packages(self.current_file(), names)
            inp.value = ""
            self.reload_table()
            self.app.notify(f"Добавлено: {', '.join(names)}")

    @on(Input.Submitted, "#pkg-add-input")
    def _add_submit(self) -> None:
        self._add()

    @on(Button.Pressed, "#pkg-remove-btn")
    def _remove_btn(self) -> None:
        self._remove()

    @work(exclusive=True)
    async def _remove(self) -> None:
        table = self.query_one("#pkg-table", DataTable)
        if table.cursor_row is None:
            return
        try:
            row_key, _ = table.coordinate_to_cell_key(table.cursor_coordinate)
        except Exception:
            return
        pkg_name = row_key.value
        if pkg_name is None:
            return
        ok = await self.app.push_screen_wait(ConfirmScreen(f"Удалить «{pkg_name}» из списка?"))
        if not ok:
            return
        core.remove_packages(self.current_file(), [pkg_name])
        self.reload_table()
        self.app.notify(f"Удалено: {pkg_name}")


# ==========================================================================
# Страница: Окружение (SDKMAN, JetBrains Toolbox, Fish)
# ==========================================================================


class EnvironmentPage(RunnerMixin, VerticalScroll):
    def compose(self) -> ComposeResult:
        os_name = core.detect_os()
        yield Label("Окружение разработчика", classes="page-title")
        yield Label("SDKMAN, JetBrains Toolbox, дефолтный шелл", classes="page-subtitle")

        with Vertical(classes="card"):
            yield Label("SDKMAN (управление версиями JDK)", classes="card-title")
            installed = (Path.home() / ".sdkman").exists()
            yield Static(
                "Статус: [green]установлен[/]" if installed else "Статус: [yellow]не установлен[/]",
                id="sdkman-status",
            )
            yield Button("Установить SDKMAN", id="sdkman-btn")

        if os_name != "wsl":
            with Vertical(classes="card"):
                yield Label("JetBrains Toolbox", classes="card-title")
                tb_installed = (Path.home() / ".local/bin/jetbrains-toolbox").exists()
                yield Static(
                    "Статус: [green]установлен[/]" if tb_installed else "Статус: [yellow]не установлен[/]",
                    id="toolbox-status",
                )
                yield Button("Скачать JetBrains Toolbox", id="toolbox-btn")

        with Vertical(classes="card"):
            yield Label("Fish shell по умолчанию", classes="card-title")
            fish_path = core.which("fish")
            if fish_path:
                yield Static(f"Найден: {fish_path}", classes="hint")
                yield Button("Сделать shell по умолчанию", id="fish-btn")
            else:
                yield Static(
                    "[yellow]fish не найден — поставь его на странице «Установка софта».[/]",
                    classes="hint",
                )

        yield RichLog(id="env-log", max_lines=300, markup=True)

    @on(Button.Pressed, "#sdkman-btn")
    def _sdkman(self) -> None:
        self.run_sdkman()

    @work(exclusive=True)
    async def run_sdkman(self) -> None:
        await self.stream("curl -s 'https://get.sdkman.io?rcupdate=false' | bash")
        ok = (Path.home() / ".sdkman").exists()
        self.query_one("#sdkman-status", Static).update(
            "Статус: [green]установлен[/]" if ok else "Статус: [red]не удалось[/]"
        )

    @on(Button.Pressed, "#toolbox-btn")
    def _toolbox(self) -> None:
        self.run_toolbox()

    @work(exclusive=True)
    async def run_toolbox(self) -> None:
        tmp = tempfile.mktemp()
        cmd = (
            "mkdir -p ~/.local/bin && curl -fsSL "
            "'https://data.services.jetbrains.com/products/download?code=TBA&platform=linux' "
            f"-o {tmp} && [ -s {tmp} ] && tar -xzf {tmp} -C ~/.local/bin --strip-components=1 "
            f"&& rm -f {tmp}"
        )
        await self.stream(cmd)
        ok = (Path.home() / ".local/bin/jetbrains-toolbox").exists()
        self.query_one("#toolbox-status", Static).update(
            "Статус: [green]установлен[/]" if ok else "Статус: [red]не удалось[/]"
        )

    @on(Button.Pressed, "#fish-btn")
    def _fish(self) -> None:
        self.run_fish()

    @work(exclusive=True)
    async def run_fish(self) -> None:
        fish_path = core.which("fish")
        if not fish_path:
            self.get_log().write("[red]fish не найден.[/]")
            return
        user = getpass.getuser()
        await self.stream(f"chsh -s {fish_path} {user}", needs_sudo=True)


# ==========================================================================
# Страница: Шрифт
# ==========================================================================


class FontPage(RunnerMixin, VerticalScroll):
    def compose(self) -> ComposeResult:
        yield Label("Шрифт JetBrainsMono Nerd Font", classes="page-title")
        yield Label("Качает последний релиз и ставит в ~/.local/share/fonts", classes="page-subtitle")
        with Vertical(classes="card"):
            installed = (Path.home() / ".local/share/fonts/JetBrainsMono").exists()
            yield Static(
                "Статус: [green]уже установлен[/]" if installed else "Статус: [yellow]не установлен[/]",
                id="font-status",
            )
            yield Button("🔤 Установить шрифт", variant="primary", id="font-btn")
        yield RichLog(id="font-log", max_lines=300, markup=True)

    @on(Button.Pressed, "#font-btn")
    def _install(self) -> None:
        self.run_install_font()

    @work(exclusive=True)
    async def run_install_font(self) -> None:
        tmp = tempfile.mktemp(suffix=".zip")
        fonts_dir = Path.home() / ".local/share/fonts/JetBrainsMono"
        cmd = (
            f"mkdir -p {fonts_dir} && "
            f"wget -qO {tmp} https://github.com/ryanoasis/nerd-fonts/releases/latest/download/JetBrainsMono.zip && "
            f"[ -s {tmp} ] && unzip -q -o {tmp} -d {fonts_dir} && rm -f {tmp} && fc-cache -f"
        )
        code = await self.stream(cmd)
        if code == 0:
            self.query_one("#font-status", Static).update("Статус: [green]установлен[/]")
            self.app.notify("Шрифт установлен ✔")


# ==========================================================================
# Страница: Ghostty
# ==========================================================================


class GhosttyPage(RunnerMixin, VerticalScroll):
    def compose(self) -> ComposeResult:
        yield Label("Ghostty — конфиг и тема", classes="page-title")
        yield Label(
            "Генерирует ./configs/ghostty/config и может сразу его применить",
            classes="page-subtitle",
        )

        with Vertical(classes="card"):
            with Horizontal(classes="row"):
                yield Label("Тема: ")
                yield Select(
                    [(t, t) for t in core.GHOSTTY_THEMES],
                    value="catppuccin-mocha",
                    id="ghostty-theme",
                    allow_blank=False,
                )
            with Horizontal(classes="row"):
                yield Label("Размер шрифта: ")
                yield Input(value="11", id="ghostty-fontsize")
            with Horizontal(classes="row"):
                yield Label("Прозрачность (0–1): ")
                yield Input(value="0.85", id="ghostty-opacity")
            with Horizontal(classes="row"):
                yield Label("Блюр: ")
                yield Input(value="20", id="ghostty-blur")
            with Horizontal(classes="row"):
                yield Switch(value=True, id="ghostty-fish")
                yield Label("Использовать fish, если найден")

        with Vertical(classes="card"):
            yield Label("Превью конфига", classes="card-title")
            yield Static(id="ghostty-preview")

        with Horizontal(classes="row"):
            yield Button("⬇️ Скачать тему", id="ghostty-theme-btn")
            yield Button("💾 Сохранить и применить", variant="primary", id="ghostty-save-btn")
        yield RichLog(id="ghostty-log", max_lines=200, markup=True)

    def on_mount(self) -> None:
        self.update_preview()

    def current_opts(self) -> core.GhosttyOptions:
        def _f(id_: str, cast, default):
            try:
                return cast(self.query_one(f"#{id_}", Input).value)
            except Exception:
                return default

        return core.GhosttyOptions(
            font_size=_f("ghostty-fontsize", int, 11),
            opacity=_f("ghostty-opacity", float, 0.85),
            blur=_f("ghostty-blur", int, 20),
            theme=self.query_one("#ghostty-theme", Select).value,
            use_fish=self.query_one("#ghostty-fish", Switch).value,
        )

    @on(Input.Changed)
    @on(Select.Changed)
    @on(Switch.Changed)
    def update_preview(self) -> None:
        try:
            text = core.generate_ghostty_config(self.current_opts())
            self.query_one("#ghostty-preview", Static).update(text)
        except Exception:
            pass

    @on(Button.Pressed, "#ghostty-theme-btn")
    def _dl_theme(self) -> None:
        self.download_theme()

    @work(exclusive=True)
    async def download_theme(self) -> None:
        opts = self.current_opts()
        core.GHOSTTY_THEME_DIR.mkdir(parents=True, exist_ok=True)
        url = core.GHOSTTY_THEME_URLS[opts.theme]
        dest = core.GHOSTTY_THEME_DIR / opts.theme
        await self.stream(f"wget -q {url} -O {dest} && [ -s {dest} ]")

    @on(Button.Pressed, "#ghostty-save-btn")
    def _save(self) -> None:
        self.save_and_apply()

    @work(exclusive=True)
    async def save_and_apply(self) -> None:
        opts = self.current_opts()
        path = core.write_ghostty_config(opts)
        self.get_log().write(f"[green]Записано: {esc(str(path))}[/]")
        ok, msg = core.apply_symlink("ghostty")
        self.get_log().write(("[green]" if ok else "[yellow]") + esc(msg) + "[/]")
        self.app.notify(msg, severity="information" if ok else "warning")


# ==========================================================================
# Страница: Симлинки конфигов
# ==========================================================================


class ConfigsPage(Vertical):
    STATE_BADGES = {
        "linked": "[green]● слинковано[/]",
        "missing": "[yellow]○ не слинковано[/]",
        "conflict": "[red]▲ конфликт: обычная папка[/]",
        "wrong-target": "[red]▲ ведёт не туда[/]",
    }

    def compose(self) -> ComposeResult:
        yield Label("Симлинки конфигов", classes="page-title")
        yield Label("./configs/<имя>  ⇄  ~/.config/<имя>", classes="page-subtitle")

        with Vertical(classes="card"):
            yield Label("Отслеживаемые конфиги", classes="card-title")
            yield DataTable(id="configs-table", cursor_type="row")
            with Horizontal(classes="row"):
                yield Button("🔗 Применить выбранный", variant="primary", id="apply-btn")
                yield Button("✂️ Снять симлинк", variant="error", id="unlink-btn")
                yield Button("🔄 Обновить", id="configs-refresh-btn")

        with Vertical(classes="card"):
            yield Label("Захватить из ~/.config", classes="card-title")
            yield Select([], id="capture-select", allow_blank=True, prompt="Выбери папку")
            yield Button("📤 Захватить", id="capture-btn")

        yield Static(id="configs-msg", classes="hint")

    def on_mount(self) -> None:
        self.reload()

    def reload(self) -> None:
        table = self.query_one("#configs-table", DataTable)
        table.clear(columns=True)
        table.add_columns("Имя", "Статус")
        for entry in core.tracked_configs():
            table.add_row(entry.name, self.STATE_BADGES[entry.state], key=entry.name)

        select = self.query_one("#capture-select", Select)
        select.set_options([(name, name) for name in core.untracked_config_dirs()])

    @on(Button.Pressed, "#configs-refresh-btn")
    def _refresh(self) -> None:
        self.reload()

    @on(Button.Pressed, "#apply-btn")
    def _apply(self) -> None:
        name = self._selected_name()
        if not name:
            return
        ok, msg = core.apply_symlink(name)
        self._msg(ok, msg)
        self.reload()

    @on(Button.Pressed, "#unlink-btn")
    def _unlink_btn(self) -> None:
        self._unlink()

    @work(exclusive=True)
    async def _unlink(self) -> None:
        name = self._selected_name()
        if not name:
            return
        ok = await self.app.push_screen_wait(ConfirmScreen(f"Снять симлинк «{name}»?"))
        if not ok:
            return
        ok, msg = core.remove_symlink(name)
        self._msg(ok, msg)
        self.reload()

    @on(Button.Pressed, "#capture-btn")
    def _capture(self) -> None:
        select = self.query_one("#capture-select", Select)
        name = select.value
        if not name or name is Select.BLANK:
            return
        ok, msg = core.capture_config(str(name))
        self._msg(ok, msg)
        self.reload()

    def _selected_name(self) -> str | None:
        table = self.query_one("#configs-table", DataTable)
        if table.cursor_row is None:
            return None
        try:
            row_key, _ = table.coordinate_to_cell_key(table.cursor_coordinate)
        except Exception:
            return None
        return row_key.value

    def _msg(self, ok: bool, msg: str) -> None:
        style = "green" if ok else "yellow"
        self.query_one("#configs-msg", Static).update(f"[{style}]{esc(msg)}[/]")
        self.app.notify(msg, severity="information" if ok else "warning")


# ==========================================================================
# Страница: Костыли (кастомные скрипты)
# ==========================================================================


class ScriptsPage(RunnerMixin, Vertical):
    def compose(self) -> ComposeResult:
        yield Label("Костыли (кастомные bash-скрипты)", classes="page-title")
        yield Label(
            "Живут в ./custom_scripts — можно гонять вручную здесь.",
            classes="page-subtitle",
        )
        with Vertical(classes="card"):
            yield DataTable(id="scripts-table", cursor_type="row")
            with Horizontal(classes="row"):
                yield Input(placeholder="имя нового скрипта", id="script-name-input")
                yield Button("➕ Создать", id="script-new-btn")
            with Horizontal(classes="row"):
                yield Button("✏️ Редактировать", id="script-edit-btn")
                yield Button("▶️ Запустить", variant="primary", id="script-run-btn")
                yield Button("🗑️ Удалить", variant="error", id="script-delete-btn")
        yield RichLog(id="scripts-log", max_lines=300, markup=True)

    def on_mount(self) -> None:
        self.reload()

    def reload(self) -> None:
        table = self.query_one("#scripts-table", DataTable)
        table.clear(columns=True)
        table.add_columns("Скрипт")
        for f in sorted(core.SCRIPTS_DIR.glob("*.sh")):
            table.add_row(f.stem, key=f.stem)

    def _selected(self) -> str | None:
        table = self.query_one("#scripts-table", DataTable)
        if table.cursor_row is None:
            return None
        try:
            row_key, _ = table.coordinate_to_cell_key(table.cursor_coordinate)
        except Exception:
            return None
        return row_key.value

    @on(Button.Pressed, "#script-new-btn")
    def _new(self) -> None:
        inp = self.query_one("#script-name-input", Input)
        name = inp.value.strip().replace(" ", "_")
        if not name:
            return
        path = core.SCRIPTS_DIR / f"{name}.sh"
        if not path.exists():
            path.write_text("#!/bin/bash\n\n# Команды:\n")
            path.chmod(0o755)
        inp.value = ""
        self.reload()
        self._open_editor(name)

    @on(Button.Pressed, "#script-edit-btn")
    def _edit(self) -> None:
        name = self._selected()
        if name:
            self._open_editor(name)

    def _open_editor(self, name: str) -> None:
        path = core.SCRIPTS_DIR / f"{name}.sh"
        content = path.read_text() if path.exists() else "#!/bin/bash\n\n"

        def _on_close(result: str | None) -> None:
            if result is not None:
                path.write_text(result)
                path.chmod(0o755)
                self.app.notify(f"Скрипт {name} сохранён")
                self.reload()

        self.app.push_screen(ScriptEditScreen(f"Редактирование: {name}.sh", content), _on_close)

    @on(Button.Pressed, "#script-run-btn")
    def _run(self) -> None:
        name = self._selected()
        if name:
            self.run_script(name)

    @work(exclusive=True)
    async def run_script(self, name: str) -> None:
        path = core.SCRIPTS_DIR / f"{name}.sh"
        await self.stream(f"bash {path}")

    @on(Button.Pressed, "#script-delete-btn")
    def _delete_btn(self) -> None:
        self._delete()

    @work(exclusive=True)
    async def _delete(self) -> None:
        name = self._selected()
        if not name:
            return
        ok = await self.app.push_screen_wait(ConfirmScreen(f"Удалить скрипт «{name}»?"))
        if not ok:
            return
        path = core.SCRIPTS_DIR / f"{name}.sh"
        if path.exists():
            path.unlink()
        self.reload()
        self.app.notify(f"Удалено: {name}")


# ==========================================================================
# Страница: SSH
# ==========================================================================


class SshPage(RunnerMixin, Vertical):
    def compose(self) -> ComposeResult:
        yield Label("SSH-ключ для GitHub", classes="page-title")
        exists = core.ssh_key_exists()
        yield Label("Ключ уже сгенерирован" if exists else "Ключа пока нет", classes="page-subtitle")

        with Vertical(classes="card", id="ssh-body"):
            if not exists:
                yield Input(placeholder="email для ключа", id="ssh-email")
                yield Button("🔑 Сгенерировать ключ", variant="primary", id="ssh-gen-btn")
            else:
                pub = core.read_pubkey() or ""
                yield Label("Публичный ключ:", classes="card-title")
                yield TextArea(pub, read_only=True, id="ssh-pubkey")
                yield Label(
                    "Чтобы ключ подхватился в текущей сессии шелла:\n"
                    "eval $(ssh-agent -s) && ssh-add ~/.ssh/id_ed25519",
                    classes="hint",
                )

        yield RichLog(id="ssh-log", max_lines=200, markup=True)

    @on(Button.Pressed, "#ssh-gen-btn")
    def _gen(self) -> None:
        email = self.query_one("#ssh-email", Input).value.strip()
        if email:
            self.generate(email)

    @work(exclusive=True)
    async def generate(self, email: str) -> None:
        key = core.SSH_KEY
        cmd = f"ssh-keygen -t ed25519 -C '{email}' -f '{key}' -N ''"
        code = await self.stream(cmd)
        if code == 0:
            self.app.notify("Ключ создан ✔")
            await self.recompose()


# ==========================================================================
# Страница: Git
# ==========================================================================


class GitPage(RunnerMixin, Vertical):
    def compose(self) -> ComposeResult:
        yield Label("Git — сохранить магию", classes="page-title")
        is_repo = core.is_git_repo()
        branch = core.git_branch() if is_repo else "—"
        yield Label(
            f"Ветка: {branch}" if is_repo else "Это не git-репозиторий", classes="page-subtitle"
        )

        if is_repo:
            with Vertical(classes="card"):
                yield Label("git status --porcelain", classes="card-title")
                yield Static(core.git_status_short() or "Нет изменений", id="git-status-view")
            with Vertical(classes="card"):
                yield Input(placeholder="комментарий коммита", id="git-msg")
                with Horizontal(classes="row"):
                    yield Button("🚀 Commit & Push", variant="primary", id="git-push-btn")
                    yield Button("🔄 Обновить статус", id="git-refresh-btn")
            yield RichLog(id="git-log", max_lines=300, markup=True)
        else:
            yield Label(
                "Инициализируй git в этой папке (git init), чтобы включить эту вкладку.",
                classes="hint",
            )

    @on(Button.Pressed, "#git-refresh-btn")
    def _refresh(self) -> None:
        self.query_one("#git-status-view", Static).update(core.git_status_short() or "Нет изменений")

    @on(Button.Pressed, "#git-push-btn")
    def _push(self) -> None:
        msg = self.query_one("#git-msg", Input).value.strip() or "Авто-сохранение окружения"
        self.run_push(msg)

    @work(exclusive=True)
    async def run_push(self, msg: str) -> None:
        await self.stream("git add .")
        await self.stream(f"git commit -m {msg!r}")
        branch = core.git_branch()
        await self.stream(f"git push origin {branch}")
        self._refresh()


# ==========================================================================
# Страница: Первый запуск — минимальный Arch -> рабочий стол
# ==========================================================================


class BootstrapPage(RunnerMixin, VerticalScroll):
    """Для системы, поставленной archinstall без окружения: DE, дисплей-менеджер, GPU."""

    def compose(self) -> ComposeResult:
        yield Label("Первый запуск: минимальный Arch → рабочий стол", classes="page-title")
        yield Label(
            "Проверяет, стоит ли DE, и ставит его вместе с драйверами, если нет.",
            classes="page-subtitle",
        )

        with Vertical(classes="card"):
            yield Label("Текущее состояние", classes="card-title")
            yield Static(id="bootstrap-status")
            yield Button("🔄 Проверить заново", id="bootstrap-check-btn")

        with Vertical(classes="card"):
            yield Label("Окружение рабочего стола", classes="card-title")
            with Horizontal(classes="row"):
                yield Label("DE: ")
                yield Select(
                    [(m["label"], k) for k, m in core.DESKTOP_ENVIRONMENTS.items()],
                    value="kde",
                    id="bootstrap-de-select",
                    allow_blank=False,
                )
            yield Label(
                "Поставит xorg, выбранное DE, дисплей-менеджер и включит его как сервис.",
                classes="hint",
            )
            yield Button("🖥️ Установить DE", variant="primary", id="bootstrap-de-btn")

        with Vertical(classes="card"):
            yield Label("Видеодрайверы", classes="card-title")
            yield Static(id="bootstrap-gpu-label")
            yield Button("🎮 Установить драйверы GPU", id="bootstrap-gpu-btn")

        with Vertical(classes="card"):
            yield Label("Сеть", classes="card-title")
            yield Static(id="bootstrap-net-label")
            yield Button("📶 Включить NetworkManager", id="bootstrap-net-btn")

        yield RichLog(id="bootstrap-log", max_lines=400, markup=True)

    def on_mount(self) -> None:
        self.refresh_status()

    @on(Button.Pressed, "#bootstrap-check-btn")
    def _check(self) -> None:
        self.refresh_status()

    def refresh_status(self) -> None:
        de = core.detect_installed_de()
        xorg = core.pacman_installed("xorg-server")
        nm_enabled = core.systemd_enabled("NetworkManager.service")
        gpu = core.detect_gpu()

        de_line = (
            f"[green]{core.DESKTOP_ENVIRONMENTS[de]['label']} установлен[/]"
            if de
            else "[yellow]DE не найдено[/]"
        )
        xorg_line = "[green]Xorg есть[/]" if xorg else "[yellow]Xorg не установлен[/]"
        self.query_one("#bootstrap-status", Static).update(f"{xorg_line}\n{de_line}")

        gpu_label = {"nvidia": "NVIDIA", "amd": "AMD", "intel": "Intel"}.get(gpu, "не определена")
        self.query_one("#bootstrap-gpu-label", Static).update(f"Видеокарта: {gpu_label}")

        self.query_one("#bootstrap-net-label", Static).update(
            "NetworkManager: [green]включён[/]" if nm_enabled else "NetworkManager: [yellow]выключен/не установлен[/]"
        )

    @on(Button.Pressed, "#bootstrap-de-btn")
    def _install_de(self) -> None:
        de_key = self.query_one("#bootstrap-de-select", Select).value
        self.run_install_de(str(de_key))

    @work(exclusive=True)
    async def run_install_de(self, de_key: str) -> None:
        meta = core.DESKTOP_ENVIRONMENTS[de_key]
        already = core.detect_installed_de()
        if already == de_key:
            ok = await self.app.push_screen_wait(
                ConfirmScreen(f"{meta['label']} уже похоже установлен. Всё равно продолжить?")
            )
            if not ok:
                return
        await self.stream(
            "pacman -Syu --needed --noconfirm xorg-server xorg-xinit networkmanager "
            f"{meta['install_pkgs']}",
            needs_sudo=True,
        )
        await self.stream(f"systemctl enable {meta['display_manager']}.service", needs_sudo=True)
        await self.stream("systemctl enable NetworkManager.service", needs_sudo=True)
        self.get_log().write(
            f"[cyan]Готово. Перезагрузи систему (reboot), чтобы зашёл {meta['display_manager']}.[/]"
        )
        self.refresh_status()

    @on(Button.Pressed, "#bootstrap-gpu-btn")
    def _install_gpu(self) -> None:
        self.run_install_gpu()

    @work(exclusive=True)
    async def run_install_gpu(self) -> None:
        gpu = core.detect_gpu()
        pkgs = core.GPU_DRIVER_PKGS.get(gpu, core.GPU_DRIVER_PKGS["unknown"])
        if gpu == "unknown":
            self.get_log().write(
                "[yellow]Видеокарта не распознана по lspci — поставлю только базовый mesa.[/]"
            )
        else:
            self.get_log().write(f"[dim]Определена видеокарта: {gpu}[/]")
        await self.stream(f"pacman -S --needed --noconfirm {pkgs}", needs_sudo=True)
        self.refresh_status()

    @on(Button.Pressed, "#bootstrap-net-btn")
    def _install_net(self) -> None:
        self.run_enable_net()

    @work(exclusive=True)
    async def run_enable_net(self) -> None:
        await self.stream("pacman -S --needed --noconfirm networkmanager", needs_sudo=True)
        await self.stream("systemctl enable --now NetworkManager.service", needs_sudo=True)
        self.refresh_status()


# ==========================================================================
# Страница: Cinnamon (только Mint)
# ==========================================================================


class CinnamonPage(RunnerMixin, Vertical):
    def compose(self) -> ComposeResult:
        yield Label("Cinnamon: строгий минимализм", classes="page-title")
        yield Label("Arc-Dark + Papirus, кнопки справа, без Plank", classes="page-subtitle")
        with Vertical(classes="card"):
            yield Label(
                "Ставит темы через apt и переключает их через gsettings. "
                "После применения перезапусти Cinnamon вручную (Alt+F2 → r).",
                classes="hint",
            )
            yield Button("🎨 Активировать", variant="primary", id="cinnamon-btn")
        yield RichLog(id="cinnamon-log", max_lines=200, markup=True)

    @on(Button.Pressed, "#cinnamon-btn")
    def _activate(self) -> None:
        self.run_theme()

    @work(exclusive=True)
    async def run_theme(self) -> None:
        await self.stream(
            "DEBIAN_FRONTEND=noninteractive apt install -y arc-theme papirus-icon-theme",
            needs_sudo=True,
        )
        await self.stream("rm -f ~/.config/autostart/plank.desktop; killall plank 2>/dev/null || true")
        await self.stream(
            "gsettings set org.cinnamon.desktop.interface gtk-theme 'Arc-Dark' && "
            "gsettings set org.cinnamon.theme name 'Arc-Dark' && "
            "gsettings set org.cinnamon.desktop.interface icon-theme 'Papirus-Dark' && "
            "gsettings set org.cinnamon.desktop.wm.preferences button-layout ':minimize,maximize,close'"
        )
        self.get_log().write("[cyan]Готово. Перезапусти Cinnamon вручную: Alt+F2 → r[/]")


# ==========================================================================
# Навигация и главное приложение
# ==========================================================================

NAV_ITEMS: list[tuple[str, str]] = [
    ("dashboard", "🏠 Dashboard"),
    ("bootstrap", "🖥️ Первый запуск (DE)"),
    ("install", "📦 Установка софта"),
    ("packages", "📝 Списки пакетов"),
    ("environment", "💻 Окружение"),
    ("font", "🔤 Шрифт"),
    ("ghostty", "👻 Ghostty"),
    ("cinnamon", "🎨 Cinnamon"),
    ("configs", "🔗 Симлинки"),
    ("scripts", "🛠️ Костыли"),
    ("ssh", "🔑 SSH"),
    ("git", "🚀 Git"),
]

PAGE_CLASSES = {
    "dashboard": DashboardPage,
    "bootstrap": BootstrapPage,
    "install": InstallPage,
    "packages": PackagesPage,
    "environment": EnvironmentPage,
    "font": FontPage,
    "ghostty": GhosttyPage,
    "cinnamon": CinnamonPage,
    "configs": ConfigsPage,
    "scripts": ScriptsPage,
    "ssh": SshPage,
    "git": GitPage,
}


class GhostCtlApp(App):
    CSS_PATH = "ghostctl.tcss"
    TITLE = "👻 GhostCtl"
    BINDINGS = [("q", "quit", "Выход")]

    def __init__(self) -> None:
        super().__init__()
        core.ensure_dirs()
        self.os_name = core.detect_os()
        self._sudo_password: str | None = None

    def _visible_nav(self) -> list[tuple[str, str]]:
        items = []
        for pid, label in NAV_ITEMS:
            if pid == "cinnamon" and self.os_name != "mint":
                continue
            if pid == "bootstrap" and self.os_name != "arch":
                continue
            items.append((pid, label))
        return items

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal(id="body"):
            with ListView(id="sidebar"):
                for page_id, label in self._visible_nav():
                    yield ListItem(Label(label), id=f"nav-{page_id}")
            with ContentSwitcher(id="content", initial="dashboard"):
                for page_id, _ in self._visible_nav():
                    yield PAGE_CLASSES[page_id](id=page_id)
        yield Footer()

    def on_mount(self) -> None:
        self.register_theme(MOCHA)
        self.theme = "ghostctl-mocha"
        self.sub_title = core.OS_LABELS[self.os_name]
        missing = core.missing_core_tools()
        if missing:
            self.notify(
                "Не найдены утилиты: " + ", ".join(missing), severity="warning", timeout=8
            )

    @on(ListView.Selected, "#sidebar")
    def _nav(self, event: ListView.Selected) -> None:
        item_id = event.item.id or ""
        if item_id.startswith("nav-"):
            self.query_one("#content", ContentSwitcher).current = item_id.removeprefix("nav-")

    async def ensure_sudo(self) -> str | None:
        if self._sudo_password is None:
            self._sudo_password = await self.push_screen_wait(SudoScreen())
        return self._sudo_password

    def action_goto(self, page_id: str) -> None:
        self.query_one("#content", ContentSwitcher).current = page_id

    def get_system_commands(self, screen: Screen):
        yield from super().get_system_commands(screen)
        for page_id, label in self._visible_nav():
            yield SystemCommand(
                f"Перейти: {label}",
                f"Открыть страницу «{label}»",
                lambda pid=page_id: self.action_goto(pid),
            )
        yield SystemCommand(
            "Забыть sudo-пароль",
            "Стереть пароль sudo, сохранённый в памяти на эту сессию",
            self._forget_sudo,
        )

    def _forget_sudo(self) -> None:
        self._sudo_password = None
        self.notify("Пароль sudo забыт")


def main() -> None:
    GhostCtlApp().run()


if __name__ == "__main__":
    main()
