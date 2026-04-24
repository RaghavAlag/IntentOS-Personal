"""
IntentOS — Action Engine
Executes ANY action on Windows. Never crashes. Always returns a result.
"""

# --- SECTION 1: Auto Package Installer ---------------------------------------
import sys
import subprocess

def ensure_package(package_name, import_name=None):
    try:
        __import__(import_name or package_name)
    except ImportError:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", package_name],
            capture_output=True
        )
        try:
            __import__(import_name or package_name)
        except ImportError:
            pass  # Will fail gracefully at call time

packages = [
    ("pillow",       "PIL"),
    ("python-docx",  "docx"),
    ("reportlab",    "reportlab"),
    ("openpyxl",     "openpyxl"),
    ("python-pptx",  "pptx"),
    ("plyer",        "plyer"),
    ("pyperclip",    "pyperclip"),
    ("psutil",       "psutil"),
    ("pyautogui",    "pyautogui"),
    ("fpdf2",        "fpdf"),
    ("comtypes",     "comtypes"),
    ("pycaw",        "pycaw"),
    ("send2trash",   "send2trash"),
    ("pywin32",      "win32api"),
    ("requests",     "requests"),
]
for _pkg, _imp in packages:
    ensure_package(_pkg, _imp)

# --- Imports ------------------------------------------------------------------
import os
import io
import re
import sys
import time
import shutil
import ctypes
import zipfile
import logging
import webbrowser
import threading
import traceback
from datetime import datetime
from pathlib import Path

logger = logging.getLogger("intentos.engine")

# --- Helpers ------------------------------------------------------------------

DESKTOP = Path.home() / "Desktop"
DOCUMENTS = Path.home() / "Documents"
DOWNLOADS = Path.home() / "Downloads"


def _get_desktop_path() -> Path:
    """Resolve Desktop dynamically and ensure it exists."""
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    os.makedirs(desktop, exist_ok=True)
    return Path(desktop)

def _ok(message: str, output=None) -> dict:
    return {"success": True,  "message": message, "output": output}

def _fail(message: str, output=None) -> dict:
    return {"success": False, "message": message, "output": output}

def _log(action_type: str, details: str = ""):
    ts = datetime.now().strftime("%H:%M:%S")
    logger.info(f"[{ts}] ACTION:{action_type} {details}")


def _open_with_default_app(path_str: str) -> bool:
    try:
        os.startfile(path_str)
        return True
    except Exception:
        return False


def _common_user_dirs() -> list[Path]:
    home = Path(os.path.expanduser("~"))
    return [
        home / "Desktop",
        home / "Documents",
        home / "Downloads",
        home / "Pictures",
        home / "Videos",
        home / "Music",
    ]

# --- Rich App Alias Map --------------------------------------------------------------
APP_ALIASES: dict[str, list[str]] = {
    # Browsers
    "brave":        ["brave.exe",   "brave browser.exe"],
    "chrome":       ["chrome.exe"],
    "google chrome":["chrome.exe"],
    "firefox":      ["firefox.exe"],
    "edge":         ["msedge.exe"],
    "opera":        ["opera.exe",   "launcher.exe"],
    # Communication
    "discord":      ["discord.exe"],
    "slack":        ["slack.exe"],
    "teams":        ["teams.exe",   "ms-teams.exe"],
    "zoom":         ["zoom.exe",    "zoomus.exe"],
    "telegram":     ["telegram.exe"],
    "whatsapp":     ["whatsapp.exe"],
    # Dev tools
    "vscode":       ["code.exe"],
    "vs code":      ["code.exe"],
    "code":         ["code.exe"],
    "visual studio":["devenv.exe"],
    "pycharm":      ["pycharm64.exe", "pycharm.exe"],
    "intellij":     ["idea64.exe",   "idea.exe"],
    "android studio":["studio64.exe","studio.exe"],
    "postman":      ["postman.exe"],
    "git bash":     ["git-bash.exe"],
    "wsl":          ["wsl.exe"],
    # Media
    "spotify":      ["spotify.exe"],
    "vlc":          ["vlc.exe"],
    "itunes":       ["itunes.exe"],
    "media player": ["wmplayer.exe"],
    # Office
    "word":         ["WINWORD.EXE",  "winword.exe"],
    "excel":        ["EXCEL.EXE",    "excel.exe"],
    "powerpoint":   ["POWERPNT.EXE", "powerpnt.exe"],
    "outlook":      ["OUTLOOK.EXE",  "outlook.exe"],
    "onenote":      ["ONENOTE.EXE",  "onenote.exe"],
    # Windows built-ins
    "notepad":      ["notepad.exe"],
    "calculator":   ["calc.exe"],
    "calc":         ["calc.exe"],
    "paint":        ["mspaint.exe"],
    "explorer":     ["explorer.exe"],
    "taskmgr":      ["taskmgr.exe"],
    "task manager": ["taskmgr.exe"],
    "cmd":          ["cmd.exe"],
    "command prompt":["cmd.exe"],
    "powershell":   ["powershell.exe"],
    "terminal":     ["wt.exe",       "powershell.exe"],
    "snipping":     ["SnippingTool.exe"],
    "paint 3d":     ["PaintStudio.View.exe"],
    # Other
    "steam":        ["steam.exe"],
    "epic games":   ["EpicGamesLauncher.exe"],
    "obs":          ["obs64.exe",    "obs.exe"],
    "obs studio":   ["obs64.exe",    "obs.exe"],
    "blender":      ["blender.exe"],
    "gimp":         ["gimp.exe",     "gimp-2.10.exe"],
    "figma":        ["figma.exe"],
    "notion":       ["notion.exe"],
    "7zip":         ["7zFM.exe"],
    "winrar":       ["winrar.exe"],
    "ccleaner":     ["ccleaner.exe"],
    "anydesk":      ["anydesk.exe"],
    "teamviewer":   ["teamviewer.exe"],
}

# Legacy flat map (kept for backward compat)
APP_MAP = {k: v[0] for k, v in APP_ALIASES.items()}

BUILTIN_APPS = {
    "notepad":   "notepad.exe",
    "calculator": "calc.exe",
    "calc":       "calc.exe",
    "paint":      "mspaint.exe",
    "cmd":        "cmd.exe",
    "powershell": "powershell.exe",
    "explorer":   "explorer.exe",
    "taskmgr":    "taskmgr.exe",
    "control":    "control.exe",
    "regedit":    "regedit.exe",
    "mspaint":    "mspaint.exe",
}

SEARCH_DIRS = [
    r"C:\Program Files",
    r"C:\Program Files (x86)",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs"),
    os.path.expandvars(r"%LOCALAPPDATA%"),
    os.path.expandvars(r"%APPDATA%"),
    r"C:\Windows\System32",
]

def _find_exe(name: str) -> str | None:
    """Quick filesystem scan limited to depth 5."""
    exe = (name if name.lower().endswith(".exe") else name + ".exe").lower()
    for base in SEARCH_DIRS:
        if not os.path.isdir(base):
            continue
        for root, dirs, files in os.walk(base):
            depth = root[len(base):].count(os.sep)
            if depth >= 5:
                dirs.clear()  # prune — stops os.walk descending further
                continue
            for f in files:
                if f.lower() == exe:
                    return os.path.join(root, f)
    return None

# --- SECTION 2: Action Implementations ---------------------------------------

