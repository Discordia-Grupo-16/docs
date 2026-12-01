# ADR-0020: Reportes de moderación en `community`, con la copia del mensaje por evento

- **Estado:** Aceptado
- **Fecha:** 2026-12-01
- **Decisores:** Persona 4, responsable de "Reportar mensaje o usuario" en la entrega final.
- **Servicios afectados:** `community` (guarda los reportes), `chat-and-real-time` (guarda la copia
  del mensaje y avisa a los moderadores), `api-gateway` (seis rutas nuevas), `web-app` (web y mobile).

## Contexto

"Reportar mensaje o usuario" deja que cualquier miembro de un servidor alerte a los moderadores sobre
un mensaje o un usuario. Los moderadores son quienes tienen `MODERATE_MEMBERS`, más `ADMINISTRATOR` y
el owner ([ADR-0011](0011-roles-y-permisos-en-community.md)). Ven los reportes pendientes agrupados
por lo reportado y los marcan como revisados. En un reporte de mensaje tienen que ver **el contenido
tal como estaba al reportarlo**, aunque después se edite o se borre: el reporte es evidencia.

Restricciones que aplican:

- El [ADR-0011](0011-roles-y-permisos-en-community.md) dejó la moderación (roles, permisos y baneos)
  en `community`, por dónde está el agregado. Un reporte no existe fuera de su servidor y es un dato
  de moderación, como un baneo.
- Los mensajes son de `chat`. El [ADR-0004](0004-comunicaciones-sincronicas.md) prohíbe las llamadas
  sincrónicas entre servicios: `community` no le puede pedir el mensaje a `chat`.
- El cliente no es una fuente confiable del contenido: si `community` guardara el texto que manda
  quien reporta, cualquiera podría inventar un mensaje y reportarlo.
- Los avisos por el WebSocket siguen la regla del payload del
  [ADR-0017](0017-eventos-de-ui-por-el-websocket.md): si el dato es de otro servicio, el aviso solo
  invalida.

## Opciones consideradas

### Opción A — Los reportes en `chat`

`chat` ya tiene el mensaje, la copia de los permisos y los sockets.

- A favor: un solo servicio; la copia del contenido se toma en la misma operación que crea el
  reporte.
- En contra: pone datos de moderación en el servicio de mensajería, que no es su dueño
  (`arquitectura/servicios.md`), y aparta a los reportes de la auditoría y del expediente, que viven
  en `community`. Los avisos serían de un dato de `chat`, así que por el ADR-0017 tendrían que llevar
  el dato, con un frame nuevo y un manejador propio en el cliente.

### Opción B — Los reportes en `community`, con una copia del mensaje firmada por `chat`

El cliente le pide a `chat` una copia del mensaje firmada con una clave que comparten los dos
servicios, y se la entrega a `community`, que verifica la firma.

- A favor: `community` valida en el momento que el mensaje existe.
- En contra: un patrón que el sistema no tiene, un secreto compartido entre dos servicios (en SSM y en
  Terraform, [ADR-0015](0015-gestion-de-configuracion.md)) y dos pedidos del cliente por cada reporte.

### Opción C — Los reportes en `community`, con la copia del mensaje guardada por `chat` al recibir el evento

`community` guarda el reporte con el id del mensaje y el del canal, y publica
`community.report.created`. `chat` lo consume y guarda la copia del mensaje en su base.

- A favor: usa el patrón de siempre, eventos y una proyección, sin secretos ni llamadas entre
  servicios. Cada dato queda en su dueño: el reporte en `community`, el contenido en `chat`.
- En contra: la copia se toma cuando `chat` procesa el evento, no en el instante del reporte, y
  `community` no puede validar al crear que el mensaje existe. La vista de los moderadores necesita dos
  pedidos: los grupos a `community` y las copias a `chat`.

## Decisión

Elegimos la **Opción C**.

El criterio fue el dueño de cada dato, el mismo que desempató el ADR-0011 y el ADR-0017: el reporte es
moderación y va a `community`; el contenido del mensaje es de `chat` y se queda en `chat`. La opción B
cumplía lo mismo, pero a costa de un mecanismo de seguridad nuevo; la C lo resuelve con el bus, como el
resto del sistema.

**Qué pasa con un mensaje que no corresponde.** Si el mensaje no existe, es de otro canal o lo escribió
quien reporta, `chat` guarda la copia marcada como **inválida**, sin autor ni contenido, y no avisa
nada. El reporte sigue pendiente como cualquier otro y los moderadores ven "Mensaje no encontrado".
Por la interfaz ninguno de esos casos es posible.

Se descartó, el 2026-12-01, que `chat` publicara el rechazo y que `community` descartara el reporte
solo: obligaba a `community` a consumir el bus por primera vez, con un estado y dos eventos más, para
casos que solo arma un cliente adulterado.

**Los avisos** siguen la regla del ADR-0017 sin excepción: los reportes son datos de `community`, así
que `chat` manda un `invalidate` con el recurso `reports`. Lo nuevo es a quién: a los moderadores del
servidor, uno por uno con `SendToUser`, y no a todo el servidor, para que los demás miembros no se
enteren ni de que hubo actividad.

## Consecuencias

**Positivas**

- `community` chequea los permisos y la membresía sin demora, como en el resto de la moderación.
- No hay llamadas entre servicios ni secretos nuevos. `community` sigue sin consumir el bus.
- Con `chat` caído, igual se puede reportar: el evento espera en la cola durable y la copia se guarda
  cuando `chat` vuelve.
- Si el mensaje ya estaba borrado al reportarlo, el reporte se acepta y la copia lleva el contenido
  que `chat` conserva por el borrado lógico (`eventos.md`, nota 10).

**Negativas / costo que aceptamos**

- **La copia no es del instante exacto del reporte.** Es la del momento en que `chat` procesa el
  evento, en general menos de un segundo después. Si el autor edita el mensaje en ese lapso, queda la
  versión editada.
- **`community` no valida al crear que el mensaje existe.** Un reporte sobre un mensaje inexistente,
  de otro canal o propio se acepta y llega a los moderadores como "Mensaje no encontrado".
- **Dos pedidos para la vista de los moderadores,** y un rato en que la copia puede no haber llegado:
  el cliente la vuelve a pedir y, mientras tanto, la tarjeta dice que el contenido no está disponible.
- La nota 10 de `eventos.md` suma una excepción: el contenido de un mensaje borrado sale por la copia
  de un reporte, solo para los moderadores.

**Qué queda pendiente por esta decisión**

- La auditoría de moderación y el expediente de investigación, si se hacen, leen los reportes de
  `community`.
- Si `community` alguna vez consume el bus por otro motivo, se puede revisar el descarte automático.

## Referencias

- [ADR-0004](0004-comunicaciones-sincronicas.md) — ningún servicio llama a otro
- [ADR-0009](0009-gateway-proxy-sincronico-para-requests-del-cliente.md) — las seis rutas nuevas
- [ADR-0011](0011-roles-y-permisos-en-community.md) — la moderación vive en `community`;
  `MODERATE_MEMBERS`
- [ADR-0017](0017-eventos-de-ui-por-el-websocket.md) — el aviso `reports`
- [`arquitectura/eventos.md`](../arquitectura/eventos.md) — `community.report.created`,
  `community.report.reviewed`, la cola `chat.report-snapshots` y las notas 10 y 18
- Contratos: `community.yaml`, `chat.yaml` y `api-gateway.yaml`
