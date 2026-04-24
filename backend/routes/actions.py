"""
IntentOS — /api/actions routes
Allows direct invocation of individual actions without AI parsing.
"""

import logging
from flask import Blueprint, request, jsonify
from actions.executor import dispatch, EXECUTOR_MAP

logger = logging.getLogger(__name__)
actions_bp = Blueprint('actions', __name__)


@actions_bp.get('/list')
def list_actions():
    """Returns the list of all available action tool names."""
    return jsonify({'actions': list(EXECUTOR_MAP.keys())})


@actions_bp.post('/run')
def run_action():
    """
    Directly runs a single action by tool name with given arguments.
    Useful for testing and manual control.

    Body: { "tool": "open_application", "arguments": { "app_name": "notepad" } }
    """
    body = request.get_json(silent=True) or {}
    tool = body.get('tool', '').strip()
    arguments = body.get('arguments', {})

    if not tool:
        return jsonify({'error': 'tool name is required'}), 400

    if tool not in EXECUTOR_MAP:
        return jsonify({'error': f'Unknown tool: {tool}', 'available': list(EXECUTOR_MAP.keys())}), 404

    result = dispatch(tool, arguments)
    status_code = 200 if result.get('success') else 500
    return jsonify(result), status_code