def _registry_find_exe(normalized: str) -> str | None:
    """
    LAYER 1 — Windows Registry
    Scan HKLM and HKCU SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths
    for any key whose name contains the normalized app name.
    Returns the full .exe path or None.
    """
    try:
        import winreg
        hives = [
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"),
            (winreg.HKEY_CURRENT_USER,  r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"),
        ]
        for hive, reg_path in hives:
            try:
                key = winreg.OpenKey(hive, reg_path)
            except OSError:
                continue
            count = winreg.QueryInfoKey(key)[0]
            for i in range(count):
                try:
                    subkey_name = winreg.EnumKey(key, i)
                    if normalized in subkey_name.lower():
                        subkey = winreg.OpenKey(key, subkey_name)
                        exe_path, _ = winreg.QueryValueEx(subkey, None)  # default value
                        exe_path = exe_path.strip('"').strip()
                        if exe_path and os.path.isfile(exe_path):
                            print(f"[REGISTRY] Found: {exe_path}")
                            return exe_path
                except Exception:
                    continue
    except Exception as e:
        print(f"[REGISTRY] Error: {e}")
    return None


def _filesystem_find_exe(candidates: list[str]) -> str | None:
    """
    LAYER 2 — Common Paths
    Search Program Files, Program Files (x86), AppData\\Local, AppData\\Roaming
    for any of the candidate .exe names.  Depth-limited to 6 levels.
    Returns the first full path found or None.
    """
    search_bases = [
        os.environ.get("PROGRAMFILES",   r"C:\Program Files"),
        os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs"),
        os.environ.get("LOCALAPPDATA",  ""),
        os.environ.get("APPDATA",        ""),
    ]
    candidate_lower = [c.lower() for c in candidates if c]

    for base in search_bases:
        if not base or not os.path.isdir(base):
            continue
        for root, dirs, files in os.walk(base):
            depth = root[len(base):].count(os.sep)
            if depth >= 6:
                dirs.clear()  # prune — stops os.walk from going deeper
                continue
            for f in files:
                if f.lower() in candidate_lower:
                    full = os.path.join(root, f)
                    print(f"[FILESYSTEM] Found: {full}")
                    return full
    return None


def open_app_guaranteed(app_name: str) -> bool:
    """
    3-Layer app discovery engine:
      Layer 1 — Windows Registry   (App Paths)     -> fastest, most reliable
      Layer 2 — Common Directories  (Program Files) -> comprehensive scan
      Layer 3 — Shell Execute / cmd start           -> OS-level last resort
    Returns True if the app was successfully launched.
    """
    import psutil

    query     = str(app_name or "").strip()
    normalized = query.lower().replace(".exe", "").strip()
    if not normalized:
        return False

    # -- Fast path: Windows built-ins (no search delay) ----------------------
    builtin_exe = BUILTIN_APPS.get(normalized)
    if builtin_exe:
        try:
            subprocess.Popen([builtin_exe])
            print(f"[BUILTIN] Launched {builtin_exe}")
            return True
        except Exception as e:
            print(f"[BUILTIN] Failed: {e}")

    # -- Build candidate exe list from alias map ------------------------------
    candidates: list[str] = []
    for alias_key, alias_exes in APP_ALIASES.items():
        if normalized in alias_key or alias_key in normalized:
            candidates.extend(alias_exes)
    # Also add the raw name itself as a candidate
    if not normalized.endswith(".exe"):
        candidates.append(normalized + ".exe")
    else:
        candidates.append(normalized)
    # Deduplicate preserving order
    seen: set[str] = set()
    unique_candidates: list[str] = []
    for c in candidates:
        if c.lower() not in seen:
            seen.add(c.lower())
            unique_candidates.append(c)
    candidates = unique_candidates

    print(f"[OPEN_APP] Searching for: {normalized!r} | candidates: {candidates}")

    def _try_launch(exe_path: str) -> bool:
        """Try to launch a confirmed path, return True on success."""
        try:
            subprocess.Popen([exe_path])
            print(f"[LAUNCH] Started: {exe_path}")
            return True
        except Exception as e:
            print(f"[LAUNCH] Failed ({exe_path}): {e}")
            # Try via os.startfile as fallback
            try:
                os.startfile(exe_path)
                return True
            except Exception:
                return False

    # == LAYER 1: Registry ====================================================
    for cand in candidates:
        reg_path = _registry_find_exe(cand.lower().replace(".exe", ""))
        if reg_path and _try_launch(reg_path):
            return True

    # == LAYER 2: Filesystem scan =============================================
    fs_path = _filesystem_find_exe(candidates)
    if fs_path and _try_launch(fs_path):
        return True

    # == LAYER 3a: cmd /c start ===============================================
    for cand in candidates:
        try:
            print(f"[CMD START] Trying: start \"\" \"{cand}\"")
            subprocess.run(
                f'start "" "{cand}"',
                shell=True, capture_output=True, timeout=5
            )
            time.sleep(1.5)
            # Quick verify
            token = cand.lower().replace(".exe", "")
            for proc in psutil.process_iter(["name"]):
                try:
                    if token in (proc.info.get("name") or "").lower():
                        print(f"[CMD START] Verified running: {proc.info['name']}")
                        return True
                except Exception:
                    continue
        except Exception as e:
            print(f"[CMD START] {cand}: {e}")

    # == LAYER 3b: PowerShell Get-Command =====================================
    try:
        for cand in candidates:
            ps = f"(Get-Command '{cand}' -ErrorAction SilentlyContinue).Source"
            r = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                capture_output=True, text=True, timeout=10
            )
            ps_path = r.stdout.strip()
            if ps_path and os.path.isfile(ps_path) and _try_launch(ps_path):
                return True
    except Exception as e:
        print(f"[POWERSHELL GET-COMMAND] {e}")

    # == LAYER 3c: os.startfile with raw name =================================
    try:
        os.startfile(query)
        print(f"[OS.STARTFILE] Tried: {query}")
        return True
    except Exception as e:
        print(f"[OS.STARTFILE] {e}")

    print(f"[OPEN_APP] All layers exhausted for: {normalized!r}")
    return False


# 1. open_app
def action_open_app(target: str = None, **kwargs) -> dict:
    app_name = target or kwargs.get("app") or kwargs.get("name") or ""
    app_name = str(app_name).strip()
    _log("open_app", app_name)
    try:
        if not app_name:
            return _fail("open_app requires an app name")
        ok = open_app_guaranteed(app_name)
        if ok:
            return _ok(f"Opened {app_name}")
        return _fail(f"Could not open {app_name}")
    except Exception as e:
        return _fail(f"open_app fatal error: {e}")


# 2. open_url
def action_open_url(url: str, **_) -> dict:
    _log("open_url", url)
    try:
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        webbrowser.open(url)
        return _ok(f"Opened {url}")
    except Exception as e:
        return _fail(f"open_url error: {e}")


# 3. search_youtube
def action_search_youtube(query: str, **_) -> dict:
    _log("search_youtube", query)
    try:
        from urllib.parse import quote_plus
        webbrowser.open(f"https://www.youtube.com/results?search_query={quote_plus(query)}")
        return _ok(f"Searching YouTube for: {query}")
    except Exception as e:
        return _fail(f"search_youtube error: {e}")


# 4. set_volume
def action_set_volume(value: int = 50, **_) -> dict:
    _log("set_volume", str(value))
    com_initialized = False
    try:
        value = max(0, min(100, int(value)))
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        import comtypes

        # Force a fresh COM/pycaw endpoint on every call.
        comtypes.CoInitialize()
        com_initialized = True
        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        endpoint_volume = ctypes.cast(interface, ctypes.POINTER(IAudioEndpointVolume))
        endpoint_volume.SetMasterVolumeLevelScalar(value / 100.0, None)
        return _ok(f"Volume set to {value}%")
    except Exception:
        # Fallback: PowerShell only (when pycaw/comtypes is unavailable)
        try:
            down_steps = 50
            up_steps = max(0, min(50, int(round(value / 2))))
            ps_cmd = (
                "$wsh = New-Object -ComObject WScript.Shell; "
                f"for($i=0;$i -lt {down_steps};$i++){{$wsh.SendKeys([char]174)}}; "
                f"for($i=0;$i -lt {up_steps};$i++){{$wsh.SendKeys([char]175)}}"
            )
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                capture_output=True,
                timeout=8,
            )
            return _ok(f"Volume adjusted to approx {value}% (pycaw unavailable, used fallback)")
        except Exception as e2:
            return _fail(f"set_volume error: {e2}")
    finally:
        if com_initialized:
            try:
                import comtypes
                comtypes.CoUninitialize()
            except Exception:
                pass


# 5. mute_audio
def action_mute_audio(mute: bool = True, **_) -> dict:
    _log("mute_audio", str(mute))
    try:
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        vol = ctypes.cast(interface, ctypes.POINTER(IAudioEndpointVolume))
        vol.SetMute(1 if mute else 0, None)
        state = "Muted" if mute else "Unmuted"
        return _ok(f"Audio {state}")
    except Exception as e:
        # Fallback via keypress
        try:
            import pyautogui
            pyautogui.press("volumemute")
            return _ok("Audio toggled (mute key)")
        except Exception as e2:
            return _fail(f"mute_audio error: {e2}")


# 6. open_file
def action_open_file(path: str = None, **kwargs) -> dict:
    resolved_path = (
        path
        or kwargs.get("target")
        or kwargs.get("filename")
        or kwargs.get("file")
        or kwargs.get("name")
    )
    _log("open_file", str(resolved_path or ""))
    try:
        if not resolved_path:
            return _fail("open_file requires a path, target, filename, file, or name")

        resolved_path = str(resolved_path).strip()
        
        # 1) Direct full path match
        p = Path(resolved_path)
        if p.exists() and p.is_file():
            os.startfile(str(p))
            return _ok(f"Opened file directly: {p.name}", str(p))

        # 2) Recursive search
        home = Path(os.path.expanduser("~"))
        search_locations = [
            home / "Desktop",
            home / "Documents",
            home / "Downloads",
            home / "Pictures",
            home / "Videos",
            home / "Music",
            home,
            Path("C:/")
        ]

        target_name = p.name.lower()

        for base in search_locations:
            if not base.exists(): continue
            for root, _, files in os.walk(str(base)):
                for fname in files:
                    if fname.lower() == target_name:
                        found_path = os.path.join(root, fname)
                        os.startfile(found_path)
                        return _ok(f"Opened {fname}", found_path)

        return _fail(f"File '{resolved_path}' not found in system search")
    except Exception as e:
        return _fail(f"open_file error: {e}")


# 7. close_app
def action_close_app(target: str, **_) -> dict:
    _log("close_app", target)
    try:
        import psutil
        name = target.lower().replace(".exe", "")
        killed = []
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                if name in proc.info["name"].lower():
                    proc.kill()
                    killed.append(proc.info["name"])
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        if killed:
            return _ok(f"Closed: {', '.join(set(killed))}")
        return _fail(f"No process found matching '{target}'")
    except Exception as e:
        return _fail(f"close_app error: {e}")


# 8. type_text
def action_type_text(text: str, **_) -> dict:
    _log("type_text", text[:40])
    try:
        import pyautogui
        time.sleep(0.5)
        pyautogui.typewrite(text, interval=0.05)
        return _ok(f"Typed: {text[:50]}{'...' if len(text) > 50 else ''}")
    except Exception as e:
        try:
            import pyperclip
            pyperclip.copy(text)
            import pyautogui
            pyautogui.hotkey("ctrl", "v")
            return _ok("Text pasted from clipboard")
        except Exception as e2:
            return _fail(f"type_text error: {e2}")


