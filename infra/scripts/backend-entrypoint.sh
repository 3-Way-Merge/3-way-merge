#!/bin/sh
set -eu

mkdir -p "${LOCAL_MEDIA_ROOT:-/app/media}"

if [ -f /app/manage.py ]; then
  echo "[backend] manage.py detected: running migrations and starting Django dev server..."
  python /app/manage.py migrate --noinput
  exec python /app/manage.py runserver 0.0.0.0:8000
fi

echo "[backend] /app/manage.py not found yet (pending T02 backend/config/ setup)."
echo "[backend] Serving placeholder health endpoint on :8000 until Django is initialized."

exec python -c '
import json
from http.server import BaseHTTPRequestHandler, HTTPServer


class PlaceholderHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        payload = json.dumps({
            "status": "pending_django_init",
            "message": "backend/manage.py not found yet (pending T02)",
        }).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format, *args):
        print(f"[backend-placeholder] {self.address_string()} - {format % args}", flush=True)


HTTPServer(("0.0.0.0", 8000), PlaceholderHandler).serve_forever()
'
