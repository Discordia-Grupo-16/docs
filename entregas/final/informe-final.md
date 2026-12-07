# Discordia — Informe final

**Discordia — Clon de Discord con microservicios**

Grupo 16 · Entrega del 04/12/2026

TA-049 - Ingeniería del Software 2 - Curso: Rojas - Docente: Rojas, Agustin - Chaia, Nicolas

| Nombre | Padrón |
| --- | --- |
| Abad Mustillo, Felipe | 109116 |
| Contreras, Bruno | 105634 |
| Formiga, Milton | 107744 |
| Mazzaro, Franco Dario | 104889 |
| Rocha Díaz, Tomás | 111085 |
| Trebejo Cruz, Luis Ángel | 109988 |

## 1. Resumen del proyecto

Discordia es un clon de Discord construido por el Grupo 16 como trabajo integrador de la materia. Permite que una persona se registre, cree o se una a **servidores** por invitación, organice sus **canales** en categorías, converse en **canales de texto** en tiempo real, hable en **canales de voz** (con video) y reciba avisos de lo que no leyó. Cada servidor tiene **roles y permisos**, y quienes lo administran pueden expulsar, banear o silenciar a otras personas. Aparte existe un **backoffice** para el staff de la plataforma, que lista usuarios y servidores, los suspende o los elimina y muestra el estado de la plataforma y sus incidentes.

El sistema se usa desde tres clientes: una **aplicación web** y un **backoffice** (React, publicados en Vercel) y una **aplicación móvil** (Expo, entregada como APK). Los tres hablan con un único punto de entrada, el **API Gateway**, que reparte el trabajo entre tres servicios de dominio: **identity** (cuentas, sesiones, perfiles), **community** (servidores, canales, roles, invitaciones, baneos) y **chat-and-real-time** (mensajes, WebSocket y voz). Los servicios no se llaman entre sí: se enteran de lo que pasa en los otros por **eventos** que viajan por RabbitMQ.

Todo corre en AWS (ECS Fargate detrás de un Application Load Balancer con HTTPS), se construye y se despliega con GitHub Actions y se puede levantar completo en una máquina local con Docker Compose.

**Algunos puntos interesantes del proyecto:**

- Se pasó de siete servicios planificados a **tres servicios y un gateway**, porque una arquitectura más chica era más defendible para un equipo de seis personas (sección 3.7).
- El chat funciona con **varias instancias** a la vez: un mensaje enviado a una instancia llega por RabbitMQ a las conexiones que viven en las otras.
- `chat` **no le pregunta nada a community** para autorizar un mensaje: mantiene una **proyección local** de los permisos, alimentada por eventos.
- La voz usa **LiveKit Cloud**: nuestros servicios solo emiten tokens y reciben webhooks, el audio nunca pasa por ellos.

---

## 2. Alcance del proyecto

### 2.1 Cómo elegimos las optativas

La consigna pide implementar todas las historias obligatorias y sumar historias optativas hasta completar el puntaje del checkpoint. Para las optativas elegimos un conjunto coherente con temática «Comunidad en vivo».

Cada optativa se montó sobre algo ya existente: las menciones sobre el fan-out de `message.sent`, el indicador de quién habla y el video sobre los eventos de LiveKit, las categorías sobre el modelo de canales, los avisos configurables sobre el estado de lectura. Esa continuidad es lo que nos permitió comprometernos con un alcance grande sin agregar infraestructura.

### 2.2 Historias obligatorias

Los 104 puntos de obligatorias están **terminados**. «Responsable» es la persona asignada en Jira; «Participaron» son quienes abrieron pull requests vinculados a la historia por su clave (las historias de los primeros sprints a veces no tienen PRs vinculados por clave, y ahí solo figura la persona responsable).

**Usuarios**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-18 · Registro de usuarios | 3 | Milton | Milton | Terminada |
| SCRUM-19 · Login con email y contraseña | 2 | Milton | Milton, Felipe | Terminada |
| SCRUM-20 · Recupero de contraseña | 3 | Felipe | Felipe | Terminada |

**Perfil**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-24 · Edición de perfil | 2 | Tomás | Tomás | Terminada |
| SCRUM-25 · Visualización de perfil propio | 1 | Tomás | Tomás | Terminada |

**Servidores**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-29 · Crear servidor | 3 | Franco | Franco | Terminada |
| SCRUM-30 · Generar invitación | 5 | Franco | Franco | Terminada |
| SCRUM-31 · Unirse a servidor vía invitación | 3 | Franco | Franco | Terminada |
| SCRUM-33 · Abandonar servidor | 2 | Franco | Franco | Terminada |
| SCRUM-35 · Transferir propiedad del servidor | 3 | Milton | Milton | Terminada |

**Canales**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-36 · Crear canal | 3 | Franco | Franco | Terminada |
| SCRUM-37 · Editar canal | 2 | Franco | Franco | Terminada |
| SCRUM-38 · Eliminar canal | 2 | Franco | Franco | Terminada |
| SCRUM-39 · Organizar canales en categorías | 3 | Franco | Franco | Terminada |

**Mensajería**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-41 · Enviar mensaje en un canal | 8 | Felipe | Felipe | Terminada |
| SCRUM-46 · Historial y reconexión | 13 | Franco | Franco | Terminada |

**Canal de Voz**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-51 · Unirse a canal de voz de servidor | 11 | Milton | Milton | Terminada |
| SCRUM-52 · Salir de canal de voz | 1 | Milton | Milton | Terminada |
| SCRUM-53 · Silenciar micrófono propio | 1 | Milton | Milton | Terminada |
| SCRUM-54 · Ver participantes conectados al canal de voz | 3 | Bruno | Bruno | Terminada |

**Roles y Permisos**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-60 · Crear rol | 3 | Franco | Franco | Terminada |
| SCRUM-61 · Editar permisos de un rol | 5 | Luis | Luis | Terminada |
| SCRUM-62 · Asignar rol a un miembro | 3 | Luis | Luis | Terminada |
| SCRUM-63 · Definir rol por defecto para nuevos miembros | 2 | Luis | Luis | Terminada |

**Moderación**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-69 · Banear miembro del servidor | 3 | Luis | Luis | Terminada |
| SCRUM-70 · Revocar baneo | 2 | Bruno | Bruno | Terminada |

**Notificaciones**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-75 · Ver notificaciones no leídas | 3 | Luis | Luis | Terminada |
| SCRUM-76 · Marcar notificaciones como leídas | 1 | Luis | Luis | Terminada |

**Administración**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-81 · Suspender usuario de la plataforma | 3 | Bruno | Bruno | Terminada |
| SCRUM-82 · Reactivar usuario suspendido | 1 | Bruno | Bruno | Terminada |
| SCRUM-83 · Ver listado de servidores desde backoffice | 2 | Tomás | Tomás | Terminada |
| SCRUM-85 · Ver listado de usuarios con filtros | 2 | Bruno | Tomás, Bruno | Terminada |

*Total: 104 puntos.*


### 2.3 Historias optativas

**Usuarios**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-21 · Login con proveedor federado | 5 | Felipe | Felipe | En curso |
| SCRUM-23 · Autenticación de dos factores (2FA) | 5 | Felipe | Felipe | Terminada |

**Perfil**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-26 · Visualización de perfil público | 2 | Felipe | Felipe | Terminada |
| SCRUM-27 · Estado de actividad | 5 | Felipe | Felipe | En curso |

**Servidores**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-32 · Administrar configuración del servidor | 3 | Franco | Franco | Terminada |
| SCRUM-34 · Eliminar servidor | 5 | Franco | Franco | Terminada |