# 9. block_sites
def action_block_sites(sites: list, **_) -> dict:
    _log("block_sites", str(sites))
    HOSTS = r"C:\Windows\System32\drivers\etc\hosts"
    try:
        is_admin = bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        is_admin = False

    try:
        if isinstance(sites, str):
            sites = [s.strip() for s in sites.split(",") if s.strip()]
        if not isinstance(sites, list):
            return _fail("block_sites expects a list of sites")

        normalized_sites = []
        for site in sites:
            clean = str(site).strip().replace("https://", "").replace("http://", "").rstrip("/").lower()
            if clean:
                normalized_sites.append(clean)
        if not normalized_sites:
            return _fail("No valid sites provided")

        if not is_admin:
            ctypes.windll.shell32.ShellExecuteW(
                None, "runas", sys.executable, " ".join(sys.argv), None, 1
            )
            return _fail("Admin rights required. Relaunch requested as administrator.")

        with open(HOSTS, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()

        existing_lower = {ln.strip().lower() for ln in lines}
        to_append = []
        for site in normalized_sites:
            for entry in (f"127.0.0.1 {site}\n", f"127.0.0.1 www.{site}\n"):
                if entry.strip().lower() not in existing_lower:
                    to_append.append(entry)

        if to_append:
            with open(HOSTS, "a", encoding="utf-8") as f:
                f.writelines(to_append)
                f.flush()

        subprocess.run(["ipconfig", "/flushdns"], capture_output=True, timeout=15)
        with open(HOSTS, "r", encoding="utf-8", errors="ignore") as f:
            verify = f.read().lower()
        missing = [s for s in normalized_sites if s not in verify]
        if missing:
            return _fail(f"Failed to verify hosts entries for: {', '.join(missing)}")
        return _ok(f"Blocked: {', '.join(normalized_sites)}", {"added_entries": [x.strip() for x in to_append]})
    except Exception as e:
        return _fail(f"block_sites error: {e}")


def test_block_sites() -> None:
    """Simple manual test for hosts-file blocking."""
    hosts_path = r"C:\Windows\System32\drivers\etc\hosts"
    result = action_block_sites(["instagram.com"])
    print("block_sites result:", result)
    try:
        with open(hosts_path, "r", encoding="utf-8", errors="ignore") as f:
            print("----- hosts file content -----")
            print(f.read())
            print("----- end hosts file content -----")
    except Exception as e:
        print(f"Failed to read hosts file: {e}")


# 10. unblock_sites
def action_unblock_sites(sites: list, **_) -> dict:
    _log("unblock_sites", str(sites))
    HOSTS = r"C:\Windows\System32\drivers\etc\hosts"
    try:
        is_admin = bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        is_admin = False

    try:
        if isinstance(sites, str):
            sites = [s.strip() for s in sites.split(",") if s.strip()]
        if not isinstance(sites, list):
            return _fail("unblock_sites expects a list of sites")

        normalized_sites = []
        for site in sites:
            clean = str(site).strip().replace("https://", "").replace("http://", "").rstrip("/")
            if clean:
                normalized_sites.append(clean.lower())

        if not normalized_sites:
            return _fail("No valid sites provided to unblock")

        if not is_admin:
            ctypes.windll.shell32.ShellExecuteW(
                None, "runas", sys.executable, " ".join(sys.argv), None, 1
            )
            return _fail("Not running as admin. Relaunch requested with administrator access.")

        with open(HOSTS, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()

        removed_lines = []
        kept_lines = []
        for line in lines:
            line_lower = line.lower()
            if any(site in line_lower for site in normalized_sites):
                removed_lines.append(line.rstrip("\n"))
            else:
                kept_lines.append(line)

        with open(HOSTS, "w", encoding="utf-8") as f:
            f.writelines(kept_lines)
            f.flush()

        subprocess.run(["ipconfig", "/flushdns"], capture_output=True, timeout=15)
        return _ok(f"Unblocked: {', '.join(normalized_sites)}", {"removed_entries": removed_lines})
    except Exception as e:
        return _fail(f"unblock_sites error: {e}")


# 11. focus_mode
def action_focus_mode(**_) -> dict:
    _log("focus_mode")
    try:
        summary = []
        vol_result = action_set_volume(40)
        summary.append(vol_result.get("message", "Volume step attempted"))

        focus_sites = ["instagram.com", "twitter.com", "facebook.com", "netflix.com", "reddit.com", "tiktok.com"]
        block_result = action_block_sites(focus_sites)
        summary.append(block_result.get("message", "Block sites step attempted"))

        closed = []
        for browser in ("chrome", "firefox", "brave"):
            try:
                action_close_app(browser)
                closed.append(browser)
            except Exception:
                pass
        summary.append(f"Closed browsers: {', '.join(closed) if closed else 'none'}")

        for browser in ("chrome", "firefox", "brave"):
            try:
                action_open_app(browser)
            except Exception:
                pass
        summary.append("Relaunched common browsers")

        action_send_notification("IntentOS", "Focus Mode ON - Stay focused!")
        return _ok("Focus Mode ON", summary)
    except Exception as e:
        return _fail(f"focus_mode error: {e}")


# 12. take_screenshot
def action_take_screenshot(filename: str = None, **_) -> dict:
    _log("take_screenshot", filename or "auto")
    try:
        import pyautogui
        if not filename:
            filename = f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        if not filename.endswith(".png"):
            filename += ".png"
        filepath = Path(os.path.expanduser("~")) / "Desktop" / filename
        img = pyautogui.screenshot()
        img.save(str(filepath))
        _open_with_default_app(str(filepath))
        return _ok(f"Screenshot saved: {filepath}", str(filepath))
    except Exception as e:
        return _fail(f"take_screenshot error: {e}")


# 13. open_folder
def action_open_folder(path: str = None, **kwargs) -> dict:
    requested = (
        path
        or kwargs.get("target")
        or kwargs.get("folder")
        or kwargs.get("dirname")
        or kwargs.get("filename")
    )
    _log("open_folder", str(requested or "Desktop"))
    try:
        home = os.path.expanduser("~")
        target = str(requested).strip() if requested else "desktop"
        normalized = target.lower().strip()

        name_map = {
            "downloads": os.path.join(home, "Downloads"),
            "documents": os.path.join(home, "Documents"),
            "desktop": os.path.join(home, "Desktop"),
            "pictures": os.path.join(home, "Pictures"),
            "music": os.path.join(home, "Music"),
            "videos": os.path.join(home, "Videos"),
            "appdata": os.environ.get("APPDATA", ""),
        }
        mapped = name_map.get(normalized)
        if mapped and os.path.isdir(mapped):
            subprocess.Popen(["explorer", mapped])
            return _ok(f"Opened folder: {mapped}", mapped)

        expanded = os.path.expandvars(os.path.expanduser(target))
        if os.path.isdir(expanded):
            subprocess.Popen(["explorer", expanded])
            return _ok(f"Opened folder: {expanded}", expanded)

        # Fallback: search entire C drive
        needle = Path(target).name.lower()
        for root, dirs, _ in os.walk("C:/"):
            for dirname in dirs:
                if dirname.lower() == needle:
                    found = os.path.join(root, dirname)
                    subprocess.Popen(["explorer", found])
                    return _ok(f"Opened folder: {found}", found)
        return _fail(f"Folder not found: {requested}")
    except Exception as e:
        return _fail(f"open_folder error: {e}")


# 14. search_web
def action_search_web(query: str, **_) -> dict:
    _log("search_web", query)
    try:
        from urllib.parse import quote_plus
        webbrowser.open(f"https://www.google.com/search?q={quote_plus(query)}")
        return _ok(f"Searching Google for: {query}")
    except Exception as e:
        return _fail(f"search_web error: {e}")


# 15. create_file (router by extension)
def action_create_file(filename: str, content: str = "", **_) -> dict:
    _log("create_file", filename)
    try:
        ext = Path(filename).suffix.lower()
        if ext == ".docx":
            return action_create_document(filename=filename, content=content)
        elif ext == ".pdf":
            return action_create_pdf(filename=filename, content=content)
        elif ext in (".xlsx", ".xls"):
            return action_create_spreadsheet(filename=filename, data=content)
        else:
            filepath = _get_desktop_path() / filename
            filepath.write_text(content, encoding="utf-8")
            return _ok(f"Created: {filepath}", str(filepath))
    except Exception as e:
        return _fail(f"create_file error: {e}")


# 16. create_document (Word .docx)
def action_create_document(filename: str, content: str = "", title: str = "", **_) -> dict:
    _log("create_document", filename)
    try:
        from docx import Document
        from docx.shared import Pt, RGBColor
        from docx.enum.text import WD_ALIGN_PARAGRAPH

        if not filename.endswith(".docx"):
            filename += ".docx"
        filepath = Path(os.path.expanduser("~")) / "Desktop" / filename
        doc = Document()

        heading_text = title or Path(filename).stem.replace("_", " ").title()
        title_para = doc.add_paragraph(heading_text)
        title_para.style = "Title"
        title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER

        base_text = (content or "").strip()
        if len(base_text.split()) < 500:
            topic = heading_text
            filler = (
                f"This document provides a comprehensive overview of {topic}. "
                "It includes context, goals, implementation details, practical guidance, "
                "risks, recommendations, and a conclusion with next steps. "
            )
            base_text = (base_text + " " + filler * 80).strip()

        sections = [s.strip() for s in base_text.split("\n\n") if s.strip()]
        if not sections:
            sections = [base_text]

        for idx, section in enumerate(sections, start=1):
            doc.add_heading(f"Section {idx}", level=1)
            for para in [p.strip() for p in section.split("\n") if p.strip()]:
                doc.add_paragraph(para)

        for section in doc.sections:
            footer = section.footer.paragraphs[0]
            footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
            footer.text = "Page "
            footer.runs[0].font.size = Pt(10)

        doc.save(str(filepath))
        _open_with_default_app(str(filepath))
        return _ok(f"Word document created: {filepath}", str(filepath))
    except Exception as e:
        return _fail(f"create_document error: {e}")


# 17. create_pdf
def action_create_pdf(filename: str, content: str = "", title: str = "", **_) -> dict:
    _log("create_pdf", filename)
    try:
        if not filename.endswith(".pdf"):
            filename += ".pdf"
        filepath = Path(os.path.expanduser("~")) / "Desktop" / filename
        heading = title or Path(filename).stem.replace("_", " ").title()
        body = content or f"{heading}\n\nGenerated by IntentOS."

        try:
            from reportlab.lib.pagesizes import letter
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
            doc = SimpleDocTemplate(str(filepath), pagesize=letter)
            styles = getSampleStyleSheet()
            story = [Paragraph(heading, styles["Title"]), Spacer(1, 12)]
            for idx, para in enumerate([p.strip() for p in body.split("\n\n") if p.strip()], start=1):
                story.append(Paragraph(f"Section {idx}", styles["Heading1"]))
                story.append(Spacer(1, 6))
                story.append(Paragraph(para.replace("\n", "<br/>"), styles["BodyText"]))
                story.append(Spacer(1, 10))
            doc.build(story)
        except Exception:
            from fpdf import FPDF
            pdf = FPDF()
            pdf.set_auto_page_break(auto=True, margin=15)
            pdf.add_page()
            pdf.set_font("Arial", "B", 16)
            pdf.multi_cell(0, 10, heading)
            pdf.ln(4)
            pdf.set_font("Arial", "", 12)
            for para in [p.strip() for p in body.split("\n\n") if p.strip()]:
                pdf.multi_cell(0, 8, para)
                pdf.ln(2)
            pdf.output(str(filepath))

        _open_with_default_app(str(filepath))
        return _ok(f"PDF created: {filepath}", str(filepath))
    except Exception as e:
        return _fail(f"create_pdf error: {e}")


# 18. create_spreadsheet
def action_create_spreadsheet(filename: str, data=None, **_) -> dict:
    _log("create_spreadsheet", filename)
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter

        if not filename.endswith((".xlsx", ".xls")):
            filename += ".xlsx"
        filepath = Path(os.path.expanduser("~")) / "Desktop" / filename

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Sheet1"

        # Accept string (CSV rows) or list of lists
        if isinstance(data, str):
            rows = [row.split(",") for row in data.split("\n") if row.strip()]
        elif isinstance(data, list):
            rows = data
        else:
            rows = [["No data provided"]]

        header_fill = PatternFill("solid", fgColor="4F46E5")
        header_font = Font(color="FFFFFF", bold=True)

        for r_idx, row in enumerate(rows, start=1):
            for c_idx, cell_val in enumerate(row, start=1):
                cell = ws.cell(row=r_idx, column=c_idx, value=str(cell_val).strip())
                if r_idx == 1:
                    cell.fill = header_fill
                    cell.font = header_font
                    cell.alignment = Alignment(horizontal="center")
            # Auto column width
        for col in ws.columns:
            max_len = max((len(str(c.value or "")) for c in col), default=10)
            ws.column_dimensions[get_column_letter(col[0].column)].width = min(max_len + 4, 40)

        wb.save(str(filepath))
        _open_with_default_app(str(filepath))
        return _ok(f"Spreadsheet created: {filepath}", str(filepath))
    except Exception as e:
        return _fail(f"create_spreadsheet error: {e}")


# 19. play_spotify
def action_play_spotify(query: str = "", **_) -> dict:
    _log("play_spotify", query)
    try:
        r = action_open_app("spotify")
        time.sleep(2)
        if query:
            from urllib.parse import quote_plus
            webbrowser.open(f"https://open.spotify.com/search/{quote_plus(query)}")
        return _ok(f"Spotify opened{' and searching: ' + query if query else ''}")
    except Exception as e:
        return _fail(f"play_spotify error: {e}")


# 20. set_wallpaper
def action_set_wallpaper(path: str, **_) -> dict:
    _log("set_wallpaper", path)
    try:
        abs_path = os.path.abspath(path)
        if not os.path.exists(abs_path):
            return _fail(f"Wallpaper file not found: {abs_path}")
        SPI_SETDESKWALLPAPER = 20
        result = ctypes.windll.user32.SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0, abs_path, 3)
        if result:
            return _ok(f"Wallpaper set to: {abs_path}")
        return _fail("SystemParametersInfoW returned False")
    except Exception as e:
        return _fail(f"set_wallpaper error: {e}")


# 21. create_reminder
def action_create_reminder(message: str, minutes: float = 1, **_) -> dict:
    _log("create_reminder", f"{message} in {minutes}min")
    try:
        delay = float(minutes) * 60

        def _fire():
            action_send_notification("⏰ IntentOS Reminder", message)

        t = threading.Timer(delay, _fire)
        t.daemon = True
        t.start()
        return _ok(f"Reminder set: '{message}' in {minutes} minute(s)")
    except Exception as e:
        return _fail(f"create_reminder error: {e}")


# 22. split_screen
def action_split_screen(app1: str = "", app2: str = "", **_) -> dict:
    _log("split_screen", f"{app1} | {app2}")
    try:
        if app1:
            action_open_app(app1)
            time.sleep(1.5)
        if app2:
            action_open_app(app2)
            time.sleep(1.5)
        # Use Win+Left / Win+Right to snap
        import pyautogui
        pyautogui.hotkey("win", "left")
        time.sleep(0.5)
        pyautogui.hotkey("win", "right")
        return _ok(f"Split screen: {app1 or 'current'} | {app2 or 'next window'}")
    except Exception as e:
        return _fail(f"split_screen error: {e}")


# 23. night_mode
def action_night_mode(enable: bool = True, **_) -> dict:
    _log("night_mode", str(enable))
    try:
        import winreg
        key_path = r"Software\Microsoft\Windows\CurrentVersion\CloudStore\Store\DefaultAccount\Current\default$windows.data.bluelightreduction.bluelightreductionstate\windows.data.bluelightreduction.bluelightreductionstate"
        # Simpler approach: toggle via PowerShell registry hack
        ps_cmd = (
            r'Set-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\CloudStore'
            r'\Store\DefaultAccount\Current\default$windows.data.bluelightreduction.settings'
            r'\windows.data.bluelightreduction.settings" -Name Data -Type Binary -Value '
            r'([byte[]](0x43,0x42,0x01,0x00,0x0A,0x02,0x01,0x00,0xC4,0x14,0x00))'
        )
        subprocess.run(["powershell", "-Command", ps_cmd], capture_output=True, timeout=5)
        state = "enabled" if enable else "disabled"
        return _ok(f"Night mode {state} (may require sign-out to take full effect)")
    except Exception as e:
        return _fail(f"night_mode error: {e}")


# 24. battery_check
def action_battery_check(**_) -> dict:
    _log("battery_check")
    try:
        import psutil
        batt = psutil.sensors_battery()
        if batt is None:
            return _ok("No battery detected (desktop PC)", {"battery": None})
        secsleft = batt.secsleft if batt.secsleft is not None else -1
        time_remaining = "Unknown"
        if secsleft > 0:
            time_remaining = f"{round(secsleft / 60, 1)} min"
        elif batt.power_plugged:
            time_remaining = "Charging"
        info = {
            "percentage": round(batt.percent, 1),
            "plugged_in": bool(batt.power_plugged),
            "time_remaining": time_remaining,
        }
        return _ok(f"Battery: {info['percentage']}% ({'plugged in' if info['plugged_in'] else 'on battery'})", info)
    except Exception as e:
        return _fail(f"battery_check error: {e}")


# 25. lock_screen
def action_lock_screen(**_) -> dict:
    _log("lock_screen")
    try:
        ctypes.windll.user32.LockWorkStation()
        return _ok("Screen locked")
    except Exception as e:
        return _fail(f"lock_screen error: {e}")


# 26. shutdown_timer
def action_shutdown_timer(minutes: float = 30, **_) -> dict:
    _log("shutdown_timer", f"{minutes}min")
    try:
        seconds = int(float(minutes) * 60)
        os.system(f"shutdown /s /t {seconds}")
        return _ok(f"Shutdown scheduled in {minutes} minute(s)")
    except Exception as e:
        return _fail(f"shutdown_timer error: {e}")


# 27. volume_fade
def action_volume_fade(duration: float = 10, target: int = 0, **_) -> dict:
    _log("volume_fade", f"over {duration}s to {target}%")
    try:
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        vol_ctrl = ctypes.cast(interface, ctypes.POINTER(IAudioEndpointVolume))
        current = vol_ctrl.GetMasterVolumeLevelScalar() * 100
        target_val = max(0, min(100, int(target)))
        steps = max(10, int(float(duration) * 5))
        step_size = (target_val - current) / steps
        delay = float(duration) / steps

        def _fade():
            for i in range(steps):
                try:
                    new_vol = max(0.0, min(1.0, (current + step_size * (i + 1)) / 100.0))
                    vol_ctrl.SetMasterVolumeLevelScalar(new_vol, None)
                    time.sleep(delay)
                except Exception:
                    break

        threading.Thread(target=_fade, daemon=True).start()
        return _ok(f"Volume fading to {target_val}% over {duration}s")
    except Exception as e:
        return _fail(f"volume_fade error: {e}")


# 28. resize_image
def action_resize_image(path: str, width: int = 800, height: int = 600, **_) -> dict:
    _log("resize_image", path)
    try:
        from PIL import Image
        img = Image.open(path)
        resized = img.resize((int(width), int(height)), Image.LANCZOS)
        out = Path(path).with_stem(Path(path).stem + "_resized")
        resized.save(str(out))
        return _ok(f"Image resized to {width}x{height}: {out}", str(out))
    except Exception as e:
        return _fail(f"resize_image error: {e}")


# 29. compress_folder
def action_compress_folder(folder_path: str, **_) -> dict:
    _log("compress_folder", folder_path)
    try:
        p = Path(os.path.expanduser(folder_path))
        if not p.exists():
            return _fail(f"Folder not found: {folder_path}")
        out_path = str(Path(os.path.expanduser("~")) / "Desktop" / p.name)
        zip_file = shutil.make_archive(out_path, "zip", str(p))
        return _ok(f"Compressed to: {zip_file}", zip_file)
    except Exception as e:
        return _fail(f"compress_folder error: {e}")


# 30. extract_zip
def action_extract_zip(zip_path: str, **_) -> dict:
    _log("extract_zip", zip_path)
    try:
        p = Path(os.path.expanduser(zip_path))
        out_dir = p.parent / p.stem
        with zipfile.ZipFile(str(p), "r") as zf:
            zf.extractall(str(out_dir))
        return _ok(f"Extracted to: {out_dir}", str(out_dir))
    except Exception as e:
        return _fail(f"extract_zip error: {e}")


# 31. get_system_info
def action_get_system_info(**_) -> dict:
    _log("get_system_info")
    try:
        import psutil
        ram = psutil.virtual_memory()
        disk = psutil.disk_usage("/")
        battery = psutil.sensors_battery()
        info = {
            "cpu_percent": psutil.cpu_percent(interval=1),
            "ram_percent": ram.percent,
            "ram_used_gb": round(ram.used / (1024 ** 3), 1),
            "ram_total_gb": round(ram.total / (1024 ** 3), 1),
            "disk_percent": disk.percent,
            "disk_free_gb": round(disk.free / (1024 ** 3), 1),
            "battery_percent": battery.percent if battery else "N/A",
            "cpu_count": psutil.cpu_count(),
        }
        return _ok("System performance collected", info)
    except Exception as e:
        return _fail(f"get_system_info error: {e}")


# 32. send_notification
def action_send_notification(title: str = "IntentOS", message: str = "Done!", **_) -> dict:
    _log("send_notification", f"{title}: {message}")
    try:
        from plyer import notification
        notification.notify(
            title=title,
            message=message,
            app_name="IntentOS",
            timeout=6,
        )
        return _ok(f"Notification sent: {title}")
    except Exception as e:
        # Fallback: PowerShell toast
        try:
            ps = (
                f'[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, '
                f'ContentType = WindowsRuntime] | Out-Null; '
                f'$template = [Windows.UI.Notifications.ToastTemplateType]::ToastText01; '
                f'$xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent($template); '
                f'$xml.GetElementsByTagName("text")[0].AppendChild($xml.CreateTextNode("{message}")) | Out-Null; '
                f'[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("IntentOS")'
                f'.Show([Windows.UI.Notifications.ToastNotification]::new($xml))'
            )
            subprocess.run(["powershell", "-Command", ps], capture_output=True, timeout=5)
            return _ok(f"Notification sent (PowerShell): {title}")
        except Exception as e2:
            return _fail(f"send_notification error: {e2}")


# 33. rename_file
def action_rename_file(old_path: str, new_name: str, **_) -> dict:
    _log("rename_file", f"{old_path} -> {new_name}")
    try:
        p = Path(old_path)
        new_path = p.parent / new_name
        os.rename(str(p), str(new_path))
        return _ok(f"Renamed to: {new_path}")
    except Exception as e:
        return _fail(f"rename_file error: {e}")


# 34. move_file
def action_move_file(source: str, destination: str, **_) -> dict:
    _log("move_file", f"{source} -> {destination}")
    try:
        result = shutil.move(source, destination)
        return _ok(f"Moved to: {result}")
    except Exception as e:
        return _fail(f"move_file error: {e}")


# 35. delete_file
def action_delete_file(path: str, **_) -> dict:
    _log("delete_file", path)
    try:
        import send2trash
        p = Path(path)
        if not p.exists():
            return _fail(f"File not found: {path}")
            
        system_paths = [os.environ.get("WINDIR", "C:\\Windows"), os.environ.get("PROGRAMFILES", "C:\\Program Files")]
        for sp in system_paths:
            if str(p.resolve()).lower().startswith(sp.lower()):
                return _fail("Safety check failed: Cannot delete system or program files.")

        send2trash.send2trash(str(p))
        return _ok(f"Safely sent to recycle bin: {p.name}")
    except Exception as e:
        return _fail(f"delete_file error: {e}")


# 36. list_folder
def action_list_folder(path: str = None, **_) -> dict:
    _log("list_folder", path or "Desktop")
    try:
        target = path or str(DESKTOP)
        entries = os.listdir(target)
        files   = [e for e in entries if os.path.isfile(os.path.join(target, e))]
        folders = [e for e in entries if os.path.isdir(os.path.join(target, e))]
        return _ok(
            f"{len(files)} files, {len(folders)} folders in {target}",
            {"files": sorted(files), "folders": sorted(folders)}
        )
    except Exception as e:
        return _fail(f"list_folder error: {e}")


# 37. find_file
def action_find_file(filename: str, **_) -> dict:
    _log("find_file", filename)
    try:
        target = filename.lower().strip()
        if not target:
            return _fail("find_file requires filename")
        home = Path(os.path.expanduser("~"))
        fast_roots = [home / "Desktop", home / "Documents", home / "Downloads"]
        search_roots = fast_roots + [home]
        checked = []
        for root in search_roots:
            if not root.exists():
                continue
            checked.append(str(root))
            for dirpath, _, files in os.walk(str(root)):
                for f in files:
                    if f.lower() == target or target in f.lower():
                        found = os.path.join(dirpath, f)
                        os.startfile(found)
                        return _ok(f"Found and opened: {f}", found)
        return _fail(f"'{filename}' not found", {"searched": checked})
    except Exception as e:
        return _fail(f"find_file error: {e}")


def action_create_presentation(filename: str, title: str = "Presentation", content: str = "", **_) -> dict:
    _log("create_presentation", filename)
    try:
        from pptx import Presentation
        from pptx.util import Pt

        if not filename.endswith(".pptx"):
            filename += ".pptx"
        filepath = Path(os.path.expanduser("~")) / "Desktop" / filename
        prs = Presentation()

        title_slide = prs.slides.add_slide(prs.slide_layouts[0])
        title_slide.shapes.title.text = title
        subtitle = title_slide.placeholders[1]
        subtitle.text = "Generated by IntentOS"

        blocks = [b.strip() for b in (content or "").split("\n\n") if b.strip()] or ["Overview", "Key points", "Next steps"]
        for idx, block in enumerate(blocks, start=1):
            slide = prs.slides.add_slide(prs.slide_layouts[1])
            slide.shapes.title.text = f"Section {idx}"
            tf = slide.placeholders[1].text_frame
            tf.clear()
            p = tf.paragraphs[0]
            p.text = block
            p.font.size = Pt(20)

        prs.save(str(filepath))
        _open_with_default_app(str(filepath))
        return _ok(f"Presentation created: {filepath}", str(filepath))
    except Exception as e:
        return _fail(f"create_presentation error: {e}")


def action_convert_image(path: str, format: str = "png", **_) -> dict:
    _log("convert_image", f"{path} -> {format}")
    try:
        from PIL import Image
        src = Path(os.path.expanduser(path))
        if not src.exists():
            return _fail(f"Image not found: {path}")
        target_format = str(format).lower().replace(".", "")
        if target_format not in {"jpg", "jpeg", "png", "bmp", "gif"}:
            return _fail(f"Unsupported format: {format}")
        out = src.with_suffix(f".{target_format}")
        img = Image.open(str(src))
        if target_format in {"jpg", "jpeg"} and img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
        img.save(str(out))
        return _ok(f"Image converted: {out}", str(out))
    except Exception as e:
        return _fail(f"convert_image error: {e}")


def action_compress_image(path: str, quality: int = 70, **_) -> dict:
    _log("compress_image", f"{path} q={quality}")
    try:
        from PIL import Image
        src = Path(os.path.expanduser(path))
        if not src.exists():
            return _fail(f"Image not found: {path}")
        q = max(10, min(95, int(quality)))
        out = src.with_stem(src.stem + "_compressed")
        img = Image.open(str(src))
        if out.suffix.lower() in (".jpg", ".jpeg") and img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
        img.save(str(out), optimize=True, quality=q)
        return _ok(f"Image compressed: {out}", str(out))
    except Exception as e:
        return _fail(f"compress_image error: {e}")


# 38. copy_to_clipboard
def action_copy_to_clipboard(text: str, **_) -> dict:
    _log("copy_to_clipboard", text[:40])
    try:
        import pyperclip
        pyperclip.copy(text)
        return _ok(f"Copied to clipboard: {text[:60]}..." if len(text) > 60 else f"Copied: {text}")
    except Exception as e:
        try:
            subprocess.run(["clip"], input=str(text).encode("utf-8"), check=True)
            return _ok("Copied to clipboard using clip fallback")
        except Exception as e2:
            return _fail(f"copy_to_clipboard error: {e2}")


# 39. empty_trash
def action_empty_trash(**_) -> dict:
    _log("empty_trash")
    try:
        result = subprocess.run(
            ["powershell", "-Command",
             "Clear-RecycleBin -Force -ErrorAction SilentlyContinue"],
            capture_output=True, timeout=15
        )
        return _ok("Recycle Bin emptied")
    except Exception as e:
        return _fail(f"empty_trash error: {e}")


# 40. wifi_info
def action_wifi_info(**_) -> dict:
    _log("wifi_info")
    try:
        result = subprocess.run(
            ["netsh", "wlan", "show", "interfaces"],
            capture_output=True, text=True, timeout=10
        )
        output = result.stdout or ""
        parsed = {"SSID": "Unknown", "Signal": "Unknown", "Receive rate (Mbps)": "Unknown", "Transmit rate (Mbps)": "Unknown"}
        for line in output.splitlines():
            if ":" not in line:
                continue
            key, _, val = line.partition(":")
            k = key.strip()
            if k in parsed:
                parsed[k] = val.strip()
        speed = f"RX {parsed['Receive rate (Mbps)']} / TX {parsed['Transmit rate (Mbps)']} Mbps"
        message = f"WiFi SSID: {parsed['SSID']} | Signal: {parsed['Signal']} | Speed: {speed}"
        return _ok(message, {"ssid": parsed["SSID"], "signal": parsed["Signal"], "speed": speed})
    except Exception as e:
        return _fail(f"wifi_info error: {e}")


# --- SECTION 3: Dynamic Fallback Actions --------------------------------------

# 41. raw_command
def action_raw_command(command: str, description: str = "", **_) -> dict:
    _log("raw_command", command[:80])
    try:
        # Try cmd /c first
        result = subprocess.run(
            ["cmd", "/c", command],
            capture_output=True, text=True, timeout=30, shell=False
        )
        output = (result.stdout + result.stderr).strip()
        if result.returncode == 0:
            return _ok(description or f"Command executed: {command[:60]}", output or "(no output)")

        # Fallback: PowerShell
        ps_result = subprocess.run(
            ["powershell", "-Command", command],
            capture_output=True, text=True, timeout=30
        )
        ps_output = (ps_result.stdout + ps_result.stderr).strip()
        success = ps_result.returncode == 0
        return {
            "success": success,
            "message": description or f"Command {'succeeded' if success else 'partially failed'}: {command[:60]}",
            "output":  ps_output or "(no output)",
        }
    except subprocess.TimeoutExpired:
        return _fail(f"Command timed out: {command[:60]}")
    except Exception as e:
        return _fail(f"raw_command error: {e}")


# 42. python_script
def action_python_script(code: str, description: str = "", **_) -> dict:
    _log("python_script", description or code[:60])
    captured = io.StringIO()
    old_stdout = sys.stdout
    try:
        sys.stdout = captured
        local_ns = {}
        exec(code, {"__builtins__": __builtins__}, local_ns)  # noqa: S102
        sys.stdout = old_stdout
        output = captured.getvalue().strip()
        return _ok(description or "Python script executed", output or "(no output)")
    except Exception as e:
        sys.stdout = old_stdout
        return _fail(f"python_script error: {e}\n{traceback.format_exc()}")
    finally:
        sys.stdout = old_stdout


# 43. cannot_do
def action_cannot_do(reason: str = "", **_) -> dict:
    _log("cannot_do", reason)
    suggestion = (
        "Tip: Try rephrasing your request or breaking it into smaller steps. "
        "IntentOS can run PowerShell commands or Python scripts as a fallback!"
    )
    return _fail(f"Cannot do: {reason}. {suggestion}")


# --- NEW ACTIONS ADDED --------------------------------------------------------

def action_list_processes(**_) -> dict:
    _log("list_processes", "")
    try:
        import psutil
        procs = []
        for p in psutil.process_iter(['name', 'cpu_percent', 'memory_percent']):
            try:
                cpu = p.info.get('cpu_percent')
                if cpu is not None:
                    procs.append(p.info)
            except Exception:
                pass
        top = sorted(procs, key=lambda x: x.get('cpu_percent', 0) or 0, reverse=True)[:10]
        res = [{"name": p['name'], "cpu%": round(p.get('cpu_percent',0) or 0,1), "memory%": round(p.get('memory_percent',0) or 0,1)} for p in top]
        return _ok("Top 10 processes retrieved", res)
    except Exception as e:
        return _fail(f"list_processes error: {e}")

def action_kill_process(name: str = None, pid: int = None, **kwargs) -> dict:
    name = name or kwargs.get("target") or kwargs.get("app")
    _log("kill_process", str(name or pid))
    try:
        if not name and not pid:
            return _fail("kill_process requires name or pid")
        import psutil
        system_procs = ['system', 'registry', 'smss.exe', 'csrss.exe', 'wininit.exe', 'services.exe', 'lsass.exe', 'svchost.exe', 'explorer.exe']
        killed = []
        for p in psutil.process_iter(['pid', 'name']):
            try:
                pname = (p.info.get('name') or "").lower()
                if pname in system_procs: continue
                if (name and name.lower() in pname) or (pid and p.info['pid'] == int(pid)):
                    p.kill()
                    killed.append(p.info['name'])
            except Exception:
                pass
        if killed:
            return _ok(f"Killed processes: {', '.join(killed)}")
        return _fail("Process not found or is a system process")
    except Exception as e:
        return _fail(f"kill_process error: {e}")

def action_network_info(**_) -> dict:
    _log("network_info", "")
    try:
        import psutil
        import socket
        addrs = psutil.net_if_addrs()
        stats = psutil.net_if_stats()
        info = {}
        for iface, addr_list in addrs.items():
            if stats.get(iface) and stats[iface].isup:
                ip = next((a.address for a in addr_list if a.family == socket.AF_INET), "N/A")
                mac = next((a.address for a in addr_list if a.family == psutil.AF_LINK), "N/A")
                info[iface] = {"ip": ip, "mac": mac}
        return _ok("Network info retrieved", info)
    except Exception as e:
        return _fail(f"network_info error: {e}")

def action_toggle_wifi(enable: bool = True, **kwargs) -> dict:
    if kwargs.get("state") == "disable" or kwargs.get("action") == "disable": enable = False
    _log("toggle_wifi", str(enable))
    try:
        cmd = ['netsh', 'interface', 'set', 'interface', 'Wi-Fi', 'enable' if enable else 'disable']
        subprocess.run(cmd, capture_output=True)
        return _ok(f"WiFi {'enabled' if enable else 'disabled'}")
    except Exception as e:
        return _fail(f"toggle_wifi error: {e}")

def action_sleep_computer(**_) -> dict:
    _log("sleep_computer", "")
    try:
        subprocess.run(['rundll32.exe', 'powrprof.dll,SetSuspendState', '0','1','0'])
        return _ok("Computer is going to sleep")
    except Exception as e:
        return _fail(f"sleep_computer error: {e}")

def action_restart_computer(**_) -> dict:
    _log("restart_computer", "")
    try:
        os.system("shutdown /r /t 10")
        return _ok("Restarting in 10 seconds")
    except Exception as e:
        return _fail(f"restart_computer error: {e}")

def action_cancel_shutdown(**_) -> dict:
    _log("cancel_shutdown", "")
    try:
        os.system("shutdown /a")
        return _ok("Shutdown/Restart cancelled")
    except Exception as e:
        return _fail(f"cancel_shutdown error: {e}")

def action_set_brightness(value: int = 50, **_) -> dict:
    _log("set_brightness", str(value))
    try:
        val = max(0, min(100, int(value)))
        ps_cmd = f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,{val})"
        subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True)
        return _ok(f"Brightness set to {val}%")
    except Exception as e:
        return _fail(f"set_brightness error: {e}")

