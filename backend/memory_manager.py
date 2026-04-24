"""
IntentOS — Memory Manager
Handles persistent storage of history, sessions, and preferences.
All I/O is guarded with file locking and try/except — never crashes.
"""

import os
import json
import uuid
import logging
import threading
from datetime import datetime
from pathlib import Path
from collections import Counter

logger = logging.getLogger("intentos.memory")

# ─── Paths ────────────────────────────────────────────────────────────────────

_BACKEND_DIR  = Path(__file__).resolve().parent
MEMORY_DIR    = _BACKEND_DIR / "memory"
HISTORY_FILE  = MEMORY_DIR / "history.json"
SESSIONS_FILE = MEMORY_DIR / "sessions.json"
PREFS_FILE    = MEMORY_DIR / "preferences.json"

# ─── Default structures ───────────────────────────────────────────────────────

_DEFAULT_HISTORY = {
    "total_intents": 0,
    "successful": 0,
    "history": [],
}

_DEFAULT_SESSIONS = {
    "sessions": [],
}

_DEFAULT_PREFS = {
    "theme": "dark",
    "volume_default": 50,
    "notify_on_complete": True,
    "auto_focus_mode": False,
    "language": "en",
}

# ─── File-level lock (prevents concurrent write corruption) ───────────────────

_FILE_LOCK = threading.Lock()


# ─── Low-level helpers ────────────────────────────────────────────────────────

def _ensure_dirs() -> None:
    """Create the memory/ directory if it doesn't exist."""
    try:
        MEMORY_DIR.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        logger.error(f"Could not create memory directory: {e}")


def _read_json(filepath: Path, default: dict) -> dict:
    """
    Read a JSON file. Returns `default` if the file is missing,
    empty, or malformed.
    """
    try:
        _ensure_storage()
        if not filepath.exists() or filepath.stat().st_size == 0:
            _write_json(filepath, default)
            return dict(default)
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
        _write_json(filepath, default)
        return dict(default)
    except json.JSONDecodeError:
        logger.warning(f"Malformed JSON in {filepath.name}, resetting to default.")
        _write_json(filepath, default)
        return dict(default)
    except Exception as e:
        logger.error(f"_read_json({filepath.name}): {e}")
        return dict(default)


def _write_json(filepath: Path, data: dict) -> bool:
    """
    Atomically write data to a JSON file using a temp file + rename.
    Returns True on success.
    """
    tmp = filepath.with_suffix(".tmp")
    try:
        _ensure_dirs()
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        tmp.replace(filepath)
        return True
    except Exception as e:
        logger.error(f"_write_json({filepath.name}): {e}")
        try:
            tmp.unlink(missing_ok=True)
        except Exception:
            pass
        return False


def _init_file(filepath: Path, default: dict) -> None:
    """Create file with defaults if it doesn't already exist."""
    if not filepath.exists():
        _write_json(filepath, default)


def _ensure_storage() -> None:
    """Ensure memory folder and required JSON files always exist."""
    _ensure_dirs()
    _init_file(HISTORY_FILE,  _DEFAULT_HISTORY)
    _init_file(SESSIONS_FILE, _DEFAULT_SESSIONS)
    _init_file(PREFS_FILE,    _DEFAULT_PREFS)


# Run bootstrap at import time
_ensure_storage()


# ─── 1. save_intent ───────────────────────────────────────────────────────────

def save_intent(
    intent: str,
    actions: list,
    result: dict = None,
    execution_time: str = "0s",
) -> dict:
    """
    Persist a completed intent to history.json.

    Args:
        intent:         Natural-language description of the goal.
        actions:        List of action dicts that were executed.
        result:         Dict containing execution results (optional).
        execution_time: Human-readable duration string e.g. '1.4s'.

    Returns:
        The saved history entry dict, or None on failure.
    """
    try:
        success = _infer_success(result, actions)

        entry = {
            "id":             str(uuid.uuid4()),
            "timestamp":      datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "intent":         intent,
            "actions_taken":  actions,
            "result":         result or {},
            "success":        success,
            "execution_time": execution_time,
        }

        with _FILE_LOCK:
            data = _read_json(HISTORY_FILE, _DEFAULT_HISTORY)
            data.setdefault("history", [])
            data.setdefault("total_intents", 0)
            data.setdefault("successful", 0)

            data["history"].insert(0, entry)          # Newest first
            data["history"] = data["history"][:500]   # Cap at 500 entries
            data["total_intents"] += 1
            if success:
                data["successful"] += 1

            _write_json(HISTORY_FILE, data)

        logger.info(f"Saved intent: '{intent}' | success={success} | time={execution_time}")
        return entry

    except Exception as e:
        logger.error(f"save_intent: {e}")
        return None


def _infer_success(result: dict, actions: list) -> bool:
    """Determine overall success from result or actions list."""
    if result is None:
        return True
    if isinstance(result, dict):
        if "success" in result:
            return bool(result["success"])
        if "results" in result and isinstance(result["results"], list):
            statuses = [r.get("result", {}).get("success", True) for r in result["results"]]
            return all(statuses)
    return True


# ─── 2. get_history ───────────────────────────────────────────────────────────

def get_history(limit: int = 20) -> list:
    """
    Return the last `limit` intent history entries (newest first).
    Returns an empty list if the file doesn't exist or is corrupt.
    """
    try:
        data = _read_json(HISTORY_FILE, _DEFAULT_HISTORY)
        history = data.get("history", [])
        return history[:max(1, int(limit))]
    except Exception as e:
        logger.error(f"get_history: {e}")
        return []