**Canales**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-40 · Reordenar canales | 2 | Franco | Franco | Terminada |

**Mensajería**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-44 · Editar mensaje | 3 | Luis | Luis | Terminada |
| SCRUM-45 · Eliminar mensaje | 3 | Luis | Luis | Terminada |
| SCRUM-47 · Menciones | 5 | Luis | Luis | En curso |
| SCRUM-48 · Adjuntar archivos en mensajes | 5 | Franco | Franco | En curso |
| SCRUM-49 · Reacciones con emoji | 3 | Luis | Luis | En curso |
| SCRUM-50 · Buscar mensajes | 5 | Franco | Franco | En revisión |

**Canal de Voz**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-56 · Indicador de quién está hablando | 3 | Bruno | Bruno | Terminada |
| SCRUM-57 · Silenciar a otro participante localmente | 2 | Bruno | Bruno | Terminada |
| SCRUM-59 · Video en llamada | 8 | Bruno | Bruno | En revisión |

**Roles y Permisos**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-64 · Eliminar rol | 3 | Milton | Milton | Terminada |
| SCRUM-65 · Reordenar jerarquía de roles | 3 | Milton | Milton | En curso |
| SCRUM-66 · Sobrescribir permisos de un rol en un canal específico | 5 | Milton | Milton, Luis | Pendiente |
| SCRUM-67 · Ver miembros por rol | 2 | Luis | Luis | Terminada |

**Moderación**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-68 · Expulsar miembro del servidor | 3 | Bruno | Bruno | Terminada |
| SCRUM-71 · Silenciar temporalmente a un miembro | 5 | Bruno | Bruno | En revisión |
| SCRUM-72 · Ver registro de auditoría de moderación | 3 | Milton | Milton | Pendiente |
| SCRUM-74 · Filtro automático de palabras prohibidas | 3 | Tomás | Tomás | En revisión |

**Notificaciones**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-77 · Silenciar notificaciones de un canal o servidor | 3 | Luis | Luis | En curso |
| SCRUM-78 · Configurar preferencias de notificación | 3 | Luis | Luis | En curso |

**Administración**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-84 · Eliminar servidor desde backoffice | 5 | Tomás | Tomás | Terminada |
| SCRUM-86 · Suspender servidor completo | 5 | Tomás | Tomás | Terminada |

**Métricas**

| Historia | Puntos | Responsable | Participaron | Estado |
| --- | --- | --- | --- | --- |
| SCRUM-92 · Estado de la plataforma e incidentes | 5 | Tomás | Tomás | En revisión |

*Total: 112 puntos.*


---

## 3. Arquitectura y por qué

Esta sección describe la arquitectura con el modelo **4+1 vistas** de Philippe Kruchten. Cada decisión importante apunta a su ADR (`docs/adr`). La sección 3.7 junta los «por qué» que atraviesan las vistas.

### 3.1 Principios que guiaron el diseño

1. **Cada servicio es dueño de sus datos.** Ningún servicio accede a la base de otro. Lo que necesita saber del resto lo recibe por eventos y lo guarda en su propia base.
2. **Un solo punto de entrada.** Los clientes hablan con el gateway; los servicios no se exponen a internet (ADR-0009).
3. **Sin comunicación sincrónica entre servicios.** Se evaluó y se rechazó (ADR-0004). Donde hace falta un dato de otro servicio, se replica por evento.
4. **Los eventos se publican después de confirmar** el cambio en la base del servicio dueño, y se consumen con **al menos una entrega** (puede repetirse), de modo que los consumidores son idempotentes.
5. **Lo más barato que cumpla.** Varias decisiones de infraestructura priorizan costo sobre durabilidad y lo asumen explícitamente (sección 6).

### 3.2 Vista de escenarios (casos de uso y contexto)

**Contexto del sistema.** Discordia tiene dos tipos de personas usuarias —quienes usan la plataforma y el staff que la administra— y se apoya en cuatro servicios externos: **LiveKit Cloud** (audio y video), **Brevo** (correos de recupero de contraseña), **Google Identity** (inicio de sesión federado) y **Cloudinary** (archivos adjuntos).

![Figura 1 — Contexto del sistema](diagramas/01-contexto.png)

**Casos de uso.** Se agrupan por quién los usa. La persona usuaria cubre cuenta, servidores, mensajería, voz y avisos; quien administra un servidor gestiona roles y moderación; el staff opera desde el backoffice.

![Figura 2 — Casos de uso por tipo de persona](diagramas/11-casos-de-uso.png)

Tres escenarios recorren todas las vistas y se detallan en la vista de procesos (3.4):

1. **Iniciar sesión y abrir el WebSocket** (con segundo factor).
2. **Enviar un mensaje** con dos instancias de `chat` conectadas.
3. **Unirse a un canal de voz y perder el permiso en pleno llamado.**

### 3.3 Vista lógica (piezas y datos)

Qué componentes existen y a quién pertenece cada dato.

![Figura 3 — Contenedores](diagramas/02-contenedores.png)

**API Gateway** (Go). Es la puerta de entrada y no tiene base de datos de dominio. Valida el **JWT**, consulta en **Redis** si el token fue revocado (ADR-0010), aplica **rate limit** por ruta (token bucket), un **circuit breaker** por servicio destino (se abre a las 5 fallas y espera 30 segundos), **reintenta solo métodos seguros**, escribe **logs estructurados** con el `X-Correlation-Id` y hace de proxy HTTP y WebSocket. Las rutas viven en un archivo de configuración (`configs/routes.yaml`), no en el código. El gateway tiene un único handler propio: la emisión del **ticket del WebSocket**.

**identity** (Python, FastAPI, PostgreSQL, Redis). Usuarios, sesiones y refresh tokens, perfiles, **2FA con TOTP** y códigos de recupero, recupero de contraseña (correo por Brevo), inicio de sesión con Google, suspensión de cuentas y el estado de la plataforma con sus incidentes.

**community** (Python, FastAPI, PostgreSQL). Servidores, categorías, canales, miembros, **roles y permisos**, invitaciones, baneos, silencios temporales, transferencia de propiedad y la suspensión o baja de servidores. Absorbió la moderación que el plan original asignaba a un servicio `mod` (ADR-0011).

**chat-and-real-time** (Go, MongoDB, varias instancias). Mensajes (con edición, borrado y reacciones), estado de lectura, preferencias de aviso, el **hub de WebSocket** y la **voz** (salas y sesiones sobre LiveKit). Es el único servicio que **consume eventos** de los otros dos.

**pubsub** es una **librería compartida** (Go y Python) que encapsula el cliente de RabbitMQ: el sobre del evento, la publicación, los consumidores con reintentos y la cola de mensajes muertos.

**Quién es dueño de qué.** Esta es la regla central de la arquitectura:

![Figura 4 — Propiedad de los datos](diagramas/03-vista-logica.png)

`chat` necesita saber, en cada mensaje, si la persona es miembro activo, si su rol incluye `SEND_MESSAGES`, si está silenciada y si el servidor sigue activo. Esos datos pertenecen a `community` e `identity`. En lugar de preguntárselos por la red cada vez, `chat` guarda una **proyección local de autorización** en sus colecciones (`memberships`, `channels`, `suspendedServers`, `deletedServers`), que se mantiene al día con los eventos. Por eso el chat sigue autorizando aun si `community` está caído. El costo es la **consistencia eventual**: un permiso quitado puede tardar unos instantes en aplicarse (sección 6).

**Modelo de datos de `community`.** Es el modelo relacional más rico del sistema. Las columnas que referencian personas (`owner_id`, `user_id`) apuntan a `identity` **sin clave foránea**, porque son bases distintas:

