#!/usr/bin/env bash
# Update the live site:  bash deploy.sh
# Set RESTART_CMD (e.g. "sudo systemctl restart nexusdown") or WSGI_FILE (PythonAnywhere) to reload the app.
set -euo pipefail

WSGI_FILE="${WSGI_FILE:-/var/www/ismoiljon_pythonanywhere_com_wsgi.py}"
RESTART_CMD="${RESTART_CMD:-}"
PYTHON="${PYTHON:-python3.13}"

cd "$(dirname "$0")"
git pull --ff-only origin main
"$PYTHON" manage.py migrate --noinput
"$PYTHON" manage.py collectstatic --noinput
"$PYTHON" manage.py check
if [ -n "$RESTART_CMD" ]; then
  $RESTART_CMD
elif [ -f "$WSGI_FILE" ]; then
  # PythonAnywhere: the "Reload" button has proven unreliable; touching the WSGI file always reloads.
  touch "$WSGI_FILE"
fi
echo "Deployed $(git log --oneline -1)"
