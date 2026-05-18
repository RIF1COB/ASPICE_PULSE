"""
serve.py
========
Production entry point for ASPICE_PULSE.

Serves the Flask application using Waitress — a production-grade pure-Python
WSGI server suitable for Windows deployments.

Usage
-----
    python serve.py              # default: port 80, all interfaces
    python serve.py --port 8080  # custom port
"""

import argparse
import os
import sys

# ---------------------------------------------------------------------------
# Ensure required directories and give early warnings about missing files
# ---------------------------------------------------------------------------
from config import EXCEL_FILES, VIOLATIONS_HISTORY_FILE

os.makedirs(r'C:\aspicepulse\input',  exist_ok=True)
os.makedirs(r'C:\aspicepulse\output', exist_ok=True)

missing = [f for f in EXCEL_FILES if not os.path.isfile(f)]
if missing:
    print("=" * 60)
    print("WARNING: The following input files are missing:")
    for f in missing:
        print(f"   {f}")
    print("Place the files in C:\\aspicepulse\\input\\ and refresh the")
    print("dashboard once they are available.")
    print("=" * 60)

# ---------------------------------------------------------------------------
# Parse arguments
# ---------------------------------------------------------------------------
parser = argparse.ArgumentParser(description='ASPICE_PULSE production server')
parser.add_argument('--port', type=int, default=80, help='TCP port to listen on (default: 80)')
parser.add_argument('--host', default='0.0.0.0', help='Interface to bind to (default: 0.0.0.0)')
args = parser.parse_args()

# ---------------------------------------------------------------------------
# Start Waitress
# ---------------------------------------------------------------------------
try:
    from waitress import serve
except ImportError:
    print("ERROR: waitress is not installed.")
    print("       Run: pip install waitress")
    sys.exit(1)

from app import app
# start_watcher() is called automatically when app.py is imported.
# Log the confirmation here for visibility.
from file_watcher import start_watcher
start_watcher()   # no-op if already started by the app import above

url = f"http://{args.host}" if args.port == 80 else f"http://{args.host}:{args.port}"
print(f"ASPICE_PULSE starting on {url}")
print("Access from any machine: http://<this-server-ip-address>")
print("Press Ctrl+C to stop.")
serve(app, host=args.host, port=args.port, threads=4)
