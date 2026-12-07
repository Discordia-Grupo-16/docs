# Catálogo de eventos del bus

Todo lo que viaja por el bus se declara acá. **Un evento que no está en esta tabla no existe**: si un servicio publica algo que nadie documentó, el consumidor se entera cuando se rompe.

> Estado: envelope, naming, versionado, reglas de idempotencia/orden/reintentos y topología de colas ya definidos (SCRUM-122 a SCRUM-125, INF-02). Catálogo del camino crítico del CP1 completo; los payloads que figuran como *a definir* o como propuesta de un consumidor los cierra el dueño del servicio que publica, en la historia que implementa el evento. Cada épica nueva suma sus eventos a la tabla en el mismo PR que los implementa.

**Por el bus viajan sólo eventos.** Un evento describe algo que ya ocurrió y nadie lo puede rechazar (`chat.message.sent`). **No hay comandos en el bus:** desde el [ADR-0009](../adr/0009-gateway-proxy-sincronico-para-requests-del-cliente.md) el gateway resuelve cada request del cliente como proxy sincrónico al servicio, y el evento lo publica el servicio recién después de confirmar la escritura. Nunca viaja por el broker una orden que todavía puede fallar, así que no hace falta un envelope de comandos ni un mecanismo de respuesta: el de abajo es el único envelope que existe.

## Convención de nombres

```
<servicio>.<agregado>.<evento-en-pasado>
```

Ejemplos: `identity.user.registered`, `community.server.created`, `mod.member.banned`, `chat.message.sent`.

Reglas:

- El verbo va **en pasado**: el evento describe algo que ya ocurrió, no una orden.
- **Tres segmentos, minúsculas, y las palabras se separan con guión medio.** No es solo
  estilo: la librería compartida `pubsub` valida el nombre con un regex, y un segmento
  con guión bajo no es un patrón de binding válido. Un evento así se publica igual —
  RabbitMQ acepta cualquier routing key— pero **ningún consumidor en Go puede bindear a
  él**, así que sale al bus y no le llega a nadie.
- El servicio que publica es el dueño del nombre. Nadie publica en el namespace de otro.
- **El payload lo define el dueño del servicio que publica**, en la historia que implementa el evento, y en ese mismo PR lo deja escrito en la tabla de abajo. Un consumidor puede proponer los campos que necesita, pero la propuesta no es el contrato hasta que el dueño la confirma acá. Un payload que quedó en "a definir" es deuda del dueño de ese servicio, no de quien lo consume.
- Un evento nuevo se agrega; **un evento existente no cambia de forma**. Si el payload tiene que cambiar de manera incompatible, se publica `v2` en paralelo y se deprecia el anterior.

## Envelope común

Todos los eventos comparten la misma estructura externa; lo específico va en `data`.

```json
{
  "eventId": "uuid",
  "eventType": "identity.user.registered",
  "eventVersion": 1,
  "occurredAt": "2026-09-08T14:32:00Z",
  "correlationId": "uuid",
  "causationId": "uuid",
  "producer": "identity",
  "data": { }
}
```

- `eventId`: identifica esta instancia del evento. Es la clave para deduplicar en el consumidor (ver "Idempotencia" más abajo).
- `correlationId` viaja desde el gateway y se propaga a todos los eventos derivados: es lo único que permite seguir un flujo completo entre 8 servicios cuando algo falla.
- `causationId`: el `eventId` del evento que causó directamente este evento. Si el evento nace de una request del cliente no hay evento causante, así que va vacío y el flujo se sigue por `correlationId`. Distinto de `correlationId`, que identifica el flujo completo; `causationId` reconstruye la cadena causal paso a paso dentro de ese flujo.
- `eventVersion` permite convivir dos versiones durante una migración.
- `occurredAt` en UTC ISO-8601 con `Z`, igual que el resto de las fechas del sistema ([convenciones](../procesos/convenciones.md)).

## Idempotencia, orden y reintentos

El bus da entrega **at-least-once**: todo consumidor puede recibir el mismo evento más de una vez y tiene que tolerarlo. Estas reglas son de cumplimiento obligatorio, no una recomendación:

### Idempotencia

- Todo handler de evento es idempotente: procesar el mismo `eventId` dos veces produce el mismo resultado que procesarlo una vez.
- Para escrituras directas (inserts), usar el `eventId` o una clave de negocio como restricción única en la base y tratar el conflicto de duplicado como éxito, no como error.
- Para **proyecciones locales** (un servicio que mantiene una copia derivada del estado de otro, alimentada por eventos), la clave `{eventId}` no alcanza porque además hay que resolver el desorden: cada entidad de la proyección guarda un `lastEventAt`, y un evento entrante se aplica **solo si su `occurredAt` es más nuevo que el `lastEventAt` guardado**. Sin esto, un evento duplicado o reordenado puede pisar un estado más reciente con uno viejo.

### Orden

- El bus **no garantiza orden global** entre eventos de agregados distintos, y con cola compartida (varias instancias compitiendo por la misma cola; la topología se detalla en la próxima sección) tampoco lo garantiza entre eventos del mismo agregado.
- Ningún consumidor asume que los eventos le llegan en el orden en que ocurrieron. El mecanismo para tolerar desorden es el mismo `lastEventAt` de la regla de idempotencia: es la única fuente de verdad sobre "qué es más nuevo", no el orden de llegada.
- Si una historia necesita orden estricto para algo puntual (por ejemplo, los mensajes de un mismo emisor), ese orden se consigue por diseño del lado del productor/consumidor —una sola conexión, una sola goroutine—, no pidiéndoselo al bus.

### Reintentos y dead-letter

- Ack manual **después** de procesar el evento con éxito, nunca al recibirlo. Si el proceso se cae a mitad de camino, el evento no se pierde: vuelve a la cola.
- `prefetch` acotado por consumidor, para no acumular en memoria más de lo que se puede procesar.
- Reintento con backoff exponencial dentro del proceso ante un error transitorio, antes de dar el evento por fallido.
- Agotados los reintentos, el evento va a una dead-letter queue (`x-dead-letter-exchange`) en vez de perderse o bloquear la cola principal. Un evento en la DLQ requiere intervención manual; no hay reproceso automático.
- **Límite conocido de RabbitMQ:** no retiene historial una vez consumido. Si una proyección local se corrompe o se pierde, no se puede reconstruir releyendo el bus — hace falta un endpoint de re-sincronización en el servicio productor (fuera de alcance de CP1) o recrearla desde un seed.

## Topología de colas (RabbitMQ)

Un único exchange **topic**, durable: `discordia.events`. La routing key es el `eventType` completo (`community.member.joined`). Cada consumidor elige su patrón de binding (`community.#`, `chat.message.*`, `#` para fan-out total como hace `metrics`).

Sobre ese exchange hay dos formas de declarar una cola, y **no son intercambiables**:

| Semántica | Cómo se declara | Para qué |
|---|---|---|
| **Cola compartida por servicio** | Durable, nombre fijo (`chat.community-projection`) | Las N instancias del servicio compiten por la cola: cada evento lo procesa **una sola**. Default para todo lo que termina escribiendo en una base |
| **Cola por instancia** | `exclusive` + `auto-delete`, nombre generado por el broker al conectar | Cada instancia recibe **todos** los eventos, no compite con las demás. Único modo que hace funcionar el fan-out multiinstancia |

`chat` necesita las dos, para cosas distintas:

