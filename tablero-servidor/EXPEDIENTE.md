# Expediente por cliente en el servidor: diseño

**Estado: etapas 1 y 2 construidas y probadas en local, sin desplegar; las demás, pendientes.** Se construye y se prueba solo con «Empresa Demo». Para usarlo con un cliente real
hay que cumplir antes las condiciones de la última sección.

El servidor guarda el avance y el registro de cada cliente. El plugin sigue generando los documentos en el equipo del
consultor. Los datos personales se guardan solo mientras hacen falta y luego se borran.

## 1. Qué se guarda y hasta cuándo

Cada documento, colección y archivo tiene una clase. Lo que no esté en la tabla se trata como **restringido**.

| Clase | Qué incluye | Vence |
|---|---|---|
| **Avance** | `estado/*`, `programa/cargos`, `formulario/areas`, `programa/semilla`, constancias | Con el expediente |
| **Confidencial** | `solicitudes/*`, `taller/decisiones`, registros de `pruebas/*`, reglas, presentación y guion en PDF | 15 días después del cierre |
| **Restringido** | `programa/ficha`, `contactos/*`, `programa/respuesta`, `programa/formulario`, contrato y archivos de prueba | Ver abajo |
| **No entra** | Excel de Forms, `.eml`, `privado/*` (`equipo.json`, `nombres-huellas.json`, borradores de correo) | El servidor lo rechaza |

`formulario/areas` no lleva nombres, pero un área de una o dos personas las delata: fuera del equipo del cliente se
muestra solo el total.

Vencimientos de lo restringido:

| Dato | Se borra cuando |
|---|---|
| Cédula (`ficha.repCedula`) | Se registra el contrato firmado (`contrato-4`) |
| Participantes y nombres de respuestas | Se aprueba «Lo que contó su equipo» |
| Archivo de asistencia | Se registra: quedan la huella y el número de asistentes; el archivo va al espacio del cliente |
| Contactos, resto de la ficha y otras pruebas | 15 días después del cierre |
| Contrato firmado | Se conserva, como permite el Anexo 2; el plazo lo define el abogado |

Son 15 días, y no 30, porque el Anexo 2 exige terminar el borrado dentro de los 30 días siguientes al fin del contrato, y los
respaldos conservan el dato 14 días más. El cierre se registra el día en que termina el contrato.

## 2. Quién entra y qué ve

La cuenta de Microsoft de Agneex dice **quién es** la persona. La base del servidor dice **en qué clientes** trabaja.

| Rol | Avance | Confidencial | Restringido | Crear clientes y asignar equipo |
|---|---|---|---|---|
| **Consultor** (solo sus clientes) | Lee y escribe | Lee y escribe | Lee y escribe | No |
| **Gerencia** | Lee todos | Lee todos | Solo el contrato | Sí |
| **Administrador** | Lee todos | No | No | Sí |
| **Lectura** (solo clientes asignados) | Lee | No | No | No |

- Mientras llega Entra (etapa 3), el perfil de cada cuenta está en `TABLERO_ROLES`, en el `.env` del servidor.
- Los roles se definirán en Entra como *app roles* y se asignan persona por persona. Asignar grupos exige licencia P1.
- Sin rol asignado no se entra, aunque la cuenta sea de Agneex.
- Los permisos se comprueban en el servidor, en una sola función, con una tabla «rol × clase × acción». Cambiar un perfil
  es cambiar esa tabla.
- Quien administra la máquina puede leer la base y el volumen. Por eso lo restringido se cifra en la aplicación.
  La clave está en el mismo servidor: protege los respaldos y las copias, no frente a quien controle la máquina.

## 3. Modelo de datos

| Tabla | Contenido |
|---|---|
| `programas` (existe) | Se agrega `nombre`; en la etapa 4, `estado` (abierto, cerrado, borrado) y `cerrado` |
| `miembros` | Programa, persona, rol en el programa, quién lo asignó, fecha. Reemplaza al dueño único |
| `documentos` (existe) | Etapa 4: `vence`, y `datos` cifrado si es restringido. La clase se deduce de la ruta |
| `archivos` (existe) | Etapa 4: `vence`, `sha256` |
| `publicados` | Ruta publicada de cada PDF y su archivo |
| `bitacora` | Fecha, persona, acción, programa y ruta. Nunca el contenido. La aplicación solo agrega filas |
| `borrados` | Qué se borró, cuándo y por qué regla, sin el dato |
| `llaves` | Huella de la llave temporal de los scripts, persona, programa, vencimiento |

Los cambios de tablas se hacen con migraciones (Alembic): `create_all` crea tablas, pero no agrega columnas.

## 4. Recorrido de un cliente

1. **Crear.** Gerencia o administración escribe nombre y código y asigna un consultor. Publicar una página deja de crear
   programas.
