# Tablero de Agneex Activa en servidor propio (prototipo)

Reemplaza lo que claude.ai daba al tablero y al tablero del taller: hosting, base de datos
(solo para el dueño), archivos adjuntos y descarga. **Las páginas del plugin no se modifican**:
el servidor les inyecta un adaptador (`app/static/shim.js`) que ofrece la misma interfaz
`window.claude.use('db' | 'assets' | 'downloads' | 'user')`.

```
Navegador (VPN) → Caddy (basicauth / Entra ID) → FastAPI → Postgres + volumen de archivos
```

## Qué hace
- `PUT /api/p/<programa>/pagina/<tablero|taller>` sube la página (sustituye a «publicar con Artifact»).
  El primero que publica un programa queda como su dueño. Republicar no borra lo marcado.
- `GET /p/<programa>/` y `/p/<programa>/taller/` sirven la página, solo al dueño.
- Documentos `coleccion/id` (estado, pruebas, contactos, solicitudes, programa/*, taller/decisiones), archivos adjuntos.
- Los PDF que la página enlaza (`documentos/…`, `guiones/…`) se suben con `publicar.sh`, con la ruta de la línea
  `PUBLICAR_ARCHIVO` del plugin. Un PDF se abre en el navegador; cualquier otro archivo solo se descarga.
- La página sincroniza leyendo cada 3 s (no hay tiempo real).

## Qué NO hace todavía
- **Lectura del Excel desde SharePoint** (capacidad `mcp` de Microsoft 365): el adaptador responde `null`
  y la página cae a «elegir el Excel descargado», que ya existe.
- **Login corporativo**: hoy confía en la cabecera `X-Forwarded-User` del proxy (basicauth provisional).
  Lo definitivo es oauth2-proxy con Microsoft Entra ID.
- Rotación de claves y monitoreo. Los respaldos están en `deploy/deploy.sh`.

## Puesta en marcha (servidor con Docker y el proxy del kit)
1. Copiar esta carpeta a `~/apps/tablero/` y crear `.env` desde `.env.example` (clave larga y propia).
2. Agregar `proxy-caddy.snippet` al Caddyfile del proxy y recargarlo.
3. `docker compose up -d --build`
4. Desde su equipo: `./publicar.sh <programa> tablero programa-ia/tablero.html`
5. Abrir `http://<servidor>/tablero/p/<programa>/`

## Cambios pendientes en el plugin (no se tocaron)
- `skills/tablero/referencias/publicar.md`: sustituir el paso «publicar con Artifact» por `publicar.sh`
  y guardar la dirección en `tablero_url`. Lo mismo para el taller.
- `tablero.py`: el modo real hoy asume claude.ai (avisos «No se pudo conectar» y textos sobre el artifact).
- Los textos que dicen que lo marcado «vive en el artifact de claude.ai» (README, SKILL, acta de salida).
- Subir la versión del plugin y correr `tests/antes_de_subir.py`.

## Pruebas
    pip install -r requirements-dev.txt
    python -m pytest tests
