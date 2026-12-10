#!/bin/sh
# Primer arranque: Watch All Sessions encendido (sin él, la oficina no adopta las conversaciones del
# bridge) y áreas visibles. Después, la configuración es la que quede guardada en el volumen.
set -eu
dir="$HOME/.pixel-agents"
mkdir -p "$dir"
if [ ! -f "$dir/config.json" ]; then
  printf '%s\n' '{"standalone":{"watchAllSessions":true,"showAreas":true}}' > "$dir/config.json"
fi
# Sin terminal: la oficina solo muestra. 0.0.0.0 dentro del contenedor; publicarla es cosa del túnel.
# El token (que da permisos de escritura) queda en $dir/standalone-token: solo lo lee el bridge.
exec node /app/dist/cli.js --no-terminal --host 0.0.0.0 --port 3100
