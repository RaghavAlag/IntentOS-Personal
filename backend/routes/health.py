"""
IntentOS — /api/health route
Simple health check endpoint for the Electron main process to poll on startup.
"""

from flask import Blueprint, jsonify
import time

health_bp = Blueprint('health', __name__)

START_TIME = time.time()


@health_bp.get('/health')
def health_check():
    return jsonify({
        'status': 'ok',
        'service': 'IntentOS Backend',
        'uptime_seconds': round(time.time() - START_TIME, 1),
        'version': '1.0.0',
    })