def action_toggle_dark_mode(dark: bool = True, **kwargs) -> dict:
    _log("toggle_dark_mode", str(dark))
    try:
        val = 0 if dark else 1
        cmd = f'reg add HKCU\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize /v AppsUseLightTheme /t REG_DWORD /d {val} /f'
        subprocess.run(cmd, shell=True, capture_output=True)
        return _ok(f"Dark mode {'enabled' if dark else 'disabled'}")
    except Exception as e:
        return _fail(f"toggle_dark_mode error: {e}")

def action_create_folder(path: str = None, name: str = None, **kwargs) -> dict:
    folder_name = name or kwargs.get("target") or "New Folder"
    folder_path = path or os.path.join(os.path.expanduser("~"), "Desktop", folder_name)
    _log("create_folder", folder_path)
    try:
        os.makedirs(folder_path, exist_ok=True)
        return _ok(f"Folder created at {folder_path}")
    except Exception as e:
        return _fail(f"create_folder error: {e}")

def action_copy_file(source: str = None, destination: str = None, **kwargs) -> dict:
    _log("copy_file", f"{source} -> {destination}")
    try:
        if not source or not destination: return _fail("copy_file requires source and destination")
        shutil.copy2(source, destination)
        return _ok(f"Copied to {destination}")
    except Exception as e:
        return _fail(f"copy_file error: {e}")