- **Cola compartida** (`chat.community-projection`) para consumir los eventos de `community` que alimentan su proyección de autorización: el Mongo de `chat` es uno solo, no tiene sentido que tres instancias apliquen el mismo `member.joined` tres veces. Desde SCRUM-71 también se bindea a `community.member.muted` y `community.member.unmuted`.
- **Cola por instancia** para `chat.message.sent`: cada instancia tiene un conjunto distinto de clientes WebSocket conectados, así que cada una necesita enterarse de **todos** los mensajes para reenviárselos a los suyos.
- **Cola por instancia** para `chat.message.reactions-updated` (SCRUM-49), por el mismo motivo: la instancia que atiende el `PUT` o el `DELETE` de una reacción no tiene a todos los miembros del canal conectados.
- **Cola por instancia** para `chat.voice.participants-changed` (SCRUM-54): el webhook de LiveKit llega a una sola instancia, pero los clientes que miran la lista de participantes están conectados a cualquiera, así que cada instancia tiene que enterarse de **todos** los cambios para reenviárselos a los suyos. Es el mismo problema y la misma solución que `chat.message.sent`.
- **Cola por instancia** para `identity.user.suspended`: los sockets del usuario suspendido pueden estar en cualquier instancia, así que todas tienen que enterarse para cerrar los suyos.
- **Cola compartida** `chat.voice-access` para cortar las llamadas de voz de quien pierde el acceso (SCRUM-51): se bindea a `community.member.left`, `community.channel.deleted`, `community.server.deleted`, `community.server.suspended`, `community.member.permissions-changed`, `community.member.muted` (SCRUM-71), `community.member.unmuted` (SCRUM-71) e `identity.user.suspended`. Es compartida porque sacar a alguien de una sala de LiveKit es una sola llamada al proveedor, que tiene que hacer una sola instancia. Los eventos por usuario cortan sesiones registradas **antes** del `occurredAt`; el borrado de canal o servidor elimina la sala completa y sus sesiones, y la suspensión de un servidor corta sus llamadas en curso. Para `community.member.muted` y `community.member.unmuted` la cola de voz **no corta la sesión**: aplica el evento a la proyección (es idempotente) y vuelve a evaluar el permiso de publicar leyendo la proyección, sin mirar cuál de los dos eventos llegó. Son dos colas que reciben el mismo evento sin orden entre ellas, así que aplicar el delta directamente podría leer el estado viejo, o dejar mudo a alguien que ya se liberó; ver nota ¹⁴.
- **Cola compartida** `chat.report-snapshots` para guardar la copia del mensaje reportado (Reportar mensaje o usuario, [ADR-0021](../adr/0021-reportes-de-moderacion-en-community.md)): se bindea a `community.report.created`. Es compartida porque escribe en el Mongo de `chat`, que es uno solo: la copia se guarda una vez. Ver nota ²².
- **Cola por instancia** para `chat.membership.changed`, el relevo interno de membresías: la instancia que aplica un `member.joined` o `.left` a la proyección no sabe cuál tiene al usuario conectado, así que avisa a todas y cada una actualiza las suscripciones de sus propias conexiones.
- **Cola por instancia** para `chat.read-state.updated` (SCRUM-76): la instancia que atiende el `PUT` de lectura no sabe en cuál está conectada la otra sesión del mismo usuario, así que avisa a todas y cada una empuja el frame a las conexiones de ese `userId` que tiene.
- **Cola por instancia** para `chat.notification-settings.updated` (SCRUM-78), por el mismo motivo que `chat.read-state.updated`. Las menciones (SCRUM-47) no suman una cola: el frame `mention` sale del mismo consumidor por instancia de `chat.message.sent`.
- **Cola por instancia** para `identity.incident.created` y `identity.incident.resolved` (SCRUM-92): cada instancia avisa a todos sus clientes WebSocket conectados para que vuelvan a pedir la lista de incidentes.
- **Cola por instancia** para `chat.presence.changed` (SCRUM-27): el cambio de estado lo detecta la instancia que tiene el socket del usuario (o la que gana el barrido de desconectados), pero los miembros que comparten un servidor con él están conectados a cualquiera, así que cada instancia tiene que enterarse de **todos** los cambios para reenviárselos a los suyos.

**Riesgo a tener presente:** si `chat.message.sent` se declara por error como cola compartida, el mensaje le llega a una sola instancia — es decir, a una fracción de los usuarios conectados. No tira error, solo un cliente que nunca recibe nada, y es muy difícil de diagnosticar sin saber que la topología estaba mal desde el arranque. Por eso queda escrito acá y no solo en la cabeza de quien lo implementa.

Las reglas de ack, prefetch, backoff y dead-letter (sección anterior) aplican igual a las dos semánticas.

## Eventos

