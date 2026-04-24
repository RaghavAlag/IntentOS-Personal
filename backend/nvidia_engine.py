"""
IntentOS — NVIDIA NIM Engine
Uses nvidia/llama-3.1-nemotron-ultra-253b-v1 via OpenAI-compatible API
for complex intent parsing, document generation, and smart suggestions.

Fallback contract: every public function returns None on failure,
so callers can transparently fall back to Groq.
"""

import os
import json
import logging
import traceback
from pathlib import Path
import subprocess
import sys

try:
    import openai  # noqa: F401
except ImportError:
    subprocess.run([sys.executable, "-m", "pip", "install", "openai"])
    import openai  # noqa: F401

from dotenv import load_dotenv

# ─── Environment ──────────────────────────────────────────────────────────────
_BASE_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _BASE_DIR.parent
load_dotenv(dotenv_path=_ROOT_DIR / ".env")
load_dotenv(dotenv_path=_BASE_DIR / ".env")

logger = logging.getLogger("intentos.nvidia")

# ─── NVIDIA client ────────────────────────────────────────────────────────────
NVIDIA_API_KEY  = os.getenv("NVIDIA_API_KEY")
NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
NVIDIA_MODEL    = "nvidia/llama-3.1-nemotron-ultra-253b-v1"

_client = None

def _get_client():
    """Lazily initialise the OpenAI-compatible NVIDIA client."""
    global _client
    if _client is not None:
        return _client
    if not NVIDIA_API_KEY:
        logger.warning("NVIDIA_API_KEY is not set — NVIDIA engine disabled.")
        return None
    try:
        from openai import OpenAI
        _client = OpenAI(
            api_key=NVIDIA_API_KEY,
            base_url=NVIDIA_BASE_URL,
        )
        logger.info(f"NVIDIA NIM client ready. Model: {NVIDIA_MODEL}")
        return _client
    except ImportError:
        logger.error("openai package is not installed. Run: pip install openai")
        return None
    except Exception as e:
        logger.error(f"Failed to init NVIDIA client: {e}")
        return None