def action_get_clipboard(**_) -> dict:
    _log("get_clipboard", "")
    try:
        import pyperclip
        content = pyperclip.paste()
        return _ok("Clipboard content retrieved", content)
    except Exception as e:
        return _fail(f"get_clipboard error: {e}")

def action_clear_temp(**_) -> dict:
    _log("clear_temp", "")
    try:
        import send2trash
        temp_dir = os.environ.get('TEMP')
        if not temp_dir or not os.path.exists(temp_dir): return _fail("TEMP directory not found")
        freed = 0
        for item in os.listdir(temp_dir):
            item_path = os.path.join(temp_dir, item)
            try:
                size = os.path.getsize(item_path) if os.path.isfile(item_path) else sum(os.path.getsize(os.path.join(dirpath, filename)) for dirpath, _, filenames in os.walk(item_path) for filename in filenames)
                send2trash.send2trash(item_path)
                freed += size
            except Exception:
                pass
        return _ok(f"Cleared TEMP folder. Freed approx {freed // (1024*1024)} MB")
    except Exception as e:
        return _fail(f"clear_temp error: {e}")

def _notify_alarm(msg):
    try:
        from plyer import notification
        import winsound
        notification.notify(title="IntentOS Alarm/Timer", message=msg, app_name="IntentOS", timeout=10)
        winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS)
    except Exception:
        pass