| Evento | Publica | Consumen | Payload (`data`) | ADR / historia                                                 |
|---|---|---|---|----------------------------------------------------------------|
| `identity.user.registered` | `identity` | `metrics` (fan-out) | *A definir por `identity`* | Historia de registro — dueño `identity`                        |
| `community.server.created` | `community` | `chat` (avisos de UI, cola por instancia) ⁷, `metrics` (fan-out) | `{ serverId, name, ownerId }` ⁷ | Historia de creación de servidor — dueño `community`; ADR-0017 |
| `community.server.updated` | `community` | `chat` (avisos de UI, cola por instancia) ⁷, `metrics` (fan-out) | `{ serverId, name }` | SCRUM-32; ADR-0017                                             |
| `community.server.deleted` | `community` | `chat` (proyección; avisos de UI, cola por instancia ⁷), `chat` (corte de voz, cola compartida `chat.voice-access`), `metrics` (fan-out) | `{ serverId }` ¹² | SCRUM-84 (productor) y SCRUM-175 (consumidor); ADR-0017        |
| `community.server.suspended` | `community` | `chat` (proyección: bloquea envíos y voz; avisos de UI, cola por instancia ⁷), `chat` (corte de voz, cola compartida `chat.voice-access`), `metrics` (fan-out) | `{ serverId }` ¹³ | SCRUM-86; ADR-0017                                             |
| `community.server.reactivated` | `community` | `chat` (proyección: vuelve a habilitar envíos y voz; avisos de UI, cola por instancia ⁷), `metrics` (fan-out) | `{ serverId }` ¹³ | SCRUM-86; ADR-0017                                             |
| `community.channel.created` | `community` | `chat` (proyección de autorización; avisos de UI, cola por instancia ⁷), `metrics` (fan-out) | `{ channelId, serverId, name, type }` ¹ | SCRUM-137; ADR-0017                                            |
| `community.channel.updated` | `community` | `chat` (avisos de UI, cola por instancia ⁷), `metrics` (fan-out) | `{ channelId, serverId, name, type }` ¹ ⁷ | SCRUM-137; ADR-0017                                            |
| `community.channel.deleted` | `community` | `chat` (proyección de autorización; avisos de UI, cola por instancia ⁷), `chat` (corte de voz, cola compartida `chat.voice-access`), `metrics` (fan-out) | `{ channelId, serverId }` ¹ ⁷ | SCRUM-137; ADR-0017                                            |
| `community.member.joined` | `community` | `chat` (proyección de autorización; avisos de UI, cola por instancia ⁷), `metrics` (fan-out) | `{ serverId, userId }` ¹ | SCRUM-137; ADR-0017                                            |
| `community.member.left` | `community` | `chat` (proyección de autorización; avisos de UI, cola por instancia ⁷), `chat` (corte de voz, cola compartida `chat.voice-access`), `metrics` (fan-out) | `{ serverId, userId, reason }` ¹ ³ | SCRUM-137, SCRUM-68, SCRUM-69; ADR-0017                        |
| `community.member.muted` | `community` | `chat` (proyección: rechaza enviar y editar; avisos de UI, cola por instancia ⁷), `chat` (permiso de publicar en la voz, cola compartida `chat.voice-access`), `metrics` (fan-out) | `{ serverId, userId, mutedUntil }` ¹⁴ | SCRUM-71; ADR-0017                                             |
| `community.member.unmuted` | `community` | `chat` (proyección: vuelve a permitir enviar y editar; avisos de UI, cola por instancia ⁷), `chat` (permiso de publicar en la voz, cola compartida `chat.voice-access`), `metrics` (fan-out) | `{ serverId, userId }` ¹⁴ | SCRUM-71; ADR-0017                                             |
| `community.member.permissions-changed` | `community` | `chat` (proyección de autorización; avisos de UI, cola por instancia ⁷), `chat` (corte de voz, cola compartida `chat.voice-access`), `metrics` (fan-out) | `{ serverId, members: [{ userId, permissions, roleIds }] }` ⁴ | SCRUM-61, SCRUM-35, SCRUM-64, SCRUM-47; ADR-0017               |
| `community.server.ownership-transferred` | `community` | `chat` (avisos de UI, cola por instancia ⁷), `metrics` (fan-out) | `{ serverId, previousOwnerId, newOwnerId }` ⁸ | SCRUM-35; ADR-0017                                             |
| `community.server.ownership-transfer-changed` | `community` | `chat` (avisos de UI, cola por instancia ⁷) | `{ serverId, fromUserId, toUserId }` ⁸ | SCRUM-35; ADR-0017                                             |
| `community.role.deleted` | `community` | `chat` (avisos de UI, cola por instancia ⁷), `metrics` (fan-out) | `{ serverId, roleId }` ¹¹ | SCRUM-64; ADR-0017                                             |
| `community.report.created` | `community` | `chat` (copia del mensaje, cola compartida `chat.report-snapshots`), `chat` (avisos de UI, cola por instancia ⁷), `metrics` (fan-out) | `{ reportId, serverId, reporterId, targetType, targetId, channelId }` ²² | Reportar mensaje o usuario; ADR-0017, ADR-0021 |
| `community.report.reviewed` | `community` | `chat` (avisos de UI, cola por instancia ⁷), `metrics` (fan-out) | `{ serverId, targetType, targetId, reviewedCount }` ²² | Reportar mensaje o usuario; ADR-0017, ADR-0021 |
| `community.audit-entry.recorded` | `community` | `chat` (avisos de UI, cola por instancia ⁷), `metrics` (fan-out) | `{ serverId, entryId, action }` ²³ | Ver registro de auditoría de moderación; ADR-0017 |
| `community.server.roles-reordered` | `community` | `chat` (avisos de UI, cola por instancia ⁷), `metrics` (fan-out) | `{ serverId }` ¹⁸ | SCRUM-65; ADR-0017                                             |
| `community.banned-word.created` | `community` | `metrics` (fan-out) | `{ serverId, wordId, word }` ¹⁹ | SCRUM-74 Filtro de palabras prohibidas                         |
| `community.banned-word.deleted` | `community` | `metrics` (fan-out) | `{ serverId, wordId, word }` ¹⁹ | SCRUM-74 Filtro de palabras prohibidas                         |
| `chat.message.sent` | `chat` | `chat` (fan-out multiinstancia, cola por instancia), `metrics` (fan-out) | `{ messageId, channelId, serverId, authorId, content, createdAt, clientMessageId, attachments?, mentions: { userIds, roleIds, everyone }, mentionedUserIds }` ¹⁶ | SCRUM-41, SCRUM-47, SCRUM-48                                   |
| `chat.message.updated` | `chat` | `chat` (fan-out multiinstancia, cola por instancia), `metrics` (fan-out) | `{ messageId, channelId, serverId, authorId, content, editedAt, mentions: { userIds, roleIds, everyone } }` ¹⁰ ¹⁶ | SCRUM-44, SCRUM-47                                             |
| `chat.message.deleted` | `chat` | `chat` (fan-out multiinstancia, cola por instancia), `metrics` (fan-out) | `{ messageId, channelId, serverId, deletedAt }` ¹⁰ | SCRUM-45                                                       |
| `chat.message.reactions-updated` | `chat` | `chat` (fan-out multiinstancia, cola por instancia) | `{ messageId, channelId, serverId, reactions: [{ emoji, userIds }], reactionsVersion }` ¹⁵ | SCRUM-49                                                       |
| `chat.membership.changed` | `chat` | `chat` (relevo entre instancias, cola por instancia) | `{ serverId, userId }` ² | SCRUM-146                                                      |
| `chat.voice.participants-changed` | `chat` | `chat` (fan-out a sockets, cola por instancia), `metrics` (fan-out) | `{ serverId, channelId, participants: [{ userId, joinedAt }], syncedAt }` | SCRUM-54; ADR-0017                                             |
| `chat.read-state.updated` | `chat` | `chat` (relevo entre instancias, cola por instancia) | `{ userId, states: [{ channelId, serverId, lastReadMessageId, lastReadAt }] }` ⁹ | SCRUM-75, SCRUM-76                                             |
| `chat.notification-settings.updated` | `chat` | `chat` (relevo entre instancias, cola por instancia) | `{ userId, setting: { scopeType, scopeId, serverId, level, muted, updatedAt } }` ¹⁷ | SCRUM-77, SCRUM-78                                             |
| `chat.presence.changed` | `chat` | `chat` (fan-out a sockets, cola por instancia), `metrics` (fan-out) | `{ userId, status, updatedAt }` ²¹ | SCRUM-27 |
| `identity.user.suspended` | `identity` | `chat` (cierre de sockets, cola por instancia), `chat` (corte de voz, cola compartida `chat.voice-access`), `metrics` (fan-out) | `{ userId, suspendedBy }` ⁵ | SCRUM-81                                                       |
| `identity.user.reactivated` | `identity` | `metrics` (fan-out) | `{ userId, reactivatedBy }` ⁵ | SCRUM-82                                                       |
| `identity.user.profile-updated` | `identity` | `chat` (aviso a los clientes conectados, cola por instancia), `metrics` (fan-out) | `{ userId }` ⁶ | SCRUM-167                                                      |
| `identity.incident.created` | `identity` | `chat` (invalidación a todos los clientes conectados, cola por instancia ⁷), `metrics` (fan-out) | `{ incident_id }` ²⁰ | SCRUM-92                                                       |
| `identity.incident.resolved` | `identity` | `chat` (invalidación a todos los clientes conectados, cola por instancia ⁷), `metrics` (fan-out) | `{ incident_id }` ²⁰ | SCRUM-92                                                       |

¹ Payload de los cinco eventos de `community` propuesto por `chat`, que es quien primero los necesita (proyección local de autorización). Es una propuesta, no el contrato: el dueño de `community` la confirma o la reemplaza en la historia que implementa cada evento y actualiza esta tabla en ese PR. Para el CP1 solo son obligatorios `member.joined` y `channel.created` (la demo depende de ellos); `chat` ya consume también `member.left` y `channel.deleted`, y se catalogan todos ahora para que el nombre y el payload no cambien cuando se implementen. `channel.updated` no lo consume la **proyección** de `chat`: el nombre y el tipo de un canal no cambian quién puede escribir en él (la regla del CP1 es que ser miembro del servidor habilita todos sus canales), así que esa cola ni siquiera se bindea a ese evento. Lo que sí lo consume es la cola de avisos de UI (nota ⁷), que no usa la proyección.

² Relevo interno de `chat`, no un hecho de negocio nuevo: lo publica la instancia que aplicó un `community.member.joined` o `.left` a su proyección, con el `eventId` de ese evento como `causationId`, para que la instancia que tiene al usuario conectado lo suscriba o lo desuscriba del servidor. No dice si el usuario entró o salió: quien lo recibe relee la proyección, así que no depende del orden de llegada ni de los duplicados. `metrics` lo recibe por su binding `#`, pero no tiene nada que contar: el hecho de negocio es el evento de `community` que lo causó.

