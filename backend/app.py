"""
IntentOS — Flask Backend (Production)
Groq-powered intent engine that converts natural language goals
into executable Windows actions.
"""

import os
import json
import logging
import traceback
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
    ACTION_ENGINE_AVAILABLE = False
    logging.getLogger("intentos").warning(f"action_engine not available: {_ie}")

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
- Be creative in finding solutions
- Never return empty actions array unless truly impossible
- Keep friendly message encouraging and helpful
- Return ONLY valid JSON, no markdown, no explanation
"""

# ─── App Factory ──────────────────────────────────────────────────────────────

def create_app() -> Flask:
    app = Flask(__name__)
    app.config["JSON_SORT_KEYS"] = False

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

        # Strip any accidental markdown code fences
        cleaned = raw_content.strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            # Remove opening ``` line and closing ``` line
            cleaned = "\n".join(
                line for line in lines
                if not line.strip().startswith("```")
            ).strip()

        try:
            plan = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            logger.error(f"Failed to parse Groq JSON: {exc}\nRaw: {raw_content}")
            return jsonify({
                "error": "Groq returned malformed JSON.",
                "raw_response": raw_content,
                "detail": str(exc)
            }), 500

        # ── Validate minimal structure ────────────────────────────────────
        if not isinstance(plan, dict):
            return jsonify({
                "error": "Groq response was not a JSON object.",
                "raw_response": raw_content
            }), 500

        # Ensure required keys exist with safe defaults
        plan.setdefault("intent",  "User goal")
        plan.setdefault("message", "Processing your request...")
        plan.setdefault("actions", [])

        if not isinstance(plan["actions"], list):
            plan["actions"] = []

        logger.info(
            f"Intent parsed: '{plan['intent']}' → {len(plan['actions'])} action(s)"
        )

        # ── Return plan ───────────────────────────────────────────────────
        return jsonify(plan), 200

    # ── Execute actions ────────────────────────────────────────────────────

    @app.post("/api/execute")
    def execute_actions():
        """
        Directly executes a list of actions on Windows via action_engine.

        Request Body:
            { "actions": [ {"type": "open_app", "target": "notepad"}, ... ] }

        Response:
            { "results": [ {"action": {...}, "result": {...}}, ... ] }
        """
        if not ACTION_ENGINE_AVAILABLE:
            return jsonify({"error": "action_engine is not available on this system"}), 503

        body = request.get_json(silent=True) or {}
        actions = body.get("actions", [])

        if not isinstance(actions, list) or not actions:
            return jsonify({"error": "Provide a non-empty 'actions' list"}), 400

        results = execute_all(actions)
        all_ok = all(r["result"].get("success") for r in results)
        return jsonify({"success": all_ok, "results": results}), 200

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
        if ACTION_ENGINE_AVAILABLE and plan["actions"]:
            results = execute_all(plan["actions"])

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