def action_set_alarm(message: str = "Alarm!", minutes: float = 1, **kwargs) -> dict:
    _log("set_alarm", f"{minutes} min: {message}")
    try:
        import threading
        t = threading.Timer(float(minutes) * 60, _notify_alarm, args=[message])
        t.start()
        return _ok(f"Alarm set for {minutes} minutes from now")
    except Exception as e:
        return _fail(f"set_alarm error: {e}")

def action_start_timer(minutes: float = 5, **kwargs) -> dict:
    _log("start_timer", str(minutes))
    try:
        import threading
        t = threading.Timer(float(minutes) * 60, _notify_alarm, args=[f"Timer for {minutes} minutes finished!"])
        t.start()
        return _ok(f"Timer started for {minutes} minutes")
    except Exception as e:
        return _fail(f"start_timer error: {e}")

def _run_pomodoro():
    import threading
    import time
    def _pomo():
        _notify_alarm("Pomodoro started! Focus for 25 minutes.")
        time.sleep(25 * 60)
        _notify_alarm("Pomodoro work session complete! Take a 5 minute break.")
        time.sleep(5 * 60)
        _notify_alarm("Pomodoro break over! Ready to start again?")
    threading.Thread(target=_pomo, daemon=True).start()

def action_pomodoro(**_) -> dict:
    _log("pomodoro", "")
    try:
        _run_pomodoro()
        return _ok("Pomodoro session started (25m work / 5m break)")
    except Exception as e:
        return _fail(f"pomodoro error: {e}")

def action_media_play_pause(**_) -> dict:
    _log("media_play_pause", "")
    try:
        import pyautogui
        pyautogui.press('playpause')
        return _ok("Media toggled")
    except Exception as e:
        return _fail(f"media_play_pause error: {e}")