# ─── 3. save_session ──────────────────────────────────────────────────────────

def save_session(session_data: dict) -> bool:
    """
    Save the current work session to sessions.json.

    session_data can contain anything (open apps, current task, etc.).
    A timestamp is always injected automatically.

    Returns True on success.
    """
    try:
        if not isinstance(session_data, dict):
            session_data = {"data": session_data}

        session_data["saved_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        session_data.setdefault("id", str(uuid.uuid4()))

        with _FILE_LOCK:
            data = _read_json(SESSIONS_FILE, _DEFAULT_SESSIONS)
            data.setdefault("sessions", [])
            data["sessions"].insert(0, session_data)
            data["sessions"] = data["sessions"][:50]   # Keep last 50
            ok = _write_json(SESSIONS_FILE, data)

        logger.info(f"Session saved: {session_data.get('id')}")
        return ok

    except Exception as e:
        logger.error(f"save_session: {e}")
        return False


# ─── 4. get_last_session ──────────────────────────────────────────────────────

def get_last_session() -> dict:
    """
    Return the most recently saved session dict, or None if no sessions exist.
    """
    try:
        data = _read_json(SESSIONS_FILE, _DEFAULT_SESSIONS)
        sessions = data.get("sessions", [])
        return sessions[0] if sessions else None
    except Exception as e:
        logger.error(f"get_last_session: {e}")
        return None


# ─── 5. save_preference ───────────────────────────────────────────────────────

def save_preference(key: str, value) -> bool:
    """
    Persist a single preference key/value pair.
    Returns True on success.
    """
    try:
        if not key or not isinstance(key, str):
            logger.warning("save_preference: key must be a non-empty string")
            return False

        with _FILE_LOCK:
            prefs = _read_json(PREFS_FILE, _DEFAULT_PREFS)
            prefs[key] = value
            ok = _write_json(PREFS_FILE, prefs)

        logger.info(f"Preference saved: {key} = {value!r}")
        return ok

    except Exception as e:
        logger.error(f"save_preference: {e}")
        return False


# ─── 6. get_preference ────────────────────────────────────────────────────────

def get_preference(key: str, default=None):
    """
    Retrieve a single preference value by key.
    Returns `default` if the key doesn't exist.
    """
    try:
        prefs = _read_json(PREFS_FILE, _DEFAULT_PREFS)
        return prefs.get(key, default)
    except Exception as e:
        logger.error(f"get_preference({key}): {e}")
        return default


# ─── 7. get_all_preferences ───────────────────────────────────────────────────

def get_all_preferences() -> dict:
    """
    Return the full preferences dict.
    Falls back to defaults if the file is missing or corrupt.
    """
    try:
        return _read_json(PREFS_FILE, _DEFAULT_PREFS)
    except Exception as e:
        logger.error(f"get_all_preferences: {e}")
        return dict(_DEFAULT_PREFS)


# ─── 8. clear_history ────────────────────────────────────────────────────────

def clear_history() -> bool:
    """
    Wipe all history entries and reset counters.
    Returns True on success.
    """
    try:
        with _FILE_LOCK:
            ok = _write_json(HISTORY_FILE, dict(_DEFAULT_HISTORY))
        logger.info("History cleared.")
        return ok
    except Exception as e:
        logger.error(f"clear_history: {e}")
        return False


# ─── 9. get_stats ────────────────────────────────────────────────────────────

def get_stats() -> dict:
    """
    Compute and return usage statistics from history.

    Returns:
        {
            "total_intents":     int,
            "successful":        int,
            "failed":            int,
            "success_rate":      float,
            "most_used_actions": list of {"action": str, "count": int},
            "favorite_time":     str,
            "history_count":     int,
        }
    """
    try:
        data    = _read_json(HISTORY_FILE, _DEFAULT_HISTORY)
        history = data.get("history", [])
        total   = data.get("total_intents", len(history))
        success = data.get("successful", sum(1 for h in history if h.get("success")))

        action_counter: Counter = Counter()
        hour_counter:   Counter = Counter()

        for entry in history:
            # Tally action types
            for action in entry.get("actions_taken", []):
                atype = action.get("type") or action.get("action")
                if atype:
                    action_counter[atype] += 1

            # Parse hour from timestamp
            ts = entry.get("timestamp", "")
            try:
                hour = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S").hour
                hour_counter[hour] += 1
            except (ValueError, TypeError):
                pass

        # Top 5 most-used actions
        most_used = [
            {"action": action, "count": count}
            for action, count in action_counter.most_common(5)
        ]

        # Favorite time of day
        favorite_time = "N/A"
        if hour_counter:
            peak_hour = hour_counter.most_common(1)[0][0]
            period    = "AM" if peak_hour < 12 else "PM"
            h12       = peak_hour % 12 or 12
            favorite_time = f"{h12}:00 {period}"

        return {
            "total_intents":     total,
            "successful":        success,
            "failed":            max(0, total - success),
            "success_rate":      round(success / total, 4) if total > 0 else 0.0,
            "most_used_actions": most_used,
            "favorite_time":     favorite_time,
            "history_count":     len(history),
        }

    except Exception as e:
        logger.error(f"get_stats: {e}")
        return {
            "total_intents":     0,
            "successful":        0,
            "failed":            0,
            "success_rate":      0.0,
            "most_used_actions": [],
            "favorite_time":     "N/A",
            "history_count":     0,
        }
