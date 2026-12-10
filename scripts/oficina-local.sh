#!/bin/sh
# Oficina local (CC-004): Pixel Agents en tu máquina, para ver tus sesiones de Claude Code.
# La oficina del equipo (oficina.maxiar.dev) muestra los agentes del dispatcher; esta, los tuyos.
#
# Usa el clon del fork maxiar-org/pixel-agents (por defecto, al lado de este repo) y lo compila si
# hace falta. La primera vez, al abrir la URL que imprime (con el token), la oficina pide permiso para
# instalar sus hooks en ~/.claude/settings.json; se aprueba una sola vez. Con la oficina apagada, los
# hooks no hacen nada (el script sale sin error).
#
#   scripts/oficina-local.sh            # http://localhost:3100
#   OFICINA_LOCAL_PORT=3200 scripts/oficina-local.sh
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
pixel="${PIXEL_AGENTS_DIR:-$here/../pixel-agents}"
port="${OFICINA_LOCAL_PORT:-3100}"

if [ ! -f "$pixel/dist/cli.js" ]; then
  echo "Compilando Pixel Agents en $pixel…"
  (cd "$pixel" && npm ci --ignore-scripts && npm run build)
fi

# Primer arranque: adoptar todas las sesiones de Claude de la máquina, no solo las de este directorio.
cfg="$HOME/.pixel-agents/config.json"
if [ ! -f "$cfg" ]; then
  mkdir -p "$(dirname "$cfg")"
  printf '%s\n' '{"standalone":{"watchAllSessions":true,"showAreas":true}}' > "$cfg"
fi

# Sin terminal: la oficina solo muestra; las sesiones las abrís vos, como siempre.
exec node "$pixel/dist/cli.js" --no-terminal --port "$port"