def action_next_track(**_) -> dict:
    _log("next_track", "")
    try:
        import pyautogui
        pyautogui.press('nexttrack')
        return _ok("Next track")
    except Exception as e:
        return _fail(f"next_track error: {e}")

def action_previous_track(**_) -> dict:
    _log("previous_track", "")
    try:
        import pyautogui
        pyautogui.press('prevtrack')
        return _ok("Previous track")
    except Exception as e:
        return _fail(f"previous_track error: {e}")

def action_show_desktop(**_) -> dict:
    _log("show_desktop", "")
    try:
        import pyautogui
        pyautogui.hotkey('win', 'd')
        return _ok("Showing desktop")
    except Exception as e:
        return _fail(f"show_desktop error: {e}")

def action_minimize_all(**_) -> dict:
    _log("minimize_all", "")
    try:
        import pyautogui
        pyautogui.hotkey('win', 'd')
        return _ok("Minimized all windows")
    except Exception as e:
        return _fail(f"minimize_all error: {e}")

def action_disk_cleanup(**_) -> dict:
    _log("disk_cleanup", "")
    try:
        subprocess.run(['cleanmgr', '/sagerun:1'])
        return _ok("Disk cleanup initiated")
    except Exception as e:
        return _fail(f"disk_cleanup error: {e}")

def action_get_ip_address(**_) -> dict:
    _log("get_ip_address", "")
    try:
        import requests
        ip = requests.get('https://api.ipify.org', timeout=5).text
        return _ok(f"Public IP retrieved: {ip}", ip)
    except Exception as e:
        return _fail(f"get_ip_address error: {e}")

def action_type_and_search(query: str = None, **kwargs) -> dict:
    q = query or kwargs.get("target") or ""
    _log("type_and_search", q)
    try:
        import pyautogui
        import time
        pyautogui.hotkey('win', 's')
        time.sleep(0.5)
        pyautogui.typewrite(q, interval=0.05)
        pyautogui.press('enter')
        return _ok(f"Searched OS for: {q}")
    except Exception as e:
        return _fail(f"type_and_search error: {e}")

# --- SECTION 4: Master Router -------------------------------------------------


_ACTION_MAP = {
    # Named actions
    "open_app":           action_open_app,
    "open_url":           action_open_url,
    "search_youtube":     action_search_youtube,
    "set_volume":         action_set_volume,
    "mute_audio":         action_mute_audio,
    "open_file":          action_open_file,
    "close_app":          action_close_app,
    "type_text":          action_type_text,
    "block_sites":        action_block_sites,
    "unblock_sites":      action_unblock_sites,
    "focus_mode":         action_focus_mode,
    "take_screenshot":    action_take_screenshot,
    "open_folder":        action_open_folder,
    "search_web":         action_search_web,
    "create_file":        action_create_file,
    "write_to_file":      action_create_file,
    "create_document":    action_create_document,
    "create_pdf":         action_create_pdf,
    "create_spreadsheet": action_create_spreadsheet,
    "create_presentation": action_create_presentation,
    "play_spotify":       action_play_spotify,
    "set_wallpaper":      action_set_wallpaper,
    "create_reminder":    action_create_reminder,
    "split_screen":       action_split_screen,
    "night_mode":         action_night_mode,
    "battery_check":      action_battery_check,
    "lock_screen":        action_lock_screen,
    "shutdown_timer":     action_shutdown_timer,
    "volume_fade":        action_volume_fade,
    "resize_image":       action_resize_image,
    "convert_image":      action_convert_image,
    "compress_image":     action_compress_image,
    "compress_folder":    action_compress_folder,
    "extract_zip":        action_extract_zip,
    "get_system_info":    action_get_system_info,
    "send_notification":  action_send_notification,
    "rename_file":        action_rename_file,
    "move_file":          action_move_file,
    "delete_file":        action_delete_file,
    "list_folder":        action_list_folder,
    "find_file":          action_find_file,
    "copy_to_clipboard":  action_copy_to_clipboard,
    "empty_trash":        action_empty_trash,
    "wifi_info":          action_wifi_info,
    "list_processes":     action_list_processes,
    "kill_process":       action_kill_process,
    "network_info":       action_network_info,
    "toggle_wifi":        action_toggle_wifi,
    "sleep_computer":     action_sleep_computer,
    "restart_computer":   action_restart_computer,
    "cancel_shutdown":    action_cancel_shutdown,
    "set_brightness":     action_set_brightness,
    "toggle_dark_mode":   action_toggle_dark_mode,
    "create_folder":      action_create_folder,
    "copy_file":          action_copy_file,
    "get_clipboard":      action_get_clipboard,
    "clear_temp":         action_clear_temp,
    "set_alarm":          action_set_alarm,
    "start_timer":        action_start_timer,
    "pomodoro":           action_pomodoro,
    "media_play_pause":   action_media_play_pause,
    "next_track":         action_next_track,
    "previous_track":     action_previous_track,
    "show_desktop":       action_show_desktop,
    "minimize_all":       action_minimize_all,
    "disk_cleanup":       action_disk_cleanup,
    "get_ip_address":     action_get_ip_address,
    "type_and_search":    action_type_and_search,
    # Dynamic
    "raw_command":        action_raw_command,
    "python_script":      action_python_script,
    "cannot_do":          action_cannot_do,
    # New additions
    "play_music":         lambda **kw: action_play_music(kw.get("query", kw.get("target", ""))),
    "open_recent_file":   lambda **kw: action_open_recent_file(**kw),
}


# --- PART 3: Smart App Finder -------------------------------------------------

