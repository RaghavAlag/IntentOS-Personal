"""
IntentOS — /api/intent routes
Handles goal submission: AI parsing and streaming execution status.
"""

import logging
import json
from flask import Blueprint, request, jsonify, Response, stream_with_context

from ai.groq_engine import GroqEngine
from actions.executor import dispatch

logger = logging.getLogger(__name__)
intent_bp = Blueprint('intent', __name__)

# Singleton engine (loaded once at blueprint registration)
_engine: GroqEngine | None = None


def get_engine() -> GroqEngine:
    global _engine
    if _engine is None:
        _engine = GroqEngine()
    return _engine


# ─── POST /api/intent/execute ─────────────────────────────────────────────────

@intent_bp.post('/execute')
def execute_intent():
    """
    Accepts a user goal, parses it with Groq, executes all tool calls,
    and returns the full execution report.
    """
    body = request.get_json(silent=True) or {}
    goal = body.get('goal', '').strip()

    if not goal:
        return jsonify({'error': 'goal is required'}), 400

    logger.info(f'Received goal: {goal!r}')

    try:
        engine = get_engine()
        plan = engine.parse_intent(goal)
        tool_calls = plan.get('tool_calls', [])
        results = []

        for tc in tool_calls:
            result = dispatch(tc['function'], tc['arguments'])
            results.append({
                'tool': tc['function'],
                'arguments': tc['arguments'],
                'result': result,
            })

        return jsonify({
            'success': True,
            'goal': goal,
            'plan_text': plan.get('plan_text', ''),
            'steps': results,
            'model': plan.get('model'),
            'usage': plan.get('usage'),
        })

    except Exception as e:
        logger.error(f'Intent execution failed: {e}', exc_info=True)
        return jsonify({'error': str(e)}), 500


# ─── POST /api/intent/stream ──────────────────────────────────────────────────

@intent_bp.post('/stream')
def stream_intent():
    """
    Server-Sent Events endpoint. Parses intent and streams each action result
    as it completes, so the UI can update in real time.
    """
    body = request.get_json(silent=True) or {}
    goal = body.get('goal', '').strip()

    if not goal:
        return jsonify({'error': 'goal is required'}), 400

    def generate():
        try:
            engine = get_engine()

            # Step 1: Emit plan description
            description = engine.describe_goal(goal)
            yield f"data: {json.dumps({'type': 'plan', 'text': description})}\n\n"

            # Step 2: Parse full intent
            plan = engine.parse_intent(goal)
            tool_calls = plan.get('tool_calls', [])

            yield f"data: {json.dumps({'type': 'start', 'total': len(tool_calls)})}\n\n"

            # Step 3: Execute each tool call and stream results
            for i, tc in enumerate(tool_calls):
                yield f"data: {json.dumps({'type': 'step_start', 'index': i, 'tool': tc['function'], 'arguments': tc['arguments']})}\n\n"

                result = dispatch(tc['function'], tc['arguments'])

                yield f"data: {json.dumps({'type': 'step_done', 'index': i, 'tool': tc['function'], 'result': result})}\n\n"

            yield f"data: {json.dumps({'type': 'complete', 'goal': goal})}\n\n"

        except Exception as e:
            logger.error(f'Stream intent failed: {e}', exc_info=True)
            yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"

    return Response(
        stream_with_context(generate()),
        mimetype='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'X-Accel-Buffering': 'no',
        },
    )


# ─── POST /api/intent/preview ─────────────────────────────────────────────────

@intent_bp.post('/preview')
def preview_intent():
    """Returns a plain-English description of what the AI will do, without executing."""
    body = request.get_json(silent=True) or {}
    goal = body.get('goal', '').strip()

    if not goal:
        return jsonify({'error': 'goal is required'}), 400

    try:
        description = get_engine().describe_goal(goal)
        return jsonify({'description': description})
    except Exception as e:
        logger.error(f'Preview intent failed: {e}')
        return jsonify({'error': str(e)}), 500