³ `reason` dice **por qué** terminó la membresía: `left` (se fue solo), `kicked` (lo expulsaron) o `banned` (lo banearon). Agregar el campo es compatible hacia atrás y no obliga a tocar Go: `chat` ya corta el acceso con este evento desde SCRUM-137 y SCRUM-146, y puede seguir ignorando el campo. Existe para que `metrics` distinga una baja voluntaria de una sanción, y para que la interfaz pueda explicarle al usuario por qué perdió el acceso. Un consumidor que reciba un `reason` que no conoce lo trata como `left`.

⁴ **Permisos efectivos de los miembros de un servidor**, decididos por el [ADR-0011](../adr/0011-roles-y-permisos-en-community.md). Cada `permissions` es el bitmask **ya calculado** por `community`: el OR de los permisos de todos los roles de ese miembro, con el owner en todos los bits y `ADMINISTRATOR` implicando el resto. `chat` lo guarda tal cual en su proyección `memberships` y **solo chequea bits**; no rehace el OR ni la jerarquía en Go.

```json
{
  "serverId": "0f4e...",
  "members": [
    { "userId": "a1b2...", "permissions": 73, "roleIds": ["5e6f..."], "channelOverrides": { "9f1c...": 1 } },
    { "userId": "c3d4...", "permissions": 511, "roleIds": [] }
  ]
}
```

`channelOverrides` es opcional y lo agrega el [ADR-0012](../adr/0012-permisos-por-canal.md): lleva el permiso efectivo **en los canales donde difiere** del de servidor. Un miembro sin excepciones no lo trae, y entonces el evento es idéntico al que define el ADR-0011.

Reglas de publicación:

- **Cuándo se publica:** al editar los permisos de un rol, al asignar o quitar un rol a un miembro, y al entrar un miembro nuevo al servidor (con lo que le dé el rol por defecto, o `0` si no hay).
- **Un evento por cambio, no uno por miembro.** `members` trae **solo los miembros afectados**, no todo el servidor: editar un rol que tienen 50 personas publica un evento con 50 entradas, y asignarle un rol a alguien publica uno con una sola. El hecho de negocio es el cambio, y cincuenta eventos serían cincuenta copias del mismo hecho con `eventId` distintos y nada que los relacione.
- **El cálculo no se delega.** La alternativa de mandar solo `{ serverId, roleId }` obligaría a `chat` a proyectar roles y asignaciones y a rehacer el OR en Go, que es justo lo que el ADR-0011 evita. Por eso el evento lleva los bitmasks resueltos aunque sea más grande.
- **Idempotencia y orden:** se aplica **por entrada de `members`**, con la misma regla que el resto de la proyección — cada miembro se actualiza solo si el `occurredAt` del evento es más nuevo que el `lastEventAt` guardado para esa membresía. Sin eso, dos ediciones seguidas del mismo rol pueden llegar al revés y dejar permisos viejos. Como la regla se evalúa por miembro, reprocesar el evento entero es seguro.
- **Cola compartida**, como los demás eventos de `community`: escribe en el Mongo de `chat`, que es uno solo.
- **Si el servidor es muy grande**, el productor puede partir el cambio en varios eventos con un subconjunto de `members` cada uno. No cambia el contrato: el consumidor ya aplica entrada por entrada.
- El bitmask **no viaja en el JWT**: cambia sin que el token cambie.
- **Bits de la entrega final (SCRUM-178).** Se agregan juntos al catálogo del [ADR-0011](../adr/0011-roles-y-permisos-en-community.md), a continuación de `MANAGE_MESSAGES` y sin reusar números. `chat` copia solo los que chequea.

  | Bit | Valor | Nombre | Qué habilita | Quién lo chequea | Rol por defecto |
  | --: | ----: | --- | --- | --- | --- |
  | 10 | 1024 | `CREATE_INVITE` | Crear, listar y revocar invitaciones ("Generar invitación") | `community` | No |
  | 11 | 2048 | `ADD_REACTIONS` | Reaccionar a los mensajes (SCRUM-49) | `chat` | Sí |
  | 12 | 4096 | `MENTION_EVERYONE` | Mencionar a todo el servidor y a un rol (SCRUM-47) | `chat` | No |
  | 13 | 8192 | `ATTACH_FILES` | Adjuntar archivos (SCRUM-48) | `chat` | Sí |
  | 14 | 16384 | `MODERATE_MEMBERS` | Silenciar temporalmente (SCRUM-71), editar las palabras prohibidas (SCRUM-74) y ver y revisar los reportes (Reportar mensaje o usuario) | `community`; `chat`, para las copias de los mensajes reportados y para avisarles a los moderadores (nota ²²) | No |
  | 15 | 32768 | `VIEW_AUDIT_LOG` | Ver el registro de auditoría de moderación (SCRUM-72) | `community`; `chat`, para avisarles las entradas nuevas a quienes lo tienen (nota ²³) | No |

  Los servidores que ya existían reciben `ADD_REACTIONS` y `ATTACH_FILES` en su rol por defecto con una migración, que no publica este evento: la proyección de `chat` no los tiene hasta el próximo `permissions-changed` de cada servidor. Para la entrega final se parte de bases vacías.

Y las que agrega `channelOverrides` (ADR-0012):

- **Solo los canales que difieren.** El consumidor resuelve `permisos(canal) = channelOverrides[canal] ?? permissions`, así que un canal ausente no significa "sin permiso" sino "lo mismo que en el servidor".
- **También llega resuelto.** No viajan los `allow`/`deny` crudos: mandarlos obligaría a `chat` a conocer los roles del miembro y rehacer el cálculo, que es lo que el ADR-0011 evita.
- **Se publica además** al crear, editar o borrar una excepción de canal, y al borrar un canal que tenía una.
- **Compatible hacia atrás:** un consumidor que ignore el campo sigue funcionando con permisos por servidor. Es lo que permite implementarlo por capas.
- **Lo que esto habilita en `chat`:** el broadcast deja de poder mandar cada mensaje a todas las conexiones del servidor. Un mensaje de un canal que el usuario no puede ver no tiene que salir hacia él, así que el hub pasa a filtrar por canal (ver las consecuencias del ADR-0012).

Y las que agrega `roleIds` (SCRUM-47):

- **Qué es:** los ids de **todos** los roles asignados al miembro en ese momento, incluido el rol por defecto, que `community` le asigna como cualquier otro al entrar. Una lista vacía es un miembro sin roles, como un owner que no se asignó ninguno.
- **Para qué lo quiere `chat`:** solo para resolver una mención a un rol (`<@&roleId>`, nota ¹⁶). `chat` sigue sin rehacer el OR ni conocer qué permite cada rol: los permisos siguen llegando resueltos en `permissions`.
- **No se publica más seguido que hoy.** Los roles de un miembro cambian en los mismos casos en que ya se publica el evento: al asignar o quitar un rol, al entrar al servidor y al borrar un rol que tenía (nota ¹¹). Editar los permisos de un rol vuelve a mandar los mismos `roleIds`, que no hace daño.
- **Misma regla de orden:** `roleIds` se guarda en la misma escritura que `permissions`, con el mismo `lastEventAt`. Llega siempre completo, nunca como delta.
- **Compatible hacia atrás:** un consumidor que ignore el campo sigue funcionando. Si `chat` recibe una entrada sin `roleIds` (un evento publicado antes del cambio), no toca los que tenía guardados.
- **Sale en el mismo cambio de contrato que `channelOverrides`** (D5 y D10 del plan del Sprint 4): las dos tocan este evento y conviene que `community` publique los dos campos en una sola versión.

