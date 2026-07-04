"""
core.py — вся системная логика GhostCtl, отделённая от интерфейса.
Ничего здесь не импортирует Textual: это можно было бы гонять и как
обычный CLI-скрипт или тестировать без UI вообще.
"""
from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable, Literal

# ==========================================================================
# Пути и константы
# ==========================================================================

APP_DIR = Path.cwd()
CONFIGS_DIR = APP_DIR / "configs"
SCRIPTS_DIR = APP_DIR / "custom_scripts"
ARCH_PKG_FILE = APP_DIR / "arch_packages.txt"
MINT_PKG_FILE = APP_DIR / "mint_packages.txt"
LOG_FILE = Path.home() / ".ghostctl.log"
GHOSTTY_CONFIG = CONFIGS_DIR / "ghostty" / "config"
GHOSTTY_THEME_DIR = CONFIGS_DIR / "ghostty" / "themes"
SSH_KEY = Path.home() / ".ssh" / "id_ed25519"

OSName = Literal["arch", "mint", "wsl", "unknown"]

LogFn = Callable[[str], None]


def ensure_dirs() -> None:
    CONFIGS_DIR.mkdir(parents=True, exist_ok=True)
    SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    ARCH_PKG_FILE.touch(exist_ok=True)
    MINT_PKG_FILE.touch(exist_ok=True)


# ==========================================================================
# Определение ОС
# ==========================================================================

def detect_os() -> OSName:
    try:
        if "microsoft" in Path("/proc/version").read_text(errors="ignore").lower():
            return "wsl"
    except OSError:
        pass
    if Path("/etc/arch-release").exists():
        return "arch"
    if Path("/etc/debian_version").exists() or Path("/etc/lsb-release").exists():
        return "mint"
    return "unknown"


OS_LABELS: dict[OSName, str] = {
    "arch": "Arch Linux",
    "mint": "Linux Mint",
    "wsl": "WSL (Ubuntu)",
    "unknown": "Неизвестная ОС",
}


def package_file_for(os_name: OSName) -> Path:
    return ARCH_PKG_FILE if os_name == "arch" else MINT_PKG_FILE


def which(binary: str) -> str | None:
    return shutil.which(binary)


def missing_core_tools() -> list[str]:
    return [t for t in ("curl", "wget", "git", "unzip") if which(t) is None]


# ==========================================================================
# Bootstrap "минимальный Arch -> рабочий стол"
# ==========================================================================

DESKTOP_ENVIRONMENTS: dict[str, dict] = {
    "kde": {
        "label": "KDE Plasma",
        "check_pkgs": ["plasma-meta", "plasma-desktop"],
        "install_pkgs": "plasma-meta konsole dolphin sddm",
        "display_manager": "sddm",
    },
    "gnome": {
        "label": "GNOME",
        "check_pkgs": ["gnome-shell"],
        "install_pkgs": "gnome gnome-tweaks gdm",
        "display_manager": "gdm",
    },
    "xfce": {
        "label": "XFCE",
        "check_pkgs": ["xfce4-session"],
        "install_pkgs": "xfce4 xfce4-goodies lightdm lightdm-gtk-greeter",
        "display_manager": "lightdm",
    },
    "cinnamon": {
        "label": "Cinnamon",
        "check_pkgs": ["cinnamon"],
        "install_pkgs": "cinnamon lightdm lightdm-gtk-greeter",
        "display_manager": "lightdm",
    },
}

GPU_DRIVER_PKGS: dict[str, str] = {
    "nvidia": "nvidia nvidia-utils nvidia-settings lib32-nvidia-utils",
    "amd": "mesa vulkan-radeon xf86-video-amdgpu lib32-mesa",
    "intel": "mesa vulkan-intel xf86-video-intel lib32-mesa",
    "unknown": "mesa",
}


def pacman_installed(pkg: str) -> bool:
    try:
        return subprocess.run(
            ["pacman", "-Qi", pkg], capture_output=True, timeout=5
        ).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def detect_installed_de() -> str | None:
    for key, meta in DESKTOP_ENVIRONMENTS.items():
        if any(pacman_installed(p) for p in meta["check_pkgs"]):
            return key
    return None


