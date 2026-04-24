"""
IntentOS — Flask Backend (Production)
Hybrid AI Pipeline:
  PRIMARY  : Gemini 1.5 Flash (google-genai SDK) — fast, free, high limit
  SECONDARY: NVIDIA NIM (openai-compat) — content creation (write/generate/report)
  FALLBACK : Groq llama-3.1-8b-instant — emergency safety net
"""

import os
import json
import time
import re
import logging
import threading
import subprocess
import traceback
import concurrent.futures
from copy import deepcopy
from datetime import datetime
from pathlib import Path

from flask import Flask, request, jsonify
from flask_cors import CORS
from groq import Groq
from openai import OpenAI as OpenAIClient
from dotenv import load_dotenv

# google-genai (new SDK) — imported lazily in init block below
try:
    from google import genai as _google_genai
    from google.genai import types as _google_types
    GOOGLE_GENAI_SDK_AVAILABLE = True
except ImportError:
    _google_genai = _google_types = None
    GOOGLE_GENAI_SDK_AVAILABLE = False

# Action engine — executes Windows actions
try:
    from action_engine import execute_all, execute_action
    ACTION_ENGINE_AVAILABLE = True
except ImportError as _ie:
    execute_all = execute_action = None
    ACTION_ENGINE_AVAILABLE = False
    logging.getLogger("intentos").warning(f"action_engine not available: {_ie}")

# Memory manager — persists history, sessions, preferences
try:
    import memory_manager as mem
    MEMORY_AVAILABLE = True
except ImportError as _me:
    mem = None
    MEMORY_AVAILABLE = False
    logging.getLogger("intentos").warning(f"memory_manager not available: {_me}")

# NVIDIA NIM engine — complex intents & document generation
try:
    import nvidia_engine as nv
    NVIDIA_AVAILABLE = nv.is_available()
except ImportError as _nve:
    nv = None
    NVIDIA_AVAILABLE = False
    logging.getLogger("intentos").warning(f"nvidia_engine not available: {_nve}")

# --- Environment --------------------------------------------------------------
# Walk up from backend/ to find .env in project root
_BASE_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _BASE_DIR.parent
load_dotenv(dotenv_path=_ROOT_DIR / ".env")
load_dotenv(dotenv_path=_BASE_DIR / ".env")  # Also check backend/.env as fallback

# --- Logging ------------------------------------------------------------------
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("intentos")

# --- Gemini Client (PRIMARY — google-genai SDK) -------------------------------
# Uses gemini-flash-latest alias which resolves to the newest available flash model.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL   = "gemini-flash-latest"  # Stable alias confirmed working

gemini_client = None
if GEMINI_API_KEY and GOOGLE_GENAI_SDK_AVAILABLE:
    try:
        gemini_client = _google_genai.Client(api_key=GEMINI_API_KEY)
        logger.info(f"[AI] Gemini PRIMARY ready. Model: {GEMINI_MODEL}")
    except Exception as _ge:
        logger.error(f"[AI] Gemini init failed: {_ge}")
        gemini_client = None
elif not GOOGLE_GENAI_SDK_AVAILABLE:
    logger.warning("[AI] google-genai SDK not installed. Run: pip install google-genai")
else:
    logger.error("[AI] GEMINI_API_KEY not set. Check your .env file.")

# --- NVIDIA NIM (SECONDARY — content creation) --------------------------------
# Used ONLY for heavy content: write, create, generate, report
NVIDIA_API_KEY  = os.getenv("NVIDIA_API_KEY")
NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
NVIDIA_NIM_MODEL = "meta/llama-3.3-70b-instruct"  # Reliable NVIDIA NIM model

nvidia_nim_client = None
if NVIDIA_API_KEY:
    try:
        nvidia_nim_client = OpenAIClient(
            api_key=NVIDIA_API_KEY,
            base_url=NVIDIA_BASE_URL,
        )
        logger.info(f"[AI] NVIDIA NIM SECONDARY ready. Model: {NVIDIA_NIM_MODEL}")
    except Exception as _nve:
        logger.error(f"[AI] NVIDIA NIM init failed: {_nve}")
        nvidia_nim_client = None
else:
    logger.warning("[AI] NVIDIA_API_KEY not set — content creation will fall back to Gemini.")