2. **Trabajar.** El consultor abre el tablero y marca, como hoy. Sube desde su equipo la página, los PDF y las constancias.
3. **Reducir.** Una tarea diaria aplica los vencimientos y deja constancia en `borrados`.
4. **Cerrar.** El expediente queda de solo lectura y empiezan los 15 días. Antes de borrar se descarga un paquete para el
   cliente.
5. **Borrar.** Quedan el contrato, las constancias y el acta de borrado. El borrado termina cuando vence el último respaldo
   que tenía el dato; entonces se le confirma por escrito al cliente, como pide el anexo.

Para los scripts (`publicar.sh`, `jornada.py`), que no pueden usar la ventana de Microsoft, el panel entrega una llave de
12 horas para un solo cliente. No sirve para leer lo restringido.

## 5. Qué hay que resolver primero

Lo encontrado al contrastar el diseño con el servidor y con el plugin 0.21.1. Las tres primeras filas quedaron resueltas en las
etapas 1 y 2.

| Hallazgo | Consecuencia | Solución |
|---|---|---|
| La página abre las pruebas en `/_blob/<id>`, y el servidor no tiene esa ruta | **Hoy se sube una prueba, pero su enlace no la abre** (404) | El servidor la sirve y adapta el enlace |
| Los PDF que claude.ai publica junto a la página (`documentos/…`, `guiones/…`) no tienen dónde subirse | «Abrir el PDF» falla | Subida de PDF con su ruta publicada |
| `leer_col` usa `LIKE` y acepta `_`, que es un comodín: `contacto_` devuelve `contactos` | Con roles, permitiría leer una colección vedada | Comparar el prefijo exacto y revisar la clase de cada fila devuelta |
| La página arma la huella de la ficha con la cédula | Al borrarla, avisa «La ficha cambió después de enviar el contrato» | Cambio en el plugin. Mientras tanto, el aviso es falso y no genera un contrato nuevo |
| Esa huella (`ficha_sha256`) va al repositorio git del cliente | Quien conozca los demás datos puede **deducir la cédula** probando números | Cambio en el plugin: sacar la cédula de la huella |
| Si se borran los participantes, la página los reconstruye desde `programa/respuesta.participantes` | El borrado no sirve si queda esa copia | Borrar los dos a la vez y dejar `editada: true` |
| Al guardar el formulario, la página reescribe `formulario/areas` | Después del borrado, los totales quedarían en cero | Dejar ambos documentos de solo lectura tras el borrado |
| Todas las páginas comparten dirección con la API | Una página de un cliente podría pedir datos de otro con la sesión de quien la abre | Panel en otro nombre de dominio, y CSP que limite cada página a la API de su programa. **La CSP ya está; sin el otro dominio, una página maliciosa aún podría saltársela abriendo otra ventana.** Solo los consultores suben páginas |
| `deploy.sh` guarda los últimos 14 respaldos, sin cifrar y sin importar su antigüedad | Un dato borrado puede seguir allí meses | Cifrarlos, borrarlos a los 14 días y repetir los borrados después de restaurar |

## 6. Etapas

Cada una termina en un PR con sus pruebas.

1. ✔ **Completar lo que falla hoy.** Abrir pruebas y PDF, corregir `leer_col`. No depende de ninguna decisión.
2. ✔ **Clientes, equipo y permisos.** Migraciones, `miembros`, tabla de permisos, bitácora y panel «Nuevo cliente».
   Se prueba con usuarios ficticios.
3. **Entrada con Microsoft.** HTTPS, oauth2-proxy con Entra, roles y llaves para los scripts.
4. **Reducción de datos.** Clases, cifrado, vencimientos, cierre, y respaldos cifrados con caducidad.
5. **Conexión del plugin.** `publicar.sh` sube también PDF y constancias; `jornada.py` usa la llave.

Generar los documentos en el servidor queda fuera: llevaría allí el Excel y las respuestas con nombre.

## 7. Condiciones para el primer cliente real

- [ ] El abogado revisó el Anexo 2. En especial, si este servidor cuenta como «archivos de este contrato» (cláusula 3.3),
      los plazos de borrado y el aviso a los empleados que responden el formulario.
- [ ] La dirección aprobó la custodia (`CUSTODIA.md`).
- [ ] Etapas 1 a 5 desplegadas; sin HTTP ni clave compartida.
- [ ] Restauración probada, incluida la repetición de los borrados.
- [ ] Definido quién administra el servidor y quién responde ante un incidente (el anexo da 48 horas para avisar).

## 8. Lo que tiene que dar infraestructura

- Un nombre de dominio para el tablero y otro para el panel, con certificado válido dentro de la VPN.
- El registro de la aplicación en Entra, con los cuatro roles y las direcciones de retorno.
- Un destino cifrado para los respaldos fuera del servidor.