def detect_gpu() -> str:
    try:
        out = subprocess.run(
            ["lspci"], capture_output=True, text=True, timeout=5
        ).stdout.lower()
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    if "nvidia" in out:
        return "nvidia"
    if "amd" in out or "radeon" in out or "advanced micro devices" in out:
        return "amd"
    if "intel" in out and "vga" in out:
        return "intel"
    return "unknown"


def systemd_enabled(unit: str) -> bool:
    try:
        out = subprocess.run(
            ["systemctl", "is-enabled", unit], capture_output=True, text=True, timeout=5
        )
        return out.stdout.strip() == "enabled"
    except (OSError, subprocess.SubprocessError):
        return False


# ==========================================================================
# Список пакетов (arch_packages.txt / mint_packages.txt)
# ==========================================================================

def read_packages(path: Path) -> list[str]:
    if not path.exists():
        return []
    seen: set[str] = set()
    result: list[str] = []
    for ln in path.read_text().splitlines():
        name = ln.strip()
        if name and name not in seen:
            seen.add(name)
            result.append(name)
    return result


def write_packages(path: Path, packages: list[str]) -> None:
    ordered = sorted(dict.fromkeys(p.strip() for p in packages if p.strip()))
    path.write_text("\n".join(ordered) + ("\n" if ordered else ""))


def add_packages(path: Path, names: list[str]) -> list[str]:
    current = read_packages(path)
    for n in names:
        n = n.strip()
        if n and n not in current:
            current.append(n)
    write_packages(path, current)
    return read_packages(path)


def remove_packages(path: Path, names: list[str]) -> list[str]:
    names_set = {n.strip() for n in names}
    current = [p for p in read_packages(path) if p not in names_set]
    write_packages(path, current)
    return current


# ==========================================================================
# Симлинки конфигов (./configs/<name> <-> ~/.config/<name>)
# ==========================================================================

SymlinkState = Literal["linked", "missing", "conflict", "wrong-target"]


@dataclass
class ConfigEntry:
    name: str
    source: Path
    target: Path
    state: SymlinkState


def tracked_configs() -> list[ConfigEntry]:
    entries: list[ConfigEntry] = []
    if not CONFIGS_DIR.exists():
        return entries
    for src in sorted(CONFIGS_DIR.iterdir()):
        name = src.name
        target = Path.home() / ".config" / name
        if not target.exists() and not target.is_symlink():
            state: SymlinkState = "missing"
        elif target.is_symlink():
            state = "linked" if target.resolve() == src.resolve() else "wrong-target"
        else:
            state = "conflict"
        entries.append(ConfigEntry(name=name, source=src, target=target, state=state))
    return entries


def untracked_config_dirs() -> list[str]:
    """Папки в ~/.config, которые ещё не под контролем GhostCtl."""
    home_cfg = Path.home() / ".config"
    if not home_cfg.exists():
        return []
    tracked_names = {e.name for e in tracked_configs()}
    out = []
    for d in sorted(home_cfg.iterdir()):
        if d.is_dir() and not d.is_symlink() and d.name not in tracked_names:
            out.append(d.name)
    return out


def apply_symlink(name: str) -> tuple[bool, str]:
    src = CONFIGS_DIR / name
    target = Path.home() / ".config" / name
    if not src.exists():
        return False, f"{src} не существует"
    backup_note = ""
    if target.exists() and not target.is_symlink():
        backup = Path.home() / f".config_backup_{name}"
        counter = 1
        while backup.exists():
            backup = Path.home() / f".config_backup_{name}_{counter}"
            counter += 1
        shutil.move(str(target), str(backup))
        backup_note = f" (бэкап: {backup})"
    elif target.is_symlink():
        target.unlink()
    target.symlink_to(src)
    return True, f"Симлинк {name} применён{backup_note}"


def capture_config(name: str) -> tuple[bool, str]:
    target = Path.home() / ".config" / name
    src = CONFIGS_DIR / name
    if not target.exists() or target.is_symlink():
        return False, "Папка не найдена или уже под контролем"
    shutil.move(str(target), str(src))
    target.symlink_to(src)
    return True, f"'{name}' захвачен и симлинкнут"


def remove_symlink(name: str) -> tuple[bool, str]:
    target = Path.home() / ".config" / name
    if target.is_symlink():
        target.unlink()
        return True, f"Симлинк {name} снят (файлы остались в ./configs)"
    return False, "Это не симлинк — трогать не стал"