# --- Groq Client (EMERGENCY FALLBACK) ----------------------------------------
GROQ_API_KEY        = os.getenv("GROQ_API_KEY")
GROQ_MODEL          = "llama-3.1-8b-instant"
GROQ_FALLBACK_MODEL = "llama-3.1-8b-instant"
groq_client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None
if GROQ_API_KEY:
    logger.info(f"[AI] Groq FALLBACK ready. Model: {GROQ_MODEL}")

# --- System Prompt ------------------------------------------------------------
SYSTEM_PROMPT = """
You are IntentOS, an AI that controls a Windows computer by converting 
user goals into executable actions.

Your job is to analyze what the user wants and return a JSON response 
with a list of actions to execute.

KNOWN ACTION TYPES (use these when they fit):
- open_app: open any application by name
- open_url: open any URL
- search_youtube: search and play on YouTube
- set_volume: set volume 0-100
- mute_audio: mute/unmute
- open_file: open any file
- close_app: close an application
- type_text: type text automatically
- block_sites: block distracting websites
- unblock_sites: unblock websites
- focus_mode: enable focus/study mode
- take_screenshot: capture screen
- open_folder: open any folder
- search_web: search on Google
- play_spotify: play music on Spotify
- create_file: create any file (txt, pdf, docx, xlsx, etc)
- write_to_file: write content to a file
- create_document: create Word document with content
- create_pdf: create PDF with content
- create_spreadsheet: create Excel file with data
- create_presentation: create PowerPoint presentation
- set_wallpaper: change wallpaper
- create_reminder: set a reminder
- split_screen: snap two apps side by side
- night_mode: enable night light
- battery_check: check battery
- lock_screen: lock Windows
- shutdown_timer: schedule shutdown
- volume_fade: gradually lower volume
- convert_image: convert image format
- list_processes: list top running processes
- kill_process: kill process by name or PID
- network_info: get IP, MAC, and wifi info
- toggle_wifi: enable or disable wifi
- sleep_computer: put computer to sleep
- restart_computer: restart the computer
- cancel_shutdown: cancel pending shutdown
- set_brightness: set screen brightness
- toggle_dark_mode: toggle Windows dark mode
- create_folder: create a new folder
- delete_file: safely send file to recycle bin
- copy_file: copy file from source to destination
- get_clipboard: get text from clipboard
- clear_temp: clear temporary files
- set_alarm: set an alarm with message
- start_timer: start a countdown timer
- pomodoro: start a 25m focus / 5m break timer
- media_play_pause: play/pause media
- next_track: skip to next track
- previous_track: go to previous track
- show_desktop: show desktop
- minimize_all: minimize all windows
- disk_cleanup: run windows disk cleanup
- get_ip_address: get public IP address
- type_and_search: open windows search and type query

DYNAMIC FALLBACK (MOST IMPORTANT RULE):
If the user asks for ANYTHING not covered above, you MUST:
1. Think: can this be done with a Windows terminal command, PowerShell, Python script, or any system command?
2. If YES: return action type as "raw_command" with the exact command
3. If it needs a Python script: return type as "python_script" with the full Python code to execute
4. If it needs multiple steps: break it into multiple actions
5. ONLY return "cannot_do" if it is truly impossible or illegal/harmful

You can do ANYTHING that is possible on a Windows computer including:
- File operations (create, rename, move, delete, zip, unzip)
- Document creation (Word, PDF, Excel, PowerPoint)
- System operations (check RAM, CPU, disk space)
- Network operations (check wifi, ping, etc)
- Browser automation
- Text processing
- Image operations
- Any Windows feature

RESPONSE FORMAT (always return valid JSON only, no extra text):
{
  "intent": "short description of what user wants",
  "message": "friendly message to user about what you are doing",
  "actions": [
    {"type": "open_app", "target": "notepad"},
    {"type": "set_volume", "value": 40},
    {"type": "raw_command", "command": "powershell Get-Process", "description": "checking running processes"},
    {"type": "python_script", "code": "import os\nos.rename('old.txt','new.txt')", "description": "renaming the file"},
    {"type": "create_document", "filename": "report.docx", "content": "document content here"},
    {"type": "cannot_do", "reason": "This would require illegal access"}
  ]
}

RULES:
- Never refuse something that is technically possible on Windows
- Always try raw_command or python_script before giving up
- For ANY blocking or unblocking request, ALWAYS use the built-in action types "block_sites" or "unblock_sites" with a "sites" array. NEVER use raw_command for anything related to hosts file, website blocking, or website unblocking. Extract the site names intelligently from user input.
- When user says "open [folder]", use "open_folder" with the exact folder name.
- When user says "find [file]", use "find_file".
- When user says "show system info" or "show performance", use "get_system_info".
- When user says "create presentation", use "create_presentation".
- When user says "convert image", use "convert_image".
- NEVER use "raw_command" when a dedicated action type exists.
- Be creative in finding solutions
- Never return empty actions array unless truly impossible
- Keep friendly message encouraging and helpful
- Return ONLY valid JSON, no markdown, no explanation
"""

