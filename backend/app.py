"""
IntentOS — Flask Backend (Production)
Groq-powered intent engine that converts natural language goals
into executable Windows actions.
"""

import os
import json
import time
import logging
import traceback
from copy import deepcopy
from datetime import datetime
from pathlib import Path

from flask import Flask, request, jsonify
from flask_cors import CORS
from groq import Groq
from dotenv import load_dotenv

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

# ─── Environment ──────────────────────────────────────────────────────────────
# Walk up from backend/ to find .env in project root
_BASE_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _BASE_DIR.parent
load_dotenv(dotenv_path=_ROOT_DIR / ".env")
load_dotenv(dotenv_path=_BASE_DIR / ".env")  # Also check backend/.env as fallback

# ─── Logging ──────────────────────────────────────────────────────────────────
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("intentos")

# ─── Groq Client ──────────────────────────────────────────────────────────────
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL   = "llama-3.3-70b-versatile"

if not GROQ_API_KEY:
    logger.error("GROQ_API_KEY is not set. Check your .env file.")

groq_client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None

# ─── System Prompt ────────────────────────────────────────────────────────────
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
- set_wallpaper: change wallpaper
- create_reminder: set a reminder
- split_screen: snap two apps side by side
- night_mode: enable night light
- battery_check: check battery
- lock_screen: lock Windows
- shutdown_timer: schedule shutdown
- volume_fade: gradually lower volume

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
- Be creative in finding solutions
- Never return empty actions array unless truly impossible
- Keep friendly message encouraging and helpful
- Return ONLY valid JSON, no markdown, no explanation
"""

# ─── App Factory ──────────────────────────────────────────────────────────────

def create_app() -> Flask:
    app = Flask(__name__)
    app.config["JSON_SORT_KEYS"] = False
    app_start = time.time()
    status_metrics = {
        "total_intents_processed": 0,
        "successful_intents": 0,
    }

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
            raise ValueError("Groq response is not an object")
        plan.setdefault("intent", "User goal")
        plan.setdefault("message", "Processing your request...")
        plan.setdefault("actions", [])
        if not isinstance(plan["actions"], list):
            plan["actions"] = []
        return plan

    # ── Health ─────────────────────────────────────────────────────────────

    @app.get("/api/health")
    def health():
        """Returns service status. Used by Electron to poll on startup."""
        return jsonify({
            "status": "running",
            "version": "1.0",
            "model": GROQ_MODEL,
            "groq_ready": groq_client is not None,
        })

    # ── Intent ─────────────────────────────────────────────────────────────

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
        # ── Validate request ──────────────────────────────────────────────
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

        # ── Check Groq availability ───────────────────────────────────────
        if groq_client is None:
            return jsonify({
                "error": "Groq API key is not configured.",
                "hint": "Set GROQ_API_KEY in your .env file and restart the backend."
            }), 503

        # ── Call Groq ─────────────────────────────────────────────────────
        logger.info(f"Processing intent: {user_input!r}")
        start_perf = time.perf_counter()

        try:
            completion = groq_client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT.strip()},
                    {"role": "user",   "content": user_input},
                ],
                temperature=0.2,        # Low temp for deterministic JSON output
                max_tokens=2048,
                top_p=1,
                stream=False,
                response_format={"type": "json_object"},  # Force JSON mode
            )
        except Exception as exc:
            logger.error(f"Groq API call failed: {exc}")
            logger.debug(traceback.format_exc())
            return jsonify({
                "error": "Failed to reach Groq API.",
                "detail": str(exc)
            }), 502

        # ── Parse Groq response ───────────────────────────────────────────
        raw_content = completion.choices[0].message.content or ""
        logger.debug(f"Groq raw response: {raw_content}")
        try:
            plan = parse_plan_response(raw_content)
        except Exception as exc:
            logger.error(f"Failed to parse Groq JSON: {exc}\nRaw: {raw_content}")
            return jsonify({
                "error": "Groq returned malformed JSON.",
                "raw_response": raw_content,
                "detail": str(exc)
            }), 500

        logger.info(
            f"Intent parsed: '{plan['intent']}' → {len(plan['actions'])} action(s)"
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

    # ── Execute actions ────────────────────────────────────────────────────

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
        defaults = ["Study Mode", "Code Session", "Movie Night", "Wind Down"]
        if not MEMORY_AVAILABLE or mem is None:
            return jsonify({"suggestions": defaults}), 200
        try:
            history = mem.get_history(limit=20)
            suggestions = [str(h.get("intent", "")).strip() for h in history if h.get("intent")]
            suggestions = suggestions[:4]
            while len(suggestions) < 4:
                suggestions.append(defaults[len(suggestions)])
            return jsonify({"suggestions": suggestions}), 200
        except Exception as exc:
            logger.error(f"get_suggestions: {exc}")
            return jsonify({"suggestions": defaults}), 200

    @app.get("/api/status")
    def api_status():
        uptime_seconds = max(0.0, time.time() - app_start)
        total = status_metrics["total_intents_processed"]
        success = status_metrics["successful_intents"]
        success_rate = (success / total * 100.0) if total else 0.0
        return jsonify({
            "uptime": f"{uptime_seconds:.1f}s",
            "total_intents_processed": total,
            "success_rate": f"{success_rate:.1f}%",
        }), 200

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

        if groq_client is None:
            return jsonify({"error": "Groq API key is not configured"}), 503

        # 1. Parse intent
        try:
            completion = groq_client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT.strip()},
                    {"role": "user",   "content": user_input},
                ],
                temperature=0.2,
                max_tokens=2048,
                response_format={"type": "json_object"},
            )
        except Exception as exc:
            return jsonify({"error": "Groq API failed", "detail": str(exc)}), 502

        raw = completion.choices[0].message.content or ""
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = "\n".join(
                l for l in cleaned.splitlines() if not l.strip().startswith("```")
            ).strip()

        try:
            plan = json.loads(cleaned)
        except json.JSONDecodeError:
            return jsonify({"error": "Groq returned malformed JSON", "raw": raw}), 500

        plan.setdefault("intent", "")
        plan.setdefault("message", "")
        plan.setdefault("actions", [])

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

    # ── 404 / 405 handlers ─────────────────────────────────────────────────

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


# ─── Entry Point ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    host  = os.getenv("FLASK_HOST", "127.0.0.1")
    port  = int(os.getenv("FLASK_PORT", 5000))
    debug = os.getenv("FLASK_DEBUG", "false").lower() == "true"

    app = create_app()

    logger.info(f"Starting IntentOS backend → http://{host}:{port}")
    logger.info(f"Model: {GROQ_MODEL} | Debug: {debug}")

    app.run(host=host, port=port, debug=debug, use_reloader=False)