# ==========================================================================
# Ghostty config generator
# ==========================================================================

GHOSTTY_THEMES = [
    "catppuccin-mocha",
    "catppuccin-macchiato",
    "catppuccin-frappe",
    "catppuccin-latte",
]

GHOSTTY_THEME_URLS = {
    name: f"https://raw.githubusercontent.com/catppuccin/ghostty/main/themes/{name}.colorscheme"
    for name in GHOSTTY_THEMES
}


@dataclass
class GhosttyOptions:
    font_size: int = 11
    opacity: float = 0.85
    blur: int = 20
    theme: str = "catppuccin-mocha"
    use_fish: bool = True


def generate_ghostty_config(opts: GhosttyOptions) -> str:
    fish_path = which("fish") if opts.use_fish else None
    lines = ["# === ЯДРО ==="]
    if fish_path:
        lines.append(f"command = {fish_path}")
    else:
        lines.append("# fish не найден в PATH — используется shell по умолчанию")
    lines += [
        "",
        "# === ШРИФТЫ ===",
        'font-family = "JetBrainsMono Nerd Font"',
        f"font-size = {opts.font_size}",
        "adjust-cell-height = 10%",
        "",
        "# === ТЕМА ===",
        f"theme = {opts.theme}",
        f"background-opacity = {opts.opacity:.2f}",
        f"background-blur-radius = {opts.blur}",
        "",
        "# === ИНТЕРФЕЙС ===",
        "window-padding-x = 12",
        "window-padding-y = 12",
        "window-decoration = true",
        "mouse-hide-while-typing = true",
        "",
    ]
    return "\n".join(lines)


def write_ghostty_config(opts: GhosttyOptions) -> Path:
    GHOSTTY_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    GHOSTTY_CONFIG.write_text(generate_ghostty_config(opts))
    return GHOSTTY_CONFIG


# ==========================================================================
# SSH
# ==========================================================================

def ssh_key_exists() -> bool:
    return SSH_KEY.exists()


def read_pubkey() -> str | None:
    pub = SSH_KEY.with_suffix(".pub")
    return pub.read_text().strip() if pub.exists() else None


# ==========================================================================
# Git
# ==========================================================================

def git_branch() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=APP_DIR, capture_output=True, text=True, timeout=5,
        )
        return out.stdout.strip() or "—"
    except Exception:
        return "—"


def git_status_short() -> str:
    try:
        out = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=APP_DIR, capture_output=True, text=True, timeout=5,
        )
        return out.stdout
    except Exception:
        return ""


def is_git_repo() -> bool:
    return (APP_DIR / ".git").exists()


# ==========================================================================
# Асинхронный запуск команд с потоковым выводом (замена спиннера eval)
# ==========================================================================

async def run_streamed(
    command: str,
    on_line: LogFn,
    sudo_password: str | None = None,
    cwd: Path | None = None,
) -> int:
    """
    Запускает shell-команду асинхронно, стримит вывод построчно в on_line.
    Если sudo_password задан, он подаётся в stdin для sudo -S команд внутри.
    Возвращает код возврата.
    """
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a") as logf:
        logf.write(f"\n--- {command}\n")

    env = os.environ.copy()
    env["DEBIAN_FRONTEND"] = "noninteractive"

    proc = await asyncio.create_subprocess_shell(
        command,
        stdin=asyncio.subprocess.PIPE if sudo_password else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        cwd=str(cwd) if cwd else None,
        env=env,
    )

    if sudo_password and proc.stdin:
        try:
            proc.stdin.write((sudo_password + "\n").encode())
            await proc.stdin.drain()
            proc.stdin.close()
        except (BrokenPipeError, ConnectionResetError):
            pass

    assert proc.stdout is not None
    with LOG_FILE.open("a") as logf:
        while True:
            raw = await proc.stdout.readline()
            if not raw:
                break
            line = raw.decode(errors="replace").rstrip("\n")
            logf.write(line + "\n")
            on_line(line)

    return await proc.wait()


def sudo_wrap(command: str) -> str:
    """Оборачивает команду в sudo -S, читающий пароль из stdin (см. run_streamed)."""
    return f"sudo -S -p '' bash -c {command!r}"
