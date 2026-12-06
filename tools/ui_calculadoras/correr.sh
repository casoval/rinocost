#!/bin/bash
# Levanta la API (8000) y el frontend (5173), corre el guion de prueba que se pasa como argumento y los apaga.
# Usa la base de /tmp/rino_ui.db: sembrarla antes con sembrar.py (ver LEEME.md).
RAIZ="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$RAIZ/backend"
DATABASE_URL=sqlite:////tmp/rino_ui.db python -W ignore -m uvicorn app.main:app --port 8000 > /tmp/api.log 2>&1 &
API=$!
cd "$RAIZ/frontend"
npx vite --port 5173 --host 127.0.0.1 > /tmp/vite.log 2>&1 &
VITE=$!
# esperar a que respondan la API y, a través del proxy del frontend, también la API (curl -f falla con 4xx/5xx)
for i in $(seq 1 60); do curl -sf localhost:8000/salud >/dev/null 2>&1 && curl -sf localhost:5173/api/salud >/dev/null 2>&1 && break; sleep 0.5; done
python "$@"
RC=$?
kill $API $VITE 2>/dev/null
exit $RC
