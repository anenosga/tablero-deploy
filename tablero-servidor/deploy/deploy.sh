#!/usr/bin/env bash
# Despliegue, reversión y respaldos de tablero-servidor. Corre EN el servidor, sin sudo (usuario del grupo docker).
#
#   ./deploy.sh desplegar sha256:<64 hex>   respalda, descarga la imagen por digest, la levanta y comprueba la salud; si falla, revierte
#   ./deploy.sh rollback                     vuelve a la imagen anterior (no toca la base de datos)
#   ./deploy.sh respaldar                    respaldo de la base y de los archivos adjuntos (rota los últimos 14)
#   ./deploy.sh restaurar <archivo.dump>     restaura la base desde un respaldo (pide confirmación)
#   ./deploy.sh estado                       imagen actual, anterior, contenedores y último respaldo
#
# Se puede dejar como «comando forzado» de una llave SSH (authorized_keys) más adelante: lee SSH_ORIGINAL_COMMAND si no recibe argumentos.
set -euo pipefail

DIR="${TABLERO_DIR:-$HOME/apps/tablero}"
RETENCION="${RETENCION:-14}"
ESPERA="${ESPERA:-3}"   # segundos entre comprobaciones de salud
cd "$DIR"

if [[ $# -eq 0 && -n "${SSH_ORIGINAL_COMMAND:-}" ]]; then
  read -r -a ARGS <<< "$SSH_ORIGINAL_COMMAND"
  set -- "${ARGS[@]}"
fi
ACCION="${1:-estado}"
ARG="${2:-}"

[[ -f .env ]] || { echo "Falta $DIR/.env" >&2; exit 2; }
set -a
# shellcheck disable=SC1091
. ./.env
set +a
IMG_BASE="${IMG_BASE:-ghcr.io/anenosga/tablero-servidor}"   # se puede fijar en .env
# compose.yaml exige TABLERO_IMAGEN en todos los comandos (también exec y logs); compose() la sustituye al desplegar.
TABLERO_IMAGEN="$(cat actual.digest 2>/dev/null || echo "${IMG_BASE}:sin-desplegar")"
export TABLERO_IMAGEN

mkdir -p respaldos
compose() { TABLERO_IMAGEN="$1" docker compose -f compose.yaml "${@:2}"; }
ahora() { date +%Y%m%d-%H%M%S; }

salud() {  # espera a que el contenedor diga «healthy»
  local i estado
  for i in $(seq 1 30); do
    estado="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}sin-healthcheck{{end}}' tablero 2>/dev/null || echo ausente)"
    [[ "$estado" == "healthy" ]] && return 0
    sleep "$ESPERA"
  done
  echo "Estado de salud al terminar la espera: $estado" >&2
  return 1
}

respaldar() {
  local sello base
  sello="$(ahora)"; base="${1:-manual}"
  # 1) base de datos (formato custom, restaurable con pg_restore)
  docker compose -f compose.yaml exec -T db pg_dump -U "$DB_USER" -Fc "$DB_NAME" > "respaldos/db-${base}-${sello}.dump"
  [[ -s "respaldos/db-${base}-${sello}.dump" ]] || { echo "El respaldo de la base salió vacío" >&2; rm -f "respaldos/db-${base}-${sello}.dump"; return 1; }
  # 2) archivos adjuntos (si el contenedor de la app está arriba)
  if docker inspect tablero >/dev/null 2>&1 && [[ "$(docker inspect --format '{{.State.Running}}' tablero)" == "true" ]]; then
    docker exec tablero tar czf - -C /data archivos > "respaldos/archivos-${base}-${sello}.tgz" || echo "Aviso: no se pudieron respaldar los archivos adjuntos" >&2
  fi
  chmod 600 respaldos/*-"${sello}".* 2>/dev/null || true
  # rotación: se conservan los últimos $RETENCION de cada tipo
  # nombres generados por este script, sin caracteres raros:
  # shellcheck disable=SC2012
  { ls -1t respaldos/db-*.dump 2>/dev/null | tail -n +"$((RETENCION + 1))" | xargs -r rm --; } || true
  # shellcheck disable=SC2012
  { ls -1t respaldos/archivos-*.tgz 2>/dev/null | tail -n +"$((RETENCION + 1))" | xargs -r rm --; } || true
  echo "Respaldo listo: respaldos/db-${base}-${sello}.dump"
}

case "$ACCION" in
  desplegar)
    [[ "$ARG" =~ ^sha256:[a-f0-9]{64}$ ]] || { echo "Digest no válido. Use: ./deploy.sh desplegar sha256:<64 hex>" >&2; exit 2; }
    NUEVA="${IMG_BASE}@${ARG}"
    ACTUAL="$(cat actual.digest 2>/dev/null || true)"
    [[ "$ACTUAL" == "$NUEVA" ]] && { echo "Esa imagen ya está desplegada."; exit 0; }
    # la base debe estar arriba para poder respaldarla
    compose "${ACTUAL:-$NUEVA}" up -d db
    for _ in $(seq 1 20); do
      [[ "$(docker inspect --format '{{.State.Health.Status}}' tablero-db 2>/dev/null)" == "healthy" ]] && break
      sleep "$ESPERA"
    done
    respaldar "pre-despliegue"
    docker pull "$NUEVA"
    compose "$NUEVA" up -d tablero
    if salud; then
      [[ -n "$ACTUAL" ]] && echo "$ACTUAL" > anterior.digest
      echo "$NUEVA" > actual.digest
      echo "Desplegado: $NUEVA"
    else
      echo "La salud falló. Revirtiendo." >&2
      if [[ -n "$ACTUAL" ]]; then
        compose "$ACTUAL" up -d tablero
        salud && echo "Revertido a $ACTUAL" >&2 || echo "OJO: la versión anterior tampoco responde. Revise: docker compose -f compose.yaml logs --tail 80" >&2
      else
        echo "No había versión anterior a la cual volver. Revise los logs." >&2
      fi
      exit 1
    fi ;;
  rollback)
    PREV="$(cat anterior.digest 2>/dev/null || true)"
    [[ -n "$PREV" ]] || { echo "No hay versión anterior registrada." >&2; exit 1; }
    ACTUAL="$(cat actual.digest 2>/dev/null || true)"
    compose "$PREV" up -d tablero
    salud || { echo "La versión anterior no quedó sana. Revise los logs." >&2; exit 1; }
    echo "$PREV" > actual.digest
    [[ -n "$ACTUAL" ]] && echo "$ACTUAL" > anterior.digest
    echo "Revertido a $PREV (la base de datos no se tocó)." ;;
  respaldar)
    respaldar "manual" ;;
  restaurar)
    [[ -n "$ARG" && -f "$ARG" ]] || { echo "Use: ./deploy.sh restaurar respaldos/db-....dump" >&2; exit 2; }
    echo "Va a SUSTITUIR la base de datos actual por: $ARG"
    read -r -p "Escriba SI para continuar: " R
    [[ "$R" == "SI" ]] || { echo "Cancelado."; exit 1; }
    ACTUAL="$(cat actual.digest 2>/dev/null || true)"
    [[ -n "$ACTUAL" ]] || { echo "No hay versión desplegada registrada." >&2; exit 1; }
    respaldar "antes-de-restaurar"
    compose "$ACTUAL" stop tablero
    # se vacía antes: si no, las tablas más nuevas que el respaldo quedarían mezcladas con las viejas
    docker compose -f compose.yaml exec -T db psql -q -v ON_ERROR_STOP=1 -U "$DB_USER" -d "$DB_NAME" -c 'DROP SCHEMA public CASCADE; CREATE SCHEMA public;'
    docker compose -f compose.yaml exec -T db pg_restore -U "$DB_USER" -d "$DB_NAME" --clean --if-exists --no-owner < "$ARG"
    compose "$ACTUAL" up -d tablero
    salud && echo "Restaurado y sano." ;;
  estado)
    echo "Actual:   $(cat actual.digest 2>/dev/null || echo '(ninguna)')"
    echo "Anterior: $(cat anterior.digest 2>/dev/null || echo '(ninguna)')"
    docker ps --filter name=tablero --format 'Contenedor {{.Names}}: {{.Status}}'
    # shellcheck disable=SC2012
    echo "Último respaldo: $(ls -1t respaldos/db-*.dump 2>/dev/null | head -1 || true)" ;;
  *)
    echo "Acción no permitida: $ACCION" >&2; exit 2 ;;
esac
