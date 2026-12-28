# Runbook de tablero-servidor

Todo se hace en el servidor, por VPN, con el usuario de despliegue (sin `sudo`). Carpeta: `~/apps/tablero`.

## Instalación inicial (una vez)
1. `mkdir -p ~/apps/tablero && cd ~/apps/tablero`, y copiar `compose.yaml` y `deploy.sh` (`chmod +x deploy.sh`).
2. Crear `.env` con una clave de base de datos aleatoria (permisos 600), sin pegarla en ningún chat ni repositorio:

       PW=$(openssl rand -hex 24)
       printf "DB_USER=tablero\nDB_PASSWORD=%s\nDB_NAME=tablero\nDATABASE_URL=postgresql+psycopg://tablero:%s@db:5432/tablero\n" "$PW" "$PW" > .env
       chmod 600 .env

   Agregar también el perfil de cada cuenta. La cuenta es el usuario del proxy (hoy, el de basicauth); perfiles en `LEEME.md`:

       TABLERO_ROLES=ana=administrador+consultor,luis=gerencia

   Sin `TABLERO_ROLES`, el servidor no arranca. Un cambio en `.env` se aplica recreando el contenedor:

       TABLERO_IMAGEN=$(cat actual.digest) docker compose -f compose.yaml up -d tablero

3. Entrar a GHCR con la cuenta de máquina (PAT *classic* solo con `read:packages`; el token se escribe en el prompt):

       docker login ghcr.io -u CUENTA_DE_MAQUINA --password-stdin

4. Primer despliegue: tomar el digest del resumen del workflow «release-tablero» y correr
   `./deploy.sh desplegar sha256:...`
5. Programar el respaldo nocturno (`crontab -e`):

       0 2 * * * cd $HOME/apps/tablero && ./deploy.sh respaldar >> respaldos/cron.log 2>&1

   Si `crontab` no está permitido para el usuario, pedirlo a infraestructura.

## Desplegar una versión nueva
1. En GitHub: la CI de `main` en verde → crear el tag `tablero-vX.Y.Z` en `main`.
2. Esperar el workflow «release-tablero» y copiar el comando del resumen.
3. En el servidor: `./deploy.sh desplegar sha256:...`
   El script respalda la base, descarga la imagen, la levanta y espera a que esté sana. Si no lo está, vuelve solo a la anterior.
4. Verificar: `./deploy.sh estado` y abrir la página.

### Al pasar de la 0.1 a la versión con clientes y permisos
Antes de `desplegar`, en el servidor:
1. Copiar de nuevo `compose.yaml` (trae `PREFIJO`) y `deploy.sh` (corrige la restauración).
2. Agregar `TABLERO_ROLES` a `.env`, con el usuario que hoy entra al tablero como `administrador+consultor`.

Si falta algo, el servidor nuevo no arranca y `deploy.sh` vuelve solo a la versión anterior. La base se actualiza al arrancar y
quien era dueño de un programa queda como su consultor. El panel está en `http://<servidor>/tablero/`, con la barra final.

## Revertir
`./deploy.sh rollback` vuelve a la imagen anterior. **No toca la base de datos.**
En la 0.1 no hay perfiles: solo entra el consultor más antiguo de cada cliente, y con acceso a todo.
Si la versión nueva cambió el esquema de forma incompatible, además hay que restaurar (abajo). Regla: cada versión solo debe
añadir columnas o tablas, nunca quitarlas, hasta una versión posterior.

## Restaurar un respaldo
1. `ls -lt respaldos/` y elegir un `db-....dump`.
2. `./deploy.sh restaurar respaldos/db-....dump` (pide escribir SI; antes hace un respaldo del estado actual).
3. **Ensayarlo cada trimestre** en un servidor o proyecto de prueba. Un respaldo que nunca se restauró no es un respaldo.

## Qué mirar
- `./deploy.sh estado` — versión actual, anterior y último respaldo.
- `docker compose -f compose.yaml logs --tail 80 tablero` — errores de la app.
- `df -h ~` — espacio (los respaldos rotan, pero los adjuntos crecen).
- Mensualmente: actualizar la imagen base (nuevo tag), revisar Dependabot, rotar el PAT de GHCR.

## Respaldos fuera del servidor
Un respaldo que vive en el mismo disco no sobrevive a la pérdida del servidor. Pedir a infraestructura una copia periódica de
`~/apps/tablero/respaldos/` a otro equipo, cifrada. Estos archivos contienen datos de clientes: tratarlos con la misma regla
de custodia que la base (ver CUSTODIA.md).

## Si todo falla
1. `docker compose -f compose.yaml ps` y `logs`.
2. `./deploy.sh rollback`.
3. Si es la base: `./deploy.sh restaurar` con el último respaldo bueno.
4. Avisar a infraestructura y a la dirección: puede haber datos de clientes involucrados.
