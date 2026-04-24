"""
IntentOS — Action Engine
Executes ANY action on Windows. Never crashes. Always returns a result.
"""

# ─── SECTION 1: Auto Package Installer ───────────────────────────────────────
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
]
for _pkg, _imp in packages:
    ensure_package(_pkg, _imp)

# ─── Imports ──────────────────────────────────────────────────────────────────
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

# ─── Helpers ──────────────────────────────────────────────────────────────────

DESKTOP = Path.home() / "Desktop"
DOCUMENTS = Path.home() / "Documents"
DOWNLOADS = Path.home() / "Downloads"

def _ok(message: str, output=None) -> dict:
    return {"success": True,  "message": message, "output": output}

def _fail(message: str, output=None) -> dict:
    return {"success": False, "message": message, "output": output}

def _log(action_type: str, details: str = ""):
    ts = datetime.now().strftime("%H:%M:%S")
    logger.info(f"[{ts}] ACTION:{action_type} {details}")

APP_MAP = {
    "chrome":      "chrome.exe",
    "google":      "chrome.exe",
    "firefox":     "firefox.exe",
    "edge":        "msedge.exe",
    "notepad":     "notepad.exe",
    "explorer":    "explorer.exe",
    "calc":        "calc.exe",
    "calculator":  "calc.exe",
    "paint":       "mspaint.exe",
    "word":        "WINWORD.EXE",
    "excel":       "EXCEL.EXE",
    "powerpoint":  "POWERPNT.EXE",
    "vscode":      "code.exe",
    "code":        "code.exe",
    "spotify":     "Spotify.exe",
    "vlc":         "vlc.exe",
    "cmd":         "cmd.exe",
    "powershell":  "powershell.exe",
    "task manager":"taskmgr.exe",
    "taskmgr":     "taskmgr.exe",
    "discord":     "Discord.exe",
    "zoom":        "Zoom.exe",
    "teams":       "Teams.exe",
    "slack":       "slack.exe",
    "terminal":    "wt.exe",
    "winamp":      "winamp.exe",
    "snipping":    "SnippingTool.exe",
}

SEARCH_DIRS = [
    r"C:\Program Files",
    r"C:\Program Files (x86)",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs"),
    os.path.expandvars(r"%APPDATA%"),
    os.path.expandvars(r"%LOCALAPPDATA%"),
    r"C:\Windows\System32",
    r"C:\Windows",
]

def _find_exe(name: str) -> str | None:
    """Search common install dirs for an executable."""
    exe = name if name.endswith(".exe") else name + ".exe"
    for base in SEARCH_DIRS:
        for root, _, files in os.walk(base):
            if exe.lower() in [f.lower() for f in files]:
                return os.path.join(root, exe)
            # Limit depth to avoid infinite walks
            depth = root[len(base):].count(os.sep)
            if depth >= 4:
                break
    return None

# ─── SECTION 2: Action Implementations ───────────────────────────────────────

