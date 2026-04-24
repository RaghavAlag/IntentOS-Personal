"""
IntentOS — Action Executor
Executes tool calls returned by the Groq AI engine on the Windows desktop.
Each executor function maps to a tool name defined in groq_engine.py.
"""

import os
import time
import logging
import subprocess
from pathlib import Path
from typing import Any

import pyautogui
import pyperclip
import psutil
from plyer import notification

logger = logging.getLogger(__name__)

# Safety settings for pyautogui
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.05


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _desktop_path() -> Path:
    return Path(os.path.expanduser('~/Desktop'))


def _resolve_output_dir(output_dir: str | None) -> Path:
    if output_dir:
        p = Path(output_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p
    return _desktop_path()


# ─── Executors ────────────────────────────────────────────────────────────────

def execute_open_application(app_name: str, args: list[str] | None = None) -> dict:
    """Opens a Windows application."""
    try:
        cmd = [app_name] + (args or [])
        subprocess.Popen(cmd, shell=True)
        time.sleep(1.5)  # Give the app time to open
        return {'success': True, 'message': f'Opened {app_name}'}
    except Exception as e:
        logger.error(f'open_application failed: {e}')
        return {'success': False, 'error': str(e)}


def execute_type_text(text: str, interval: float = 0.02) -> dict:
    """Types text using pyautogui."""
    try:
        pyautogui.write(text, interval=interval)
        return {'success': True, 'message': f'Typed {len(text)} characters'}
    except Exception as e:
        logger.error(f'type_text failed: {e}')
        return {'success': False, 'error': str(e)}


def execute_press_key(keys: list[str], hotkey: bool = False) -> dict:
    """Presses keys or a hotkey combination."""
    try:
        if hotkey:
            pyautogui.hotkey(*keys)
        else:
            for key in keys:
                pyautogui.press(key)
                time.sleep(0.05)
        return {'success': True, 'message': f'Pressed keys: {keys}'}
    except Exception as e:
        logger.error(f'press_key failed: {e}')
        return {'success': False, 'error': str(e)}


def execute_take_screenshot(filename: str = 'screenshot', region: dict | None = None) -> dict:
    """Takes a screenshot and saves it to the Desktop."""
    try:
        output_dir = _desktop_path() / 'IntentOS_Screenshots'
        output_dir.mkdir(parents=True, exist_ok=True)
        filepath = output_dir / f'{filename}.png'

        if region:
            img = pyautogui.screenshot(region=(
                region['x'], region['y'], region['width'], region['height']
            ))
        else:
            img = pyautogui.screenshot()

        img.save(str(filepath))
        return {'success': True, 'filepath': str(filepath)}
    except Exception as e:
        logger.error(f'take_screenshot failed: {e}')
        return {'success': False, 'error': str(e)}


def execute_set_volume(level: int | None = None, mute: bool | None = None) -> dict:
    """Sets system volume using pycaw."""
    try:
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        import ctypes

        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        volume = ctypes.cast(interface, ctypes.POINTER(IAudioEndpointVolume))

        if mute is not None:
            volume.SetMute(int(mute), None)

        if level is not None:
            scalar = max(0.0, min(1.0, level / 100.0))
            volume.SetMasterVolumeLevelScalar(scalar, None)

        return {'success': True, 'message': f'Volume set to {level}%, mute={mute}'}
    except Exception as e:
        logger.error(f'set_volume failed: {e}')
        return {'success': False, 'error': str(e)}


def execute_create_document(
    doc_type: str,
    filename: str,
    content: str,
    title: str = '',
    output_dir: str | None = None,
) -> dict:
    """Creates a document file of the specified type."""
    out_dir = _resolve_output_dir(output_dir)
    filepath = out_dir / f'{filename}.{doc_type}'

    try:
        if doc_type == 'docx':
            from docx import Document
            doc = Document()
            if title:
                doc.add_heading(title, level=1)
            for paragraph in content.split('\n'):
                if paragraph.strip():
                    doc.add_paragraph(paragraph)
            doc.save(str(filepath))

        elif doc_type == 'pdf':
            from reportlab.lib.pagesizes import letter
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
            from reportlab.lib.styles import getSampleStyleSheet

            doc = SimpleDocTemplate(str(filepath), pagesize=letter)
            styles = getSampleStyleSheet()
            story = []
            if title:
                story.append(Paragraph(title, styles['Title']))
                story.append(Spacer(1, 12))
            for line in content.split('\n'):
                if line.strip():
                    story.append(Paragraph(line, styles['Normal']))
                    story.append(Spacer(1, 6))
            doc.build(story)

        elif doc_type == 'xlsx':
            from openpyxl import Workbook
            wb = Workbook()
            ws = wb.active
            ws.title = title or 'Sheet1'
            for i, line in enumerate(content.split('\n'), start=1):
                cells = line.split(',')
                for j, cell in enumerate(cells, start=1):
                    ws.cell(row=i, column=j, value=cell.strip())
            wb.save(str(filepath))

        elif doc_type == 'pptx':
            from pptx import Presentation
            from pptx.util import Inches, Pt

            prs = Presentation()
            slide_layout = prs.slide_layouts[1]  # Title and Content
            slide = prs.slides.add_slide(slide_layout)
            slide.shapes.title.text = title or filename
            slide.placeholders[1].text = content
            prs.save(str(filepath))

        else:
            return {'success': False, 'error': f'Unsupported doc_type: {doc_type}'}

        logger.info(f'Document created: {filepath}')
        return {'success': True, 'filepath': str(filepath)}

    except Exception as e:
        logger.error(f'create_document failed: {e}')
        return {'success': False, 'error': str(e)}


def execute_clipboard_action(action: str, text: str | None = None) -> dict:
    """Reads from or writes to the system clipboard."""
    try:
        if action == 'read':
            content = pyperclip.paste()
            return {'success': True, 'content': content}
        elif action == 'write':
            if text is None:
                return {'success': False, 'error': 'text is required for write action'}
            pyperclip.copy(text)
            return {'success': True, 'message': 'Text copied to clipboard'}
        else:
            return {'success': False, 'error': f'Unknown clipboard action: {action}'}
    except Exception as e:
        logger.error(f'clipboard_action failed: {e}')
        return {'success': False, 'error': str(e)}


def execute_send_notification(title: str, message: str, timeout: int = 5) -> dict:
    """Sends a Windows desktop notification."""
    try:
        notification.notify(
            title=title,
            message=message,
            app_name='IntentOS',
            timeout=timeout,
        )
        return {'success': True}
    except Exception as e:
        logger.error(f'send_notification failed: {e}')
        return {'success': False, 'error': str(e)}


def execute_list_processes(name_filter: str | None = None) -> dict:
    """Lists running processes, optionally filtered by name."""
    try:
        processes = []
        for proc in psutil.process_iter(['pid', 'name', 'status', 'cpu_percent', 'memory_info']):
            info = proc.info
            if name_filter and name_filter.lower() not in info['name'].lower():
                continue
            processes.append({
                'pid': info['pid'],
                'name': info['name'],
                'status': info['status'],
                'cpu_percent': info['cpu_percent'],
                'memory_mb': round(info['memory_info'].rss / 1024 / 1024, 1) if info['memory_info'] else 0,
            })
        return {'success': True, 'processes': processes[:50]}  # Limit to 50
    except Exception as e:
        logger.error(f'list_processes failed: {e}')
        return {'success': False, 'error': str(e)}


def execute_kill_process(name: str | None = None, pid: int | None = None) -> dict:
    """Kills a process by name or PID."""
    try:
        killed = []
        for proc in psutil.process_iter(['pid', 'name']):
            if pid and proc.pid == pid:
                proc.kill()
                killed.append(f'PID {pid}')
            elif name and name.lower() in proc.info['name'].lower():
                proc.kill()
                killed.append(proc.info['name'])
        return {'success': True, 'killed': killed}
    except Exception as e:
        logger.error(f'kill_process failed: {e}')
        return {'success': False, 'error': str(e)}


# ─── Dispatcher ───────────────────────────────────────────────────────────────

EXECUTOR_MAP = {
    'open_application': execute_open_application,
    'type_text': execute_type_text,
    'press_key': execute_press_key,
    'take_screenshot': execute_take_screenshot,
    'set_volume': execute_set_volume,
    'create_document': execute_create_document,
    'clipboard_action': execute_clipboard_action,
    'send_notification': execute_send_notification,
    'list_processes': execute_list_processes,
    'kill_process': execute_kill_process,
}


def dispatch(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """
    Dispatches a tool call to the appropriate executor function.
    Returns a result dict with at minimum a 'success' key.
    """
    executor = EXECUTOR_MAP.get(tool_name)
    if not executor:
        logger.warning(f'No executor found for tool: {tool_name}')
        return {'success': False, 'error': f'Unknown tool: {tool_name}'}

    logger.info(f'Executing tool: {tool_name} | args: {arguments}')
    return executor(**arguments)
