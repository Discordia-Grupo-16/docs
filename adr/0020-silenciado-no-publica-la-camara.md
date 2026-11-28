# ADR-0020: Un miembro silenciado por un moderador tampoco publica la cámara

- **Estado:** Propuesto
- **Fecha:** 2026-11-28
- **Decisores:** Persona 1 (dueño de SCRUM-71 y SCRUM-59). La decisión se consultó con el corrector,
  que la aprobó y pidió dejarla documentada.
- **Servicios afectados:** `chat-and-real-time` (el token de voz y el permiso de publicar en
  LiveKit) y `web-app` (web y mobile: el botón de la cámara y el aviso de silenciado).

> Este ADR es **transversal** porque fija una regla que cruza `chat` y los clientes, y porque
> interpreta la consigna: qué significa "silenciar temporalmente" una vez que la llamada tiene video.
> El número 0020 se reserva al abrir el PR (0016 está reservado por otro PR).

## Contexto

SCRUM-71 permite que un moderador silencie temporalmente a un miembro. En la voz, `chat` lo resuelve
con el permiso de publicar de LiveKit
([ADR-0005](0005-tecnologia-del-canal-de-voz.md)): al silenciado le firma el token con
`CanPublish = false` y, si ya está en la llamada, le cambia el permiso en caliente con
`UpdateParticipant`. LiveKit hace cumplir ese permiso en el servidor, no en la app, y al quitarlo
despublica todos los tracks del participante.

Cuando se hizo SCRUM-71 la llamada era solo de audio, así que "no puede publicar" era lo mismo que
"no puede hablar". SCRUM-59 agrega la cámara: suma la fuente `camera` a la lista de fuentes que se
pueden publicar (`publishableSources`, en `internal/livekit/signer.go`), que es una sola para el token y
para el permiso en caliente. Hay que decidir si un silenciado conserva la cámara o la pierde junto
con el micrófono. La consigna habla de silenciar y no dice nada del video.

## Opciones consideradas

### Opción A: silenciado = no publica nada, tampoco la cámara

El silencio sigue siendo `CanPublish = false` con la lista de fuentes vacía, como en SCRUM-71.

- A favor: no cambia nada de SCRUM-71 ni del contrato del token. El permiso de publicar sigue siendo
  uno solo y lo hace cumplir LiveKit. Es una regla fácil de explicar: mientras dura el silencio, el
  miembro no transmite. Le sirve al moderador para cortar también un video molesto, que con la
  Opción B no podría.
- En contra: un silenciado que quería seguir mostrando la cámara sin hablar no puede.

### Opción B: el silencio solo quita el micrófono

El silenciado firma `CanPublish = true` con la lista sin `"microphone"` (solo `["camera"]`).

- A favor: el silencio afecta solo al audio, que es lo que dice la palabra.
- En contra: cambia `Sign` y `SetPublishPermission` en `chat`, el contrato del token y la forma en
  que los clientes detectan el silencio. Hoy lo detectan con `permissions.canPublish`, que con esta
  opción seguiría en `true`. Habría que mirar la lista de fuentes en los dos adapters y en el
  controller. Además, el moderador no tendría forma de cortar el video de alguien.

## Decisión

Elegimos **la Opción A**.

Porque mantiene un solo permiso de publicar, que hace cumplir LiveKit, sin tocar nada de SCRUM-71.
Además "silenciado = no transmite" es la regla más simple de explicar y la que le sirve al moderador.
El corrector la aprobó en la consulta.

Cómo queda:

- **`chat`:** el silenciado firma `CanPublish = false` con `CanPublishSources` vacío, y el permiso en
  caliente hace lo mismo. Al levantarse o vencer el silencio vuelven `CanPublish = true` y las fuentes
  de `publishableSources` (`microphone` y `camera`).
- **Clientes:** si el miembro tenía la cámara prendida, LiveKit la despublica y los demás dejan de ver
  su video. El botón de la cámara queda deshabilitado mientras `serverMuted`. Al terminar el silencio
  la cámara **no vuelve sola**: el miembro la prende de nuevo si quiere, igual que el micrófono.

## Consecuencias

**Positivas**

- SCRUM-71 y SCRUM-59 no se pisan: la cámara se agregó con una palabra en la lista de fuentes.
- La regla la hace cumplir el servidor de LiveKit: un cliente modificado no puede publicar video
  mientras está silenciado.

**Negativas / costo que aceptamos**

- Un silenciado no puede mostrar la cámara aunque no hable.

**Qué queda pendiente por esta decisión**

- Si alguna vez se quiere un silencio solo de audio, es la Opción B. Los cambios están detallados en
  la sección 11 del plan de SCRUM-59.
- Cualquier fuente que se agregue a `publishableSources` (por ejemplo, compartir pantalla) también
  queda bloqueada por el silencio, salvo que se revise este ADR.

## Referencias

- [ADR-0005](0005-tecnologia-del-canal-de-voz.md): tecnología del canal de voz (LiveKit).
- SCRUM-71: silenciar temporalmente a un miembro.
- SCRUM-59: video en llamada (decisión C1 del plan).
