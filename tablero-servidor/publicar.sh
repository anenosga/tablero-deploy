#!/usr/bin/env bash
# Sustituye a «publicar con Artifact»: sube al servidor el tablero, el taller o un PDF que la página enlaza.
# Uso: ./publicar.sh <programa> <tablero|taller|ruta publicada del PDF> <archivo> <URL_BASE>
# Ejemplo: ./publicar.sh demo-co tablero tablero.html http://SERVIDOR/tablero
# La ruta del PDF es la de la línea PUBLICAR_ARCHIVO del plugin:
#          ./publicar.sh demo-co documentos/CT-demo-co-v1.pdf CT-demo-co-v1.pdf http://SERVIDOR/tablero
# Pide la clave de basicauth; no la deje en el historial ni en scripts.
set -euo pipefail
PROG="${1:?programa}"; PAG="${2:?tablero|taller|documentos/….pdf}"; ARCH="${3:?archivo}"
BASE="${4:?URL base, por ejemplo http://SERVIDOR/tablero}"
case "$PAG" in
  tablero|taller) DESTINO="pagina/$PAG" ;;
  documentos/*.pdf|guiones/*.pdf) DESTINO="publicado/$PAG" ;;
  *) echo "Es tablero, taller, documentos/<nombre>.pdf o guiones/<nombre>.pdf" >&2; exit 2 ;;
esac
read -r -p "Usuario: " USR
curl --fail -sS -u "$USR" -X PUT --data-binary "@$ARCH" "$BASE/api/p/$PROG/$DESTINO"
echo; echo "Abra: $BASE/p/$PROG/$(case "$PAG" in tablero) ;; taller) echo taller/ ;; *) echo "$PAG" ;; esac)"