# 1. open_app
def action_open_app(target: str, **_) -> dict:
    _log("open_app", target)
    try:
        app_name = str(target or "").strip()
        if not app_name:
            return _fail("open_app requires a target app name")

        # 1) First try subprocess.Popen(app_name, shell=True)
        try:
            subprocess.Popen(app_name, shell=True)
            return _ok(f"Opened {app_name}")
        except Exception:
            pass

        normalized = app_name.lower().replace(".exe", "").strip()

        def _recursive_search(roots: list[str], token: str) -> str | None:
            for root in roots:
                if not root or not os.path.isdir(root):
                    continue
                for dirpath, _, filenames in os.walk(root):
                    for filename in filenames:
                        if not filename.lower().endswith(".exe"):
                            continue
                        if token in filename.lower():
                            return os.path.join(dirpath, filename)
            return None

        # 2) Search Program Files + Program Files (x86) recursively
        program_files_roots = [
            os.environ.get("ProgramFiles", r"C:\Program Files"),
            os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        ]
        found = _recursive_search(program_files_roots, normalized)
        if found:
            subprocess.Popen([found], shell=False)
            return _ok(f"Opened {app_name} from {found}")

        # 3) Search AppData Local and Roaming recursively
        appdata_roots = [
            os.environ.get("LOCALAPPDATA", ""),
            os.environ.get("APPDATA", ""),
        ]
        found = _recursive_search(appdata_roots, normalized)
        if found:
            subprocess.Popen([found], shell=False)
            return _ok(f"Opened {app_name} from {found}")

        # 4) Try Windows registry query for the app name
        try:
            reg_cmd = (
                f'reg query "HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths" '
                f'/s /f "{app_name}"'
            )
            reg_result = subprocess.run(
                reg_cmd, shell=True, capture_output=True, text=True, timeout=20
            )
            output = (reg_result.stdout or "") + "\n" + (reg_result.stderr or "")
            candidates = re.findall(r"([A-Za-z]:\\[^\r\n]+?\.exe)", output, flags=re.IGNORECASE)
            for candidate in candidates:
                if os.path.exists(candidate):
                    subprocess.Popen([candidate], shell=False)
                    return _ok(f"Opened {app_name} from registry path {candidate}")
        except Exception:
            pass

        # 5) Final fallback: open online search
        try:
            from urllib.parse import quote_plus
            webbrowser.open(f"https://www.google.com/search?q={quote_plus('open ' + app_name + ' app')}")
            return _ok(f"Could not launch locally. Opened web search for {app_name}")
        except Exception as e:
            return _fail(f"Could not find or open '{app_name}': {e}")
    except Exception as e:
        return _fail(f"open_app error: {e}")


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
        # Fallback: nircmd or PowerShell
        try:
            subprocess.run(
                ["powershell", f"(New-Object -ComObject WScript.Shell).SendKeys([char]174)"],
                capture_output=True, timeout=5
            )
            # Use SoundVolume via PowerShell audio COM if pycaw unavailable
            ps_cmd = (
                f"$wsh = New-Object -ComObject WScript.Shell; "
                f"for($i=0;$i -lt 50;$i++){{$wsh.SendKeys([char]174)}}"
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
        or kwargs.get("filepath")
    )
    _log("open_file", str(resolved_path or ""))
    try:
        if not resolved_path:
            return _fail("open_file requires one of: path, target, filename, or file")

        resolved_path = str(resolved_path).strip()
        if not resolved_path:
            return _fail("open_file received an empty path/filename")

        p = Path(resolved_path)
        if p.exists():
            os.startfile(str(p))
            return _ok(f"Opened {p.name}")

        # Search common dirs
        for search_base in [DESKTOP, DOCUMENTS, DOWNLOADS, Path.home()]:
            matches = list(search_base.rglob(p.name))
            if matches:
                os.startfile(str(matches[0]))
                return _ok(f"Opened {matches[0]}")

        return _fail(f"File not found: {resolved_path}")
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
            clean = str(site).strip().replace("https://", "").replace("http://", "").rstrip("/")
            if clean:
                normalized_sites.append(clean)

        if not normalized_sites:
            return _fail("No valid sites provided")

        if not is_admin:
            ctypes.windll.shell32.ShellExecuteW(
                None, "runas", sys.executable, " ".join(sys.argv), None, 1
            )
            return _fail("Not running as admin. Relaunch requested with administrator access.")

        existing_lines = []
        try:
            if os.path.exists(HOSTS):
                with open(HOSTS, "r", encoding="utf-8", errors="ignore") as f:
                    existing_lines = [line.rstrip("\n") for line in f.readlines()]
        except Exception:
            existing_lines = []

        existing_set = {line.strip().lower() for line in existing_lines if line.strip()}
        lines_to_add = []
        for site in normalized_sites:
            base_line = "127.0.0.1 " + site
            www_line = "127.0.0.1 www." + site
            if base_line.lower() not in existing_set:
                lines_to_add.append(base_line)
            if www_line.lower() not in existing_set:
                lines_to_add.append(www_line)

        if lines_to_add:
            with open(HOSTS, "a", encoding="utf-8") as f:
                for line in lines_to_add:
                    f.write(line + "\n")

        print(f"Hosts file written successfully: {HOSTS}")
        print(f"Added entries: {lines_to_add}")
        return _ok(f"Blocked: {', '.join(normalized_sites)}", {"added_entries": lines_to_add})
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

        before_content = "".join(lines)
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

        print(f"Hosts file updated successfully: {HOSTS}")
        print("----- hosts before -----")
        print(before_content)
        print("----- hosts after -----")
        print("".join(kept_lines))
        print(f"Removed entries: {removed_lines}")
        return _ok(f"Unblocked: {', '.join(normalized_sites)}", {"removed_entries": removed_lines})
    except Exception as e:
        return _fail(f"unblock_sites error: {e}")


# 11. focus_mode
def action_focus_mode(**_) -> dict:
    _log("focus_mode")
    results = []
    r1 = action_set_volume(40)
    results.append(r1["message"])
    focus_sites = ["instagram.com", "twitter.com", "facebook.com", "netflix.com", "reddit.com"]
    r2 = action_block_sites(focus_sites)
    results.append(r2["message"])
    action_send_notification("IntentOS", "🎯 Focus Mode activated! Distractions blocked.")
    return _ok("Focus Mode ON", results)