![Figura 5 — Modelo de datos de community](diagramas/04-modelo-community.png)

Los permisos de un rol son un **bitmask entero** (ADR-0011): un rol es un número, y comprobar un permiso es una operación de bits. El mismo bitmask viaja en los eventos, así que `chat` puede evaluarlo sin consultar nada.

**Contratos.** Cada servicio expone su API bajo `/api/v1/` y la documenta en un contrato **OpenAPI** que vive en el repositorio `docs`. Todas las respuestas siguen la misma convención: éxito con `{ "data": ... }`, errores como `application/problem+json` (RFC 7807) con título y detalle en español, fechas en UTC y UUID v4 para las entidades.

### 3.4 Vista de procesos (comunicación y concurrencia)

Qué ocurre **en tiempo de ejecución**: qué es sincrónico, qué viaja por eventos y qué corre en paralelo.

- **Sincrónico, del cliente al gateway y de este a los servicios** (ADR-0009). Es un proxy: el gateway no orquesta ni compone respuestas.
- **Asincrónico, entre servicios, por RabbitMQ** (ADR-0003). El servicio dueño del dato publica el evento **después de confirmar** el cambio; quien lo necesita lo consume.

**Topología del bus.** Hay un único exchange *topic* durable, `discordia.events`, con claves `<dominio>.<entidad>.<acción>`. Hay dos tipos de colas, y la diferencia es deliberada:

![Figura 6 — Topología de eventos](diagramas/05-topologia-eventos.png)

- **Colas compartidas** (`chat.community-projection`, `chat.voice-access`): todas las instancias de `chat` consumen de la misma cola y RabbitMQ reparte, de modo que **cada evento lo procesa una sola instancia**. Sirven para actualizar la proyección y cortar sesiones de voz, trabajos que no deben repetirse.
- **Colas exclusivas por instancia** (mensajes, reacciones, participantes de voz, avisos de interfaz): cada instancia crea su propia cola temporal y recibe **todos** los eventos. Sirve para el fan-out: cada instancia reenvía el evento a las conexiones WebSocket que ella sostiene.

Todos los consumidores confirman a mano (`ack`) recién después de procesar, reintentan con espera creciente y, agotados los intentos, mandan el mensaje a una cola de mensajes muertos. Como la entrega es *al menos una vez*, cada consumidor es **idempotente**: descarta un evento ya visto por su `eventId` o más viejo que el último aplicado (`lastEventAt`). Todos los eventos usan el mismo sobre (`eventId`, `eventType`, `eventVersion`, `occurredAt`, `correlationId`, `causationId`, `producer`, `data`); el catálogo completo está en `docs/arquitectura/eventos.md`.

**WebSocket.** Cada persona abre **un solo socket** que multiplexa todos sus canales (ADR-0008). Por él viajan los mensajes y también los **avisos de interfaz** —no leídos, preferencias, participantes de voz, invalidaciones— en lugar de que el cliente consulte periódicamente (ADR-0017 y ADR-0019). Los frames son `message.send`, `message.ack`, `message.created`, `mention`, `message.updated`, `message.deleted`, reacciones, `read-state.updated`, `notification-settings.updated` y `voice-participants.updated`.

**Escenario 1 — Iniciar sesión y abrir el WebSocket.** Un navegador no puede enviar el encabezado `Authorization` al abrir un WebSocket, y poner el JWT en la URL lo dejaría en los logs. Por eso el cliente pide un **ticket de un solo uso** (vence a los 30 segundos y se borra al canjearse) y lo manda en la URL (ADR-0018). El inicio de sesión con 2FA no abre sesión hasta validar el código TOTP, con protección anti-repetición.

![Figura 7 — Inicio de sesión, 2FA y apertura del WebSocket](diagramas/06-escenario-login-websocket.png)

**Escenario 2 — Enviar un mensaje con dos instancias.** `chat` valida el texto (hasta 2000 caracteres), autoriza con su proyección y guarda el mensaje en MongoDB con un índice único por `clientMessageId`, lo que hace idempotente el reintento del cliente. Recién después publica `chat.message.sent`. Cada instancia lo recibe en su cola exclusiva y reenvía solo a las conexiones suscriptas al servidor y con permiso `VIEW_CHANNEL`. **Si RabbitMQ cae, el mensaje ya está guardado**: la persona que no lo recibió en vivo lo recupera por el historial al reconectarse.

![Figura 8 — Envío de un mensaje](diagramas/07-escenario-mensaje.png)

**Escenario 3 — Voz y revocación de permisos.** El cliente pide un token de sala (vence a los 10 minutos), `chat` autoriza con la proyección y el audio y video van **directo del cliente a LiveKit**. LiveKit avisa los ingresos y salidas con un webhook firmado, que `chat` convierte en un evento de participantes. Si más tarde `community` le quita el permiso `CONNECT` a esa persona o la banea, publica el evento después de confirmar el cambio: `chat` **corta la sesión en LiveKit** y actualiza su proyección para rechazar nuevos tokens.

![Figura 9 — Voz y revocación de permisos](diagramas/08-escenario-voz-permisos.png)

**Resiliencia y seguridad en ejecución.**

- *Circuit breaker y reintentos:* el gateway deja de llamar a un servicio que falla y reintenta solo métodos seguros, para no duplicar una escritura.
- *Revocación de JWT con Redis* (ADR-0010): si Redis no responde, el gateway **sigue sirviendo** en lugar de bloquear a todo el mundo (*fail-open*); es una decisión consciente de disponibilidad sobre seguridad estricta.
- *Rate limit* por IP y por cuenta en login, 2FA y recupero (ADR-0018). El recupero de contraseña **siempre responde 202**, exista o no la cuenta, para no revelar quién está registrado.
- *Salud:* cada servicio expone `/livez` y `/readyz`; el balanceador usa `/readyz`.

### 3.5 Vista de desarrollo (código, build y entrega)

Cada servicio vive en su **propio repositorio** de la organización `Discordia-Grupo-16`. Esto fuerza los límites entre servicios.

![Figura 10 — Repositorios, integración continua y despliegue](diagramas/09-vista-desarrollo.png)

| Repositorio | Contenido |
| --- | --- |
| `api-gateway` | Go. Auth, rate limit, circuit breaker, proxy |
| `identity`, `community` | Python + FastAPI + PostgreSQL, migraciones con Alembic |
| `chat-and-real-time` | Go + MongoDB |
| `pubsub` | Cliente del bus, en Go y en Python |
| `web-app` | Monorepo npm: `apps/web`, `apps/backoffice`, `apps/mobile` y los paquetes `api`, `core` y `ui` |
| `docs` | ADRs, contratos OpenAPI, arquitectura, procesos y entregas |
| `discordia-ci` | Workflows reutilizables de CI |

**Dos lenguajes de backend** (ADR-0001, opción B): Go para lo que sostiene conexiones y carga concurrente (gateway y chat), y Python con FastAPI para el modelo de negocio con base relacional (identity y community).

**Estructura del front.** El monorepo está en capas con dependencias en un solo sentido: `shared → features → app`. La regla está **forzada por ESLint**, de modo que una importación en el sentido contrario rompe el lint. Web y mobile comparten los paquetes `api` (cliente tipado de los contratos), `core` y `ui`.

**Integración continua.** Todos los repositorios llaman a workflows reutilizables de `discordia-ci` (versionados como `@v1`), así que las reglas son iguales en todos: lint, tests, **cobertura mínima del 70 %** como compuerta, `govulncheck` y `gosec` para Go y **gitleaks** para detectar secretos en todos. El flujo de trabajo es: una historia = un pull request a `develop` con review de otra persona; merge commit; los *tags* anotados (`x.y.z`) disparan el despliegue.

