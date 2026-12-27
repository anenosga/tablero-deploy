# tablero-deploy

Servidor propio del tablero de Agneex Activa: reemplaza lo que claude.ai daba al tablero (hosting, base de datos del dueño,
archivos adjuntos) con una app FastAPI + Postgres en Docker, detrás de un proxy.

- `tablero-servidor/` — la app, sus pruebas y el compose de desarrollo. Ver `tablero-servidor/LEEME.md`.
- `tablero-servidor/deploy/` — despliegue por digest, respaldos, reversión y restauración. Ver `deploy/RUNBOOK.md`.
- `.github/workflows/ci.yml` — validación en cada PR (secretos y datos personales, ruff, pruebas con Postgres, imagen, compose).
- `.github/workflows/release.yml` — al crear un tag `tablero-vX.Y.Z` en `main` publica la imagen en GHCR (no despliega).

**No suba aquí datos de clientes, claves, `.env` ni respaldos.** Antes de usar el servidor con clientes reales, resolver `tablero-servidor/CUSTODIA.md`.