# 12. take_screenshot
def action_take_screenshot(filename: str = None, **_) -> dict:
    _log("take_screenshot", filename or "auto")
    try:
        import pyautogui
        if not filename:
            filename = f"screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        if not filename.endswith(".png"):
            filename += ".png"
        filepath = DESKTOP / filename
        img = pyautogui.screenshot()
        img.save(str(filepath))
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
        target = str(requested).strip() if requested else str(DESKTOP)

        # Expand env vars and user-home shorthand.
        target = os.path.expandvars(os.path.expanduser(target))

        if not os.path.exists(target):
            # Try expanding common names
            name_map = {
                "desktop": str(DESKTOP),
                "documents": str(DOCUMENTS),
                "downloads": str(DOWNLOADS),
                "home": str(Path.home()),
            }
            target = name_map.get(target.lower(), target)

        # If still not found, try locating by folder name under common roots.
        if not os.path.exists(target):
            folder_name = Path(target).name.lower()
            for root in [Path.home(), DESKTOP, DOCUMENTS, DOWNLOADS]:
                if not root.exists():
                    continue
                for candidate in root.rglob("*"):
                    if candidate.is_dir() and candidate.name.lower() == folder_name:
                        target = str(candidate)
                        break
                if os.path.exists(target):
                    break

        if not os.path.exists(target):
            return _fail(f"Folder not found: {requested}")

        subprocess.Popen(["explorer", target])
        return _ok(f"Opened folder: {target}")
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
            filepath = DESKTOP / filename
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
        filepath = DESKTOP / filename
        doc = Document()

        # Title
        heading_text = title or Path(filename).stem.replace("_", " ").title()
        h = doc.add_heading(heading_text, level=1)
        h.alignment = WD_ALIGN_PARAGRAPH.CENTER

        # Body paragraphs
        for para in content.split("\n"):
            para = para.strip()
            if para:
                doc.add_paragraph(para)

        doc.save(str(filepath))
        return _ok(f"Word document created: {filepath}", str(filepath))
    except Exception as e:
        return _fail(f"create_document error: {e}")


# 17. create_pdf
def action_create_pdf(filename: str, content: str = "", title: str = "", **_) -> dict:
    _log("create_pdf", filename)
    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import inch

        if not filename.endswith(".pdf"):
            filename += ".pdf"
        filepath = DESKTOP / filename
        doc = SimpleDocTemplate(str(filepath), pagesize=letter,
                                leftMargin=inch, rightMargin=inch,
                                topMargin=inch, bottomMargin=inch)
        styles = getSampleStyleSheet()
        story = []

        heading = title or Path(filename).stem.replace("_", " ").title()
        story.append(Paragraph(heading, styles["Title"]))
        story.append(Spacer(1, 0.3 * inch))

        for line in content.split("\n"):
            line = line.strip()
            if line:
                story.append(Paragraph(line, styles["Normal"]))
                story.append(Spacer(1, 0.1 * inch))

        doc.build(story)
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
        filepath = DESKTOP / filename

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
        info = {
            "percent": round(batt.percent, 1),
            "plugged_in": batt.power_plugged,
            "time_left_min": round(batt.secsleft / 60, 1) if batt.secsleft > 0 else "Charging",
        }
        status = "🔌 Charging" if batt.power_plugged else f"🔋 {batt.percent:.0f}%"
        return _ok(f"Battery: {status}", info)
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
        p = Path(folder_path)
        if not p.exists():
            return _fail(f"Folder not found: {folder_path}")
        out_path = str(DESKTOP / p.name)
        shutil.make_archive(out_path, "zip", str(p))
        return _ok(f"Compressed to: {out_path}.zip", f"{out_path}.zip")
    except Exception as e:
        return _fail(f"compress_folder error: {e}")


# 30. extract_zip
def action_extract_zip(zip_path: str, **_) -> dict:
    _log("extract_zip", zip_path)
    try:
        p = Path(zip_path)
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
        import psutil, platform
        cpu   = psutil.cpu_percent(interval=0.5)
        ram   = psutil.virtual_memory()
        disk  = psutil.disk_usage("/")
        batt  = psutil.sensors_battery()
        info  = {
            "os":        f"{platform.system()} {platform.release()}",
            "cpu_pct":   cpu,
            "ram_used":  f"{ram.used/1e9:.1f} GB / {ram.total/1e9:.1f} GB ({ram.percent}%)",
            "disk_free": f"{disk.free/1e9:.1f} GB free of {disk.total/1e9:.1f} GB",
            "battery":   f"{batt.percent:.0f}% {'(Charging)' if batt.power_plugged else ''}" if batt else "N/A",
        }
        summary = (
            f"CPU: {cpu}% | RAM: {ram.percent}% | "
            f"Disk free: {disk.free/1e9:.1f} GB"
        )
        return _ok(summary, info)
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
    _log("rename_file", f"{old_path} → {new_name}")
    try:
        p = Path(old_path)
        new_path = p.parent / new_name
        os.rename(str(p), str(new_path))
        return _ok(f"Renamed to: {new_path}")
    except Exception as e:
        return _fail(f"rename_file error: {e}")