**Pruebas.** Cada repositorio tiene tests unitarios; `chat-and-real-time` y `pubsub` además tienen pruebas de integración contra MongoDB y RabbitMQ reales. El detalle está en la sección 5.3.

### 3.6 Vista física (despliegue)

Todo el backend corre en **AWS, región us-east-1**, definido con **Terraform** (`docs/infra/terraform`). Los clientes web y backoffice se sirven desde **Vercel**; la app mobile se compila con **EAS Build** como APK y se adjunta al release de GitHub.

![Figura 11 — Despliegue en AWS](diagramas/10-vista-fisica-aws.png)

- **Red.** Una VPC con dos subredes públicas y **sin NAT Gateway** (ADR-0013): el NAT tiene costo fijo mensual y el presupuesto no lo admitía. La seguridad la dan los *security groups*: el balanceador acepta 80 y 443 desde internet, el gateway solo recibe tráfico del balanceador (8080), los servicios internos solo del gateway y las bases solo de sus servicios.
- **Entrada.** Un Application Load Balancer con certificado ACM para `discordia-g16.me`; el puerto 80 redirige a HTTPS; el *health check* usa `/readyz`.
- **Cómputo.** ECS Fargate (`discordia-cluster`), con descubrimiento de servicios por **Cloud Map** (`discordia.local`). Autoescalado por CPU al 70 %: gateway 1–3 tareas, identity 1–3, community 1–3 y **chat 2–5** (el único con mínimo de dos instancias, porque es el servicio que sostiene las conexiones).
- **Datos.** PostgreSQL, MongoDB, Redis y RabbitMQ corren **como contenedores en Fargate, sin disco persistente** (ADR-0014). Es la decisión más riesgosa de la infraestructura y se asume explícitamente: reiniciar un contenedor de base pierde sus datos (sección 6).
- **Configuración.** Los secretos están en **SSM Parameter Store** y la configuración en un archivo `.env` por servicio en **S3** (ADR-0015); las tareas los leen al arrancar.
- **Entrega continua.** Los workflows de despliegue se disparan con un *tag*: construyen la imagen, la suben a **ECR** autenticándose con **OIDC** (sin claves de AWS guardadas en GitHub) y fuerzan un nuevo despliegue en ECS.
- **Observabilidad.** Logs estructurados a **CloudWatch Logs**.
- **Entorno local.** `docs/infra/docker-compose*.yaml` levanta todo el sistema, con LiveKit en modo desarrollo para no usar cuentas ni cuota de la nube.

### 3.7 Por qué esta arquitectura

**De siete servicios a tres más el gateway** (ADR-0001, ADR-0011). El plan inicial tenía siete servicios (`identity`, `community`, `mod`, `chat`, `notifications`, `metrics`, `monetization`). Al diseñar permisos vimos que la moderación y los roles no se podían separar de la membresía sin que cada acción cruzara servicios, así que `mod` se fundió en `community`. `notifications`, `metrics` y `monetization` pertenecían a funcionalidades optativas que no elegimos (sección 2.1). Esto implicó menos infraestructura y eventos.

**Gateway como proxy sincrónico en lugar de orquestador por eventos** (ADR-0002 → ADR-0009). El diseño original hacía que el gateway publicara al bus y no llamara a los servicios. Resultó innecesariamente complejo para operaciones que necesitan una respuesta inmediata. Se simplificó a un proxy y los eventos quedaron para lo que realmente es asincrónico: avisar a otros servicios lo que ya ocurrió.

**RabbitMQ y no Kafka o Redis** (ADR-0003). Cubre con una sola pieza los dos casos que teníamos: eventos de dominio durables y fan-out efímero entre instancias. Kafka ofrecía un rendimiento que el proyecto no necesita y un costo de operación que sí lo afectaba; Redis obligaba a elegir entre perder eventos o construir la durabilidad a mano.

**La proyección de autorización en `chat`** en lugar de consultar a `community`. Elimina una dependencia sincrónica en el camino más caliente del sistema (cada mensaje) y mantiene el chat vivo si `community` falla. Lo pagamos con consistencia eventual y con la obligación de mantener bien los eventos.

**LiveKit Cloud en lugar de un servidor de medios propio** (ADR-0005). La consigna evalúa que la voz funcione, no que se implemente a bajo nivel. Un servicio gestionado liberó semanas en la épica de mayor riesgo técnico, no exige abrir puertos UDP en nuestra red y deja una salida barata (LiveKit de código abierto usa los mismos SDK).

**AWS con contenedores para todo** (ADR-0006, ADR-0013, ADR-0014, ADR-0015). Se eligió AWS por ser un estándar de la industria y por los créditos educativos. De ahí en adelante, **cada decisión de infraestructura priorizó el costo**: subredes públicas en vez de NAT, bases en contenedores en vez de RDS, configuración en S3 en vez de servicios gestionados. Son decisiones coherentes entre sí y cada una tiene su contracara documentada en la sección 6.

**Un socket por persona** (ADR-0008, ADR-0017, ADR-0019). Evita que el cliente haga polling y reduce conexiones. Es la razón por la que `chat` es el único servicio con estado de conexión y el que más instancias necesita.

### 3.8 Consistencia distribuida y fallos parciales

La consigna pide que un flujo que toca varios servicios no deje estados inconsistentes si uno de ellos falla. En Discordia acotamos el problema gracias a una regla de diseño fundamental que es que **ninguna operación abarca dos servicios dentro de una misma transacción**. Cada dato lo escribe un único dueño en su propia base (sección 3.3) y los demás se enteran por un evento.

Las decisiones están repartidas entre los ADR-0003, 0004 y 0009 y en el catálogo `docs/arquitectura/eventos.md`.

**1. Primero se confirma, después se avisa:** El servicio dueño guarda el cambio en su base y recién entonces publica el evento. **Ejemplo:** En `chat` el mensaje se persiste en MongoDB antes de publicar `chat.message.sent`, si RabbitMQ no responde, el mensaje igual existe y se recupera por el historial.

**2. Los consumidores toleran duplicados:** El bus entrega *al menos una vez*, así que un mismo evento puede llegar dos veces. Cada handler es idempotente porque las proyecciones comparan el `occurredAt` del evento con la marca `lastEventAt` de cada documento y aplican el cambio solo si es más nuevo (`applyIfNewer`). Las altas usan `$setOnInsert` o una restricción única, y el conflicto se trata como éxito.

**3. Los consumidores toleran el desorden:** RabbitMQ no garantiza orden entre eventos de entidades distintas, y con una cola compartida tampoco dentro de una misma entidad. La misma marca `lastEventAt` resuelve el caso con un evento atrasado de suspensión que no vuelve a bloquear un servidor que ya fue reactivado. Los eventos de avisos de interfaz son aún más simples, porque un duplicado solo provoca que el cliente vuelva a pedir el dato.

**4. El reintento del cliente no duplica:** Cada mensaje lleva un `clientMessageId` generado por quien lo envía. `chat` tiene un índice único sobre `{channelId, clientMessageId}`: si el cliente reenvía un mensaje cuyo `ack` se perdió, el servidor no lo inserta de nuevo y responde con el que ya existe. Las operaciones de moderación (`PUT` y `DELETE` de baneos, silencios y roles) son idempotentes por contrato: repetirlas deja el mismo estado.

**5. Se distingue el fallo transitorio del permanente:** Reintentar lo que puede arreglarse solo y derivar lo que no:

| Qué falla | Tipo | Qué hace el sistema |
| --- | --- | --- |
| Un consumidor no puede procesar un evento (por ejemplo, la base no responde) | Transitorio | Reintenta 3 veces con espera exponencial (200 ms, 400 ms, 800 ms, con jitter). Si se agotan, el evento va a la cola de mensajes muertos |
| Un evento mal formado o que el handler declara irrecuperable | Permanente | Va directo a la cola de mensajes muertos, sin reintentar |
| El gateway no logra conectarse a un servicio | Transitorio | Reintenta solo `GET` y `DELETE`; no reintenta `POST` ni `PATCH`, porque podría crear dos veces el recurso |
| Un servicio falla repetidamente | Persistente | Tras 5 fallas el *circuit breaker* se abre durante 30 segundos y el gateway responde `503` sin esperar |
| El cliente no recibe el `ack` de un mensaje en 10 segundos | Transitorio | El mensaje queda marcado como no enviado y la persona puede reintentarlo; el mismo `clientMessageId` evita duplicados |
| Redis no responde al consultar la revocación de un token | Decisión de diseño | El gateway sigue sirviendo (*fail-open*, ADR-0010) |

**Un ejemplo completo:** Banear a una persona inicia `community` cuando guarda el baneo en PostgreSQL y publica `community.member.left`. `chat` recibe el evento por dos colas: la compartida actualiza la proyección (los próximos mensajes y tokens de voz se rechazan) y la de acceso a voz corta la sesión en LiveKit. Si el evento se demora, la persona sigue conectada unos instantes pero no puede reingresar; si se duplica, el segundo procesamiento no cambia nada; si llega después de un nuevo ingreso, la marca `lastEventAt` lo descarta.

**Qué no cubre este diseño.** Hay una ventana entre el *commit* y la publicación: `identity` y `community` publican en modo *mejor esfuerzo*, es decir que si la publicación falla después de confirmar el cambio, el error se registra en el log con su `eventId` y su `correlationId`, pero el evento no se reenvía. El efecto es una proyección de `chat` desactualizada hasta el siguiente evento de esa misma entidad. El ADR-0009 anticipó el remedio, un *outbox* transaccional en los servicios Python, y también un `Idempotency-Key` para los `POST`; ninguno de los dos se implementó. Tampoco hay un proceso que reconstruya la proyección completa ni alguien que vigile la cola de mensajes muertos: un evento que llega ahí requiere intervención manual. Son los riesgos de la sección 6 y los primeros candidatos de mejora técnica.

---

## 4. Decisiones de arquitectura

El texto completo de cada decisión, con sus alternativas, está en `docs/adr`. Esta tabla las resume.

| ADR | Decisión |
| --- | --- |
| 0001 | Dos lenguajes de backend: Go (gateway, chat) y Python + FastAPI (identity, community) |
| 0002 | API Gateway como único punto de entrada |
| 0003 | RabbitMQ como bus de eventos y de fan-out entre instancias |
| 0004 | Comunicaciones sincrónicas entre servicios |
| 0005 | LiveKit Cloud para el canal de voz |
| 0006 | AWS como cloud y GitHub Actions como CI/CD |
| 0007 | Gestión de secretos (nunca llegó a una decisión) |
| 0008 | Proxy WebSocket del gateway hacia `chat` |
| 0009 | El gateway resuelve las requests como proxy sincrónico |
| 0010 | Revocación de JWT con Redis, *fail-open* |
| 0011 | Roles y permisos en `community`, con bitmask propagado por evento; absorbe `mod` |
| 0012 | Permisos por canal como excepción al modelo de 0011 |
| 0013 | Subredes públicas, sin NAT, para reducir costos |
| 0014 | Bases de datos como contenedores en ECS Fargate |
| 0015 | Secretos en SSM y configuración en S3 |
| 0017 | Eventos de interfaz por el WebSocket en vez de polling |
| 0018 | Recupero de contraseña, 2FA y ticket de un solo uso del WebSocket |
| 0019 | Suscripción a avisos separada de la de mensajes |

Los repositorios `identity`, `community` y `api-gateway` tienen además ADR propios del servicio.

---

## 5. Requisitos no funcionales y calidad

### 5.1 Cumplimiento de los requisitos de la consigna

| Requisito | Cómo se cumple | Dónde se ve |
| --- | --- | --- |
| Al menos dos lenguajes de backend | Go y Python | ADR-0001 |
| Base relacional y base documental | PostgreSQL (identity, community) y MongoDB (chat) | Sección 3.3 |
| Comunicación asincrónica por pub/sub | RabbitMQ con la librería `pubsub` | ADR-0003, `eventos.md` |
| Entrega al menos una vez e idempotencia | `eventId` + `lastEventAt`; índice único por `clientMessageId` | Sección 3.4 |
| Escalado horizontal con estado compartido | `chat` en 2–5 instancias; fan-out por colas exclusivas | Sección 3.4 y 3.6 |
| Salud de los servicios | `/livez` y `/readyz` en todos; el balanceador usa `/readyz` | Sección 3.6 |
| Logs estructurados con correlación | `X-Correlation-Id` propagado desde el gateway | Sección 3.3 |
| Rate limit | Token bucket por ruta en el gateway; límites por IP y cuenta en login | Sección 3.3 y 3.4 |
| Resiliencia ante fallas | Circuit breaker, reintentos solo seguros, mensaje persistido antes del evento | Sección 3.4 |
| Seguridad de acceso | JWT con revocación, 2FA, ticket de WebSocket, recupero que no filtra cuentas | Sección 3.4 |
| Sin secretos en el repositorio | `gitleaks` en la integración continua; SSM + S3 | ADR-0015 |
| Cobertura mínima del 70 % | Compuerta en los workflows reutilizables | Sección 5.2 |
| Despliegue en la nube, reproducible | Terraform + GitHub Actions + OIDC | Sección 3.6 |
| Cliente móvil | App Expo, APK por EAS Build | Sección 3.5 |
| Consistencia ante fallos parciales | Evento después del *commit*, consumidores idempotentes, reintentos y cola de mensajes muertos | Sección 3.8 |
| Pruebas de integración | `chat` con dos instancias reales, MongoDB y RabbitMQ; `pubsub` contra el broker | Sección 5.3 |
| Resiliencia en la capa de presentación | Estados de carga y error, reintentos, reconexión del WebSocket y reenvío idempotente | Sección 5.6 |

### 5.2 Cobertura e integración continua

Los workflows de `discordia-ci` exigen **70 % de cobertura** en cada servicio de backend y bloquean el merge si baja de ese valor. Para los clientes (`web-app`) el piso es del **50 % de líneas**, porque la consigna fija el 70 % solo para los servicios backend. Además ejecutan los análisis de seguridad indicados en 3.5.

Los porcentajes son los del último *run* verde de la integración continua sobre `develop` al 03/12/2026. La columna de tests cuenta las funciones de prueba del repositorio, sin los subcasos de las tablas de datos.

| Repositorio | Cobertura (último CI verde en `develop`) | Tests |
| --- | --- | --- |
| `api-gateway` | 87,1 % | 167 |
| `identity` | 96,3 % | 302 |
| `community` | 95,6 % | 498 |
| `chat-and-real-time` | 89,2 % | 676 |
| `pubsub` | 92,4 % en Go y 99,2 % en Python | 91 en Go y 98 en Python |
| `web-app` | web 80,4 %, móvil 77,9 %, paquete `api` 89,5 % (líneas). | 1763 casos en 190 archivos de prueba |

### 5.3 Pruebas más allá de la cobertura

**Pruebas de integración.** Hay dos conjuntos que corren contra infraestructura real y no contra simulaciones:

- **`chat-and-real-time`** levanta, con *testcontainers*, **dos instancias reales** del servicio (cada una con su hub, su conexión al bus y su servidor HTTP y WebSocket) contra un MongoDB y un RabbitMQ también reales. Los casos entran por donde entra un cliente (un frame `message.send` por WebSocket) y verifican de punta a punta la autorización contra la proyección, la persistencia, el `ack` al emisor y la llegada del evento a la otra instancia. Cubren el envío de mensajes, la edición, el borrado, las reacciones, las menciones a personas y a roles, el estado de lectura, las preferencias de notificación, la eliminación de un servidor y una **desconexión abrupta** (el sistema sigue estable y el mensaje queda guardado). Es la prueba directa del requisito de escalado horizontal.
- **`pubsub`** prueba el cliente del bus contra un RabbitMQ real (`make test-integration`) y tiene una prueba de **interoperabilidad Go ↔ Python**: cada cliente lee los sobres que emitió el otro desde archivos de ejemplo compartidos, de modo que si cualquiera de los dos cambia la forma del JSON, los dos conjuntos de pruebas fallan en el mismo cambio. El caso que más importa es la precisión de `occurredAt` (nanosegundos en Go, microsegundos en Python).

Los workflows reutilizables de `discordia-ci` pueden levantar un MongoDB o un RabbitMQ como servicio del *job* (`needs-mongo`, `needs-rabbitmq`) para que estas pruebas no se salten en silencio en la integración continua. Los servicios Python (`identity` y `community`) prueban sus endpoints contra un PostgreSQL real de prueba; el bus y Redis se simulan, así que no tienen pruebas contra un broker real.

**Verificación de contratos.** Los contratos OpenAPI son la fuente de verdad (sección 3.3): están en `docs/arquitectura/contratos` y `chat-and-real-time` mantiene además su `openapi.yaml`. Los servicios Python generan también su propia documentación interactiva con FastAPI. Pero **no hay verificación automática entre el contrato y la implementación** (Schemathesis, Dredd o Pact). La coherencia se cuida por proceso: el contrato se corrige en el mismo pull request que detecta una diferencia.

### 5.4 Pruebas de carga (k6)

**Herramienta.** Se utilizó K6 para las pruebas, herramienta en la cual se definen escenarios a ejecutar y se crean VUs (Virtual Users) escalonadamente, según los *stages* configurados, los cuales ejecutan los escenarios definidos constantemente.

**Escenarios ejecutados.** Los escenarios probados fueron Registro, Inicio de Sesión y envío de mensajes de múltiples usuarios dentro de un servidor.

**Registro.** Para este caso se realizaron pruebas con dos versiones del microservicio Identity, una en la cuál se utilizaron los parámetros de Argon2 para PasswordHash por defecto, y un segundo caso donde se relajaron los parámetros utilizados para alivianar el consumo de CPU a la hora de hashear las contraseñas.

- Stages definidos: 0-20 VUs en 1m, 20-40 VUs en 1m, 40-50 VUs en 1m, 50-0 VUs en 1m.
- Observaciones: Cuando se utilizaron los parámetros por defecto de Argon2, el consumo de CPU se disparó por encima del 98%, mientras que al utilizar los parámetros más relajados el servicio no superó el 80% de uso de CPU, logró responder a más peticiones y en un menor tiempo promedio. En ninguno de los casos hubo errores en las respuestas ni caídas del servicio.

| Escenario | Requests totales | Avg. Req. Duration | Med. Req. Duration | P(95) |
| --- | --- | --- | --- | --- |
| Registro Argon2 Default | 1505 | 3.43s | 3.2s | 7.91s |
| Registro Argon2 Relajado | 5052 | 300.23ms | 237.48ms | 603.54ms |

**Inicio de Sesión.** Al igual que en el caso de Registro, se realizaron pruebas tanto con Argon2 por defecto, como con parámetros relajados para comparar. Los tiempos de respuesta y consumo de CPU no variaron entre ambas pruebas, no se detectó la causa de esto.

- Stages definidos:
  - 0-20 VUs en 1m, 20-40 VUs en 1m, 40-50 VUs en 1m, 50-0 VUs en 1m.
  - 0-10 VUs en 1m, 10-0 VUs en 1m. (Solo Argon2 relajado)
- Observaciones: Los tiempos de respuesta, cantidad de peticiones y uso de CPU no varió entre las dos pruebas, en ninguno de los casos hubo errores en las respuestas ni caídas del servicio.

| Escenario | Requests totales | Avg. Req. Duration | Med. Req. Duration | P(95) |
| --- | --- | --- | --- | --- |
| Inicio de Sesión Argon2 Default | 1501 | 3.42s | 3.33s | 8.01s |
| Inicio de Sesión Argon2 Relajado | 1505 | 3.41s | 3.23s | 7.81ms |
| Inicio de Sesión Argon2 Relajado (Stage 0-10, 10-0) | 425 | 496.03ms | 446.62ms | 771.15ms |

**Envío de mensajes.** Utilizando el Argon2 relajado, se corrió un escenario donde un usuario se registra, accede a un servidor mediante una invitación y envía 5 mensajes en el canal general, los cuales le deben llegar al resto de usuarios conectados.

- Stages definidos: 0-20 VUs en 30s, 20-40 VUs en 1m, 40-50 VUs en 2m, 50-0 VUs en 30s.
- Observaciones: Los mensajes llegan correctamente y no hay latencias severas.

| Escenario | Conexiones totales | Mensajes enviados | ACK mensajes | WS connecting avg. | WS connecting P(95) | WS ACK latency avg. | WS ACK latency P(95) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Envío de mensajes en un servidor | 778 | 3890 | 3890 | 659.7ms | 676.25ms | 169.82ms | 181 ms |

### 5.5 Medición de Performance (APM)

**Herramientas utilizadas.**

- **ECS Metrics:** Dado que utilizamos ECS Fargate, contamos con acceso a métricas tanto de consumo de CPU como de utilización de memoria para cada uno de nuestros servicios desplegados, incluyendo bases de datos.
- **CloudWatch:** Almacenamos durante 7 días los logs de cada una de nuestras tareas lanzadas en Fargate, lo que permite tener un seguimiento de lo ejecutado por cada servicio y detectar las causas de los errores.

**Cuellos de botella detectados.**

- Analizando el consumo de CPU en ciertas funcionalidades, como es el hash de contraseñas o el hash en el caso del MFA, logramos identificar que los recursos asignados para ciertos servicios no estaban siendo suficientes y debíamos mejorarlos para la utilización en AWS.

### 5.6 Resiliencia en la capa de presentación

La consigna exige que la aplicación móvil, el cliente web y el backoffice manejen de forma explícita los errores y la latencia, y que una falla de red no deje la interfaz en un estado inconsistente ni sin aviso. La mayor parte de esa lógica no está repetida en cada aplicación: vive en los paquetes compartidos `@discordia/api` (cliente HTTP y cliente de WebSocket) y `@discordia/core` (estado del chat), de modo que web y móvil se comportan igual y cada aplicación solo decide cómo mostrarlo.

**Tiempo de espera en todas las llamadas.** Las tres aplicaciones crean su cliente HTTP con el mismo componente y un tiempo máximo de espera configurable (10 segundos por defecto). Una llamada que no responde termina en error en lugar de dejar la pantalla cargando para siempre.

**Renovación de sesión sin sacar a la persona.** Si el servidor responde `401`, el cliente renueva el token una sola vez y reintenta el pedido original. Si varios pedidos fallan a la vez, esperan la misma renovación en lugar de disparar una cada uno. La sesión se cierra solo cuando el servidor rechaza el *refresh token* (`401` o `403`): si la renovación falla porque no hay red, hubo un *timeout* o el servidor devolvió un error `5xx` o `429`, la sesión se conserva y el siguiente pedido vuelve a intentarlo. Cuando la sesión sí vence, una señal común lleva a la pantalla de inicio de sesión.