⁵ Suspensión de cuentas. `userId` es la cuenta suspendida o reactivada; `suspendedBy` y `reactivatedBy`, el `userId` del staff que hizo la acción (queda para la auditoría). El momento es el `occurredAt` del envelope: no se repite en `data`.

- **Orden dentro de `identity`:** primero marca la cuenta, después revoca todas sus sesiones (borra los refresh tokens y pone cada `jti` de access token en el denylist de Redis, [ADR-0010](../adr/0010-revocacion-de-tokens-con-redis.md)) y recién después publica. Así, cuando `chat` cierra el socket, el cliente ya no puede volver a entrar: el gateway rechaza el token tanto en la API como en el handshake del WebSocket.
- **Qué hace `chat`:** cada instancia cierra los sockets de ese `userId` con el código `4403` (ver el endpoint del WebSocket en [`contratos/chat.yaml`](contratos/chat.yaml)). Solo cierra las conexiones **abiertas antes** del `occurredAt` del evento: si el evento llega tarde, después de una reactivación y un login nuevo, no corta la sesión nueva. Con esa regla el handler no guarda estado y es idempotente: un duplicado no encuentra nada que cerrar.
- **Si una instancia estaba caída** cuando se publicó el evento, se lo pierde (la cola por instancia nace al conectar), pero tampoco tenía sockets: se cayeron con ella, y al reconectar el gateway ya rechaza el token.
- **`reactivated` no lo consume `chat`:** no hay nada que reabrir. El usuario vuelve a loguearse y obtiene un token nuevo. El perfil público lo resuelve `identity` con su propio estado, sin eventos.

⁶ Cambio de perfil (D17). `userId` es la cuenta cuyo perfil cambió. **El payload es solo el id, a propósito:** por el bus no viaja ningún dato personal (ni nombre, ni bio, ni `avatarUrl`), y quien se entera vuelve a pedir el perfil por HTTP, así que siempre ve el estado actual y no el del momento del evento.

- **Cuándo se publica:** después del commit, en `PATCH /users/me` y en `PUT /users/me/avatar`. Un cambio que no modifica nada no publica.
- **Nombre:** con guión medio (`profile-updated`), no guión bajo, por la regla de la sección "Convención de nombres": con `profile_updated` ningún consumidor en Go podría bindear.
- **Qué hace `chat`:** cada instancia avisa por sus sockets abiertos a los clientes que comparten un servidor con ese usuario, para que vuelvan a pedir el perfil sin recargar. Es una **cola por instancia**: cada instancia tiene sus propias conexiones. No escribe en Mongo.
- **Idempotencia:** un duplicado solo repite un aviso que provoca una relectura; no hay estado que corromper, así que no necesita `lastEventAt`.

⁷ Avisos de UI ([ADR-0017](../adr/0017-eventos-de-ui-por-el-websocket.md), SCRUM-167). Cada instancia de `chat` traduce estos eventos a un frame `invalidate` para sus clientes conectados, que vuelven a pedir por HTTP lo que quedó viejo. El frame no lleva datos de `community` ni de `identity`, y la tabla de qué evento genera qué aviso está en el ADR.

- **Cola por instancia, y propia.** Cada instancia tiene sus propias conexiones, así que todas tienen que ver cada evento: con una cola compartida lo recibiría una sola. Va aparte de la cola de la proyección (que sí es compartida, porque escribe en un Mongo único) y de la de mensajes, para que una lectura lenta no demore los broadcasts. Como RabbitMQ le entrega una copia a cada cola bindeada, que esta cola exista no le saca nada a la proyección.
- **Lecturas de proyección.** `identity.user.profile-updated` lee los servidores del usuario. `community.server.deleted` lee los miembros capturados en el tombstone para enviar la invalidación por usuario, aunque un relevo de membresía atrasado ya haya quitado sus suscripciones al servidor.
- **Idempotencia:** igual que `profile-updated` (nota ⁶), un duplicado o un evento fuera de orden repite un aviso que provoca una relectura. No hay `lastEventAt` que mantener.
- **Los payloads de esta fila salen de lo que `community` publica hoy.** `server.created` lleva `{ serverId, name, ownerId }`, y `channel.updated` y `channel.deleted` llevan `serverId`, que el catálogo no listaba y que el consumidor necesita para saber a quiénes avisar. Un consumidor que no use el campo lo ignora.
- **Requisito para los productores:** el evento se publica **después del commit**. Si no, el cliente relee antes de que el dato exista.


⁸ **Transferencia de propiedad** (SCRUM-35, D6). Los dos se publican **después del commit**.
   - **`ownership-transferred`** se publica al aceptarse la transferencia, cuando el owner ya cambió. `previousOwnerId` es el owner anterior y `newOwnerId`, el nuevo. Va junto con `community.member.permissions-changed` para los dos usuarios, porque el owner tiene todos los permisos por serlo y no por un rol ([ADR-0011](../adr/0011-roles-y-permisos-en-community.md)).
   - **`ownership-transfer-changed`** avisa que cambió la transferencia pendiente del servidor: se creó, el owner la canceló, el destinatario la rechazó, o se canceló sola porque el destinatario dejó de ser miembro. Le llega a los dos involucrados: `toUserId`, el destinatario, y `fromUserId`, el owner que la propuso. No dice cuál de las cuatro, porque cada uno vuelve a pedir su fuente: el destinatario `GET /users/me/ownership-transfers` y el owner `GET /servers/{serverId}/ownership-transfer`. Al aceptarse no se publica: la acción la hizo el destinatario, y `ownership-transferred` ya avisa al resto del servidor.
   - **Idempotencia:** igual que los avisos de la nota ⁷, un duplicado o un evento fuera de orden repite un aviso que provoca una relectura.


⁹ **Estado de lectura** (SCRUM-75 y SCRUM-76). Es un relevo interno de `chat`, como el de la nota ², pero con datos: el estado de lectura es de `chat` y no de otro servicio, así que el frame que llega al cliente (`read-state.updated`) lleva el contenido y no es un `invalidate` (regla del [ADR-0017](../adr/0017-eventos-de-ui-por-el-websocket.md): se invalida solo lo que es de otro servicio). Lo publica la instancia que aplicó un `PUT /channels/{channelId}/read` o un `PUT /users/me/read-all` **solo si cambió algo**, y cada instancia lo entrega a las conexiones de `userId` que tiene abiertas. `states` trae un elemento por canal que avanzó (uno en el `PUT` de un canal, todos los que cambiaron en el de "marcar todo").
   - **Idempotencia y orden:** el estado de un canal solo avanza. Se ordena por `(createdAt, messageId)` del mensaje, la misma tupla que usa el historial, así que un evento repetido o fuera de orden no retrocede nada: el cliente aplica `lastReadMessageId` solo si es posterior al que ya tiene.
   - **Qué no publica:** el avance de lectura del autor al enviar un mensaje. Sus otras sesiones ya reciben el `message.created` con su propio `authorId` y lo deducen solas.
   - **Menciones:** el `GET` de no leídos devuelve un `mentionCount` por canal, que desde SCRUM-47 se calcula al leer (nota ¹⁶). El evento no lo lleva: marcar leído un canal pone su cuenta en cero, y el cliente lo deduce solo.