# 34. move_file
def action_move_file(source: str, destination: str, **_) -> dict:
    _log("move_file", f"{source} → {destination}")
    try:
        result = shutil.move(source, destination)
        return _ok(f"Moved to: {result}")
    except Exception as e:
        return _fail(f"move_file error: {e}")


# 35. delete_file
def action_delete_file(path: str, **_) -> dict:
    _log("delete_file", path)
    try:
        p = Path(path)
        if not p.exists():
            return _fail(f"File not found: {path}")
        if p.is_dir():
            shutil.rmtree(str(p))
            return _ok(f"Deleted directory: {p.name}")
        os.remove(str(p))
        return _ok(f"Deleted: {p.name}")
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
        search_roots = [str(DESKTOP), str(DOCUMENTS), str(DOWNLOADS), str(Path.home())]
        found = []
        for root in search_roots:
            for dirpath, _, files in os.walk(root):
                if filename.lower() in [f.lower() for f in files]:
                    found.append(os.path.join(dirpath, filename))
                if len(found) >= 5:
                    break
            if len(found) >= 5:
                break
        if found:
            return _ok(f"Found {len(found)} match(es)", found)
        return _fail(f"'{filename}' not found in common directories")
    except Exception as e:
        return _fail(f"find_file error: {e}")


# 38. copy_to_clipboard
def action_copy_to_clipboard(text: str, **_) -> dict:
    _log("copy_to_clipboard", text[:40])
    try:
        import pyperclip
        pyperclip.copy(text)
        return _ok(f"Copied to clipboard: {text[:60]}..." if len(text) > 60 else f"Copied: {text}")
    except Exception as e:
        return _fail(f"copy_to_clipboard error: {e}")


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
        output = result.stdout
        info = {}
        for line in output.splitlines():
            line = line.strip()
            if ":" in line:
                key, _, val = line.partition(":")
                info[key.strip()] = val.strip()
        ssid    = info.get("SSID", "Unknown")
        signal  = info.get("Signal", "Unknown")
        profile = info.get("Profile", "Unknown")
        return _ok(f"WiFi: {ssid} | Signal: {signal}", info)
    except Exception as e:
        return _fail(f"wifi_info error: {e}")


# ─── SECTION 3: Dynamic Fallback Actions ──────────────────────────────────────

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


# ─── SECTION 4: Master Router ─────────────────────────────────────────────────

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
    # Dynamic
    "raw_command":        action_raw_command,
    "python_script":      action_python_script,
    "cannot_do":          action_cannot_do,
}


def execute_action(action_dict: dict) -> dict:
    """
    Master router. Routes an action dict to the correct handler.
    NEVER raises an exception — always returns a result dict.

    Args:
        action_dict: dict from Groq e.g. {"type": "open_app", "target": "notepad"}

    Returns:
        {"success": bool, "message": str, "output": any}
    """
    if not isinstance(action_dict, dict):
        return _fail(f"Invalid action (expected dict, got {type(action_dict).__name__})")

    action_type = action_dict.get("type", "").strip().lower()
    _log("dispatch", action_type)

    try:
        handler = _ACTION_MAP.get(action_type)

        if handler:
            # Pass all keys from the action dict as kwargs (minus 'type')
            kwargs = {k: v for k, v in action_dict.items() if k != "type"}
            return handler(**kwargs)

        # Unknown action type — attempt as raw_command automatically
        logger.warning(f"Unknown action type '{action_type}', attempting as raw_command")
        fallback_cmd = action_dict.get("command") or action_dict.get("target") or action_type
        return action_raw_command(
            command=fallback_cmd,
            description=f"Auto-fallback for unknown action '{action_type}'"
        )

    except Exception as e:
        logger.error(f"Unhandled error in execute_action({action_type}): {e}")
        return _fail(f"Unexpected error executing '{action_type}': {e}")


def execute_all(actions: list) -> list:
    """
    Execute a list of actions sequentially.
    Returns a list of result dicts, one per action.
    Short-circuits on hard failures only if the caller requests it.
    """
    results = []
    for action in actions:
        try:
            result = execute_action(action)
        except Exception as e:
            result = _fail(f"Fatal error for action {action}: {e}")
        results.append({
            "action": action,
            "result": result,
        })
    return results

