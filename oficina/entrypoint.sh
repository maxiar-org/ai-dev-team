#!/bin/sh
# Primer arranque: Watch All Sessions encendido (sin él, la oficina no adopta las conversaciones del
# bridge), áreas visibles y el layout con un área por repo. Después, la configuración y el layout son
# los que queden guardados en el volumen: lo que se edite desde la UI no se pisa.
set -eu
dir="$HOME/.pixel-agents"
mkdir -p "$dir"
if [ ! -f "$dir/config.json" ]; then
  printf '%s\n' '{"standalone":{"watchAllSessions":true,"showAreas":true}}' > "$dir/config.json"
fi
# El layout del repo reemplaza al guardado solo si trae un layoutRevision mayor (por ejemplo, la sala
# común): la oficina es de solo lectura, así que no hay ediciones de la UI que perder.
node -e '
const fs = require("fs");
const [image, saved] = process.argv.slice(1);
const rev = (f) => { try { return JSON.parse(fs.readFileSync(f, "utf8")).layoutRevision ?? 0; } catch { return -1; } };
if (!fs.existsSync(saved) || rev(image) > rev(saved)) fs.copyFileSync(image, saved);
' /app/oficina/layout.json "$dir/layout.json"
# Cada repo se sienta en su área (el bridge usa /projects/<repo> como directorio). Solo si todavía
# no hay asignaciones: las que se cambien desde la UI quedan.
node -e '
const fs = require("fs");
const file = process.argv[1];
const cfg = JSON.parse(fs.readFileSync(file, "utf8"));
const s = (cfg.standalone ??= {});
let changed = false;
if (!s.areaMappings || Object.keys(s.areaMappings).length === 0) {
  s.areaMappings = JSON.parse(fs.readFileSync("/app/oficina/area-mappings.json", "utf8"));
  changed = true;
}
// Etiquetas siempre visibles: un agente que espera respuesta ("Waiting for input") no tiene burbuja
// y sin esto solo se ve pasando el mouse. Si se apaga desde la UI, queda apagado.
if (typeof s.alwaysShowLabels !== "boolean") {
  s.alwaysShowLabels = true;
  changed = true;
}
if (changed) fs.writeFileSync(file, JSON.stringify(cfg, null, 2) + "\n");
' "$dir/config.json"
# Sin terminal: la oficina solo muestra. 0.0.0.0 dentro del contenedor; publicarla es cosa del túnel.
# El token (que da permisos de escritura) queda en $dir/standalone-token: solo lo lee el bridge.
exec node /app/dist/cli.js --no-terminal --host 0.0.0.0 --port 3100
