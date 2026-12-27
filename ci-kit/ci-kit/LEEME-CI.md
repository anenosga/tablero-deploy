# CI de agneex-kit

Copie el contenido de esta carpeta a la RAÍZ del repositorio (respetando las rutas):

    .github/workflows/ci.yml     el pipeline
    .github/dependabot.yml       actualiza acciones, dependencias e imagen base
    .github/CODEOWNERS           quién aprueba cambios sensibles (cambie @anenosga por el equipo)
    .gitleaks.toml               reglas de secretos + cédula y NIT
    plugins/agneex-programa-ia/tests/validar_json.py   JSON contra sus esquemas
    .github/workflows/release.yml  publica la imagen en GHCR al crear un tag tablero-vX.Y.Z (no despliega)
    tablero-servidor/              pyproject.toml, pruebas y la carpeta deploy/
    tablero-servidor/deploy/compose.yaml   compose de producción (imagen por digest)
    tablero-servidor/deploy/deploy.sh      desplegar, rollback, respaldar, restaurar, estado
    tablero-servidor/deploy/RUNBOOK.md     instalación, despliegue, reversión y restauración

## Qué valida
| Job | Dónde | Qué hace |
|---|---|---|
| secretos | Linux | gitleaks (binario fijado y verificado) con reglas de cédula/NIT, historial completo |
| plugin (Linux) | Linux | ruff (solo errores graves), JSON contra esquemas, y la compuerta del propio plugin: `tests/antes_de_subir.py --ci` (prueba de flujo, arquitectura, versiones, README, `claude plugin validate`, página del taller en Chromium) |
| plugin (Windows) | Windows | `tests/prueba_flujo.py` (el plugin corre en Windows con Git Bash) |
| tablero-servidor | Linux | ruff, pruebas contra Postgres 16, la imagen construye, el compose es válido |
| ci-ok | Linux | único check obligatorio; los jobs omitidos cuentan como bien |

Los jobs de plugin y de servidor solo corren si cambian sus carpetas; `ci-ok` siempre corre.

## Activarlo
1. Suba estos archivos en una rama y abra un PR: la primera ejecución es la prueba.
2. Settings → Rules → Rulesets → main: PR obligatorio, check requerido `ci-ok`, sin force-push.
   (En repos privados esto exige plan Pro/Team/Enterprise.)
3. Settings → Actions → General: «Fork pull request workflows» desactivado; permisos del token en solo lectura.

## Despliegue (fase 1: manual por VPN)
Tag `tablero-vX.Y.Z` en `main` → `release-tablero` publica la imagen y deja el digest en el resumen → en el servidor
`./deploy.sh desplegar sha256:...`. Respalda antes, revierte solo si la salud falla. Pasos completos en `deploy/RUNBOOK.md`.
Ya probado `deploy.sh` con un `docker` simulado: digest inválido, dos despliegues, mismo digest repetido, rollback,
fallo de salud con reversión automática, restauración con y sin confirmación, rotación de respaldos, permisos 600,
acción no permitida y modo comando forzado SSH. `shellcheck` y `actionlint` limpios.

## Lo que NO se pudo probar aquí
- `deploy.sh` contra un Docker y un Postgres reales, y `release.yml` (publicación en GHCR).
- El workflow completo (no hay GitHub Actions en el entorno de desarrollo): se validó con `actionlint` y como YAML.
- `antes_de_subir.py --ci` y `prueba_flujo.py` (necesitan el repositorio completo y la CLI de Claude Code). Si fallan en la
  primera ejecución, el log dirá qué falta; es la información que se busca.
- Las pruebas del servidor contra Postgres (aquí solo con SQLite). El resto sí corrió.
- Las reglas de cédula/NIT: cargan y no marcan nada en el contenido real del plugin, pero **no se probaron con ejemplos
  positivos**, porque el hook de datos del plugin bloqueó los ejemplos. Pruébelas con números inventados en un archivo
  fuera de cualquier carpeta de programa y ajuste las expresiones.
- Chromium con Playwright: si `tests/taller/probar.py` necesita algo más, la primera ejecución lo mostrará.

## Ya verificado
- Las versiones y SHA de las acciones (consultados en GitHub el 27-dic-2026) y el checksum de gitleaks.
- `tests/validar_json.py` pasa sobre el plugin actual (8 archivos con esquema, 6 esquemas válidos).
- gitleaks con esta configuración: «no leaks found» sobre el contenido del plugin que revisé.
- `ruff` y las 7 pruebas del servidor pasan.