¹⁰ **Edición y borrado de mensajes** (SCRUM-44 y SCRUM-45). Son la continuación de `chat.message.sent`: mismo problema (cada instancia tiene sus propios sockets), misma solución (**cola por instancia**, y cada una hace `Broadcast(serverId)` del frame `message.updated` o `message.deleted`). Si se declaran por error como cola compartida, el cambio le llega a una fracción de los clientes, sin ningún error. Los destinatarios son los miembros con `VIEW_CHANNEL`.
   - **Cuándo se publican:** después de confirmar la escritura en Mongo, y **solo si algo cambió**. Una edición con el mismo contenido y un borrado de un mensaje ya borrado responden bien pero no publican.
   - **`message.deleted` no lleva contenido.** El mensaje borrado conserva su `content` en Mongo (borrado lógico: `deletedAt`, `deletedBy`) como evidencia de moderación, pero nunca sale por la API ni por el bus. La única excepción es la copia de un mensaje reportado (nota ²²): si el mensaje ya estaba borrado al reportarlo, la copia lleva ese contenido, y solo la leen los moderadores del servidor con `GET /servers/{serverId}/report-snapshots`.
   - **Idempotencia y orden:** el cliente aplica `message.updated` solo si su `editedAt` es más nuevo que el que ya tiene para ese mensaje (comparado como instante), así que un duplicado o un evento cruzado no retrocede una edición. `message.deleted` es definitivo: no hay forma de deshacer un borrado, así que un duplicado no hace nada.
   - **Lo que el bus no cubre:** una sesión desconectada no recibe estos frames. Al reconectar, el cliente vuelve a pedir la última página del historial y la fusiona; una edición o borrado de un mensaje más viejo no se ve hasta recargar ese tramo.
   - **Permiso nuevo:** borrar un mensaje ajeno exige `MANAGE_MESSAGES` (`1 << 9`), que se agrega al catálogo de permisos del [ADR-0011](../adr/0011-roles-y-permisos-en-community.md). No está en el rol por defecto. La proyección de `chat` de un owner o admin ya guardado no tiene el bit hasta el próximo `community.member.permissions-changed` de ese servidor.

¹¹ **Eliminación de un rol** (SCRUM-64). Se publica **después del commit** y **siempre**, aunque nadie tuviera el rol: es lo que les avisa a todos los miembros que el rol ya no está. Si alguien lo tenía, va además `community.member.permissions-changed` con los permisos ya recalculados de esos miembros.
   - **Idempotencia:** igual que los avisos de la nota ⁷, un duplicado o un evento fuera de orden repite un aviso que provoca una relectura. Eliminar un rol que ya no existe responde `404` y no publica nada.

¹² **Eliminación de un servidor** (SCRUM-84 y SCRUM-175). `community` lo publica **después del commit**, al eliminar un servidor desde el backoffice. Es **permanente**: la proyección de `chat` borra los canales, las membresías y **todos los mensajes** del servidor, y guarda un tombstone en `deletedServers` con los miembros activos en ese momento.
   - **Idempotencia:** el tombstone se crea una sola vez (`$setOnInsert`) y un evento atrasado de ese servidor no lo vuelve a habilitar. Un duplicado vuelve a borrar lo que quede, que ya no es nada.
   - **Avisos de UI:** van a cada miembro guardado en el tombstone, con `server` y `servers`, así no dependen del orden con los relevos de membresía (nota ⁷).

¹³ **Suspensión y reactivación de un servidor** (SCRUM-86). `community` los publica **después de guardar** el cambio, desde el backoffice. La suspensión no borra nada: es reversible.
   - **Qué hace `chat` con `suspended`:** guarda la marca en su proyección (`suspendedServers`) y desde ahí rechaza con `forbidden` los mensajes nuevos y la entrada a la voz de ese servidor; corta las llamadas en curso (`chat.voice-access`) y avisa a cada miembro con `server` y `servers` para que el cliente relea. `reactivated` quita la marca y vuelve a avisar.
   - **Qué sigue respondiendo:** `community` saca el servidor de `GET /servers/`, pero `GET /servers/{serverId}` y el historial de mensajes siguen respondiendo.
   - **Idempotencia y orden:** la marca se aplica por `occurredAt` (`applyIfNewer`), así que un `suspended` atrasado no vuelve a bloquear un servidor ya reactivado, y un duplicado no cambia nada.

¹⁴ **Silencio temporal de un miembro** (SCRUM-71). `community` los publica **después del commit**. El silencio le saca al miembro la capacidad de enviar, editar y publicar audio, sin terminar su membresía.
   - **`mutedUntil`** es el instante en que vence, en ISO-8601 **en UTC y con `Z`** (por ejemplo `2026-11-23T18:30:00Z`), a diferencia de las demás fechas de `community`. Se compara contra el reloj en tres lados (`community`, `chat` y el cliente), y sin zona un navegador la leería como hora local. El payload no lleva quién silenció: quién lo hizo queda en el registro de auditoría de `community`, que avisa con su propio evento (nota ²³).
   - **El vencimiento no publica nada.** Al vencer no pasa nada que haya que avisar: `chat` ya guarda `mutedUntil` y compara con su reloj en cada pedido, así que llega solo a la misma conclusión, sin job ni temporizador. Por eso no existe un evento `mute-expired`.
   - **Volver a silenciar publica otro `muted`**, con el `mutedUntil` nuevo: reemplaza al anterior. `unmuted` solo se publica si había un silencio **vigente** que levantar (`muted_until` en el futuro); levantar uno que no existe, o que ya venció, responde bien y no publica (si la fila vencida seguía ahí, se borra igual).
   - **Idempotencia y orden:** marca de agua propia, `muteEventAt`, sobre el documento de membresía de la proyección. Un evento se aplica solo si su `occurredAt` es más nuevo que esa marca, igual que la regla de las proyecciones, pero **independiente** de `lastEventAt` (`member.joined` y `member.left`) y de `permissionsEventAt` (`permissions-changed`): con una sola marca, un `member.joined` nuevo haría ignorar un `muted` más viejo que todavía no llegó. `unmuted` no borra el campo: lo deja en `null` **con su marca**, que es lo que frena a un `muted` atrasado. Un duplicado tiene la misma fecha y se descarta.
   - **El silencio no se borra con `member.left`:** sobrevive a irse y volver a entrar con una invitación, porque no depende de la membresía. Un `muted` que llega antes que el `member.joined` crea el documento igual, y el `joined` posterior conserva `mutedUntil`.
   - **Qué hace `chat`:** la cola de la proyección (compartida) guarda `mutedUntil` y desde ahí rechaza enviar (código `MUTED` del WebSocket) y editar (`403`); los avisos de UI (cola por instancia, nota ⁷) mandan `members` a todo el servidor y `permissions` al afectado, que relee `GET /servers/{serverId}` y recibe `my_muted_until`. La cola `chat.voice-access` (compartida) le quita o devuelve el permiso de publicar en LiveKit; ver la sección "Topología de colas".
   - **Voz al vencer:** `chat` no tiene temporizador. El cliente pide el permiso con `PUT /channels/{channelId}/voice-permissions` (ver [`contratos/chat.yaml`](contratos/chat.yaml)) y `chat` vuelve a evaluar.