**Mensajes de error que dicen qué hacer.** Los errores del servidor (`problem+json`) se traducen a textos de interfaz propios y no se muestra el mensaje técnico. Por ejemplo, «No tenés permiso para escribir en este canal», «Este canal ya no existe», «No se pudo cargar el historial» o «Ese emoji no se puede usar», con textos distintos según el código de estado. Cuando el fallo puede ser pasajero, la pantalla ofrece un botón **«Reintentar»**; el botón aparece en más de treinta lugares de las tres aplicaciones (historial, carga de más mensajes, listados, guardado de preferencias, subida de archivos).

**Estados de carga.** Las listas y pantallas muestran un indicador de carga mientras esperan datos (lo usan unos treinta archivos de las aplicaciones) y un estado de error con reintento si la carga falla. El historial de un canal distingue tres casos: la carga inicial, la carga de mensajes anteriores y la actualización tras una reconexión.

**Mensajes en vuelo.** Un mensaje enviado aparece de inmediato como *enviando*. Si el servidor no confirma en 10 segundos queda como no enviado («No hubo respuesta del servidor»); si se corta la conexión, «Se perdió la conexión». Solo los fallos pasajeros se pueden reintentar: un mensaje rechazado por falta de permiso o por un canal inexistente fallaría de nuevo, así que no ofrece el botón. El reenvío usa el mismo `clientMessageId`, por lo que no puede duplicarse (sección 3.8). Si el servidor rechaza el texto (vacío o demasiado largo), este vuelve al campo de escritura en lugar de quedar como un mensaje fallido.

**Reconexión del WebSocket.** Ante una caída, el cliente reconecta con espera creciente (de 0,5 a 15 segundos) y pide un ticket nuevo en cada intento, porque cada ticket sirve una sola vez. Un banner informa el estado: «Conectando…», «Se perdió la conexión. Reconectando…» o «Desconectado». Los cierres que el servidor marca como definitivos (códigos 4400 a 4499, por ejemplo cuenta suspendida) **no se reintentan**: la aplicación decide qué hacer, normalmente cerrar la sesión. Al reconectar, el cliente recupera lo que se perdió: pide los mensajes posteriores al último que tenía (con un cursor, hasta 20 páginas), vuelve a consultar ediciones, borrados y reacciones ocurridos mientras estaba desconectado, y vuelve a pedir los datos que cambiaron cuando recibe un aviso de invalidación. La aplicación móvil cierra el socket a propósito al pasar a segundo plano y lo reabre al volver, sin mostrar «Desconectado» en el intervalo.

**Voz.** El adaptador de la llamada clasifica las fallas de conexión (por ejemplo, sin red) para mostrar un mensaje acorde en lugar de un error genérico.

### 5.7 Diseño y experiencia de usuario

Para las decisiones de UI/UX nos basamos plenamente en Discord, replicamos todo su estilo y usabilidad y tratamos de que los flujos sean similares manteniendo una coherencia a la hora de acceder a las distintas features con sus recorridos. Hicimos los primeros prototipos en Figma y en base a ese diseño construimos el resto de la página bajo la misma línea de diseño.

---

## 6. Riesgos

Cada decisión de la sección 4 tiene un costo. Los riesgos son **la cara negativa de esas decisiones**, asumida a conciencia.

| Decisión | Riesgo que se aceptó | Qué pasa si ocurre | Cómo se mitiga hoy |
| --- | --- | --- | --- |
| Bases de datos en contenedores sin disco (ADR-0014) | **Se pierden los datos** si el contenedor se reinicia o se redespliega | Se pierden cuentas, servidores y mensajes | Se priorizó el costo para la etapa de desarrollo. No hay mitigación en producción: el siguiente paso sería RDS y DocumentDB o Atlas |
| RabbitMQ en un solo contenedor sin persistencia (ADR-0003, 0014) | **Punto único de falla** del bus; los eventos en cola se pierden si cae | La proyección de `chat` deja de actualizarse y el fan-out en vivo se corta | El mensaje se guarda antes de publicarse y se recupera por historial; los consumidores reintentan |
| Proyección local de autorización (ADR-0011) | **Consistencia eventual**: un permiso quitado tarda unos instantes en aplicarse | Una persona baneada puede enviar un mensaje en esa ventana | Los eventos se publican después de confirmar; el corte de voz es por evento directo |
| Publicación del evento después del *commit*, sin *outbox* (ADR-0009, sección 3.8) | Si la publicación falla después de confirmar el cambio, el evento no se reenvía; solo queda en el log | `chat` autoriza con datos viejos hasta el siguiente evento de esa entidad | Reintentos del consumidor, cola de mensajes muertos e idempotencia cubren el procesamiento, no la publicación. No hay reconstrucción completa de la proyección |
| Subredes públicas sin NAT (ADR-0013) | Las tareas tienen IP pública; la seguridad depende de los security groups | Una regla mal puesta expone un servicio | Reglas por origen: cada capa solo acepta a la anterior |
| Revocación de JWT *fail-open* (ADR-0010) | Si Redis cae, **un token revocado sigue siendo válido** hasta que venza | Una sesión cerrada sigue operando un rato | Los tokens de acceso vencen por sí solos |
| Gateway único | Punto único de entrada | Si cae, cae todo el acceso | Autoescalado de 1 a 3 tareas, circuit breaker y health checks |
| Un socket por persona en `chat` (ADR-0008) | El estado de conexión vive en la instancia | Al reiniciar una instancia se cortan sus conexiones | El cliente se reconecta y recupera lo perdido por historial |
| LiveKit Cloud (ADR-0005) | Dependencia de un tercero y de su plan gratuito | Cuota agotada o caída del proveedor: no hay voz | Salida barata a LiveKit propio con los mismos SDK |
| Credenciales de terceros (Brevo, Cloudinary, Google) | Dependencia de servicios externos | Sin correos de recupero, sin adjuntos o sin login con Google | Los fallos no afectan el resto del sistema |
| Secretos en SSM y `.env` en S3 (ADR-0015) | Un `.env` mal subido filtra configuración | Exposición de datos de entorno | `gitleaks` en CI y barreras operativas del flujo de trabajo |
| Dos lenguajes de backend y seis personas | Mayor costo de contexto entre Go y Python | Reviews más lentos entre equipos | Convenciones comunes, contratos OpenAPI y la librería `pubsub` en ambos lenguajes |
| Documentación | `servicios.md` y `eventos.md` conservan referencias a servicios que no se construyeron (`mod`, `metrics`) | Quien lea la documentación se confunde | Esta sección y la 3.7 documentan el cambio; falta corregir esos archivos |

---

## 7. Cómo seguiría el proyecto

Si Discordia siguiera creciendo, estas son las cosas que sumaríamos pensando en quien la usa:

- **Mensajes directos**, para hablar con una persona sin pasar por un servidor, con **bloqueo** de usuarios.
- **Llamadas privadas** de voz y video uno a uno, y **compartir pantalla**.
- **Notificaciones en el celular** aunque la app esté cerrada, y un **centro de notificaciones** con historial.
- **Emojis personalizados** por servidor, para que cada comunidad tenga su identidad.
- **Plan Premium y puntos**: suscribirse, comprar puntos y usarlos para **potenciar un servidor** con beneficios visibles. Es el camino natural para que la plataforma se financie.
- **Reportar** mensajes y personas, con un **registro de auditoría** para quienes moderan.
- **Estadísticas para quienes administran un servidor**: actividad, crecimiento de miembros y exportación de datos; y para el staff, métricas globales de la plataforma.
- **Permisos por canal**, para canales solo de lectura o de acceso restringido.
- **Estado personalizado** y registro con PIN.

