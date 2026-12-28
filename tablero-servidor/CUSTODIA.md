# Custodia de datos: decisión previa al despliegue

**Situación actual.** El plugin se apoya en «cero custodia»: Agneex no guarda datos del cliente; lo vivo
queda en espacios del cliente o en la cuenta del consultor. El tablero guarda nombres, correos y cédula
del representante (ficha), contactos, pruebas adjuntas y decisiones del taller.

**Con este servidor, esos datos pasarían a una máquina de la empresa.** Eso cambia la posición de Agneex
frente al cliente y frente a la Ley 1581 de 2012: pasa a ser encargado (o responsable) del tratamiento
de esos datos, con las obligaciones que eso trae.

## Hay que decidir (dirección + jurídico + infraestructura)
1. ¿Se acepta ser custodio de estos datos? Si no, el servidor solo puede guardar estado sin datos
   personales y la ficha con nombres y cédulas debe quedar fuera.
2. Contrato: el Anexo 2 ya prevé que Agneex trate datos personales como encargado durante el programa, pero dice
   «Revisión del abogado pendiente». Falta confirmar que este servidor cabe en su cláusula 3.3 (no guardar copias fuera
   de los archivos del contrato). «Cero custodia» es lo que promete el acta de salida al terminar.
3. Autorización del titular y política de tratamiento: qué se guarda, para qué, por cuánto tiempo.
4. Registro de la base de datos (RNBD) si aplica a Agneex.

## Controles mínimos si se aprueba
- Acceso solo por VPN y con identidad corporativa (Entra ID), un dueño por programa.
- Cifrado del disco o del volumen; clave de la base fuera del repositorio.
- Respaldos cifrados con retención definida y prueba de restauración.
- Borrado verificable de los datos del programa al cerrarlo (acta de salida).
- Registro de accesos y de cambios; lista de quién administra el servidor.
- Prohibido usar el servidor para clientes reales hasta cerrar los puntos 1 a 3.

Mientras tanto, usar solo el tablero de demostración («Empresa Demo»).

La propuesta para guardar menos datos y borrarlos a tiempo está en `EXPEDIENTE.md`.