¹⁵ **Reacciones a un mensaje** (SCRUM-49). Es la continuación de la nota ¹⁰: el mensaje es de `chat`, así que el frame que llega al cliente (`message.reactions`) lleva los datos y no es un `invalidate` ([ADR-0017](../adr/0017-eventos-de-ui-por-el-websocket.md)). Va por **cola por instancia** y cada una hace `Broadcast(serverId)` a los miembros con `VIEW_CHANNEL`, incluido quien reaccionó. Si se declara por error como cola compartida, la reacción le llega a una fracción de los clientes, sin ningún error.
   - **Cuándo se publica:** después de confirmar la escritura en Mongo, y **solo si algo cambió**. Reaccionar con un emoji que el usuario ya puso, o quitar uno que no tenía, responde bien pero no publica.
   - **Payload completo, no un delta.** `reactions` trae todas las reacciones del mensaje después del cambio (`[{ emoji, userIds }]`, hasta 20 emojis distintos), con la forma de `Reaction` en [`contratos/chat.yaml`](contratos/chat.yaml). Así el consumidor no necesita el estado anterior para aplicarlo.
   - **Idempotencia y orden:** `reactionsVersion` sube en 1 con cada cambio, en la misma escritura atómica de Mongo que lo produce. El cliente aplica el frame **solo si su `reactionsVersion` es mayor** que el que ya tiene para ese mensaje: un duplicado no cambia nada, y dos reacciones casi simultáneas publicadas por instancias distintas no dejan fija la vieja si llegan al revés. No se usa el `occurredAt`, porque dos cambios en el mismo milisegundo empatarían.
   - **Permiso:** agregar exige `ADD_REACTIONS` (`1 << 11`, en el rol por defecto, SCRUM-178). Quitar la propia solo pide `VIEW_CHANNEL`, como borrar un mensaje propio.
   - **Mensajes borrados:** un mensaje borrado no acepta reacciones (`404`) y nunca vuelve a mostrar las que tenía. El borrado no publica este evento: el `message.deleted` ya saca el mensaje entero.
   - **Lo que el bus no cubre:** una sesión desconectada no recibe estos frames. Al reconectar, el historial trae `reactions` y `reactionsVersion` de cada mensaje, y el cliente se queda con el de versión mayor.
   - **Sin datos personales:** solo ids y emojis.

¹⁶ **Menciones** (SCRUM-47). No tienen evento propio: viajan dentro de `chat.message.sent`, y la "notificación destacada" en vivo es el frame `mention` ([`contratos/chat.yaml`](contratos/chat.yaml), `MentionFrame`). Las marcas y sus reglas están en el schema `Mentions` de ese archivo.
   - **Qué suma al payload:** `mentions` (`{ userIds, roleIds, everyone }`), lo que quedó guardado en el mensaje; y `mentionedUserIds`, los usuarios a los que hay que avisar, ya resueltos: los de `mentions.userIds` más los miembros activos con `VIEW_CHANNEL` que tienen alguno de `mentions.roleIds`, sin repetidos y sin el autor. Va vacío si no hay menciones y también si `everyone` es `true`.
   - **Por qué dentro de `chat.message.sent` y no en un evento aparte:** el aviso sale junto con el mensaje o no sale ninguno de los dos. Con dos eventos podría publicarse uno sin el otro. Además no hace falta otra cola: el consumidor por instancia que ya hace `Broadcast(serverId)` del `message.created` manda también el `mention`, con `SendToUser` a cada uno de `mentionedUserIds` que tenga conectado.
   - **Por qué resuelve la instancia que guarda:** resolver un rol es una consulta a la proyección. Se hace una sola vez, al guardar, y no una vez por instancia.
   - **`@everyone` no se lista:** con `everyone` en `true` el `mention` sale por `Broadcast(serverId)`, que ya llega solo a quienes tienen `VIEW_CHANNEL`, y el cliente descarta el suyo si es el autor. Así el evento no crece con el tamaño del servidor. Un rol con muchos miembros sí se lista: en un servidor de este trabajo son decenas de ids.
   - **Permiso:** `@everyone` y las menciones a roles exigen `MENTION_EVERYONE` (`1 << 12`, fuera del rol por defecto, SCRUM-178). Sin él quedan como texto y no avisan (CA4). Mencionar a un usuario no pide nada más que poder enviar el mensaje.
   - **Roles:** `chat` conoce los roles de cada miembro por el `roleIds` de `community.member.permissions-changed` (nota ⁴). Un rol mencionado que nadie tiene no avisa a nadie.
   - **El contador se calcula al leer.** El `mentionCount` del `GET /users/me/unread` cuenta los mensajes no leídos cuyo `mentions` incluye al usuario, con los roles que tiene **al leer**. Si alguien gana o pierde un rol después de un mensaje, el contador puede diferir de los `mention` que recibió en vivo, y se corrige en el siguiente `GET`.
   - **Desde cuándo cuenta:** desde lo último que el usuario leyó y, además, desde que entró al servidor: un `@everyone` anterior no le llega al que acaba de entrar, ni al que salió y volvió a entrar conservando su estado de lectura (volver a entrar mueve `joinedAt`). Para eso la proyección de `chat` guarda `joinedAt`, el `occurredAt` del `community.member.joined` que activó la membresía. El evento de `community` no cambia.
   - **Edición:** `chat.message.updated` lleva `mentions` recalculado, pero no `mentionedUserIds`: editar no avisa. El contador ya refleja el cambio, porque se calcula al leer.
   - **Idempotencia:** el cliente cuenta `messageId` distintos, así que un `mention` duplicado no suma dos veces. El `message.created` duplicado ya se deduplicaba por `messageId`.
   - **Lo que el bus no cubre:** una sesión desconectada no recibe el `mention`. Al reconectar, el `GET /users/me/unread` trae el `mentionCount` de cada canal.
   - **Sin datos personales:** solo ids. El nombre del mencionado lo resuelve el cliente con `identity`, como el del autor.

¹⁷ **Preferencias de notificación** (SCRUM-77 y SCRUM-78). Es un relevo interno de `chat` con datos, como el de la nota ⁹: las preferencias son de `chat`, así que el frame `notification-settings.updated` lleva el ajuste y no es un `invalidate` ([ADR-0017](../adr/0017-eventos-de-ui-por-el-websocket.md)). Lo publica la instancia que aplicó un `PUT` o un `DELETE` de `/users/me/notification-settings/...` **solo si cambió algo**, y cada instancia lo entrega a las conexiones de `userId` que tiene abiertas.
   - **El borrado no tiene forma propia:** un `DELETE` publica el ajuste con `level: null` y `muted: false`, que equivale al valor por defecto. Así el cliente aplica los dos casos igual.
   - **Idempotencia y orden:** el cliente aplica `setting` solo si su `updatedAt` es más nuevo que el que tiene para ese alcance (`scopeType` y `scopeId`). Un duplicado o dos cambios desde dos dispositivos que llegan al revés no dejan fijo el viejo.
   - **Qué hace el cliente con él:** actualiza su lista de ajustes y vuelve a pedir `GET /users/me/unread`, que trae el `notificationLevel` de cada canal ya resuelto. La resolución entre canal, servidor y silencio vive solo en `chat`.
   - **Al dejar un servidor se borran:** cuando `chat` procesa un `community.member.left` (sea `left`, `kicked` o `banned`, nota ³), borra los ajustes del usuario en ese servidor, el del servidor y los de sus canales, y no publica este evento: el cliente los descarta al sacar el servidor de su lista. Si vuelve a entrar, arranca con el valor por defecto. Solo se borra si la membresía guardada sigue inactiva, así un `member.left` viejo que llega después de un `member.joined` nuevo no borra lo que el usuario guardó al volver.
   - **Y al borrarse un servidor o un canal:** con `community.server.deleted`, `chat` borra los ajustes de ese servidor y de sus canales, de todos los usuarios; con `community.channel.deleted`, los de ese canal. Sin mirar nada antes, porque lo borrado no vuelve: repetir el borrado no hace daño. Tampoco publica este evento. Suspender un servidor (`community.server.suspended`) no borra nada, porque se puede reactivar.
   - **Sin datos personales:** solo ids y el nivel elegido.