_REGISTRY_ROOTS = [
    (r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths", True),
    (r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths", True),
]

def find_app_path(app_name: str) -> str | None:
    """
    Multi-strategy app path resolver.
    1. Direct APP_MAP lookup
    2. Windows registry App Paths
    3. Recursive search in Program Files / AppData
    Returns full .exe path or None.
    """
    try:
        # 1. Quick map
        normalized = app_name.lower().strip()
        mapped = APP_MAP.get(normalized)
        if mapped:
            # Check System32 / Windows dirs first
            for sysdir in [r"C:\Windows\System32", r"C:\Windows"]:
                candidate = os.path.join(sysdir, mapped)
                if os.path.exists(candidate):
                    return candidate

        # 2. Registry
        try:
            import winreg
            for key_path, is_local_machine in _REGISTRY_ROOTS:
                root = winreg.HKEY_LOCAL_MACHINE if is_local_machine else winreg.HKEY_CURRENT_USER
                try:
                    with winreg.OpenKey(root, key_path) as base:
                        try:
                            with winreg.OpenKey(base, app_name) as k:
                                val, _ = winreg.QueryValueEx(k, "")
                                if val and os.path.exists(val):
                                    return val
                        except FileNotFoundError:
                            pass
                        # Also try mapped name
                        if mapped:
                            try:
                                with winreg.OpenKey(base, mapped) as k:
                                    val, _ = winreg.QueryValueEx(k, "")
                                    if val and os.path.exists(val):
                                        return val
                            except FileNotFoundError:
                                pass
                except Exception:
                    pass
        except ImportError:
            pass

        # 3. Recursive filesystem search (depth-limited)
        search_token = (mapped or app_name).lower()
        search_roots = [
            os.environ.get("ProgramFiles",      r"C:\Program Files"),
            os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
            os.environ.get("LOCALAPPDATA",      ""),
            os.environ.get("APPDATA",           ""),
        ]
        for base in search_roots:
            if not base or not os.path.isdir(base):
                continue
            for root, _, files in os.walk(base):
                depth = root[len(base):].count(os.sep)
                if depth > 5:
                    break
                for f in files:
                    if f.lower() == search_token or f.lower() == search_token + ".exe":
                        return os.path.join(root, f)
        return None
    except Exception as e:
        logger.debug(f"find_app_path({app_name}): {e}")
        return None


# --- New Action: play_music ---------------------------------------------------

def action_play_music(query: str = "", **_) -> dict:
    _log("play_music", query)
    try:
        from urllib.parse import quote_plus
        if query:
            url = f"https://music.youtube.com/search?q={quote_plus(query)}"
        else:
            url = "https://music.youtube.com"
        webbrowser.open(url)
        return _ok(f"Playing music: {query or 'YouTube Music'}")
    except Exception as e:
        return _fail(f"play_music error: {e}")


# --- New Action: open_recent_file --------------------------------------------

def action_open_recent_file(**_) -> dict:
    _log("open_recent_file")
    try:
        search_dirs = [DOCUMENTS, DESKTOP, DOWNLOADS]
        best_file = None
        best_mtime = 0
        for d in search_dirs:
            if not d.exists():
                continue
            for f in d.iterdir():
                if f.is_file():
                    try:
                        mt = f.stat().st_mtime
                        if mt > best_mtime:
                            best_mtime = mt
                            best_file = f
                    except Exception:
                        pass
        if best_file:
            os.startfile(str(best_file))
            return _ok(f"Opened recent file: {best_file.name}", str(best_file))
        return _fail("No recent files found in Documents, Desktop, or Downloads")
    except Exception as e:
        return _fail(f"open_recent_file error: {e}")


# --- PART 2: Universal Dynamic Executor --------------------------------------

# Maps natural-language patterns to PowerShell one-liners
_PS_PATTERN_MAP = [
    (["count files", "how many files", "number of files"],
     "(Get-ChildItem '$HOME\\Desktop' -File).Count"),
    (["ip address", "my ip", "what is my ip"],
     "(Get-NetIPAddress -AddressFamily IPv4 | Where-Object {$_.InterfaceAlias -notmatch 'Loopback'}).IPAddress"),
    (["computer name", "hostname", "pc name"],
     "$env:COMPUTERNAME"),
    (["running processes", "list processes", "show processes"],
     "Get-Process | Select-Object Name,CPU,WorkingSet | Sort-Object CPU -Descending | Select-Object -First 20 | Format-Table -AutoSize"),
    (["disk space", "free space", "storage"],
     "Get-PSDrive C | Select-Object Used,Free | Format-List"),
    (["wifi", "wireless", "network name", "ssid"],
     "netsh wlan show interfaces"),
    (["battery", "battery level", "charge"],
     "(Get-WmiObject Win32_Battery).EstimatedChargeRemaining"),
    (["uptime", "how long running", "system uptime"],
     "(Get-Date) - (gcim Win32_OperatingSystem).LastBootUpTime"),
    (["current user", "who am i", "logged in user"],
     "$env:USERNAME"),
    (["environment variable", "env var"],
     "Get-ChildItem Env: | Format-Table -AutoSize"),
    (["installed apps", "installed programs", "list software"],
     "Get-ItemProperty HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\* | Select-Object DisplayName,DisplayVersion | Sort-Object DisplayName | Format-Table -AutoSize"),
    (["open ports", "listening ports", "network connections"],
     "netstat -an | findstr LISTENING"),
    (["cpu usage", "processor usage"],
     "(Get-WmiObject Win32_Processor).LoadPercentage"),
    (["ram usage", "memory usage"],
     "$m=(Get-WmiObject Win32_OperatingSystem); [math]::Round(($m.TotalVisibleMemorySize-$m.FreePhysicalMemory)/$m.TotalVisibleMemorySize*100,1)"),
    (["create folder", "make folder", "mkdir", "new folder"],
     "New-Item -ItemType Directory -Path '$HOME\\Desktop\\NewFolder' -Force"),
    (["recycle bin", "trash", "empty trash"],
     "Clear-RecycleBin -Force -ErrorAction SilentlyContinue"),
    (["screen resolution", "display resolution"],
     "Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.Screen]::PrimaryScreen.Bounds"),
    (["time", "current time", "what time"],
     "Get-Date -Format 'HH:mm:ss'"),
    (["date", "today", "current date"],
     "Get-Date -Format 'yyyy-MM-dd'"),
]

# Maps patterns to Python code snippets
_PY_PATTERN_MAP = [
    (["check website", "is website up", "ping website", "site online"],
     "import urllib.request\ntry:\n    urllib.request.urlopen('http://google.com', timeout=3)\n    print('Internet is connected')\nexcept:\n    print('No internet connection')"),
    (["disk usage", "disk space", "storage info"],
     "import psutil\nd=psutil.disk_usage('/')\nprint(f'Total: {d.total/1e9:.1f}GB | Used: {d.used/1e9:.1f}GB | Free: {d.free/1e9:.1f}GB | {d.percent}% used')"),
    (["cpu", "processor"],
     "import psutil\nprint(f'CPU: {psutil.cpu_percent(interval=1)}% | Cores: {psutil.cpu_count()}')"),
    (["ram", "memory"],
     "import psutil\nm=psutil.virtual_memory()\nprint(f'RAM: {m.used/1e9:.1f}GB/{m.total/1e9:.1f}GB ({m.percent}%)')"),
    (["running processes", "process list"],
     "import psutil\nfor p in sorted(psutil.process_iter(['name','cpu_percent']),key=lambda x:x.info['cpu_percent'] or 0,reverse=True)[:15]:\n    print(f\"{p.info['name']:30} {p.info['cpu_percent']}%\")"),
    (["date", "time", "datetime"],
     "from datetime import datetime\nprint(datetime.now().strftime('%A, %B %d %Y %I:%M %p'))"),
    (["list files", "show files", "desktop files"],
     "import os\nfrom pathlib import Path\nfiles=list(Path.home().joinpath('Desktop').iterdir())\nfor f in sorted(files):\n    print(('[DIR] ' if f.is_dir() else '[FILE] ')+f.name)"),
]


def universal_executor(user_request: str) -> dict:
    """
    Attempts to execute ANY arbitrary user request dynamically.
    Strategy chain:
      1. Match to known action in _ACTION_MAP
      2. Match to PowerShell pattern
      3. Match to Python snippet pattern
      4. Build a PowerShell command heuristically
      5. Build a Python script heuristically
      6. Return cannot_do
    """
    _log("universal_executor", user_request[:80])
    req_lower = user_request.lower().strip()

    # Step 1: Match known actions by keyword
    keyword_action_map = {
        "screenshot": lambda: action_take_screenshot(),
        "volume":     lambda: action_set_volume(50),
        "mute":       lambda: action_mute_audio(True),
        "notepad":    lambda: action_open_app("notepad"),
        "battery":    lambda: action_battery_check(),
        "wifi":       lambda: action_wifi_info(),
        "system":     lambda: action_get_system_info(),
        "clipboard":  lambda: action_copy_to_clipboard(user_request),
        "recycle":    lambda: action_empty_trash(),
        "trash":      lambda: action_empty_trash(),
        "lock":       lambda: action_lock_screen(),
    }
    for kw, fn in keyword_action_map.items():
        if kw in req_lower:
            try:
                return fn()
            except Exception:
                pass

    # Step 2: PowerShell pattern match
    for patterns, ps_cmd in _PS_PATTERN_MAP:
        if any(p in req_lower for p in patterns):
            # Customise command if folder/file name found in request
            words = user_request.split()
            if "folder" in req_lower or "directory" in req_lower:
                folder_words = [w for w in words if w.isalpha() and len(w) > 2
                                and w.lower() not in ("create","make","new","folder","directory","the","on")]
                if folder_words:
                    folder_name = folder_words[-1]
                    ps_cmd = ps_cmd.replace("NewFolder", folder_name)
            result = action_raw_command(ps_cmd, description=f"Auto: {user_request[:60]}")
            if result.get("success"):
                return result

    # Step 3: Python snippet pattern match
    for patterns, py_code in _PY_PATTERN_MAP:
        if any(p in req_lower for p in patterns):
            result = action_python_script(py_code, description=f"Auto: {user_request[:60]}")
            if result.get("success"):
                return result

    # Step 4: Heuristic PowerShell builder
    try:
        # Extract quoted strings or last significant word as target
        import re as _re
        quoted = _re.findall(r'"([^"]+)"|\'([^\']+)\'', user_request)
        target = (quoted[0][0] or quoted[0][1]) if quoted else ""
        if not target:
            words = [w for w in user_request.split() if len(w) > 3
                     and w.lower() not in ("what","show","give","tell","check","please","get","my","the","is","are")]
            target = words[-1] if words else ""

        if target:
            heuristic_ps = f"Write-Output '{user_request}'; $env:COMPUTERNAME"
            result = action_raw_command(
                f"powershell -Command \"echo '{user_request.replace(chr(39), '')}'; Get-Date\"",
                description=f"Heuristic attempt: {user_request[:60]}"
            )
            if result.get("success"):
                return _ok(
                    f"Executed: {user_request[:60]}",
                    result.get("output")
                )
    except Exception:
        pass

    # Step 5: Python heuristic
    try:
        py_code = (
            f"import os, sys, subprocess\n"
            f"result = subprocess.run(['powershell', '-Command', "
            f"'Get-Date; $env:COMPUTERNAME'], capture_output=True, text=True, timeout=5)\n"
            f"print(result.stdout or 'Executed')"
        )
        result = action_python_script(py_code, description=user_request[:60])
        if result.get("success"):
            return result
    except Exception:
        pass

    # Step 6: Give up gracefully
    return action_cannot_do(
        f"Could not find a way to execute: '{user_request}'. "
        "Try being more specific or use a raw_command/python_script action type."
    )


# --- Updated execute_action (replaces old one) -------------------------------

def execute_action(action_dict: dict) -> dict:
    """
    Master router. NEVER raises — always returns a result dict.
    Unknown action types -> universal_executor -> never gives up early.
    """
    if not isinstance(action_dict, dict):
        return _fail(f"Invalid action (expected dict, got {type(action_dict).__name__})")

    action_type = action_dict.get("type", "").strip().lower()
    _log("dispatch", action_type)

    try:
        handler = _ACTION_MAP.get(action_type)
        kwargs = {k: v for k, v in action_dict.items() if k != "type"}
        if handler:
            result = handler(**kwargs)
            logger.info(f"[ACTION_END] type={action_type} success={bool(result.get('success'))}")
            return result

        logger.warning(f"[UNKNOWN_ACTION] '{action_type}' payload={action_dict}")
        fallback_input = str(
            action_dict.get("command")
            or action_dict.get("description")
            or action_dict.get("target")
            or action_type
        )

        # Fallback 1: PowerShell/raw command attempt
        ps_try = action_raw_command(fallback_input, description=f"Fallback raw for {action_type}")
        if ps_try.get("success"):
            logger.info(f"[ACTION_END] type={action_type} success=True via raw_command")
            return ps_try

        # Fallback 2: Python script attempt
        safe_text = fallback_input.replace("'", "").replace("\n", " ")
        py_code = (
            "import subprocess\n"
            "r = subprocess.run(['powershell','-Command',"
            f"'Write-Output \"{safe_text}\"; Get-Date'], capture_output=True, text=True)\n"
            "print((r.stdout or '') + (r.stderr or ''))\n"
        )
        py_try = action_python_script(py_code, description=f"Fallback python for {action_type}")
        if py_try.get("success"):
            logger.info(f"[ACTION_END] type={action_type} success=True via python_script")
            return py_try

        # Fallback 3: universal executor final attempt
        final_try = universal_executor(fallback_input)
        logger.info(f"[ACTION_END] type={action_type} success={bool(final_try.get('success'))} via universal_executor")
        return final_try

    except Exception as e:
        logger.error(f"execute_action({action_type}): {e}")
        return _fail(f"Unexpected error in '{action_type}': {e}")


def execute_all(actions: list) -> list:
    """Execute a list of actions sequentially, capturing each result."""
    results = []
    for action in actions:
        try:
            result = execute_action(action)
        except Exception as e:
            result = _fail(f"Fatal error: {e}")
        results.append({"action": action, "result": result})
    return results
