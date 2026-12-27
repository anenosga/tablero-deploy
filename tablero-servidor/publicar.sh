#!/usr/bin/env bash
# Sustituye a «publicar con Artifact»: sube el tablero (o el taller) al servidor.
# Uso: ./publicar.sh <programa> <tablero|taller> <archivo.html> [URL_BASE]
# Ejemplo: ./publicar.sh dymaxion-co tablero programa-ia/tablero.html http://192.168.1.238/tablero
# Pide la clave de basicauth; no la deje en el historial ni en scripts.
set -euo pipefail
PROG="${1:?programa}"; PAG="${2:?tablero|taller}"; ARCH="${3:?archivo}"
BASE="${4:-http://192.168.1.238/tablero}"
read -r -p "Usuario: " USR
curl --fail -sS -u "$USR" -X PUT --data-binary "@$ARCH" "$BASE/api/p/$PROG/pagina/$PAG"
echo; echo "Abra: $BASE/p/$PROG/$([ "$PAG" = taller ] && echo taller/)"
