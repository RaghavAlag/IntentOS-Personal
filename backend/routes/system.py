"""
IntentOS — /api/system routes
Provides Windows system information: CPU, RAM, disk, running processes.
"""

import logging
import psutil
import platform
from flask import Blueprint, jsonify

logger = logging.getLogger(__name__)
system_bp = Blueprint('system', __name__)


@system_bp.get('/info')
def system_info():
    """Returns comprehensive system hardware and OS information."""
    try:
        cpu_freq = psutil.cpu_freq()
        ram = psutil.virtual_memory()
        disk = psutil.disk_usage('/')

        return jsonify({
            'os': {
                'system': platform.system(),
                'release': platform.release(),
                'version': platform.version(),
                'machine': platform.machine(),
                'processor': platform.processor(),
            },
            'cpu': {
                'physical_cores': psutil.cpu_count(logical=False),
                'logical_cores': psutil.cpu_count(logical=True),
                'usage_percent': psutil.cpu_percent(interval=0.5),
                'frequency_mhz': round(cpu_freq.current, 1) if cpu_freq else None,
            },
            'ram': {
                'total_gb': round(ram.total / 1e9, 2),
                'available_gb': round(ram.available / 1e9, 2),
                'used_gb': round(ram.used / 1e9, 2),
                'usage_percent': ram.percent,
            },
            'disk': {
                'total_gb': round(disk.total / 1e9, 2),
                'used_gb': round(disk.used / 1e9, 2),
                'free_gb': round(disk.free / 1e9, 2),
                'usage_percent': disk.percent,
            },
        })
    except Exception as e:
        logger.error(f'system_info failed: {e}')
        return jsonify({'error': str(e)}), 500


@system_bp.get('/processes')
def running_processes():
    """Returns the top 20 processes by memory usage."""
    try:
        procs = []
        for p in psutil.process_iter(['pid', 'name', 'status', 'memory_info', 'cpu_percent']):
            try:
                info = p.info
                procs.append({
                    'pid': info['pid'],
                    'name': info['name'],
                    'status': info['status'],
                    'memory_mb': round(info['memory_info'].rss / 1024 / 1024, 1) if info['memory_info'] else 0,
                    'cpu_percent': info['cpu_percent'],
                })
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

        procs.sort(key=lambda x: x['memory_mb'], reverse=True)
        return jsonify({'processes': procs[:20]})
    except Exception as e:
        logger.error(f'running_processes failed: {e}')
        return jsonify({'error': str(e)}), 500
