#!/usr/bin/env bash
# Instala (o con --uninstall, saca) el hook del colector de la oficina en Claude Code de esta Mac (CC-012).
#
# Copia scripts/oficina-colector.py a ~/.local/share/oficina-colector/ y agrega una entrada por evento en
# ~/.claude/settings.json, al lado de las de Pixel Agents, sin tocarlas. Antes guarda una copia del
# settings.json. Es idempotente: correrlo dos veces deja una sola entrada por evento.
#
# Las credenciales van aparte, en ~/.config/oficina-colector.env (0600); sin ese archivo el hook no manda nada.
# Diseño: docs/superpowers/specs/2026-12-10-oficina-colector-design.md
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.local/share/oficina-colector"
HOOK="$DEST/oficina-colector.py"
SETTINGS="${CLAUDE_SETTINGS:-$HOME/.claude/settings.json}"
MODE="install"
[[ "${1:-}" == "--uninstall" ]] && MODE="uninstall"

if [[ "$MODE" == "install" ]]; then
  mkdir -p "$DEST"
  install -m 0755 "$HERE/oficina-colector.py" "$HOOK"
fi

mkdir -p "$(dirname "$SETTINGS")"
[[ -f "$SETTINGS" ]] || echo '{}' > "$SETTINGS"
cp "$SETTINGS" "$SETTINGS.bak-oficina-colector"

python3 - "$SETTINGS" "$HOOK" "$MODE" <<'PY'
import json, sys
path, hook, mode = sys.argv[1:4]
EVENTS = ["SessionStart", "PreToolUse", "PostToolUse", "PostToolUseFailure", "Stop", "Notification", "SessionEnd"]
MARK = "oficina-colector"
settings = json.load(open(path))
hooks = settings.setdefault("hooks", {})
for event in list(hooks):
    groups = [g for g in hooks[event] if not any(MARK in h.get("command", "") for h in g.get("hooks", []))]
    if groups:
        hooks[event] = groups
    else:
        del hooks[event]
if mode == "install":
    for event in EVENTS:
        hooks.setdefault(event, []).append(
            {"matcher": "", "hooks": [{"type": "command", "command": f'python3 "{hook}"', "timeout": 5}]})
if not hooks:
    del settings["hooks"]
with open(path, "w") as f:
    json.dump(settings, f, indent=2, ensure_ascii=False)
    f.write("\n")
PY

if [[ "$MODE" == "uninstall" ]]; then
  rm -rf "$DEST"
  echo "Hook del colector sacado de $SETTINGS (copia en $SETTINGS.bak-oficina-colector)."
else
  echo "Hook del colector instalado en $SETTINGS (copia en $SETTINGS.bak-oficina-colector)."
  [[ -f "$HOME/.config/oficina-colector.env" ]] || echo "Falta ~/.config/oficina-colector.env: hasta crearlo, el hook no manda nada."
fi
