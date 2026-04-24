"""
IntentOS — Groq AI Engine
Handles intent parsing and action plan generation using Groq's LLM API.
"""

import os
import json
import logging
from typing import Any

from groq import Groq

logger = logging.getLogger(__name__)

# ─── Tool Definitions ─────────────────────────────────────────────────────────
# These are the tools the LLM can call to execute actions on Windows.

AVAILABLE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "open_application",
            "description": "Opens a Windows application by name (e.g., notepad, calculator, chrome, spotify).",
            "parameters": {
                "type": "object",
                "properties": {
                    "app_name": {"type": "string", "description": "Application name or executable path"},
                    "args": {"type": "array", "items": {"type": "string"}, "description": "Optional command-line arguments"},
                },
                "required": ["app_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "type_text",
            "description": "Types text using the keyboard, simulating keystrokes.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "The text to type"},
                    "interval": {"type": "number", "description": "Delay between keystrokes in seconds (default 0.02)"},
                },
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "press_key",
            "description": "Presses one or more keyboard keys (e.g., enter, ctrl+c, alt+tab).",
            "parameters": {
                "type": "object",
                "properties": {
                    "keys": {"type": "array", "items": {"type": "string"}, "description": "List of keys to press in sequence or hotkey combo"},
                    "hotkey": {"type": "boolean", "description": "If true, presses all keys simultaneously as a hotkey"},
                },
                "required": ["keys"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "take_screenshot",
            "description": "Takes a screenshot of the current screen and saves it.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Output file name (without extension)"},
                    "region": {
                        "type": "object",
                        "description": "Optional screen region {x, y, width, height}",
                        "properties": {
                            "x": {"type": "integer"},
                            "y": {"type": "integer"},
                            "width": {"type": "integer"},
                            "height": {"type": "integer"},
                        },
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_volume",
            "description": "Sets the system audio volume to a specified level.",
            "parameters": {
                "type": "object",
                "properties": {
                    "level": {"type": "integer", "description": "Volume level 0-100"},
                    "mute": {"type": "boolean", "description": "Mute or unmute the system"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_document",
            "description": "Creates a document file (Word .docx, PDF, Excel .xlsx, or PowerPoint .pptx) with given content.",
            "parameters": {
                "type": "object",
                "properties": {
                    "doc_type": {"type": "string", "enum": ["docx", "pdf", "xlsx", "pptx"], "description": "Document type"},
                    "filename": {"type": "string", "description": "Output file name without extension"},
                    "title": {"type": "string", "description": "Document title"},
                    "content": {"type": "string", "description": "Main body content or data"},
                    "output_dir": {"type": "string", "description": "Output directory path (defaults to Desktop)"},
                },
                "required": ["doc_type", "filename", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "clipboard_action",
            "description": "Reads from or writes to the system clipboard.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["read", "write"], "description": "Read from or write to clipboard"},
                    "text": {"type": "string", "description": "Text to write (required for write action)"},
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "send_notification",
            "description": "Sends a desktop notification with a title and message.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Notification title"},
                    "message": {"type": "string", "description": "Notification body"},
                    "timeout": {"type": "integer", "description": "Display duration in seconds"},
                },
                "required": ["title", "message"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_processes",
            "description": "Lists all running processes or checks if a specific process is running.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name_filter": {"type": "string", "description": "Optional process name to filter by"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "kill_process",
            "description": "Terminates a running process by name or PID.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Process name (e.g., notepad.exe)"},
                    "pid": {"type": "integer", "description": "Process ID"},
                },
                "required": [],
            },
        },
    },
]

SYSTEM_PROMPT = """You are IntentOS, an intelligent AI agent that controls a Windows desktop computer.

Your job is to:
1. Parse the user's natural language goal
2. Break it into a precise sequence of actions
3. Call the appropriate tool functions to execute each action

Guidelines:
- Always prefer the most direct path to accomplish the goal
- Chain actions logically (e.g., open app → wait → type → press enter)
- For document creation, generate meaningful, relevant content
- Be precise with key names (use lowercase: 'enter', 'ctrl', 'alt', 'tab', etc.)
- If a goal is ambiguous, make reasonable assumptions and proceed
- Always explain what you're doing in a brief, friendly way

You MUST use tool calls to execute actions. Do not describe what to do — actually do it by calling tools.
"""


class GroqEngine:
    """Manages all interactions with the Groq LLM API."""

    def __init__(self):
        api_key = os.getenv('GROQ_API_KEY')
        if not api_key:
            raise EnvironmentError('GROQ_API_KEY is not set in environment variables.')
        self.client = Groq(api_key=api_key)
        self.model = os.getenv('GROQ_MODEL', 'llama3-groq-70b-8192-tool-use-preview')
        self.max_tokens = int(os.getenv('GROQ_MAX_TOKENS', 4096))
        self.temperature = float(os.getenv('GROQ_TEMPERATURE', 0.1))
        logger.info(f'GroqEngine initialized with model: {self.model}')

    def parse_intent(self, user_goal: str) -> dict[str, Any]:
        """
        Sends the user's goal to Groq and returns the parsed action plan
        as a list of tool calls with arguments.
        """
        logger.info(f'Parsing intent: {user_goal!r}')

        messages = [
            {'role': 'system', 'content': SYSTEM_PROMPT},
            {'role': 'user', 'content': f'Goal: {user_goal}'},
        ]

        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            tools=AVAILABLE_TOOLS,
            tool_choice='auto',
            max_tokens=self.max_tokens,
            temperature=self.temperature,
        )

        choice = response.choices[0]
        tool_calls = []

        if choice.message.tool_calls:
            for tc in choice.message.tool_calls:
                try:
                    args = json.loads(tc.function.arguments)
                except json.JSONDecodeError:
                    args = {}
                tool_calls.append({
                    'id': tc.id,
                    'function': tc.function.name,
                    'arguments': args,
                })

        return {
            'plan_text': choice.message.content or '',
            'tool_calls': tool_calls,
            'model': response.model,
            'usage': {
                'prompt_tokens': response.usage.prompt_tokens,
                'completion_tokens': response.usage.completion_tokens,
            },
        }

    def describe_goal(self, user_goal: str) -> str:
        """
        Returns a plain-English description of what the AI plans to do,
        without executing any tools.
        """
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    'role': 'system',
                    'content': 'You are IntentOS. Briefly describe (2-3 sentences) what actions you will take to accomplish the user\'s goal on a Windows PC. Be concise and confident.',
                },
                {'role': 'user', 'content': user_goal},
            ],
            max_tokens=256,
            temperature=0.3,
        )
        return response.choices[0].message.content.strip()