¹⁸ **Reorden de la jerarquía de roles** (SCRUM-65). Se publica **después del commit** y **solo si el orden cambió**: pedir el orden que ya hay responde `200` sin publicar. No va acompañado de `community.member.permissions-changed`, porque el permiso efectivo es el OR de los roles y no depende del orden ([ADR-0011](../adr/0011-roles-y-permisos-en-community.md)): nadie gana ni pierde canales ni voz. El payload es solo el `serverId`, sin el orden: quien lo recibe relee la lista de roles y la de miembros por HTTP.
   - **Idempotencia:** igual que los avisos de la nota ⁷, un duplicado solo repite una relectura.

¹⁹ **Palabras baneadas.** `community.banned-word.created` y `community.banned-word.deleted` llevan `{ serverId, wordId, word }`. Se publican después de confirmar la creación o eliminación. Banear una palabra que ya existe en el servidor es idempotente: devuelve el registro existente y no publica otro evento. El evento de eliminación se publica solo cuando se elimina un registro existente.

²⁰ **Incidentes** (SCRUM-92). `identity.incident.created` se publica después de guardar un incidente nuevo; `identity.incident.resolved`, después de guardar su resolución. Ambos llevan `{ incident_id }`.
   - **Aviso de UI:** cada instancia de `chat` convierte ambos eventos en un `invalidate` con `resources: ["incidents"]` y lo envía a todas sus conexiones WebSocket abiertas. No depende de pertenecer a un servidor ni lleva `serverId`.
   - **Idempotencia:** un duplicado solo repite el aviso y provoca una relectura; no hay estado que mantener.

²¹ **Estado de actividad** (SCRUM-27). La presencia es un dato de `chat`, así que el frame que llega al cliente (`presence`) lleva el dato y no es un `invalidate` ([ADR-0017](../adr/0017-eventos-de-ui-por-el-websocket.md)). `status` es el estado **derivado**: `online`, `idle`, `dnd` u `offline` (ver `PresenceStatus` en [`contratos/chat.yaml`](contratos/chat.yaml)). Un usuario invisible se publica como `offline`: el estado manual no sale de `chat`.
   - **Cuándo se publica:** solo cuando el estado derivado **cambia**. Lo cambian la primera conexión del usuario (`online`), el frame `presence.activity` (`idle` o de vuelta a `online`), el `PUT /users/me/presence` (`dnd`, `offline` por invisible, o de vuelta al automático), el cierre de su última conexión en la última instancia, y el barrido de desconectados.
   - **Barrido de desconectados:** cada instancia de `chat` renueva cada 15 s un latido por usuario conectado, y un latido de más de 45 s ya no cuenta. Cada 30 s, cada instancia busca a los usuarios sin latido vigente y los pasa a `offline` con un compare-and-set (`status != offline`): **solo una instancia gana y publica**, así que una instancia caída no deja a sus usuarios "en línea" ni genera eventos duplicados. El TTL de Mongo no sirve para esto: su monitor corre cada 60 s y no avisa cuando borra.
   - **Qué hace `chat`:** cada instancia entrega el frame `presence { userId, status, updatedAt }` con `BroadcastNotice` a cada servidor del usuario (`MemberServers`, [ADR-0019](../adr/0019-suscripcion-a-avisos-separada-de-mensajes.md)): lo ven todos los miembros que comparten un servidor con él. No escribe en Mongo.
   - **Idempotencia y orden:** `updatedAt` es el momento en que `chat` guardó el cambio, el mismo que queda en la colección `presence`. El frame lleva el estado completo y no un delta, y el cliente lo aplica **solo si su `updatedAt` es más nuevo** que el que ya tiene para ese usuario: un duplicado no cambia nada y dos cambios cruzados (por ejemplo, el `online` de una instancia y el `offline` del barrido de otra) no dejan fijo el viejo. El snapshot trae el mismo campo.
   - **Sin datos personales:** solo el `userId` y el estado.

²² **Reportes de mensajes y usuarios** (Reportar mensaje o usuario, [ADR-0021](../adr/0021-reportes-de-moderacion-en-community.md)). Los reportes viven en `community`; la copia del mensaje reportado, en `chat`, que es el dueño del mensaje. Los dos eventos se publican **después del commit**, y ninguno lleva el motivo ni el contenido del mensaje.
   - **`community.report.created`** se publica solo al crear el reporte (`201`), no en el reintento del mismo envío (`200`). `targetType` es `message` o `user`; `targetId` es el id del mensaje o del usuario; `channelId` es `null` en los de usuario. `reporterId` va para que `chat` detecte que el mensaje es de quien reporta.
   - **`community.report.reviewed`** se publica solo si la revisión cambió algún reporte: revisar lo ya revisado no publica. `reviewedCount` es cuántos reportes pasaron a revisados.
   - **Qué hace `chat` con la copia** (cola compartida `chat.report-snapshots`): ignora los de usuario. En uno de mensaje busca el mensaje en ese canal, también si está borrado. Si existe y no es de quien reporta, guarda una copia válida con el autor, el contenido, la fecha y el `editedAt` y el `deletedAt` de ese momento; si no existe, es de otro canal o es de quien reporta, guarda una copia **inválida**, sin autor ni contenido, y no publica nada: el reporte sigue pendiente y los moderadores ven "Mensaje no encontrado". La copia se escribe con `$setOnInsert` por `reportId`, así que un evento duplicado no pisa la primera. Si `chat` está caído, el evento espera en la cola durable.
   - **Qué hace `chat` con los avisos** (cola por instancia, nota ⁷): por los dos eventos, lee de su proyección los moderadores del servidor (membresías activas con `MODERATE_MEMBERS`, que incluye a `ADMINISTRATOR` y al owner) y les manda `invalidate` con `reports` por `SendToUser` a los que tiene conectados. No sale por `Broadcast(serverId)`: los demás miembros no tienen que enterarse ni de que hubo actividad. Un duplicado solo provoca una relectura.
   - **Al borrarse un servidor** (`community.server.deleted`), `community` borra sus reportes en cascada y `chat` borra las copias de ese servidor.
   - **Sin datos personales:** solo ids.

²³ **Registro de auditoría de moderación** (Ver registro de auditoría de moderación). Las entradas viven en `community`, que las escribe en la misma transacción que la acción de moderación: expulsar, banear, revocar un baneo, silenciar, levantar un silencio o eliminar un rol (ver `GET /servers/{serverId}/audit-log` en [`contratos/community.yaml`](contratos/community.yaml)).
   - **`community.audit-entry.recorded`** se publica **después del commit**, una vez por entrada. `action` es `kick`, `ban`, `unban`, `mute`, `unmute` o `role_delete`. No lleva el motivo del baneo, ni quién actuó, ni el afectado: el cliente relee el registro por HTTP. Una acción rechazada, o que no cambió nada, no deja entrada y no publica.
   - **Qué hace `chat`** (cola por instancia, nota ⁷): lee de su proyección los miembros activos del servidor con `VIEW_AUDIT_LOG` (que incluye a `ADMINISTRATOR` y al owner) y les manda `invalidate` con `auditLog` por `SendToUser` a los que tiene conectados. Nunca sale por `Broadcast(serverId)`: el afectado y los demás miembros no se enteran. Un duplicado solo provoca una relectura; si no hay nadie conectado, no manda nada y la entrada queda guardada igual.
   - **Sin datos personales:** solo ids y la acción.

## Nota sobre los dos lenguajes

Los tipos del payload se escriben dos veces: structs en Go y modelos Pydantic en Python ([ADR-0001](../adr/0001-stack-y-lenguajes-por-servicio.md)). Esta tabla es la fuente de verdad que los mantiene alineados. Si el equipo prefiere generar los tipos desde un esquema (JSON Schema, Avro, Protobuf), es un ADR nuevo.
