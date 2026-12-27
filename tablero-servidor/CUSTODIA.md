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
2. Contrato, anexos y acta de salida: hoy dicen «cero custodia». Habría que reescribirlos.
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
