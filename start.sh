#!/usr/bin/env bash
# Levanta Classroom Copilot en segundo plano.
#   ./start.sh          app (localhost:8000) + gateway de alumnos (localhost:8001)
#   ./start.sh --lan    alumnos en la misma red Wi-Fi
#   ./start.sh --ngrok  publica el gateway de alumnos en internet con ngrok
set -euo pipefail
cd "$(dirname "$0")"

RUN_DIR=.run
HOST=127.0.0.1
MODE=local

case "${1:-}" in
  "") ;;
  --lan) MODE=lan; HOST=0.0.0.0 ;;
  --ngrok) MODE=ngrok ;;
  *) echo "Uso: $0 [--lan | --ngrok]"; exit 1 ;;
esac

fail() { echo "Error: $*" >&2; exit 1; }

# Requisitos
for pid_file in "$RUN_DIR"/*.pid; do
  [ -e "$pid_file" ] || continue
  kill -0 "$(cat "$pid_file")" 2>/dev/null && fail "la aplicación ya está corriendo. Ejecutá ./stop.sh primero."
done
for port in 8000 8001; do
  if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
    fail "el puerto $port está ocupado (ver: lsof -nP -iTCP:$port -sTCP:LISTEN)."
  fi
done
if [ "$MODE" = ngrok ]; then
  command -v ngrok >/dev/null || fail "ngrok no está instalado."
fi
[ -f .env ] || fail "falta .env. Copiá .env.example a .env y colocá OPENAI_API_KEY."

# Entorno virtual
if [ ! -x .venv/bin/python ]; then
  echo "Creando entorno virtual e instalando dependencias..."
  python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' || fail "se necesita Python 3.12 o superior."
  python3 -m venv .venv
  .venv/bin/python -m pip install -q -r requirements.txt
fi

mkdir -p "$RUN_DIR"

# Si algo falla a mitad del arranque, no dejar procesos sueltos
trap 'echo "Arranque interrumpido, deteniendo procesos..."; ./stop.sh' EXIT
trap 'exit 130' INT TERM

launch() { # nombre comando...
  local name=$1; shift
  nohup "$@" >"$RUN_DIR/$name.log" 2>&1 </dev/null &
  echo $! >"$RUN_DIR/$name.pid"
}

wait_for() { # nombre url
  local i
  for i in $(seq 1 60); do
    kill -0 "$(cat "$RUN_DIR/$1.pid")" 2>/dev/null || break
    curl -fs -o /dev/null "$2" && return 0
    sleep 0.5
  done
  tail -n 20 "$RUN_DIR/$1.log" >&2
  fail "$1 no respondió. Log completo en $RUN_DIR/$1.log"
}

# Gateway de alumnos
launch gateway .venv/bin/python -m uvicorn app.student_gateway:app --host 127.0.0.1 --port 8001
wait_for gateway http://127.0.0.1:8001/

# URL que usa el QR. La variable de entorno tiene prioridad sobre .env.
PUBLIC_URL=""
if [ "$MODE" = ngrok ]; then
  launch ngrok ngrok http 8001 --log=stdout --log-format=logfmt
  for i in $(seq 1 40); do
    PUBLIC_URL=$(sed -n 's/.*msg="started tunnel".* url=\(https:[^ ]*\).*/\1/p' "$RUN_DIR/ngrok.log" | head -n 1)
    [ -n "$PUBLIC_URL" ] && break
    kill -0 "$(cat "$RUN_DIR/ngrok.pid")" 2>/dev/null || break
    sleep 0.5
  done
  [ -n "$PUBLIC_URL" ] || { tail -n 20 "$RUN_DIR/ngrok.log" >&2; fail "ngrok no entregó una URL."; }
elif [ "$MODE" = lan ]; then
  IP=$(ipconfig getifaddr en0 || ipconfig getifaddr en1) || fail "no se pudo detectar la IP de la red local."
  PUBLIC_URL="http://$IP:8000"
fi
if [ -n "$PUBLIC_URL" ]; then
  export PUBLIC_BASE_URL="$PUBLIC_URL"
fi

# Servidor principal. Un solo worker y sin --reload: las clases viven en memoria.
launch app .venv/bin/python -m uvicorn app.main:app --host "$HOST" --port 8000
wait_for app http://127.0.0.1:8000/api/config

trap - EXIT

echo
echo "Classroom Copilot en marcha"
echo "  Profesor: http://localhost:8000"
if [ -n "$PUBLIC_URL" ]; then
  echo "  Alumnos:  $PUBLIC_URL (usar el QR o enlace de la sala)"
else
  echo "  Alumnos:  según PUBLIC_BASE_URL en .env (o usar --lan / --ngrok)"
fi
echo "  Logs:     $RUN_DIR/"
echo "  Detener:  ./stop.sh"