Y, más hacia adentro, lo que haría falta para que todo esto corra en serio: bases de datos con respaldo, un bus de mensajes con alta disponibilidad y monitoreo continuo con alertas.

---

## 8. Retrospectiva

En retrospectiva el equipo se llevó muchísimo aprendizaje de este proyecto como principal punto a destacar. El trabajo en equipo se fue construyendo y consolidando con las semanas, logramos armar un gran ambiente de trabajo en donde todos los integrantes estaban dispuestos a colaborar desde su rol, y también una vez terminadas sus tareas asignadas ofrecer ayuda al resto. A medida que íbamos pasando los sprints fuimos evolucionando el flujo de trabajo mediante la retrospectiva posterior y mejorándolo sustancialmente, logrando mejores resultados semana a semana. La comunicación fue uno de los puntos más fuertes, el canal principal (grupo de WhatsApp) nos permitió anunciar logros y features importantes, pedir datos necesarios de los demás e inclusive pedir ayuda en caso de ser necesario y siempre había un compañero respondiendo y ayudando. Al principio de cada sprint armamos un plan para el sprint general con la ayuda de la IA en donde establecemos los roles de cada integrante, el alcance, los objetivos tanto principales como ideales, y tratando de repartir equitativamente las responsabilidades, luego cada integrante se fue identificando en su rol lo cual facilitaba a quien pedirle que recurso. Este plan era compartido entre todos y debía ser aprobado para enviar al profe y en tal caso quedaba fijo durante el sprint. Este plan también facilitaba la retrospectiva siguiente donde cada uno ofrece su feedback y se retroalimentan para el siguiente sprint. Este trabajo para todos fue el proyecto extra-laboral más grande hasta el momento y por lo tanto haberlo llevado adelante de manera exitosa y sin contratiempos lo consideramos un gran logro grupal e individual, nos llevamos una gran experiencia de aprendizaje y un gran grupo de trabajo de personas comprometidas y proactivas.

---

## Anexo A. Mapa de la documentación entregable

La consigna pide README por repositorio, contratos de API, diagramas de arquitectura, ADR y la retrospectiva. Esta tabla indica dónde está cada pieza. Los enlaces apuntan a la rama `develop` de cada repositorio de la organización [Discordia-Grupo-16](https://github.com/Discordia-Grupo-16).

### A.1 README por repositorio

Los ocho repositorios tienen README con las instrucciones de instalación local.

| Repositorio | README | Otra documentación en el repositorio |
| --- | --- | --- |
| `api-gateway` | [README](https://github.com/Discordia-Grupo-16/api-gateway/blob/develop/README.md) | [AGENTS.md](https://github.com/Discordia-Grupo-16/api-gateway/blob/develop/AGENTS.md), [ADR-0001 del servicio](https://github.com/Discordia-Grupo-16/api-gateway/blob/develop/docs/adr/0001-api-gateway-as-single-entry-point.md) |
| `identity` | [README](https://github.com/Discordia-Grupo-16/identity/blob/develop/README.md) | [ADR-0001: proveedor de correo](https://github.com/Discordia-Grupo-16/identity/blob/develop/docs/adr/0001-proveedor-de-email.md) |
| `community` | [README](https://github.com/Discordia-Grupo-16/community/blob/develop/README.md) | [ADR-0001: posición de los roles nuevos](https://github.com/Discordia-Grupo-16/community/blob/develop/docs/adr/0001-posicion-de-los-roles-nuevos.md) |
| `chat-and-real-time` | [README](https://github.com/Discordia-Grupo-16/chat-and-real-time/blob/develop/README.md) | [Protocolo de tiempo real](https://github.com/Discordia-Grupo-16/chat-and-real-time/blob/develop/arquitectura/protocolo-tiempo-real.md), [openapi.yaml](https://github.com/Discordia-Grupo-16/chat-and-real-time/blob/develop/openapi.yaml), skills en `.claude/skills` |
| `pubsub` | [README](https://github.com/Discordia-Grupo-16/pubsub/blob/develop/README.md) | Skills de eventos, idempotencia y topología en `.claude/skills` |
| `web-app` | [README](https://github.com/Discordia-Grupo-16/web-app/blob/develop/README.md) | Skills de Expo y de testing en `.agents/skills` |
| `discordia-ci` | [README](https://github.com/Discordia-Grupo-16/discordia-ci/blob/main/README.md) | Workflows reutilizables en `.github/workflows` |
| `docs` | [README](https://github.com/Discordia-Grupo-16/docs/blob/develop/README.md) | [CONTRIBUTING](https://github.com/Discordia-Grupo-16/docs/blob/develop/CONTRIBUTING.md) |

### A.2 Contratos de API (OpenAPI)

| Contrato | Ubicación |
| --- | --- |
| API Gateway (reexpone los tres servicios bajo `/api/v1`) | [api-gateway.yaml](https://github.com/Discordia-Grupo-16/docs/blob/develop/arquitectura/contratos/api-gateway.yaml) |
| identity | [identity.yaml](https://github.com/Discordia-Grupo-16/docs/blob/develop/arquitectura/contratos/identity.yaml) |
| community | [community.yaml](https://github.com/Discordia-Grupo-16/docs/blob/develop/arquitectura/contratos/community.yaml) |
| chat-and-real-time (HTTP y frames de WebSocket) | [chat.yaml](https://github.com/Discordia-Grupo-16/docs/blob/develop/arquitectura/contratos/chat.yaml) y [openapi.yaml](https://github.com/Discordia-Grupo-16/chat-and-real-time/blob/develop/openapi.yaml) en el repositorio del servicio |
| Convenciones y divergencias conocidas | [README de contratos](https://github.com/Discordia-Grupo-16/docs/blob/develop/arquitectura/contratos/README.md) |
| Catálogo de eventos del bus | [eventos.md](https://github.com/Discordia-Grupo-16/docs/blob/develop/arquitectura/eventos.md) |

`identity` y `community` exponen además su documentación interactiva autogenerada por FastAPI en `/docs`.

### A.3 Registro de decisiones de arquitectura (ADR)

| Qué | Ubicación |
| --- | --- |
| Índice de todas las decisiones | [adr/README.md](https://github.com/Discordia-Grupo-16/docs/blob/develop/adr/README.md) |
| 18 ADR transversales (0001 a 0019, sin el 0016) | [adr](https://github.com/Discordia-Grupo-16/docs/tree/develop/adr) |
| ADR de servicio | En los repositorios `api-gateway`, `identity` y `community` (ver A.1) |

### A.4 Procesos, infraestructura y entregas

| Qué | Ubicación |
| --- | --- |
| Convenciones, definición de terminado y flujo de git | [procesos](https://github.com/Discordia-Grupo-16/docs/tree/develop/procesos) |
| Contrato de integración continua | [contrato-ci.md](https://github.com/Discordia-Grupo-16/docs/blob/develop/arquitectura/contrato-ci.md) |
| Contexto y catálogo de servicios | [contexto.md](https://github.com/Discordia-Grupo-16/docs/blob/develop/arquitectura/contexto.md) y [servicios.md](https://github.com/Discordia-Grupo-16/docs/blob/develop/arquitectura/servicios.md) |
| Infraestructura (Terraform y Docker Compose) | [infra](https://github.com/Discordia-Grupo-16/docs/tree/develop/infra) |
