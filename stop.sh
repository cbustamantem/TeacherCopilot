#!/usr/bin/env bash
# Detiene los procesos levantados por start.sh.
# Atención: las clases viven en memoria y se pierden al detener.
set -euo pipefail
cd "$(dirname "$0")"

RUN_DIR=.run
stopped=0

stop_process() { # nombre patrón
  local pid_file="$RUN_DIR/$1.pid" pid i
  [ -f "$pid_file" ] || return 0
  pid=$(cat "$pid_file")
  # Verificar el comando: el PID pudo haber sido reutilizado por otro proceso
  if ps -p "$pid" -o command= 2>/dev/null | grep -q -- "$2"; then
    kill "$pid" 2>/dev/null || true
    for i in $(seq 1 20); do
      kill -0 "$pid" 2>/dev/null || break
      sleep 0.5
    done
    if kill -0 "$pid" 2>/dev/null; then
      kill -9 "$pid" 2>/dev/null || true
    fi
    echo "Detenido: $1 (PID $pid)"
    stopped=1
  fi
  rm -f "$pid_file"
}

stop_process ngrok "ngrok http 8001"
stop_process app "app.main:app"
stop_process gateway "app.student_gateway:app"

[ "$stopped" = 1 ] || echo "No había procesos en ejecución."