# --- App Factory --------------------------------------------------------------

def create_app() -> Flask:
    app = Flask(__name__)
    app.config["JSON_SORT_KEYS"] = False
    app_start = time.time()
    status_metrics = {
        "total_intents_processed": 0,
        "successful_intents": 0,
    }
    ai_state = {"active_model": "gemini" if gemini_client else ("nvidia_nim" if nvidia_nim_client else ("groq" if groq_client else "none"))}

    # Allow requests from Electron renderer (localhost in dev, file:// in prod)
    CORS(app, resources={
        r"/api/*": {
            "origins": [
                "http://localhost:3000",
                "http://127.0.0.1:3000",
                "file://*",
                "*",   # Electron packaged apps use file:// which varies
            ]
        }
    })

    @app.before_request
    def log_request():
        ts = datetime.utcnow().isoformat() + "Z"
        payload = request.get_json(silent=True)
        if payload is None:
            payload = dict(request.args) if request.args else {}
        logger.info(f"[REQUEST] {ts} {request.method} {request.path} input={payload}")

    @app.after_request
    def disable_http_caching(response):
        # Ensure repeated identical requests are never served from caches.
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response

    def parse_plan_response(raw_content: str) -> dict:
        cleaned = (raw_content or "").strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            cleaned = "\n".join(
                line for line in lines if not line.strip().startswith("```")
            ).strip()
        plan = json.loads(cleaned)
        if not isinstance(plan, dict):
            raise ValueError("AI response is not an object")
        plan.setdefault("intent", "User goal")
        plan.setdefault("message", "Processing your request...")
        plan.setdefault("actions", [])
        if not isinstance(plan["actions"], list):
            plan["actions"] = []
        return plan

    def _normalize_plan(plan: dict) -> dict:
        if not isinstance(plan, dict):
            raise ValueError("AI plan is not an object")
        plan.setdefault("intent", "User goal")
        plan.setdefault("message", "Processing your request...")
        plan.setdefault("actions", [])
        if not isinstance(plan["actions"], list):
            plan["actions"] = []
        return plan

    def _run_with_timeout(fn, timeout_sec: int):
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(fn)
            return future.result(timeout=timeout_sec)

    def try_gemini(user_input: str) -> dict | None:
        """PRIMARY: Call Gemini Flash for intent parsing. Returns plan dict or None."""
        if gemini_client is None:
            print("[GEMINI] Skipped — client not initialised")
            return None
        try:
            prompt = f"{SYSTEM_PROMPT.strip()}\n\nUser request: {user_input}"
            response = _run_with_timeout(
                lambda: gemini_client.models.generate_content(
                    model=GEMINI_MODEL,
                    contents=prompt,
                    config=_google_types.GenerateContentConfig(
                        temperature=0.2,
                        max_output_tokens=2048,
                        response_mime_type="application/json",
                    ),
                ),
                15,
            )
            raw = (getattr(response, "text", "") or "").strip()
            plan = _normalize_plan(parse_plan_response(raw))
            print("[GEMINI] [OK] Success")
            return plan
        except Exception as exc:
            logger.error(f"[GEMINI] API call failed: {exc}")
            logger.debug(traceback.format_exc())
            print("[GEMINI] [X] Failed")
            return None

    def try_nvidia_nim(user_input: str) -> dict | None:
        """SECONDARY: Call NVIDIA NIM for content-heavy requests. Returns plan dict or None."""
        if nvidia_nim_client is None:
            print("[NVIDIA NIM] Skipped — client not initialised")
            return None
        try:
            completion = _run_with_timeout(
                lambda: nvidia_nim_client.chat.completions.create(
                    model=NVIDIA_NIM_MODEL,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT.strip()},
                        {"role": "user",   "content": user_input},
                    ],
                    temperature=0.2,
                    max_tokens=2048,
                    top_p=1,
                    stream=False,
                ),
                30,
            )
            raw = (completion.choices[0].message.content or "").strip()
            plan = _normalize_plan(parse_plan_response(raw))
            print("[NVIDIA NIM] [OK] Success")
            return plan
        except Exception as exc:
            logger.error(f"[NVIDIA NIM] API call failed: {exc}")
            logger.debug(traceback.format_exc())
            print("[NVIDIA NIM] [X] Failed")
            return None

    def try_groq(user_input: str) -> dict | None:
        """EMERGENCY FALLBACK: Groq llama-3.1-8b-instant."""
        if groq_client is None:
            print("[GROQ] Skipped — client not initialised")
            return None
        for model_name in [GROQ_MODEL, GROQ_FALLBACK_MODEL]:
            try:
                _m = model_name  # capture for lambda closure
                completion = _run_with_timeout(
                    lambda: groq_client.chat.completions.create(
                        model=_m,
                        messages=[
                            {"role": "system", "content": SYSTEM_PROMPT.strip()},
                            {"role": "user",   "content": user_input},
                        ],
                        temperature=0.2,
                        max_tokens=2048,
                        top_p=1,
                        stream=False,
                        response_format={"type": "json_object"},
                    ),
                    10,
                )
                raw = (completion.choices[0].message.content or "").strip()
                plan = _normalize_plan(parse_plan_response(raw))
                print(f"[GROQ] [OK] Success ({model_name})")
                return plan
            except Exception as exc:
                logger.error(f"[GROQ] API call failed ({model_name}): {exc}")
                logger.debug(traceback.format_exc())
        print("[GROQ] [X] Failed")
        return None

    # Legacy shim — old nvidia_engine module calls (non-NIM)
    def try_nvidia(user_input: str) -> dict | None:
        if not (NVIDIA_AVAILABLE and nv):
            return try_nvidia_nim(user_input)
        try:
            plan = _run_with_timeout(lambda: nv.analyze_complex_intent(user_input), 30)
            if plan:
                return _normalize_plan(plan)
        except Exception:
            pass
        return try_nvidia_nim(user_input)

    # Keywords that trigger the NVIDIA NIM content-generation route
    _CONTENT_KEYWORDS = {
        "create", "write", "generate", "report",
        "document", "essay", "presentation",
        "summarize", "draft", "compose", "letter",
        "email", "article", "plan",
    }

    def route_to_ai(user_input: str) -> tuple[dict | None, str]:
        """
        Hybrid routing logic:
          Content keywords  -> NVIDIA NIM first, then Gemini, then Groq
          Everything else   -> Gemini first, then NVIDIA NIM, then Groq
        If all fail -> return (None, 'all_failed').
        """
        lower = user_input.lower()
        is_content = any(kw in lower for kw in _CONTENT_KEYWORDS)

        if is_content:
            print("[AI ROUTER] Content task -> NVIDIA NIM")
            result = try_nvidia_nim(user_input)
            if result:
                return result, "nvidia_nim"
            print("[AI ROUTER] NVIDIA NIM failed -> Gemini fallback")
            result = try_gemini(user_input)
            if result:
                return result, "gemini"
        else:
            print("[AI ROUTER] Simple task -> Gemini")
            result = try_gemini(user_input)
            if result:
                return result, "gemini"
            print("[AI ROUTER] Gemini failed -> NVIDIA NIM fallback")
            result = try_nvidia_nim(user_input)
            if result:
                return result, "nvidia_nim"

        # Emergency: try Groq as last resort for any request
        print("[AI ROUTER] All primary engines failed -> Groq emergency fallback")
        result = try_groq(user_input)
        if result:
            return result, "groq"

        return None, "all_failed"

    # -- Health -------------------------------------------------------------

    @app.get("/api/health")
    def health():
        """Detailed connectivity status for all AI engines and the action engine."""
        return jsonify({
            "status":          "running",
            "version":         "2.0",
            "pipeline": {
                "primary":     {"engine": "Gemini Flash",  "model": GEMINI_MODEL,     "ready": gemini_client is not None},
                "secondary":   {"engine": "NVIDIA NIM",    "model": NVIDIA_NIM_MODEL,  "ready": nvidia_nim_client is not None},
                "fallback":    {"engine": "Groq",          "model": GROQ_MODEL,        "ready": groq_client is not None},
            },
            "action_engine":   ACTION_ENGINE_AVAILABLE,
            "memory":          MEMORY_AVAILABLE,
            "active_model":    ai_state["active_model"],
            "content_keywords": sorted(_CONTENT_KEYWORDS),
        })

    @app.get("/api/status")
    def status():
        """Compatibility endpoint for frontend polling."""
        return jsonify({
            "status": "running",
            "active_model": ai_state["active_model"],
            "memory_items": len(ai_state.get("memory", [])),
            "requests_handled": len(ai_state.get("history", [])),
        })

    # -- Intent -------------------------------------------------------------

    @app.post("/api/intent")
    def process_intent():
        """
        Accepts a plain-English goal from the user, sends it to Groq,
        and returns a structured action plan.

        Request Body:
            { "input": "I want to study, open PDF and lower volume" }

        Response:
            {
              "intent": "...",
              "message": "...",
              "actions": [ ... ]
            }
        """
        # -- Validate request ----------------------------------------------
        if not request.is_json:
            return jsonify({
                "error": "Content-Type must be application/json"
            }), 415

        body = request.get_json(silent=True) or {}
        user_input = body.get("input", "").strip()

        if not user_input:
            return jsonify({
                "error": "Missing required field: 'input'",
                "hint": "Send { \"input\": \"your goal here\" }"
            }), 400

        if len(user_input) > 2000:
            return jsonify({
                "error": "Input too long. Maximum 2000 characters."
            }), 400

        # --- AI Routing: 3-tier intelligent router ---------------------------
        logger.info(f"Processing intent: {user_input!r}")
        start_perf = time.perf_counter()

        plan, ai_engine_used = route_to_ai(user_input)
        if not plan:
            logger.error("All AI engines failed for /api/intent")
            return jsonify({
                "error": "All AI engines unavailable. Please wait 60 seconds and try again."
            }), 502
        ai_state["active_model"] = ai_engine_used

        logger.info(
            f"[{ai_engine_used.upper()}] Intent: '{plan['intent']}' -> {len(plan['actions'])} action(s)"
        )
        action_results = []
        overall_success = True
        if plan["actions"] and not ACTION_ENGINE_AVAILABLE:
            logger.warning("action_engine unavailable during /api/intent request")

        # Execute from a deep-copied action list to guarantee fresh runs.
        actions_to_execute = deepcopy(plan["actions"])

        for idx, action in enumerate(actions_to_execute, start=1):
            action_type = str(action.get("type", "unknown"))
            target = action.get("target") or action.get("command") or ""
            if not isinstance(action, dict):
                result = {
                    "success": False,
                    "message": f"Invalid action at index {idx}; expected object",
                    "output": action,
                }
            elif not ACTION_ENGINE_AVAILABLE:
                result = {
                    "success": False,
                    "message": "action_engine is not available on this system",
                    "output": None,
                }
            else:
                try:
                    # Unknown action types are intentionally passed through.
                    logger.info(f"[ACTION_CALL] #{idx} execute_action type={action_type} target={target}")
                    result = execute_action(action)
                    logger.info(
                        f"[ACTION_RESULT] #{idx} success={bool(result.get('success'))} "
                        f"message={result.get('message', '')}"
                    )
                except Exception as exc:
                    logger.error(f"[ACTION_ERROR] #{idx} type={action_type} error={exc}")
                    result = {
                        "success": False,
                        "message": f"Execution failed: {exc}",
                        "output": traceback.format_exc(),
                    }

            success = bool(result.get("success"))
            if not success:
                overall_success = False

            action_results.append({
                "type": action_type,
                "target": target,
                "status": "completed" if success else "failed",
                "message": result.get("message", ""),
                "output": result.get("output", ""),
            })

        status_metrics["total_intents_processed"] += 1
        if overall_success:
            status_metrics["successful_intents"] += 1

        execution_time = f"{(time.perf_counter() - start_perf):.1f}s"
        response_payload = {
            "intent": plan.get("intent", "User goal"),
            "message": plan.get("message", "Done"),
            "actions": action_results,
            "overall_success": overall_success,
            "execution_time": execution_time,
            "ai_engine": ai_engine_used,
        }

        if MEMORY_AVAILABLE and mem is not None:
            try:
                mem.save_intent(
                    intent=response_payload["intent"],
                    actions=response_payload["actions"],
                    result={"success": overall_success},
                    execution_time=execution_time,
                )
            except Exception as exc:
                logger.error(f"Failed to save intent to memory: {exc}")
                logger.debug(traceback.format_exc())

        return jsonify(response_payload), 200

    # -- Execute actions ----------------------------------------------------

    @app.post("/api/execute")
    def execute_actions():
        """
        Directly executes a single action on Windows via action_engine.

        Request Body:
            { "action": {"type": "open_app", "target": "notepad"} }

        Response:
            { "action": {...}, "result": {...} }
        """
        if not ACTION_ENGINE_AVAILABLE:
            return jsonify({"error": "action_engine is not available on this system"}), 503

        if not request.is_json:
            return jsonify({"error": "Content-Type must be application/json"}), 415

        body = request.get_json(silent=True) or {}
        actions = body.get("actions") or ([body["action"]] if "action" in body else None)
        if not isinstance(actions, list) or not actions:
            return jsonify({"error": "Provide an 'actions' list or single 'action' object"}), 400
        try:
            results = execute_all(deepcopy(actions))
            all_ok = all(r["result"].get("success") for r in results)
            return jsonify({"success": all_ok, "results": results}), 200
        except Exception as exc:
            logger.error(f"execute failed: {exc}")
            return jsonify({"success": False, "error": str(exc)}), 500

    @app.get("/api/history")
    def get_history():
        if not MEMORY_AVAILABLE or mem is None:
            return jsonify({"history": [], "warning": "memory_manager is not available"}), 200
        try:
            limit = int(request.args.get("limit", 20))
            return jsonify({"history": mem.get_history(limit=limit)}), 200
        except Exception as exc:
            logger.error(f"get_history: {exc}")
            return jsonify({"error": str(exc)}), 500

    @app.delete("/api/history")
    def clear_history():
        if not MEMORY_AVAILABLE or mem is None:
            return jsonify({"error": "memory_manager is not available"}), 503
        try:
            ok = mem.clear_history()
            return jsonify({"success": ok}), 200
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    @app.get("/api/stats")
    def get_stats():
        if not MEMORY_AVAILABLE or mem is None:
            return jsonify({"error": "memory_manager is not available"}), 503
        try:
            return jsonify(mem.get_stats()), 200
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    @app.get("/api/preferences")
    def get_preferences():
        if not MEMORY_AVAILABLE or mem is None:
            return jsonify({"preferences": {}}), 200
        return jsonify({"preferences": mem.get_all_preferences()}), 200

    @app.post("/api/preferences")
    def save_preference():
        if not request.is_json:
            return jsonify({"error": "Content-Type must be application/json"}), 415
        if not MEMORY_AVAILABLE or mem is None:
            return jsonify({"error": "memory_manager is not available"}), 503
        body = request.get_json(silent=True) or {}
        key   = body.get("key", "")
        value = body.get("value")
        if not key:
            return jsonify({"error": "'key' is required"}), 400
        ok = mem.save_preference(key, value)
        return jsonify({"success": ok}), 200

    @app.get("/api/suggestions")
    def get_suggestions():
        """Return 4 personalised suggestions — NVIDIA-powered when history exists."""
        _defaults = [
            "Study Mode: lower volume, block social media, open documents",
            "Code Session: open VS Code, set volume to 50%",
            "Movie Night: open VLC, set volume to 80%",
            "Wind Down: lower volume, enable night mode",
        ]
        try:
            history = mem.get_history(limit=10) if (MEMORY_AVAILABLE and mem) else []

            # Use NVIDIA for smart suggestions when history and API available
            if NVIDIA_AVAILABLE and nv and history:
                smart = nv.generate_smart_suggestions(history)
                if smart and len(smart) >= 1:
                    return jsonify({"suggestions": smart, "source": "nvidia"}), 200

            # Fallback: extract recent intents as suggestions
            if history:
                suggestions = [str(h.get("intent", "")).strip() for h in history if h.get("intent")]
                suggestions = suggestions[:4]
                while len(suggestions) < 4:
                    suggestions.append(_defaults[len(suggestions)])
                return jsonify({"suggestions": suggestions, "source": "history"}), 200

            return jsonify({"suggestions": _defaults, "source": "defaults"}), 200
        except Exception as exc:
            logger.error(f"get_suggestions: {exc}")
            return jsonify({"suggestions": _defaults, "source": "defaults"}), 200

    @app.post("/api/generate-document")
    def generate_document():
        """
        Generate a full professional document using NVIDIA Nemotron.

        Request Body:
            { "doc_type": "report", "topic": "Q3 Sales", "details": "..." }

        Response:
            { "content": "...", "doc_type": "report", "topic": "Q3 Sales" }
        """
        if not request.is_json:
            return jsonify({"error": "Content-Type must be application/json"}), 415
        body      = request.get_json(silent=True) or {}
        doc_type  = body.get("doc_type", "report")
        topic     = body.get("topic", "").strip()
        details   = body.get("details", "")

        if not topic:
            return jsonify({"error": "'topic' is required"}), 400

        content = None
        source  = "none"

        if NVIDIA_AVAILABLE and nv:
            content = nv.generate_smart_document(doc_type, topic, details)
            if content:
                source = "nvidia"

        prompt = f"Write a professional {doc_type} about: {topic}. Details: {details or 'none'}"

        if not content and gemini_model:
            print("[AI] Trying Gemini first...")
            try:
                r = gemini_model.generate_content(
                    prompt,
                    generation_config={"temperature": 0.5, "max_output_tokens": 3000},
                )
                content = (getattr(r, "text", "") or "").strip()
                if content:
                    source = "gemini"
            except Exception as exc:
                logger.error(f"generate_document Gemini failed: {exc}")

        if not content and groq_client:
            print("[AI] Gemini failed, trying Groq...")
            try:
                r = groq_client.chat.completions.create(
                    model=GROQ_MODEL,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.5, max_tokens=3000,
                )
                content = r.choices[0].message.content or ""
                source  = "groq"
            except Exception as exc:
                logger.error(f"generate_document Groq fallback failed: {exc}")

        if not content and NVIDIA_AVAILABLE and nv:
            print("[AI] Groq failed, trying NVIDIA...")
            content = nv.generate_smart_document(doc_type, topic, details)
            if content:
                source = "nvidia"

        if not content:
            return jsonify({"error": "All AI engines failed to generate document"}), 502

        return jsonify({"content": content, "doc_type": doc_type, "topic": topic, "source": source}), 200

    @app.post("/api/creative-writing")
    def creative_writing():
        """
        Handle creative writing tasks using NVIDIA Nemotron.

        Request Body:
            { "task": "Write an email to my manager about taking Friday off" }

        Response:
            { "content": "...", "source": "nvidia" }
        """
        if not request.is_json:
            return jsonify({"error": "Content-Type must be application/json"}), 415
        body = request.get_json(silent=True) or {}
        task = body.get("task", "").strip()

        if not task:
            return jsonify({"error": "'task' is required"}), 400

        content = None
        source  = "none"

        if not content and gemini_model:
            print("[AI] Trying Gemini first...")
            try:
                r = gemini_model.generate_content(
                    task,
                    generation_config={"temperature": 0.6, "max_output_tokens": 3000},
                )
                content = (getattr(r, "text", "") or "").strip()
                if content:
                    source = "gemini"
            except Exception as exc:
                logger.error(f"creative_writing Gemini failed: {exc}")

        if not content and groq_client:
            print("[AI] Gemini failed, trying Groq...")
            try:
                r = groq_client.chat.completions.create(
                    model=GROQ_MODEL,
                    messages=[{"role": "user", "content": task}],
                    temperature=0.6, max_tokens=3000,
                )
                content = r.choices[0].message.content or ""
                source  = "groq"
            except Exception as exc:
                logger.error(f"creative_writing Groq fallback: {exc}")

        if not content and NVIDIA_AVAILABLE and nv:
            print("[AI] Groq failed, trying NVIDIA...")
            content = nv.handle_creative_writing(task)
            if content:
                source = "nvidia"

        if not content:
            return jsonify({"error": "All AI engines failed"}), 502

        return jsonify({"content": content, "source": source}), 200

    @app.get("/api/status")
    def api_status():
        """Rich status endpoint for the frontend stats bar."""
        uptime_s = max(0.0, time.time() - app_start)
        hrs, rem  = divmod(int(uptime_s), 3600)
        mins, _   = divmod(rem, 60)
        uptime_str = f"{hrs}h {mins}m" if hrs else f"{mins}m"

        total   = status_metrics["total_intents_processed"]
        success = status_metrics["successful_intents"]
        success_rate = f"{(success / total * 100.0):.0f}%" if total else "100%"

        today_key  = datetime.utcnow().strftime("%Y-%m-%d")
        today_done = status_metrics.get(f"today_{today_key}", 0)

        return jsonify({
            "status":         "running",
            "uptime":         uptime_str,
            "total_intents":  total,
            "today_intents":  today_done,
            "success_rate":   success_rate,
            "ai_model":       GEMINI_MODEL,
            "gemini_ready":   gemini_model is not None,
            "nvidia_ready":   NVIDIA_AVAILABLE,
            "groq_ready":     groq_client is not None,
        }), 200

    @app.post("/api/speak")
    def speak_text():
        """
        Windows TTS — IntentOS speaks back to the user.
        Request Body: { "text": "Task completed successfully" }
        """
        if not request.is_json:
            return jsonify({"error": "Content-Type must be application/json"}), 415
        body = request.get_json(silent=True) or {}
        text = body.get("text", "").strip()
        if not text:
            return jsonify({"error": "'text' is required"}), 400

        def _speak(t):
            try:
                import pyttsx3
                engine = pyttsx3.init()
                engine.setProperty("rate", 175)
                engine.setProperty("volume", 0.9)
                engine.say(t)
                engine.runAndWait()
                engine.stop()
            except ImportError:
                # Fallback: PowerShell SAPI
                try:
                    ps = f'Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak("{t}")'
                    subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                                   capture_output=True, timeout=15)
                except Exception:
                    pass
            except Exception as e:
                logger.warning(f"TTS error: {e}")

        threading.Thread(target=_speak, args=(text,), daemon=True).start()
        return jsonify({"success": True, "text": text}), 200

    @app.post("/api/intent-and-execute")
    def intent_and_execute():
        """
        All-in-one: parses the user's goal with Groq AND immediately
        executes the resulting actions on Windows.

        Request Body:
            { "input": "Open Notepad and type hello" }

        Response:
            { "intent", "message", "actions", "results" }
        """
        if not request.is_json:
            return jsonify({"error": "Content-Type must be application/json"}), 415

        body = request.get_json(silent=True) or {}
        user_input = body.get("input", "").strip()

        if not user_input:
            return jsonify({"error": "Missing required field: 'input'"}), 400

        # 1. Parse intent using the same AI priority chain
        plan, ai_engine_used = route_to_ai(user_input)
        if not plan:
            return jsonify({"error": "All AI engines unavailable. Please wait 60 seconds and try again."}), 502
        ai_state["active_model"] = ai_engine_used

        # 2. Execute actions
        results = []
        start_t = time.perf_counter()
        if ACTION_ENGINE_AVAILABLE and execute_all and plan["actions"]:
            results = execute_all(deepcopy(plan["actions"]))
        exec_time = f"{time.perf_counter() - start_t:.1f}s"

        # 3. Persist to memory
        if MEMORY_AVAILABLE and mem:
            try:
                overall_ok = all(r["result"].get("success") for r in results) if results else True
                mem.save_intent(
                    intent=plan["intent"],
                    actions=plan["actions"],
                    result={"success": overall_ok},
                    execution_time=exec_time,
                )
            except Exception:
                pass

        return jsonify({
            "intent":  plan["intent"],
            "message": plan["message"],
            "actions": plan["actions"],
            "results": results,
        }), 200

    # -- 404 / 405 handlers -------------------------------------------------

    @app.errorhandler(404)
    def not_found(e):
        return jsonify({"error": "Endpoint not found"}), 404

    @app.errorhandler(405)
    def method_not_allowed(e):
        return jsonify({"error": "Method not allowed"}), 405

    @app.errorhandler(500)
    def internal_error(e):
        logger.error(f"Unhandled exception: {e}")
        return jsonify({"error": "Internal server error"}), 500

    logger.info(f"IntentOS Flask app initialized. Model: {GROQ_MODEL}")
    return app


# --- Entry Point --------------------------------------------------------------

if __name__ == "__main__":
    host  = os.getenv("FLASK_HOST", "127.0.0.1")
    port  = int(os.getenv("FLASK_PORT", 5000))
    debug = os.getenv("FLASK_DEBUG", "false").lower() == "true"

    app = create_app()

    print("\n" + "=" * 50)
    print("[SUCCESS] IntentOS Backend Ready")
    print(f"[INFO] Running on http://{host}:{port}")
    print("=" * 50 + "\n")
    
    logger.info(f"Starting IntentOS backend -> http://{host}:{port}")
    logger.info(f"Model: {GROQ_MODEL} | Debug: {debug}")

    app.run(host=host, port=port, debug=debug, use_reloader=False)