def _chat(messages: list, temperature: float = 0.3, max_tokens: int = 4096) -> str | None:
    """
    Low-level call to NVIDIA NIM chat endpoint.
    Returns the assistant message text, or None on any failure.
    """
    client = _get_client()
    if client is None:
        return None
    try:
        resp = client.chat.completions.create(
            model=NVIDIA_MODEL,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return (resp.choices[0].message.content or "").strip()
    except Exception as e:
        logger.error(f"NVIDIA API call failed: {e}")
        logger.debug(traceback.format_exc())
        return None


# ─── System prompts ───────────────────────────────────────────────────────────

_INTENT_SYSTEM = """
You are IntentOS, an advanced AI that controls a Windows computer.
Analyze the user's complex, multi-step goal and return a JSON action plan.

KNOWN ACTION TYPES:
open_app, open_url, search_youtube, set_volume, mute_audio, open_file,
close_app, type_text, block_sites, unblock_sites, focus_mode,
take_screenshot, open_folder, search_web, play_spotify, create_file,
write_to_file, create_document, create_pdf, create_spreadsheet,
set_wallpaper, create_reminder, split_screen, night_mode, battery_check,
lock_screen, shutdown_timer, volume_fade, resize_image, compress_folder,
extract_zip, get_system_info, send_notification, rename_file, move_file,
delete_file, list_folder, find_file, copy_to_clipboard, empty_trash,
wifi_info, raw_command, python_script

FALLBACK RULE: If no known action fits, use raw_command (PowerShell/cmd)
or python_script. Only use cannot_do if truly impossible or harmful.

RESPONSE FORMAT — return ONLY valid JSON, no markdown, no explanation:
{
  "intent": "short description",
  "message": "friendly message to user",
  "actions": [
    {"type": "open_app", "target": "notepad"},
    {"type": "set_volume", "value": 40},
    {"type": "create_document", "filename": "report.docx", "content": "..."},
    {"type": "raw_command", "command": "powershell ...", "description": "..."}
  ]
}
""".strip()

_DOCUMENT_SYSTEM = """
You are an expert professional writer and content creator.
Generate high-quality, detailed, well-structured content based on the user's request.
Write naturally without headers like "Here is your document:".
Return ONLY the document content itself — nothing else.
""".strip()

_SUGGESTIONS_SYSTEM = """
You are IntentOS, a personal AI assistant that knows the user's computing habits.
Based on the user's recent activity history, generate exactly 4 personalized,
actionable suggestion strings. Each should be a complete natural-language goal
(e.g. "Open VS Code and set up my Python environment").
Return ONLY a JSON array of 4 strings, nothing else.
Example: ["Do X", "Do Y", "Do Z", "Do W"]
""".strip()

_CREATIVE_SYSTEM = """
You are an expert creative and technical writer.
Complete the user's writing task with high quality output.
Return ONLY the written content — no preamble, no explanation, no wrapping.
""".strip()


# ─── 1. analyze_complex_intent ────────────────────────────────────────────────

def analyze_complex_intent(user_input: str) -> dict | None:
    """
    Parse a complex multi-step user goal using NVIDIA Nemotron.

    Best for requests requiring 3+ actions or complex coordination.
    Returns same dict shape as Groq engine:
      {"intent": str, "message": str, "actions": list}
    Returns None on failure (caller should fall back to Groq).
    """
    if not user_input or not user_input.strip():
        return None

    logger.info(f"NVIDIA: analyzing complex intent: {user_input!r}")

    raw = _chat(
        messages=[
            {"role": "system",  "content": _INTENT_SYSTEM},
            {"role": "user",    "content": user_input.strip()},
        ],
        temperature=0.2,
        max_tokens=3000,
    )
    if raw is None:
        return None

    # Strip accidental markdown fences
    cleaned = raw
    if cleaned.startswith("```"):
        cleaned = "\n".join(
            ln for ln in cleaned.splitlines()
            if not ln.strip().startswith("```")
        ).strip()

    try:
        plan = json.loads(cleaned)
        if not isinstance(plan, dict):
            raise ValueError("Response is not a JSON object")
        plan.setdefault("intent",  "User goal")
        plan.setdefault("message", "On it! 🚀")
        plan.setdefault("actions", [])
        if not isinstance(plan["actions"], list):
            plan["actions"] = []
        logger.info(
            f"NVIDIA intent: '{plan['intent']}' → {len(plan['actions'])} action(s)"
        )
        return plan
    except (json.JSONDecodeError, ValueError) as e:
        logger.error(f"NVIDIA: failed to parse JSON response: {e}\nRaw: {raw[:300]}")
        return None


# ─── 2. generate_smart_document ───────────────────────────────────────────────

_DOC_TEMPLATES = {
    "report":    "Write a detailed, professional {topic} report. Include: executive summary, key findings, analysis, and recommendations. Details: {details}",
    "essay":     "Write a well-structured academic essay on: {topic}. Details: {details}",
    "study_plan":"Create a comprehensive study plan for: {topic}. Include daily schedule, resources, milestones. Details: {details}",
    "resume":    "Write a professional resume for: {topic}. Details: {details}",
    "proposal":  "Write a professional business proposal for: {topic}. Details: {details}",
    "email":     "Write a professional email about: {topic}. Details: {details}",
    "letter":    "Write a formal letter regarding: {topic}. Details: {details}",
    "plan":      "Create a detailed action plan for: {topic}. Details: {details}",
    "article":   "Write an informative article about: {topic}. Details: {details}",
    "summary":   "Write a comprehensive summary of: {topic}. Details: {details}",
}

def generate_smart_document(
    doc_type: str,
    topic: str,
    details: str = "",
) -> str | None:
    """
    Generate full professional document content using NVIDIA Nemotron.

    Args:
        doc_type: One of: report, essay, study_plan, resume, proposal,
                  email, letter, plan, article, summary (or any string).
        topic:    What the document is about.
        details:  Extra context or requirements.

    Returns:
        The generated content as a string, or None on failure.
    """
    if not topic:
        return None

    logger.info(f"NVIDIA: generating {doc_type} about '{topic}'")

    # Build a rich prompt
    template = _DOC_TEMPLATES.get(doc_type.lower().replace(" ", "_"), None)
    if template:
        prompt = template.format(topic=topic, details=details or "No additional details")
    else:
        prompt = (
            f"Create a professional {doc_type} about: {topic}.\n"
            f"Additional details: {details or 'None provided'}.\n"
            "Make it comprehensive, well-structured, and ready to use."
        )

    content = _chat(
        messages=[
            {"role": "system", "content": _DOCUMENT_SYSTEM},
            {"role": "user",   "content": prompt},
        ],
        temperature=0.5,
        max_tokens=4096,
    )

    if content:
        logger.info(f"NVIDIA: document generated ({len(content)} chars)")
    return content


# ─── 3. generate_smart_suggestions ───────────────────────────────────────────

_DEFAULT_SUGGESTIONS = [
    "Study Mode: lower volume, block social media, open documents folder",
    "Code Session: open VS Code, set volume to 50%, open projects folder",
    "Movie Night: open VLC, set volume to 80%, enable night mode",
    "Wind Down: lower volume to 20%, enable night mode, lock screen in 30 minutes",
]

def generate_smart_suggestions(history_list: list) -> list:
    """
    Analyse recent intent history and generate 4 personalised suggestions.

    Args:
        history_list: List of history dicts from memory_manager.get_history().

    Returns:
        List of 4 suggestion strings. Falls back to defaults on failure.
    """
    if not history_list:
        logger.debug("NVIDIA suggestions: empty history, returning defaults")
        return _DEFAULT_SUGGESTIONS[:]

    # Build a condensed history summary
    lines = []
    for entry in history_list[:10]:
        intent = entry.get("intent", "")
        ts     = entry.get("timestamp", "")
        ok     = "✓" if entry.get("success") else "✗"
        if intent:
            lines.append(f"{ok} [{ts}] {intent}")

    history_text = "\n".join(lines) or "No recent activity"

    logger.info("NVIDIA: generating smart suggestions from history")

    raw = _chat(
        messages=[
            {"role": "system", "content": _SUGGESTIONS_SYSTEM},
            {"role": "user",   "content": f"Recent user activity:\n{history_text}\n\nGenerate 4 personalised suggestions."},
        ],
        temperature=0.7,
        max_tokens=512,
    )

    if raw is None:
        return _DEFAULT_SUGGESTIONS[:]

    # Try to parse as JSON array
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = "\n".join(
            ln for ln in cleaned.splitlines()
            if not ln.strip().startswith("```")
        ).strip()

    try:
        suggestions = json.loads(cleaned)
        if isinstance(suggestions, list) and len(suggestions) >= 1:
            # Ensure exactly 4
            suggestions = [str(s) for s in suggestions[:4]]
            while len(suggestions) < 4:
                suggestions.append(_DEFAULT_SUGGESTIONS[len(suggestions)])
            logger.info(f"NVIDIA: generated {len(suggestions)} smart suggestions")
            return suggestions
    except (json.JSONDecodeError, ValueError):
        pass

    # Plain-text fallback: split by newline
    try:
        lines_out = [ln.lstrip("•-1234567890. ").strip() for ln in raw.splitlines() if ln.strip()]
        lines_out = [l for l in lines_out if len(l) > 5][:4]
        if lines_out:
            while len(lines_out) < 4:
                lines_out.append(_DEFAULT_SUGGESTIONS[len(lines_out)])
            return lines_out
    except Exception:
        pass

    logger.warning("NVIDIA suggestions: could not parse response, using defaults")
    return _DEFAULT_SUGGESTIONS[:]


# ─── 4. handle_creative_writing ───────────────────────────────────────────────

def handle_creative_writing(task: str) -> str | None:
    """
    Handle creative or technical writing tasks.

    Examples:
      - "Write an email to my manager about sick leave"
      - "Write Python code to parse CSV files"
      - "Write a 30-day fitness plan"
      - "Write a cover letter for a software engineer role"

    Returns:
        The written content as a string, or None on failure.
    """
    if not task or not task.strip():
        return None

    logger.info(f"NVIDIA: creative writing task: {task!r}")

    content = _chat(
        messages=[
            {"role": "system", "content": _CREATIVE_SYSTEM},
            {"role": "user",   "content": task.strip()},
        ],
        temperature=0.6,
        max_tokens=4096,
    )

    if content:
        logger.info(f"NVIDIA: creative content generated ({len(content)} chars)")
    return content


# ─── Utility helpers for app.py ───────────────────────────────────────────────

def is_available() -> bool:
    """Returns True if the NVIDIA client can be initialised."""
    return _get_client() is not None


def is_complex_intent(user_input: str) -> bool:
    """
    Heuristic: should this request go to NVIDIA instead of Groq?
    True when the input is likely to need 3+ actions or rich content generation.
    """
    lower = user_input.lower()

    COMPLEX_KEYWORDS = [
        "create", "write", "generate", "make", "build", "draft",
        "compose", "report", "document", "essay", "proposal", "resume",
        "plan", "schedule", "letter", "email", "article", "summary",
        "study plan", "business plan", "presentation",
    ]

    MULTI_STEP_SIGNALS = [
        " and ", " then ", " after ", " also ", " plus ",
        "set up", "prepare", "organise", "organize",
    ]

    has_create = any(kw in lower for kw in COMPLEX_KEYWORDS)
    has_multi  = any(sig in lower for sig in MULTI_STEP_SIGNALS)
    word_count = len(user_input.split())

    return has_create or (has_multi and word_count >= 8)
